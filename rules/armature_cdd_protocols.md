# CDD Protocols (Drift Scan, ADR Capture, Per-Directory Context)

> Loaded on demand by Armature skills. Not an always-on rule.

## 9. Pre-Execution Drift Scan

After completing context loading (items 1–7), and before executing the invoked
skill's primary protocol, perform a lightweight drift check:

1.  **Diff stat:** Run a VCS diff stat (`git diff --stat`) against the last
    Armature / Conductor checkpoint commit (or HEAD if no checkpoint exists).
    This yields the list of files with uncommitted or recent changes.
2.  **Scope matching:** For each changed file, scan the loaded ADRs in
    `{PROJECT_CONTEXT_DIR}/adr/*.md` and directory context files for scope
    annotations that reference the changed file or its parent directory.
3.  **Targeted read:** For each scope match, read the changed file and the
    matching ADR decision statement or confirmation rule. Check for
    surface-level contradictions (e.g., ADR says "use WebSocket for mutations"
    but the file adds a direct REST call).
4.  **Fixture & Schema Conformance:** For database mutation scripts, reset
    utilities, or test fixtures, verify table names, column types, and enum
    literals against authoritative schema declarations (Protobuf definitions,
    SQL DDL, ORM models, or type interfaces). Verify that CLI tool wrappers obey
    execution constraints (e.g., single-statement execution vs batch piping).
    -   **4b. UI Flow Altitude & Token Drift Check (`ADR 0021`):** When a track
        spec contains `## User Flows`, validate it via `validate_flow_specs.py`
        for Altitude leaks (raw hex/px in behavioral flows), 4-question step
        completeness, and UI Stack edge-state coverage. When `DESIGN.md` exists,
        flag added (`+`) UI lines introducing unapproved hex literals as
        `[WARNING] Token Drift` (falling back to `product-guidelines.md` on
        legacy repos without `DESIGN.md`).
    -   **4c. Multi-Directory Watermark & Non-Armature Change Scan
        (`ADR 0023`):** In `/arm-drift`, discover all owned code and docs
        directories from `## Owned Project Directories` in `tech-stack.md` (with
        automatic fallback from non-legacy referenced paths) and scan submitted
        commits since `drift_watermark` in `.api_surface_cache.json` via
        `skills/arm-drift/scripts/scan_project_drift.py`. Auto-sync mechanical
        index links and the watermark in Tier A, and batch undocumented teammate
        code comments/docstrings, human doc updates (`docs/`, `README.md`), and
        candidate ADRs behind one Tier B `ask_question` confirmation gate before
        writing prose or editing source files.
5.  **Two-Tier Drift Classification & Resolution (Auto-Update & Notify by
    Default on Mechanical Drift):**
    -   **Tier A — Mechanical & Deterministic Documentation Drift (Auto-Update &
        Notify by Default — Zero Permission Prompt):**
        -   *Included items:* Stale track status in `tracks.md` /
            `metadata.json` (`[~]` $\to$ `[x] Completed` when all `plan.md`
            tasks are `[x]` and the commit/PR is on `HEAD`), multi-line `: :`
            wrapped Markdown tables in `tracks.md` / `index.md` missing
            `<!-- mdformat off(prevent table wrapping) -->` /
            `<!-- disableFinding(LINE_OVER_80) -->`, missing `tracks.md` /
            `index.md` / `sitemap.md` links for existing tracks, ADRs, or human
            docs, additive `.api_surface_cache.json` (including compact
            `drift_watermark` per `ADR 0023`) and `terms.md` symbol sync, and
            installer/packaging manifest arrays (`install.sh`, `install.bat`,
            `plugin.json`, `README.md`).
        -   *Default behavior (unless `--check` / `--report-only` is passed):*
            Automatically apply all Tier A fixes in-place via
            `replace_file_content` / `write_to_file` in the **exact same turn**
            without calling `ask_question`, update
            `{ARTIFACT_DIR}/arm_status.md` in lockstep if it exists in the
            session, and notify the user in chat
            (`✅ Fixpoint Reached (N mechanical drift issue(s) auto-updated)`
            with a bulleted list of applied updates).
        -   *Read-only CI exemption (`--check` / `--report-only`):* Perform zero
            repository file mutations and output pass/fail status.
    -   **Tier B — Semantic / Architectural Contradictions, Breaking Removals &
        Fence Decisions (Interactive `ask_question` Gate):**
        -   *Included items:* Source code contradicting an active ADR
            (`adr/*.md`) or approved `spec.md` (`CB2`), breaking public API
            symbol removals (`[ERROR] Breaking API Surface Change` requiring a
            MAJOR semver bump), `[WARNING] Diff-to-Tag Mismatch` (`ADR 0010`),
            unauthorized edits inside `<deprecated_path>`
            (`[BLOCKING] Legacy Fence Violation`, `CB1`), a fenced directory
            deleted from disk (`[DRIFT] Stale Legacy Fence`, `VAL_LF_04`), or
            grouped undocumented teammate code comments/docstrings and human doc
            (`docs/`/`README.md`) prose updates (`ADR 0023`).
        -   *Behavior:* Auto-apply any co-occurring Tier A mechanical fixes
            first, NEVER silently rewrite an approved `ADR` or `spec.md`,
            present a `> [!WARNING]` callout naming the ADR/rule, the file, and
            the contradiction, and use `ask_question`:
            *   For ADR/spec contradictions: `["(Recommended) Fix the code now",
                "Update the ADR", "Acknowledge as tech debt and proceed", "Show
                me the details"]`.
            *   For grouped undocumented code and human doc sync batches
                (`ADR 0023`): `["(Recommended) Document all listed code and doc
                gaps now", "Update human and Armature docs only (skip source
                code comments)", "Log gaps in arm_drift.md and update watermark
                only", "Show full details for each gap before deciding"]`.
        -   Handle the selection:
            -   **Fix the code now**: Apply a targeted fix before proceeding
                with the originally invoked command.
            -   **Update the ADR**: Draft an update or amendment to the relevant
                ADR and enter a Draft Review Loop.
            -   **Acknowledge as tech debt**: Log the divergence in the active
                track's `spec.md` under a `## Tech Debt` section (create if
                absent) and proceed.
            -   **Show me the details**: Display the full ADR text and the
                relevant diff, then re-present the resolution options.
