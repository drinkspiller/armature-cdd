# Multi-Expert Review-and-Repair Loop & Host Adapter (`ADR 0015`)

This reference defines the 3-Tier Runtime-Polymorphic Review-and-Repair Loop
with **3-Arm Cross-Family Tournament**, **Peer Cross-Grading & Adversarial
Falsification**, and **Borda Synthesis** used by `/arm-review`
(`Steps 2.1, 2.3-2.4, 3.1`) and `/arm-implement` (`Step 3.6` Pre-Closeout Gate).

## 1. Adaptive Sizing Gate (`TINY` Fast-Path vs. `STANDARD` Tournament)

-   **`TINY` Fast-Path (`< 30` modified LoC across code/configs, docs/markdown
    only, or `--fast` passed):** Run deterministic linters (or any active host
    review adapter) plus a single direct line-by-line audit against
    `references/deep_review_checklists.md` and `spec_and_adr_verifier`, skipping
    multi-round subagent fan-out.
-   **`STANDARD / HIGH-RISK` (`>= 30` modified LoC touching code/configs):** Run
    the full **3-Round Cross-Family Tournament** below.

## 2. 3-Tier Runtime Polymorphism & Round 1 Parallel Discovery

-   **Tier 1 (Optional Host Review Adapter — When Active):** If the active host
    environment provides an automated review-loop adapter, run it as **Arm A**
    (`start_new_loop=true` on `iteration == 1`, `start_new_loop=false` on
    `iteration > 1`; counting findings strictly via top-level `len(comments)`
    and verifying each citation exists on disk within `±25` lines of modified
    diff hunks) in parallel with blinded Arm B, blinded cross-family Arm C, and
    `spec_and_adr_verifier`.
-   **Tier 2 (Native Multi-Persona Parallel Tournament — Default Multi-Agent
    Path):** Dispatch parallel read-only subagents (`workspace: "inherit"`,
    mapped across supported harnesses: Claude Code `Task`, OpenCode
    `@explore`/`@scout`, Codex `explorer`, Antigravity `invoke_subagent`):
    -   **Arm A (`deterministic_linter_runner`):** Executes the repository's
        configured formatters, static analyzers, and linter checks from
        `tech-stack.md` / `workflow.md` (alongside any optional host review
        adapter when present).
    -   **Arm B (Adversarial & State-Machine Critic — Blinded,
        `include_intent: false`):** Spawn a read-only critic applying every
        section of `references/deep_review_checklists.md` §A plus any harvested
        static-analysis, mutation, or coverage leads, tracing callers,
        validators, sibling repositories, and cited companion changes.
    -   **Arm C (Cross-Family Architecture, Necessity & Test Critic — Blinded,
        `include_intent: false`):** Spawn a cross-family read-only critic
        (routed to a distinct model family when supported by the harness,
        falling back to the primary model otherwise). Instruct Arm C to perform
        a **blank-sheet cold read of the raw diff FIRST** without checklist
        anchoring, and *then* apply every section of
        `references/deep_review_checklists.md` §B and harvested analyzer leads.
    -   **Parallel CDD Context Verifier (`spec_and_adr_verifier`,
        `include_intent: true`):** Audits `spec.md`, `plan.md`, `adr/*.md`,
        `terms.md`, `manual_testing.md`, and active `legacy_fences`.
    -   **Required Candidate Contract (Arms B & C):** Every finding must carry
        `file_path`, 1-based `line_number`, `severity`, verbatim code quote on
        disk, diff attribution (`INTRODUCED` vs. `PRE-EXISTING` at base),
        concrete failure scenario, and a **source-verified replacement code or
        unit-test snippet**.
-   **Tier 3 (Single-Thread Sequential Pass):** Execute deterministic linters,
    the blinded §A/§B checklist audits, and `spec_and_adr_verifier` sequentially
    in-thread when subagents are unavailable.

## 3. Round 2 Peer Cross-Grading & Round 3 Borda Synthesis

-   **`0`-Finding Fast-Path:** If all arms return `0` findings in Round 1, skip
    Rounds 2–3 and exit the pass cleanly.
-   **Round 2 — Counter-Evidence Cross-Grading (Peer Cross-Grading):** Bundle
    candidate findings from all arms (`Response A`, `Response B`, `Response C`)
    and send them in parallel to Arm B and Arm C (telling each which response is
    its own, using subagent follow-up messaging when supported or a fresh
    cross-grading pass otherwise). Each peer cross-examines the *other* arms
    against files on disk, applying the **counter-evidence-only drop rule**:
    mark a finding `FALSIFIED` **only** with a `file:line` and verbatim quote
    proving the path is unreachable, already handled, pre-existing unchanged base
    code, out-of-diff, or mandated by an ADR/spec (never drop valid
    test-falsifiability, mutation-testing, i18n, or ARIA catches as
    minor/style). Mark all other verified findings `KEEP` with a 1-line proof,
    and return a scorecard (`A-F`, `1-100`, peer rank excluding self-votes).
-   **Round 3 — Borda Synthesis & Mechanical Citation Gate:** Compute mean peer
    Borda points (normalized by peer ballot count), merge all peer-verified
    `KEEP` findings across all arms (never dropping a unique verified `KEEP`
    defect from a lower-ranked arm), cluster by `(file_path, ±10 lines)`,
    mechanically verify every surviving line number and verbatim quote on disk,
    and map to `P0-P3 × S0-S3`.

## 4. Selective Author-Intent Blinding & Spec/ADR Precedence

-   **Blinded General Reviewers (`include_intent: false`):** General code
    critics (Arms A, B, C) inspect the raw VCS diff and touched files without
    `spec.md` or conversational rationales so they judge code on its own merits.
-   **Context-Aware CDD Verifier (`include_intent: true`):** Only
    `spec_and_adr_verifier` reads `spec.md`, `plan.md`, `adr/*.md`, `terms.md`,
    and `legacy_fences`.
-   **Spec/ADR Precedence Rule:** If a blinded reviewer's suggestion contradicts
    an explicit requirement in `spec.md` or an `ACCEPTED` ADR, mark the finding
    `status: skipped_spec_adr_precedence` with a citation to the governing
    spec/ADR section.

## 5. Four Repair Safety Circuit Breakers (`max_iterations = 3`)

1.  **Legacy-Boundary Context Fence Firewall:** Never apply a review fix that
    edits a deprecated path listed in `legacy_fences`
    (`status: blocked_by_legacy_fence`).
2.  **Spec & ADR Immutability:** Automated repair passes may only edit
    implementation/test files, never `spec.md`, `plan.md`, or `adr/*.md`
    (`status: deferred_spec_conflict`).
3.  **Unit-Test Regression Reversion & Anti-Oscillation Ledger:** Run unit tests
    after each repair pass; if tests fail or a file/line oscillates across
    passes, revert the offending hunk and mark
    `status: reverted_test_regression`.
4.  **Final-Pass Application, Post-Fix Delta Check & Doc Hygiene:** Always apply
    valid fixes found on the final pass, re-run affected unit tests, run the
    repository's configured Markdown formatter on every modified `.md` file
    (including `armature/*.md`), and verify `armature/tracks.md`,
    `metadata.json`, and `armature/active_context.md` statuses agree before
    sealing `review.md`. On localized follow-up passes (`< 30` newly changed
    LoC), re-verify with Arm A plus one focused verifier pass running a
    **Post-Fix Delta Self-Check** on the edited hunks (checking upstream caller
    i18n dataflow, sync-throw guard cleanup, destroyed-component callbacks, and
    real entry-point test falsifiability) rather than re-running a full 3-round
    tournament.
