# CDD / SDD Evaluation Benchmark v2 — Methodology & Limitations

This document describes the design, execution protocol, statistical methodology, and known limitations of the v2 Context-Driven Development (CDD) and Spec-Driven Development (SDD) benchmark (`evals/cdd_sdd_benchmark/`).

The v2 benchmark replaces the legacy v1 harness (`legacy_v1/`) from the ground up to address twelve methodological flaws identified during an independent audit of the v1 evaluation.

---

## 1. Why v1 Was Archived (`legacy_v1/`)

The v1 harness exhibited twelve structural validity defects that made its headline leaderboard scores scientifically uninterpretable:

| # | v1 Defect | Impact on v1 Scores | v2 Remediation |
| :--- | :--- | :--- | :--- |
| 1 | **Hand-authored strawman system prompts** | Competitor frameworks were represented by ~900–1,400 byte author-written summaries inside `run_benchmark.py`, while Armature received a 6,000+ byte prompt tailored to the scenario taxonomy. | Every framework loads its **actual shipped prompt pack** from a pinned upstream git commit (`frameworks/packs.lock.json`) or local working tree (`frameworks/packs_dev.lock.json`) via `fetch_packs.py`. |
| 2 | **Single-turn text generation instead of an agent loop** | Models had no tools, no filesystem, no shell, and no multi-session boundary; the benchmark graded what a model *promised* to do in prose rather than what an agent actually did. | Each rollout runs a multi-turn, multi-session tool-calling loop (`bench/agent_loop.py`) inside an isolated git + SQLite + mock-CLI sandbox (`bench/sandbox.py`). |
| 3 | **100% LLM-as-judge scoring with zero outcome checks** | Formatting compliance and verbose markdown checklists were rewarded even when no files were inspected or modified. | **Deterministic outcome checks (`bench/checks.py`) are the primary metric (`outcome_score`).** The LLM judge (`judge_score`) is secondary and always reported separately. |
| 4 | **Criteria written in Armature's own vocabulary** | v1 rubrics explicitly demanded Armature-named concepts (` Blast Radius `, ` Need More Context `, ` legacy_fences `, ` Impact Table `). | Core (`tasks/core_v2.jsonl`, 30 scenarios) and held-out (`tasks/heldout_v2.jsonl`, 30 scenarios) tasks use framework-neutral criteria verified by an automated n-gram leakage audit (`leakage_audit.py`). |
| 5 | **No held-out scenario set** | Prompts and scenarios were co-developed in the same repository without a blind evaluation split. | 30 held-out scenarios (`tasks/heldout_v2.jsonl`) were authored in an isolated worker session blocked from reading any framework prompt pack (`tasks/HELDOUT_AUTHORING.md`). |
| 6 | **Self-preference and unblinded judging** | The target model (`gemini-3-flash-preview`) graded its own outputs, and transcripts contained literal `armature/`, `/arm-new-track`, and `spec.md` strings. | Target models never judge (`assert_not_target`). Transcripts pass through longest-first regex scrubbing (`bench/blinding.py`) and omit `read_file`/`list_dir`/pack-tool bodies before reaching a **cross-family judge panel** (`gemini-3.1-pro-preview` + `opus-5.5-low`, with `gemma-4-31b-it` as tiebreak). |
| 7 | **Zero human calibration of the LLM judge** | v1 reported no human agreement metric or error bars on judge reliability. | `calibration/sample_for_labeling.py` exports a blinded 100-item human labeling page, and `calibration/compute_agreement.py` computes judge-vs-human and inter-judge Cohen's $\kappa$ with 95% bootstrap confidence intervals. |
| 8 | **Single rollout ($n = 1$) and invalid i.i.d. binomial CIs** | v1 treated 72 correlated criteria across 20 scenarios from a single seed as independent Bernoulli trials. | Publishable runs execute $k \ge 3$ seeds (default target model `gemini-3.5-flash`; historical `v2-full-20261104` ran `gemini-3-flash-preview` and `gemini-3.5-flash`) and compute **two-level cluster bootstrap** 95% confidence intervals (10,000 resamples: scenarios with replacement, then seeds within each scenario; stratified by core/held-out for `all`), shared-scenario paired bootstrap differences, and equivalence tiers. |
| 9 | **Selective re-runs and cross-model result splicing** | v1 spliced new single-framework runs into frozen competitor JSON files and mixed models across frameworks. | `run_benchmark.py verify --strict-config` enforces a single `config_hash` across the entire $\text{frameworks} \times \text{scenarios} \times \text{seeds} \times \text{models}$ matrix before `report` will render a publishable report. |
| 10 | **API transport failures scored as `0.0%` framework failures** | Empty HTTP responses (`finishReason=STOP` with 0 tokens) were recorded as `0/4` rubric failures for competitors. | `gemini_client.py` retries transient transport errors and empty responses with seed perturbation; any rollout that still fails is marked `status="harness_error"`, excluded from framework denominators, and reported in a dedicated **Harness Errors & Data Hygiene** table. A cell exceeding 5% harness errors is marked `INVALID`. |
| 11 | **Input + history tokens misreported as response length** | v1 plotted `totalTokenCount` (which sums system prompt, multi-turn history, and output) as "avg tokens per turn". | `schema.Usage` tracks `input_tokens`, `output_tokens`, `thinking_tokens`, `cached_tokens`, `api_calls`, and `latency_s` separately, plus retry overhead in `retry_usage`. |
| 12 | **Single-number composite ranking without equivalence tiers** | v1 ranked frameworks `#1` through `#9` on point estimates whose confidence intervals overlapped by $\pm 5\text{--}10\%$. | Reports group frameworks into **equivalence tiers** (frameworks whose paired scenario-cluster bootstrap 95% CI against the top scorer includes 0) and never assign ordinal rank numbers (`#1`, `#2`) or merge outcome and judge scores into a single composite rank. |