6.  **No drift:** If no scope matches are found or no contradictions are
    detected, proceed silently — no output overhead.

## 10. ADR Capture Protocol

Architectural decisions and non-negotiable behavioral contracts (ordering
constraints, null-check requirements, state guards, initialization rules) must
be recorded in `{PROJECT_ROOT}/{PROJECT_CONTEXT_DIR}/adr/NNNN-slug.md`.

### 3-Pillar Invariant Taxonomy

To prevent both missed architectural records (spec enclosure) and ADR
hyper-inflation (bloat), decisions must satisfy at least one of three
qualification pillars:

1.  **Cross-Cutting Invariant:** Establishes a convention, contract, or state
    invariant that constrains future tracks or touches multiple components
    (e.g., optimistic UI rollback rules, error-envelope schemas, multi-tab
    sync).
2.  **Architecture / Dependency Binding:** Binds the repository to a storage
    engine, transport protocol, or third-party library that would be costly to
    rip out later (e.g., SQLite WAL, WebSocket vs. SSE, Protobuf vs. JSON).
3.  **Negative Constraint (Discarded Alternative):** Rejects an obvious,
    standard pattern due to a subtle project gotcha or race condition (e.g.,
    forbidding `sessionStorage` because it does not sync across tabs).

Decisions failing all three (local component markup, single route slugs, error
strings, styling) are classified as `[Track Spec Only]`.

### Capture Triggers

ADR capture operates across a dual-stage lifecycle alongside targeted in-flight
hooks:

1.  **Phase 5c Pre-Spec ADR Triage Gate** (`/arm-new-track` Step 5c):
    Immediately after Phase 5b Devil's Advocate resolves, the agent audits all
    settled decisions recorded in `spec.md` (`## Settled Decisions`) against the
    3-Pillar Taxonomy.
    -   *Silent Zero-Candidate Bypass:* If zero decisions qualify, the agent
        silently transitions to Step 6 without an extra modal turn.
    -   *Interactive Triage Table:* If candidates qualify, outputs
        `### ADR Candidate Triage Table` and prompts via a multi-select
        `ask_question` modal in a single turn.
2.  **Stage 2 Track Closeout Harvest** (`/arm-implement` Step 4): During living
    documentation sync, the agent scans the final diff and verified test
    runbooks for emergent invariants introduced during implementation, offering
    to capture them or update ADR confirmation checklists.
3.  **During implementation** (`/arm-implement` Step 3): when the agent writes a
    guard, assertion, or safety constraint that extends beyond the active track.
4.  **During review** (`/arm-review` § 2.4): when a correctness finding implies
    an architectural rule or race condition fix.
5.  **User-initiated**: when the user explicitly states a non-negotiable rule.

### In-Flight Capture Interaction

At in-flight trigger points (triggers 3–5), the agent follows this protocol:

1.  Identify the architectural decision or behavioral contract (ordering
    constraint, state guard, initialization requirement).
2.  Present via `ask_question` with a randomized prompt:
    *   "This establishes an architectural rule: '{description}'. Record an
        ADR?"
    *   "A load-bearing constraint worth preserving: '{description}'. Capture it
        as an ADR?"
    *   *Options*: `["Yes — draft an ADR", "Yes, but rephrase it", "No —
        track-specific only"]`