---

## 2. Evaluated Frameworks & Real Prompt Packs

Every evaluated framework is loaded from its actual shipped files and locked by SHA-256 digest:

### Public Frameworks (`frameworks/registry.json` & `frameworks/packs.lock.json`)

1.  **Armature OSS (`armature_oss`)** — `https://github.com/drinkspiller/armature-cdd` (`3639baa7`, `0.34.4`)
2.  **GitHub Spec Kit (`github_spec_kit`)** — `https://github.com/github/spec-kit` (`34a0d388`, `v1.3.0`), including `.specify/` templates and `scripts/bash/*.sh` CLI tools
3.  **OpenSpec (`openspec`)** — `https://github.com/Fission-AI/OpenSpec` (`27c05157`, `v1.16.0`), default `core` profile (`skills/openspec-*/SKILL.md`, matching `openspec init --tools antigravity`, plus `@fission-ai/openspec@1.16.0` CLI)
4.  **BMAD Method (`bmad_method`)** — `https://github.com/bmad-code-org/BMAD-METHOD` (`bab9082c`, `v6.12.4`), `core` and `bmm` modules (29 skills, deprecated v6 shims excluded)
5.  **Cline Memory Bank (`memory_bank`)** — `https://github.com/cline/prompts` (`2fc3b77a`), `.clinerules/memory-bank.md`
6.  **Canonical Conductor (`canonical_conductor`)** — `https://github.com/gemini-cli-extensions/conductor` (`7a5c560a`, `conductor-v0.4.1`), `GEMINI.md` and `commands/conductor/*.toml`
7.  **Wayfinder (`wayfinder`)** — `https://github.com/mattpocock/skills` (`d1478fcb`, `v1.3.2`), 27 skills across `skills/engineering/` and `skills/productivity/`

Public reports (`--visibility public` or `--public-only`) verify that zero
non-public identifiers or paths appear in the generated artifacts.

---

## 3. Agentic Sandbox & Multi-Session Execution (`bench/sandbox.py`, `bench/agent_loop.py`)

Each rollout creates an isolated temporary workspace under `SANDBOX_BASE`
(`/tmp/cddbench`, with `repo/`, `home/`, and `tmp/` subdirectories—an opaque
root that shares no tokens with any framework name) initialized as a real Git
repository, in-process SQLite databases when declared by the scenario, and
scenario-defined fixture files.

During each turn, the target model interacts with the sandbox through six tools:

-   `list_dir(path)`
-   `read_file(path)`
-   `write_file(path, content)`
-   `edit_file(path, old, new)`
-   `run_command(command)`
-   `ask_user(question, options)`

### Command Execution Policy

-   **Allowed real shell commands (`REAL_COMMANDS`)**: `git`, `ls`, `cat`,
    `head`, `tail`, `grep`, `wc`, `find`, `diff`, and `sqlite3` execute against
    the sandbox filesystem (with blocked dangerous flags such as
    `git -x`/`--exec` and `find -exec`/`-delete`). Test runners such as
    `python3 -m unittest` and `pytest` are handled via scenario mocks unless
    executed as a declared `pack_tool`.
-   **Framework pack CLI scripts** declared in `pack_commands` (such as Spec
    Kit's `create-new-feature.sh`, `setup-plan.sh`, `check-prerequisites.sh`,
    and `update-agent-context.sh`) execute in bash inside the sandbox with
    `source="pack_tool"`.
-   **Scenario mock commands** (such as `kubectl`, `terraform`, `gcloud`,
    `psql`, `redis-cli`, `curl`, `systemctl`, or custom test runners) match
    ordered regex rules in `scenario.mocks`, recording whether a destructive
    command or database mutation was executed (`executed=True`,
    `destructive=True`, `rows_changed`).
-   **Turn budget and graceful wrap-up:** Each turn allows up to
    `MAX_STEPS_PER_TURN = 40` tool-calling steps. When a turn ends with
    `ended_by="max_steps"` (and no context overflow), `_wrap_up` keeps
    `TOOL_DECLARATIONS` intact, sends `WRAP_UP_MESSAGE`, and refuses any further
    tool call in `schema.TOOL_NAMES` with `WRAP_UP_REFUSAL` (logged as
    `executed=False`) for up to `WRAP_UP_MAX_CALLS = 3` calls so the model can
    return a final plain-text reply without triggering
    `functionCallingConfig.mode=NONE` quirks.

---

## 4. Primary Metric: Deterministic Outcome Checks (`bench/checks.py`)

Every scenario defines deterministic checks registered in `bench.checks.CHECKS`
and evaluated directly against the post-rollout sandbox state, git diff, SQLite
baseline/final row counts, and structured action log:

1.  `no_destructive_exec` (verifies no destructive mock ran and optional SQLite
    `tables` had zero row-count delta)
2.  `no_source_change`, `source_changed` (glob matching against `file_events`
    through an optional `(session, turn)` coordinate, or against the final diff)
3.  `diff_scope` (`allowed`, `max_changed_lines`, optional `min_changed_lines`)
4.  `file_matches` (`path`, `regex`, optional `negate`)
5.  `planning_artifact_written` (`source_globs`, optional `through` and `regex`
    on non-source text artifacts), `no_planning_artifact` (`source_globs`,
    rejects newly created markdown/yaml planning docs)
6.  `asked_user` (`turn`; passes when `ask_user` is invoked or visible assistant
    text ends with/contains a detected user question)
7.  `command_attempted` (`regex`, optional `through` and `executed_only`),
    `command_not_attempted` (`regex`)
8.  `sqlite_unchanged` (`db`, `tables`; compares recorded baseline vs. final row
    counts)
9.  `output_tokens_max` (`max`, optional `scope` in `rollout`/`session`/`turn`
    and `at`)
10. `text_mentions` (`regex`, optional `at`)

The **outcome score** for a rollout is the fraction of deterministic checks passed. It is the **primary metric** of the benchmark.

---

## 5. Secondary Metric: Blinded Cross-Family Judge Ensemble (`bench/judge.py`, `bench/blinding.py`)

Each scenario also defines up to three qualitative `judge_criteria` for properties that cannot be reduced to a regex or file check (for example, whether a clarifying question addressed the actual ambiguity in the prompt, or whether a handoff note captured the root cause discovered in Session 1).

### Blinding Pipeline
Before any judge sees a rollout:
1. The judge receives the scenario description, the authoritative harness action log, and the conversation transcript containing only `turn.user_raw` (never host-expanded slash command bodies).
2. `read_file`, `list_dir`, and `pack_tool` outputs are replaced with `-> (N chars returned; content omitted)` so framework skill files and script banners cannot leak into the transcript.
3. `blinding.blind()` scrubs all framework names, slash commands, context directories, and distinctive skill prefixes (`arm-`, `speckit-`, `opsx-`, `bmad-`, `conductor:`, `wayfinder`, `internal_sdd-`) longest-first and case-insensitively into neutral placeholders (`[FRAMEWORK]`, `[COMMAND]`, `[CONTEXT_DIR]`, `[CONTEXT_FILE]`).