3.  If accepted:
    -   Check **both** `{PROJECT_ROOT}/{PROJECT_CONTEXT_DIR}/adr/` on disk
        (`max(NNNN) + 1`) **and** pending VCS work (active branches, worktrees,
        stacked commits, and open pull requests touching `adr/`) before claiming
        the next sequential number (e.g., `0003-slug.md`). In parallel branches
        or isolated worktrees where another change may claim the next number
        before merge, save provisionally as `DRAFT-<track_id>-<slug>.md` (for
        example, `adr/DRAFT-dark-mode-theme-tokens.md`) and promote right before
        PR creation/merge after re-verifying uniqueness.
    -   Draft the ADR following standard MADR format (`Status`, `Date`, `Track`,
        `## Context`, `## Decision`, `## Considered Options`, `## Consequences`,
        `## Confirmation`).
    -   Save to `{PROJECT_ROOT}/{PROJECT_CONTEXT_DIR}/adr/NNNN-slug.md` (or
        `DRAFT-<track_id>-<slug>.md` if provisional). When promoting a
        provisional `DRAFT-` ADR, rewrite both the `# ADR NNNN:` H1 heading and
        any inbound links referencing the old `DRAFT-*.md` path (such as in
        `index.md`, `spec.md`, and `plan.md`) alongside the rename.

## 11. Per-Directory Context Protocol

For complex project modules, per-directory context reduces the context loading
tax by scoping what the agent reads to what's relevant for the current task.

### Section Format

Armature manages a `## Armature Context` (or legacy `## Conductor Context`)
section inside existing agent context files (`GEMINI.md`, `CLAUDE.md`,
`AGENTS.md`, or `AGENT.md`). The section is delimited by boundary comments:

```markdown
<!-- Armature Context: START (manual edits go above this line) -->
## Armature Context

### Purpose
{1-2 sentences describing the directory's role}

### Local Rules
{Directory-scoped rules, handler conventions, and failure handling policies}

### Relevant ADRs
- [ADR-NNNN: Title](file:///armature/adr/NNNN-slug.md)

### Key Types
{Primary exported types, classes, and functions}

### Term Overrides
{Terms used differently in this directory vs project-level terms.md}
<!-- Armature Context: END (manual edits go below this line) -->
```

### Multi-File Discovery & Creation

Before modifying files in a directory for the first time in a track, check
case-insensitively for existing agent context files: `GEMINI.md`, `CLAUDE.md`,
`AGENTS.md`, or `AGENT.md`.

-   **Discovery**: If any of these files exist and contain a
    `## Armature Context` or `## Conductor Context` section, use that file and
    do NOT prompt to create a new one.
-   **Appending**: If exactly one of those files exists but lacks a context
    section, append the `## Armature Context` section to that existing file
    rather than creating a second context file.
-   **Creation & Architectural Justification**: Do NOT automatically prompt to
    create a context file based on arbitrary file counts. Only prompt if there
    is a concrete architectural justification (multiple interacting services,
    complex stateful controllers, subtle local rules, or domain gotchas). If
    multiple files exist without a context section or if creating a new file
    from scratch, prompt the user via `ask_question` to select their preferred
    filename (`GEMINI.md`, `AGENTS.md`, `AGENT.md`, `CLAUDE.md`).
-   **Simple Directories**: If the directory is simple (straightforward UI
    components, simple utilities, or basic CRUD wrappers), skip prompting
    entirely.

### Loading

See context loading item 8 in `armature_protocol.md` §0a. The agent reads the
nearest context file (`GEMINI.md`, `CLAUDE.md`, `AGENTS.md`, or `AGENT.md`)
containing a `## Armature Context` or `## Conductor Context` section in the
parent directory chain of each file the current task touches. Innermost
directory wins.

### Updates

At phase checkpoints, if the agent added new exports or discovered new local
rules in a directory, propose appending them to the directory's context file
section. Only modify content between the START and END boundary comments.

--------------------------------------------------------------------------------

## 4. Automated Live-Application Screencast & Screenshot Capture (`ADR 0019`)

When running `/arm-review` Step 2.5 (detailed in
`skills/arm-review/references/screencast_adapter.md`):

-   **Risk-Scoped Triggering:** Automatically skip recording prompts on pure
    documentation, configuration, or backend refactor tracks (unless `--record`
    is passed). On visual-only `[Micro-Verification Plan]` tracks, offer static
    screenshot capture (or a single-clip spot check when motion is modified); on
    stateful UI and end-to-end tracks, offer a multi-scenario timelapse
    screencast reel (`.mp4`, `.webm`, and `1080px` `.gif`).
-   **Live-Server & Prerequisite Pre-Flight:** Require a live `localhost` HTTP/S
    server (`file://` and `data:` HTML mocks rejected outside `/prototype`).
    Verify port reachability and required binaries (`google-chrome`/`chromium`/
    `playwright`, `ffmpeg`, `gifsicle`) before recording, and prompt via
    `ask_question` before auto-starting servers or installing tools.
-   **TrustedTypes-Safe Overlays, Timelapse & Secret Scrubbing:** Construct
    `#cdp-demo-overlay-root`, `#cdp-demo-caption-hud`, `#cdp-demo-target-box`,
    and `#cdp-demo-cursor` exclusively via `document.createElement` and
    `document.createElementNS` (zero `.innerHTML`), mask password/token/secret
    DOM inputs and URL query/hash parameters prior to frame capture, compress
    extended async waits (`4x-10x`) via `wait_for_js(...,
    capture_interval_s=0.6)` with diagnostic frame capture + spawned server
    cleanup on timeout/error, stage clips per scenario (`scenario_<id>.mp4`) for
    selective re-recording, and require manual preview confirmation before
    remote publishing.