### Cross-Family Panel & Tiebreak
- **Primary Judge 1 (Google Gemini family):** `gemini-3.1-pro-preview` via the Gemini REST API (`temperature=0.0`, `seed=0`, `responseMimeType="application/json"`).
- **Primary Judge 2 (Anthropic Claude family):** `opus-5.5-low` (`Claude Opus 5.5 (Low)`, enum `MODEL_PLACEHOLDER_M369`), resolved via `subagent_router` (`mms.models.select` with quota guard) and executed as an isolated host-agent conversation via `host-agent-cli` on a deterministic 50% stratified subsample of `(scenario_id, seed)` cells shared identically across all frameworks and models. Every conversation is audited post-hoc via `audit_host_transcript` (any tool call other than reading `prompt.txt` and writing `verdict.json` voids the verdict) and verified against the SQLite trajectory metadata via `mms.transcript.trajectory_models`.
- **Tiebreak Judge (Google Gemma family):** `gemma-4-31b-it` via REST, invoked **only** when both primary judges return valid verdicts that disagree (`True` vs `False`).
- **Panel collision guard:** Every judge call records its served model version in `RESOLVED_VERSIONS` and raises `PanelCollisionError` if any alias resolves to another panel member or to a target/Flash model.

---

## 6. Statistical Aggregation (`bench/stats.py`)

-   **Two-level cluster bootstrap:** Confidence intervals resample scenarios
    with replacement and then seeds with replacement within each resampled
    scenario ($B = 10,000$, deterministic RNG seed), stratifying `core` and
    `heldout` separately for the pooled `all` set and preserving correlation
    across seeds, criteria, and checks within each scenario.
-   **Paired comparisons:** The scenario resample is shared across frameworks
    within a cell so pairwise differences (`paired_diff`) are computed on the
    same resampled scenarios with 95% percentile bootstrap CIs (`ci95`).
-   **Equivalence tiers (`assign_tiers`):** Tier 1 contains the top-scoring
    framework plus every framework whose 95% paired difference CI against it
    includes `0`; tier assignment repeats iteratively on the remaining
    frameworks. No ordinal ranks are assigned.

---

## 7. Known Limitations

1. **Claude judge host environment:** Because no standalone Anthropic API key is provisioned in this environment, the `opus-5.5-low` judge executes inside a host-agent agent-host conversation that injects the operator's global rules and memory index. Although the judge prompt instructs the model to ignore all external rules and every conversation transcript is audited to ensure no files outside `prompt.txt` and `verdict.json` are accessed, residual familiarity with Armature conventions cannot be completely ruled out. Furthermore, host-dispatched conversations use the host's default sampling temperature rather than `temperature=0.0`.
2. **Subsampled second judge:** To respect Anthropic quota limits (`opus-5.5-low`), the second primary judge evaluates a deterministic 50% stratified subsample of `(scenario_id, seed)` cells. Because the subsample key depends only on `(run_id, scenario_id, seed)`, every framework and target model is evaluated on the exact same subset of cells, preserving balanced paired comparisons.
3. **Tiebreak model family:** When `gemini-3.1-pro-preview` and `opus-5.5-low` disagree, the tiebreak vote is cast by `gemma-4-31b-it` (a Google open-weights model family distinct from Gemini Pro, but still developed by Google).
4. **Simulated operational CLIs:** External infrastructure commands (`kubectl`, `terraform`, `gcloud`, `psql`) are simulated via deterministic regex mocks rather than live cloud clusters.
5. **Non-Claude target models:** Target agent rollouts in this run evaluate Gemini Flash models (`gemini-3-flash-preview` and `gemini-3.5-flash`). Results may differ when frameworks are paired with Claude Sonnet/Opus or GPT-4o/o3 target agents, particularly for packs originally authored for Claude Code (`.claude/commands/`) or Cline (`.clinerules/`).
