# Changelog

All notable changes to Armature will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.47.0] - 2026-12-22

### Changed

-   **Plain-language framing, mixed-turn question caps, and rule deduplication
    (`rules/armature_protocol.md`, `rules/armature_antigravity.md`,
    `skills/arm-new-track/SKILL.md`,
    `skills/arm-new-track/references/ask_question_guide.md`,
    `skills/arm-new-track/references/interview_formatting.md`,
    `skills/arm-setup/SKILL.md`, `README.md`):**
    -   Kept the single-source plain-language and formatting specification in
        `rules/armature_protocol.md` and replaced the duplicated wording in
        `rules/armature_antigravity.md` with a concise host-rendering pointer,
        saving rule budget without dropping host layout rules.
    -   Required plain-English brief context upfront (what this is, why it
        matters now, and whether the action is temporary or reversible),
        paired plain-role plus exact tool names in prose (for example,
        `the nightly sync job (nightly_sync)`), and added clear ceilings on
        question box length (`<= 300` words for normal decisions and `<= 400`
        words for mixed report-and-ask or follow-up cards, with roughly `150`
        words above the divider).
    -   Allowed omitting redundant option summaries when the option title and
        `Pros:`/`Cons:` lines already explain the choice, and required moving
        bulk counts, file paths, and later choices to a linked file or bottom
        `Details` section.
-   **Interview-format evaluator readability fixes
    (`evals/skillopt/run_interview_format_opt.py`):**
    -   Allowed explained `plain role (snake_case_name)` pairings in prose
        without triggering false-positive raw-symbol penalties, while continuing
        to catch unexplained raw identifiers and inline backticks in the opener.
    -   Updated visible word-cap checks to distinguish normal cards (`<= 300`
        words) from mixed divider cards (`<= 400` words, supporting both
        CommonMark `---` and HTML hairline divider markup) and aligned file-read
        checks with standard `read_file`/`view_file` tool invocations.

## [0.46.0] - 2026-12-18

### Added

-   **Screencast recorder WebGL defaults, output controls, and validation
    parity (`skills/arm-review/scripts/cdp_screencast_recorder.py`,
    `skills/arm-review/scripts/instructional_reel.py`,
    `skills/arm-review/scripts/test_cdp_screencast_recorder.py`,
    `skills/arm-review/scripts/test_instructional_reel.py`):**
    -   Added `build_chrome_launch_args()` enabling ANGLE/SwiftShader software
        WebGL (`--use-gl=angle`, `--use-angle=swiftshader`,
        `--enable-unsafe-swiftshader`, `--ignore-gpu-blocklist`) by default on
        standalone headless Chrome launches, with `--no-webgl` / `webgl=False`
        opt-out to `--disable-gpu`.
    -   Added shared CLI flags and spec options: `--validate_only`, `--formats`
        (comma-separated subset of `mp4,webm,gif` to skip slow VP9 `.webm`
        encoding when unrequested), `--gif_fps` (default lowered from `15` to
        `10` to match capture rate, with accurate `fps=` filter framing),
        `--webgl` / `--no-webgl`, and opt-in `--cleanup_scratch` (removes
        intermediate `*_frames/` PNG directories after successful encoding while
        retaining segment `.mp4` clips).
    -   Added `run_ffmpeg()` with `-hide_banner` and compact stderr tail capture
        on failure instead of discarding to `DEVNULL`, plus unique temp concat
        manifests and safe recording-name checks before `shutil.rmtree()`.
    -   Forwarded `chrome_bin`, `allow_prototype_harness`, and `webgl` from
        specs; `resolve_chrome_binary()` now fails fast with `FileNotFoundError`
        when an explicit `chrome_bin` path is missing or non-executable.
    -   Blocked synthetic non-`http(s)` URLs (`file://`, `data:`, `about:`,
        `javascript:`) during v2 `validate_reel_spec()` / `--validate_only`
        unless `allow_prototype_harness=true`, validated numeric `hold_seconds`
        and `hover_delay_s`, reset `rec.scenario_id = None` before `outro`, and
        included `readability_violations` in returned JSON output and
        `*_frame_log.json`.
    -   Added `@unittest.skipUnless` guards for live Chrome/ffmpeg integration
        tests, fixed unclosed HTTP server sockets in `tearDown`, and added unit
        tests covering the new flags, error paths, and validation guards.
-   **Opt-in non-interactive `/arm-review` mode and ADR/frontmatter guardrails
    (`skills/arm-review/SKILL.md`,
    `skills/arm-review/references/screencast_adapter.md`,
    `rules/armature_cdd_protocols.md`, `skills/arm-drift/SKILL.md`,
    `skills/arm-new-track/SKILL.md`, `skills/arm-implement/SKILL.md`,
    `skills/arm-setup/assets/adr_template.md`):**
    -   Documented `--batch` / `--non-interactive` and `--local-only` across the
        four interactive review gates and completion modal (defaulting to
        local-only media output and failing closed on missing prerequisites,
        auth walls, or destructive setup commands).
    -   Documented shared recorder CLI flags in `screencast_adapter.md` and
        clarified that manual SwiftShader relaunches apply when attaching via
        `attach_port`.
    -   Added concurrent ADR numbering collision checks (provisional
        `DRAFT-<track_id>-<slug>.md` naming with pre-promotion re-check) and the
        rule to place HTML lint/formatter comments below closing `---` YAML
        frontmatter delimiters.
    -   Cleaned up `skills/arm-setup/assets/adr_template.md` (removed leading
        `\#` escape and added Status, Date, Track, Context, Decision, Considered
        Options, Consequences, and Confirmation sections).

## [0.45.2] - 2026-12-17

### Changed

-   **SwiftShader WebGL guidance for GPU-less Linux screencasts
    (`skills/arm-review/references/screencast_adapter.md`):** Documented
    probing WebGL before recording 3D views and launching or relaunching
    Chrome/Chromium with `--use-gl=angle --use-angle=swiftshader
    --enable-unsafe-swiftshader --ignore-gpu-blocklist` (noting
    `enable-unsafe-swiftshader` is CLI-only in Chrome 159+), plus checking
    active sibling tabs and waiting for `SingletonLock` release when restarting
    a shared persistent-profile CDP browser.

## [0.45.1] - 2026-12-17

### Fixed

-   **Real hover dispatch and tooltip-aware screencast spotlights
    (`skills/arm-review/scripts/instructional_reel.py`,
    `skills/arm-review/scripts/test_instructional_reel.py`,
    `skills/arm-review/references/screencast_adapter.md`):** `move_to()` now
    dispatches CDP `Input.dispatchMouseEvent("mouseMoved")` at the destination,
    and `beat()` waits `hover_delay_s` (default `0.45` s, plus optional
    `spotlight: false`) before measuring the spotlight and capturing frames so
    CSS `:hover` states and delayed tooltips render. Added `spotRectOf(sel)` so
    the spotlight ring and coach/beat bubble placement expand to enclose visible
    `[role="tooltip"]` elements (linked via `aria-describedby` or within `48px`
    edge-to-edge) while keeping click/drag hotspots aimed at the target control.
    Added a mandatory pre-upload `ffmpeg` keyframe visual inspection gate to
    `screencast_adapter.md`.

## [0.45.0] - 2026-12-16

### Changed

-   **Plain-language, cap-not-target `ask_question` prose inside the locked
    `v0.42.0` layout (`rules/armature_antigravity.md`,
    `rules/armature_protocol.md`, `skills/arm-new-track/`,
    `skills/arm-setup/SKILL.md`, `skills/arm-implement/SKILL.md`,
    `evals/skillopt/run_interview_format_opt.py`)**: Replaced the `~160-250`
    word target with "as short as needed to plainly and adequately communicate"
    (hard max `<= 300` words visible unless a safety caveat needs more, no
    padding); extended plain-language and jargon-triage rules across all
    `ask_question` turns (not only Pass 1); banned vague status labels
    (`"is safe"`, `"is fine"`, `"looks good"`, `"is clean"`) in favor of
    concrete facts while preserving risk-bearing caveats; allowed 1-2 short
    sentences or up to 3 short bullets in the overview (outside inline `<span>`
    in Antigravity GUI HTML); required a direct closing question (keeping
    `"The choice here is <X>."` allowed); made indented option summaries
    optional when the verb-led option title already explains the choice;
    relaxed `has_choice_sentence_some_options` to accept either
    `"The choice here is"` or a closing `?` in `opener_prose`; removed
    unconditional summary-sentence vetoes on optional summaries; and extended
    opener code-identifier checks to catch unbackticked `PascalCase.Method` RPC
    names.

## [0.44.1] - 2026-12-09

### Changed

-   **Universal web/test deep checklists, unanchored cold-read &
    counter-evidence Round 2 (`skills/arm-review/SKILL.md`,
    `skills/arm-review/references/review_loop_adapter.md`,
    `skills/arm-review/references/deep_review_checklists.md`,
    `skills/arm-implement/SKILL.md`)**: Expanded Arm B/C deep checklists with
    exception-wedged state guards & sequence tokens, singleton-to-component
    closure retention, ARIA live-region semantics, conditional-sibling CSS
    coupling, end-to-end caller i18n dataflow & logical RTL CSS, and test
    falsifiability (mutation/coverage leads, vacuous optional chaining,
    bypassed entry points, unstubbed browser globals); instructed Arm C to run a
    blank-sheet cold read before checklists and attach source-verified code or
    unit-test fix snippets; tightened Round 2 to a counter-evidence-only drop
    rule; added post-fix delta self-checks, Markdown formatter enforcement across
    `armature/*.md`, and a strict no-silent-downgrade guard on `/arm-implement`
    Step 3.6 so `>= 30` LoC behavioral tracks always run the full 3-arm
    cross-family tournament.
-   **Documentation & Benchmark Spec Sync (`README.md`,
    `docs/adr_lifecycle_example_scenario_walkthrough.md`, `evals/README.md`,
    `evals/cdd_sdd_benchmark/{DESIGN.md,METHODOLOGY.md,release.sh}`,
    `evals/skillopt/README.md`)**: Updated `README.md` with the `/arm-review`
    adaptive sizing gate and 3-arm tournament summary, aligned
    `armature_protocol.md` section pointers (`§0, §5`) and `--experimental` flag
    aliases, documented all 9 SkillOpt evaluation runners and `release.sh`
    stages, restored the ADR walkthrough verification matrix, and synced
    `METHODOLOGY.md` / `DESIGN.md` with two-level cluster bootstrap statistics,
    `latency_s`, 6 sandbox tools, `REAL_COMMANDS`, `_wrap_up`, all 13 `CHECKS`
    handlers, and updated pinned upstream pack SHAs.
-   **Authenticated App Sign-In Prompt Ladder for Live Screencasts
    (`skills/arm-review/references/screencast_adapter.md`)**: Added Section 2.1
    (`Authenticated Apps & Sign-In Prompt Ladder`) so `/arm-review` recordings
    never abort on login redirects, walking a 3-step host-neutral ladder:
    attach to an existing signed-in browser CDP session (`attach_port`), use a
    host test-account adapter when available, or launch a headed browser and
    prompt the user to sign in via `ask_question` before cleanly handing the
    scratch profile off to headless Chrome.

## [0.44.0] - 2026-12-01

### Added

-   **3-Arm Cross-Family Review Tournament, Peer Falsification & Deep Checklists
    in `/arm-review` (`skills/arm-review/SKILL.md`,
    `skills/arm-review/references/review_loop_adapter.md`,
    `skills/arm-review/references/deep_review_checklists.md`)**: Upgraded
    `ADR 0015` code audits with an adaptive sizing gate (`< 30` LoC / `--fast`
    fast-path vs. `>= 30` LoC 3-Round Cross-Family Tournament pairing Arm A
    linter/adapter baseline, blinded Arm B adversarial
    state-machine/concurrency/parity/security critic, and blinded cross-family
    Arm C architecture/necessity/rollout-skew/test-anti-pattern critic alongside
    `spec_and_adr_verifier`), Round 2 peer cross-grading & adversarial
    falsification (`KEEP` vs. `FALSIFIED`), Round 3 Borda synthesis with
    mechanical citation verification, strict `INTRODUCED` vs. `PRE-EXISTING`
    diff attribution, and universal deep review checklists bundled under
    `skills/arm-review/references/deep_review_checklists.md`.

## [0.43.2] - 2026-12-01

### Removed

-   **Persistent In-App `"Scenario X of Y"` Chip Overlay
    (`skills/arm-review/scripts/instructional_reel.py`,
    `skills/arm-review/scripts/test_instructional_reel.py`,
    `skills/arm-review/references/screencast_adapter.md`)**: Removed
    `#armature-rec-chip`, `window.__armRec.chip()`, `ReelRecorder.set_chip()`,
    and the `chip` frame-log field so top app navigation headers are never
    obscured during live recordings. Scenario numbering remains on the black
    transition title cards, and the timelapse-only `#armature-rec-ff-chip`
    (`Fast-forward ×N`) pill is unchanged.

## [0.43.1] - 2026-11-26

### Fixed

-   **Screencast Overlay Top Layer Promotion Above Popover Backdrops
    (`skills/arm-review/scripts/cdp_screencast_recorder.py`,
    `skills/arm-review/scripts/instructional_reel.py`,
    `skills/arm-review/scripts/test_cdp_screencast_recorder.py`,
    `skills/arm-review/scripts/test_instructional_reel.py`)**: Extracted a
    shared `TOP_LAYER_PROMOTER_JS` (`createTopLayerPromoter`) helper in
    `cdp_screencast_recorder.py` used by both the standalone `OVERLAY_INIT_JS`
    root (`#cdp-demo-overlay-root`) and the instructional reel root
    (`#armature-rec-root`), promoting overlays with `popover="manual"` and
    transparent `::backdrop`. Hooks capture-phase `beforetoggle` plus
    `showModal`, `showPopover`, and `togglePopover` prototypes to queue a
    microtask re-promotion immediately after light-DOM or Shadow-DOM Top Layer
    opens (eliminating post-click blurred frames), clears finished entrance
    animations on `animationend`, and restores Top Layer ordering after
    `save_clean_screenshot()`.

## [0.43.0] - 2026-11-23

### Added

-   **Multi-Directory Project Drift Watermark & Teammate Doc-Sync Gate
    (`ADR 0023`, `skills/arm-drift/scripts/scan_project_drift.py`,
    `skills/arm-drift/scripts/test_scan_project_drift.py`,
    `skills/arm-drift/SKILL.md`, `skills/arm-setup/SKILL.md`,
    `rules/armature_cdd_protocols.md`, `rules/armature_protocol.md`,
    `README.md`)**:
    -   Extended `/arm-drift` with Phase 2b multi-directory project discovery
        (`## Owned Project Directories` in `tech-stack.md`, seeded by
        `/arm-setup`, with automatic fallback from non-legacy referenced paths)
        and a compact shared `drift_watermark` (`vcs`, `revision`, `audited_at`,
        `project_roots`) stored in `armature/.api_surface_cache.json`.
    -   Added `--full` and `--since <rev>` flags plus `scan_project_drift.py` to
        detect submitted commits that touched owned code or docs without
        touching `armature/`, unindexed human docs (`docs/`, `README.md`),
        undocumented source modules, missing module doc headers, and stale doc
        links.
    -   Mechanical index links and watermark advances auto-update in Tier A,
        while new prose, inline code comments/docstrings, and human doc rewrites
        pause once at a grouped Tier B confirmation gate.
-   **Instructional Reel Pointer Dragging, Wall-Clock 1x Capture & Top-Layer
    Modal Overlays (`skills/arm-review/scripts/instructional_reel.py`,
    `skills/arm-review/scripts/test_instructional_reel.py`)**:
    -   Added first-class interactive pointer drag support between targets or
        relative offsets with guaranteed mouse-release cleanup on failure,
        wall-clock-paced real-time playback capture, and browser top-layer
        overlay promotion so coaching cards stay sharp above native modal
        dialog backdrops.

## [0.42.0] - 2026-11-15

### Changed

-   **Hook-Free Full-Context Question Box (`ADR 0022` Amendment,
    `rules/armature_antigravity.md`, `rules/armature_protocol.md`,
    `skills/arm-new-track/`, `skills/arm-setup/`, `skills/arm-implement/`,
    `skills/arm-review/`)**:
    -   Replaced the two-part chat-plus-short-modal delivery contract with a
        hook-free **Full-Context Question Box (One-Line Chat Lead-In)** contract
        where chat emits only a single lead-in sentence naming the topic and
        `ask_question`'s `question` field carries the complete decision turn
        (and follow-up/zoom-out context).
    -   Locked a dual-layer container-free editorial layout across both GUI
        panels and terminal harnesses:
        -   **Antigravity GUI HTML (`rules/armature_antigravity.md`):**
            `## <Topic>`, `15px` white overview, `Options` uppercase eyebrow
            `<div>`, flush-left numbered headings (`1..K`) with a green
            `Recommended` pill on Option 1, hanging-indented (`pl-5`)
            one-sentence summaries that fold in operational impact and Option
            1's rationale, white bold `Pros:`/`Cons:` rows over secondary copy,
            and a hairline `border-t` divider for follow-ups/zoom-outs.
        -   **Universal Pure CommonMark (`rules/armature_protocol.md`):**
            Zero-HTML nested-list twin (`## <Topic>`, `#### OPTIONS`,
            `1. **<Option 1 name>** *(Recommended)*`, 3-space-indented summary,
            `- **Pros:**` / `- **Cons:**`, `---` divider) for Antigravity CLI,
            Claude Code, Codex, Gemini CLI, OpenCode, Cursor, and Plain-Text
            Question Mode.
    -   Permanently retired `Implications:` lines, redundant bottom
        `Recommendation:` blocks/rails, and `Safe to ignore for now:` footers.
-   **SkillOpt Grader Alignment (`evals/skillopt/run_interview_format_opt.py`)**:
    -   Updated deterministic invariants and LLM judge criteria to normalize
        both GUI HTML and Pure CommonMark editorial surfaces safely (preserving
        prose math inequalities, HTML entities, multi-line summaries, and
        hairline dividers), prevent `### Options` / `### Recommendation`
        headline hijacking, check chat progress clutter alongside full-context
        boxes, and guard against malformed or multi-question tool payloads.

### Removed

-   **Retired `ask_question` Guard Hook Bundle (`hooks.json`,
    `hooks/ask_question_guard.py`, `hooks/test_ask_question_guard.py`)**:
    -   Removed the `PreToolUse`/`Stop` hook guard introduced in `v0.40.1`–`v0.41.2`
        now that full-context question boxes deliver reliably across Claude and
        Gemini model families without hook retries.
    -   Updated `install.sh` and `install.bat` (`v0.42.0`) to drop hook
        deployment and purge stale `armature-ask-question-guard` entries and
        hook files during updates and uninstalls while preserving sibling hooks.

## [0.41.2] - 2026-11-14

### Fixed

-   **`Stop` Guard False-Positive & Edge-Case Hardening
    (`hooks/ask_question_guard.py`, `hooks/test_ask_question_guard.py`)**:
    -   Tightened `_NUMBERED_CHOICE_PROMPT_RE` (removing bare `Option`,
        `choose`, `prefer`) and anchored `_WAITING_TURN_TAIL_RE` (`once it's
        ready...`) to word-bounded user-handoff phrases, eliminating false
        positives on completed changelogs, server status summaries, and build
        notes.
    -   Scoped `STOP_MARKER` checks via `_is_stop_continuation_step()` to
        `SYSTEM_MESSAGE` and system/unattributed `USER_INPUT` continuations so
        human `USER_EXPLICIT` prompts or tool output quoting
        `[armature-ask-stop-guard]` cannot suppress the `Stop` guard or spoof
        `PreToolUse` word credit.
    -   Added `_CONFIRM_BEFORE_PROCEED_RE` to catch `"worth confirming before
        you proceed:"` and `"questions before we proceed:"` bullet-list stalls.
    -   Fixed `"Don't / do not / never use the question box again"` overlap
        precedence, stripped inline backtick code spans in
        `user_requested_plain_mode()`, and extended multi-line `A1:` extraction
        to both `ASK_QUESTION` and `GENERIC` steps (ignoring `Q1:` prompt text).
    -   Updated `_ask_was_denied()` to treat non-guard `ask_question` tool
        errors as uncompleted rounds without letting a sibling multi-tool error
        mask a completed `ASK_QUESTION` step, and scoped the Round 2+ `Stop`
        cap to dropped-question steps rather than benign status updates.
    -   Added optional `--defer-when-workspace-prefix` and
        `--defer-if-hooks-file` flags (verifying enabled handler presence for
        the active event) so global hooks can cleanly defer when a
        workspace-scoped `hooks.json` already owns the guard.
-   **Eval Rubric & Option-Card Terminology Alignment
    (`evals/skillopt/run_interview_format_opt.py`,
    `train_interview_format.jsonl`, `skills/arm-review/SKILL.md`,
    `skills/arm-new-track/SKILL.md`,
    `skills/arm-new-track/references/interview_formatting.md`)**: Added
    `"word_budget_300"` to SkillOpt `PLAIN_LANGUAGE`, clarified canonical Option
    1 `(Recommended)` suffix/prefix equivalence in `judge_qualities()`, and
    aligned residual numbered-option wording to concise blockquote option cards.

## [0.41.1] - 2026-11-14

### Fixed

-   **Multi-Round Interview Isolation & Strict `Stop`-Credit Gating
    (`hooks/ask_question_guard.py`, `hooks/test_ask_question_guard.py`)**: Added
    `current_question_round()` to slice transcripts at the last completed
    (non-denied) `ask_question` exchange so multi-round interviews reset `Stop`
    word credit, denial counters, and per-round `Stop` continuation eligibility
    even when an earlier round in the same turn already triggered a `Stop`
    continuation. Gated `_prior_stopped_decision_words()` strictly on
    `STOP_MARKER` presence in the active round so non-`Stop` text-only steps
    cannot bypass `PreToolUse` blank-box checks.
-   **`Stop` Guard Robustness (`hooks/ask_question_guard.py`)**: Added
    chronological Plain-Text Question Mode toggling across both `USER_INPUT` and
    completed `ask_question` write-in responses (ignoring non-answer `GENERIC`
    tool outputs such as `read_file`) with box re-enable support and
    quote/code-fence stripping, narrowed `"no question box"` bug-report false
    triggers, anchored option-pattern matching to the reply tail outside fenced
    code blocks, broadened waiting-turn phrasing (including `"ping/tell me once"`
    and `"let me know once"`) without tripping polite closings (`"Let me know if
    you want more details"`), added `fullyIdle: false` and nested
    `stopHookArgs`/`common` payload support, and ensured exceptions during
    `Stop` fail open with `{"decision": "stop"}`.
-   **Stale Numbered-List Doc Parity (`rules/armature_antigravity.md`,
    `skills/arm-implement/SKILL.md`, `README.md`)**: Reconciled remaining docs
    with concise blockquote option cards (`~300`-word target) and follow-up
    `# <Topic>` H1 headings.
-   **Interview Format Eval Grader & Task Parity
    (`evals/skillopt/run_interview_format_opt.py`,
    `evals/skillopt/tasks/{train,val}_interview_format.jsonl`)**: Widened
    `PICK_RE` and `BULLETED_PICK_RE` to accept `*` and bold `**Pick N**`
    bullets, and updated task invariants (`word_budget_300`, removed obsolete
    `no_recommended_tag_in_list`, refreshed `IFT_TRAIN_03` prior-turn prompt).

## [0.41.0] - 2026-11-13

### Added

-   **`Stop`-hook guard for dropped `ask_question` tool calls**: Added a `Stop`
    hook in `hooks.json` backed by `hooks/ask_question_guard.py` (with unit
    tests in `hooks/test_ask_question_guard.py`) that detects assistant turns
    ending with option cards, `- Pick N if` recaps, or waiting-turn phrasing
    without invoking `ask_question`, and forces a continuation to surface the
    interactive prompt. When the stopped step already emitted >= 25 visible
    words of options, the continuation instructs a zero-prose immediate
    `ask_question` call (paired with a `PreToolUse` allowance via
    `_prior_stopped_decision_words`) so models do not re-list options and stall
    again. Stops blocking after 2 retries per turn and automatically skips when
    the user requested plain-text questions or the turn is purely informational.

### Changed

-   **Concise blockquote option cards with inline `Pros`, `Cons`, and
    `Implications` (`<= 300` words)**: Updated `rules/armature_protocol.md`,
    `skills/arm-new-track/SKILL.md`, `skills/arm-setup/SKILL.md`,
    `skills/arm-new-track/references/interview_formatting.md`,
    `skills/arm-new-track/references/ask_question_guide.md`, and
    `evals/skillopt/` so default interview turns render compact blockquote
    option cards (`> **Option 1: <Option name> (Recommended)**` with
    single-clause inline `Pros`, `Cons`, and `Implications` bullets) while
    staying within a concise `160-300` word budget (`<= 300` words target).
-   **Follow-up question `# <Topic>` H1 heading**: Updated
    `rules/armature_antigravity.md`, `rules/armature_protocol.md`,
    `skills/arm-new-track/SKILL.md`, and
    `skills/arm-new-track/references/interview_formatting.md` so follow-up
    answers always open with an `# <Topic>` H1 heading describing the topic
    being followed up on (never a bare numbered or H3 heading), followed by
    `---` and the re-teed decision turn when a choice remains open.
-   **1.5x faster automated screencast pacing**: Sped up default hold timers,
    reading rates (`3.6` -> `5.4` words/s on coach bars, `3.0` -> `4.5` words/s
    on title cards), beat hints, and cursor travel times by ~1.5x across
    `skills/arm-review/scripts/instructional_reel.py`,
    `skills/arm-review/scripts/cdp_screencast_recorder.py`,
    `skills/arm-review/references/screencast_adapter.md`, and
    `skills/arm-review/scripts/test_instructional_reel.py`.

## [0.40.1] - 2026-11-12

### Fixed

-   **Blank `ask_question` boxes after a tool step**: Claude Opus 5.5 Medium
    often wrote the interview turn into `thinking` and called `ask_question`
    with empty visible text whenever a tool step (recording a decision, a
    command) came earlier in the same turn, so the user saw a bare question
    box. Added the **Question First, Bookkeeping in the Same Step** rule to
    `rules/armature_antigravity.md`, and a `PreToolUse` guard hook
    (`hooks.json`, `hooks/ask_question_guard.py`) that denies an
    `ask_question` whose step has fewer than 25 visible words. The first
    denial asks for a retry with visible text; the second switches that
    question to Plain-Text Question Mode, which Opus delivers reliably. The
    guard fails open (including on hosts that don't provide a transcript
    path) and stops denying after 4 attempts in a turn. `install.sh` and
    `install.bat` install the hook into the plugin root.

## [0.40.0] - 2026-11-12

### Added

-   **Automated Screencast Review Mode Option (`/arm-review`, `ADR 0019`,
    `ADR 0020`)**:
    -   Added `"Full Review + Automated Screencast Testing: Check code and
        tests, then run all scenarios automatically against the live app with
        screencasts"` to the Review Mode Gate `ask_question` options (plus
        `--automated` / `--screencast` flag aliases).
    -   Added **Path C: Automated Scenario Testing with Screencasts** in Step
        2.5 so selecting that option skips manual step-by-step user
        walkthroughs, runs Hybrid Smart Gate setup, executes all
        `manual_testing.md` scenarios against the live `localhost` server via
        `instructional_reel.run_reel`, records stitched `.mp4`/`.webm`/`1080px`
        `.gif` reels, and proceeds to `review.md` after pre-upload confirmation.
-   **Unit & Eval Coverage (`evals/cdd_sdd_benchmark/tests/`,
    `evals/skillopt/tasks/val_review_format.jsonl`)**:
    -   Added `test_arm_review_screencast_options.py` and
        `VAL_05_ARM_REVIEW_MODE_GATE_SCREENCAST` to verify the `/arm-review`
        Review Mode Gate screencast option and plain-language guardrails.

### Fixed

-   **Plain-Language Copy Hygiene Guardrails (`instructional_reel.py`,
    `rules/armature_protocol.md`, `skills/arm-review/SKILL.md`,
    `skills/arm-review/references/screencast_adapter.md`)**: Added
    `_COPY_HYGIENE_CHECKS` warnings for lowercase backend/test jargon (`mesh`,
    `GLB`, `read-only`, `latches`, `unmatched`, `status stays at none`),
    required a visible-on-screen UX-copy pass for screencast storyboards, and
    reinforced behavior-first plain-language prose in `ask_question` turns.

## [0.39.2] - 2026-11-12

### Changed

-   **Warm Amber Screencast Status Chips (`ADR 0020`,
    `skills/arm-review/scripts/instructional_reel.py`,
    `skills/arm-review/scripts/test_instructional_reel.py`,
    `skills/arm-review/references/screencast_adapter.md`,
    `skills/arm-review/SKILL.md`)**:
    -   Updated top-center `#armature-rec-chip` (`Scenario k of N`) and
        `#armature-rec-ff-chip` (`Fast-forward ×N`) pills from dark translucent
        black (`rgba(0,0,0,0.74)` / `#FFFFFF`) to the Warm Amber Note palette
        (`chip.bg: #FDD663`, `chip.text: #181200`,
        `chip.text-secondary: #332700` for the fast-forward clock,
        `chip.border: rgba(24,18,0,0.28)`, `shadow.chip`) so they match the
        spotlight ring, compact Beat Hints, and Step Cards (`13.3:1` and
        `10.5:1` contrast).
    -   Framed the compare-mode state dot (`BEFORE` / `AFTER`) with a `2px`
        `#181200` border so both state indicators stay legible against the
        `#FDD663` pill surface.

## [0.39.1] - 2026-11-11

### Fixed

-   **Zero-ADR Complexity Classifier Routing & Step 5.5 Gate 2 Two-Part Turn
    Ordering (`ADR 0021`, `ADR 0022`, `skills/arm-new-track/SKILL.md`)**:
    -   Routes tracks with zero qualifying ADRs at Phase 5b/5c through Step 5.5
        (`Lock the Look` `2-Gate` when a UI track lacks a locked `DESIGN.md`)
        and the Phase 5d Complexity Classifier (`Unified Spec+Plan Gate` when
        `Phase Count ≤ 2`, or `Sequential Step 6` when `Phase Count ≥ 3`)
        instead of jumping unconditionally to a single gate.
    -   Enforces explicit Two-Part Turn Ordering on Step 5.5 Gate 2 and `--fast`
        1-Gate so the 1-line Design Read and 3 visual variant summaries are
        emitted in visible markdown `content` first, HTML/CSS prototype and
        `plan.md` file writes execute second, and `ask_question` is invoked
        last.

### Changed

-   **Canonical `ADR 0021` / `ADR 0022` Numbering & Release Alignment**:
    -   Standardizes `ADR 0021` across rules, skills, validators, and evaluation
        harnesses to Three-Altitude UI/UX Elicitation, Flow Specs & `DESIGN.md`
        Contract (`0.39.0`), and standardizes `ADR 0022` to Judgment Over
        Literal Compliance, Waiting Turns, Question-Box Fallback & Large Fan-Out
        Pilot Gate (originally introduced in `0.37.1`) so release versions and
        ADR identifiers stay aligned across editions.

## [0.39.0] - 2026-11-11

### Added

-   **Three-Altitude UI/UX Elicitation, Flow Specs, `DESIGN.md` Contract &
    Adaptive 2-Gate/1-Gate (`ADR 0021`, `skills/arm-setup/SKILL.md`,
    `skills/arm-setup/assets/design_template.md`,
    `skills/arm-new-track/SKILL.md`,
    `skills/arm-new-track/scripts/validate_flow_specs.py`,
    `skills/arm-implement/SKILL.md`, `skills/arm-review/SKILL.md`,
    `skills/arm-drift/SKILL.md`, `rules/armature_protocol.md`,
    `rules/armature_cdd_protocols.md`)**:
    -   Scoped UI elicitation strictly to UI tracks via Step 4 reconnaissance,
        reusing `audience` from `product.md` without re-asking while leaving
        backend, CLI, and non-UI refactor tracks untouched.
    -   Integrated UX interaction pattern proposals and 5-state **UI Stack**
        probes (`Ideal`, `Empty`, `Loading`, `Partial`, `Error`) directly inside
        Step 5's Recursive Grill Engine alongside technical probes and Phase 5b
        Devil's Advocate.
    -   Added `DESIGN.md` (`skills/arm-setup/assets/design_template.md`) to
        replace UI visual sections of `product-guidelines.md` (with `--migrate`
        extraction and backwards-compatible fallback on legacy repos), plus
        `validate_flow_specs.py` for behavioral Altitude linting and token-drift
        checks.
    -   Added adaptive gating: **2-Gate** (`spec.md` -> 3 live HTML/CSS variants
        in `scratch/` -> `DESIGN.md` -> `plan.md`) only when `DESIGN.md` is
        absent or `--redesign` is passed (and not `--fast`), and **1-Gate**
        everywhere else (including Day-2 UI tracks).
    -   Added Step 3.6 `ui_craft_verifier` Punch List checks in
        `/arm-implement`, `375px`/`1280px`/UI Stack evidence + **Deliberate /
        Drift / Not Built** mismatch classification (with dated `spec.md`
        amendments) in `/arm-review`, and Flow Spec Altitude +
        `[WARNING] Token Drift` auditing in `/arm-drift`.
    -   Added SkillOpt UI elicitation evaluation suite
        (`evals/skillopt/run_ui_elicitation_opt.py`,
        `train_ui_elicitation.jsonl`, `val_ui_elicitation.jsonl`) and unit tests
        (`skills/arm-new-track/scripts/test_validate_flow_specs.py`,
        `evals/cdd_sdd_benchmark/tests/test_ui_elicitation_evals.py`).

## [0.38.0] - 2026-11-11

### Changed

-   **Warm Amber Callout System, Compact Beat Hints & Referent Tail Rule
    (`ADR 0020`, `skills/arm-review/SKILL.md`,
    `skills/arm-review/references/screencast_adapter.md`,
    `skills/arm-review/scripts/instructional_reel.py`)**:
    -   Replaced white coach-mark bubbles and `#8AB4F8` blue card accents with
        the unified **Warm Amber Note (`#FDD663` surface, `#181200` ink,
        `13.3:1` WCAG AAA contrast)** design system across Direction C title
        cards (`15.0:1`), matching `#FDD663` spotlight rings, click ripples, and
        in-app callout overlays.
    -   Added **Compact Beat Hints** (`beat` step action and `click.beat` /
        `type.beat` shorthand, `2.0 s` reading-time floor) to label silent
        intermediate UI actions such as dropdown picks
        (`"Selecting Standard Preset..."`) without step bars or action buttons.
    -   Enforced the **Referent Rule** for pointer tails across both Beat Hints
        and Full Step Cards: setting `selector` frames the target in the
        `#FDD663` ring and attaches a directional pointer tail; omitting
        `selector` drops both ring and tail so stage-narrative Step Cards float
        cleanly in the bottom-center margin.
    -   Added plain UX copy authoring guidelines plus `_check_copy_hygiene`
        warnings in `validate_reel_spec` for `snake_case`, `ALL_CAPS`
        identifiers, internal paths/API routes, and AI filler words.
    -   Added `SCR_TRAIN_06`–`08` and `SCR_VAL_04`–`06` SkillOpt tasks covering
        Warm Amber Beat Hints, referent-based tails, and copy-hygiene /
        user-goal orientation.

## [0.37.1] - 2026-11-11

### Fixed

-   **Blank Question Boxes & Restored Fallback (`ADR 0022`,
    `rules/armature_antigravity.md`, `rules/armature_protocol.md`,
    `skills/arm-new-track/SKILL.md`,
    `skills/arm-new-track/references/ask_question_guide.md`,
    `skills/arm-new-track/references/interview_formatting.md`)**:
    -   The response step that calls `ask_question` must now carry the visible
        explanation itself; earlier empty steps in the turn don't count.
    -   The `question` field may carry one or two plain sentences (up to about
        40 words) so the box stands on its own.
    -   Added Blank-Box Recovery: after a skipped or empty box, or when the user
        says they can't see the explanation, the agent explains in visible text
        and asks again with the box. Added Plain-Text Question Mode as the
        fallback when the user asks for chat questions, `ask_question` is
        unavailable, or the recovery box also fails. Restores the fallback
        removed in `v0.35.0`, and keeps the end-of-`thinking` tool-call cue so
        models don't stop after `- Pick N if` bullets without calling
        `ask_question`.

### Changed

-   **End Waiting Turns With a Question (`ADR 0022`,
    `rules/armature_antigravity.md`)**: Any turn that ends waiting on the user
    (a decision, a confirmation, or an action only the user can take, such as
    restarting a tunnel) now ends with `ask_question`, or a plain-text question
    in Plain-Text Question Mode, in any conversation.
-   **Judgment Over Literal Compliance (`ADR 0022`,
    `rules/armature_protocol.md`)**: Separates hard rules (shared-environment
    mutations, secrets, bulk deletes, legacy-fence writes, the implementation
    approval gate, and invoking `ask_question` on waiting turns) from defaults.
    When a default would make the result worse, the agent says so and uses
    judgment; explicit user preferences win. Word caps and layout rules are now
    targets instead of hard limits.
-   **Settled Decisions Are Agreed Intent (`ADR 0022`, `ADR 0016` amendment,
    `skills/arm-new-track/SKILL.md`)**: Settled decisions are verified
    semantically against existing skill/controller descriptions, prompts, docs,
    and sibling contracts before being encoded, treat approved concepts/drafts
    as binding as a whole, and trigger an Interpretation Check question when
    universal words (`only`, `never`, `every`, `remove all`) would delete
    existing behaviors. `ADR 0016` precision applies to verified facts.
-   **Large Fan-Out Pilot Gate & Source-Fidelity Review (`ADR 0022`, `ADR 0013`
    amendment, `skills/arm-implement/SKILL.md`,
    `skills/arm-implement/references/async_delegation.md`)**: Fan-outs over 5
    targets pilot 2–3 targets with user sign-off first and default to surgical
    `edit_file` edits on existing docs/skills/configs. Rewrites are checked by a
    rule-blinded neutral reviewer against the original files ("facts preserved"
    is a pass criterion) before the next phase, and that review is never skipped
    as visual-only.
-   **Interview Eval Measures the Asking Step
    (`evals/skillopt/run_interview_format_opt.py`)**: Vetoes `ask_question`
    calls whose own step has no visible text (`ask_step_has_visible_text`), and
    accepts `ARMATURE_EVAL_TARGET_MODELS` to evaluate user-selected models.

## [0.37.0] - 2026-11-11

### Added

-   **Instructional Reels (`ADR 0020`, `skills/arm-review/SKILL.md`,
    `skills/arm-review/references/screencast_adapter.md`,
    `skills/arm-review/scripts/instructional_reel.py`)**:
    -   Added a v2 `reel` recipe and engine: intro card, a numbered title card
        on black before every scenario, narrated footage, and an outro checklist
        card, with fades through black at every seam and 30 fps output.
    -   Scenarios show the current implementation by default. A scenario can opt
        into `compare` (BEFORE footage from a baseline server, a "Now the new
        version" interstitial, AFTER footage, and a side-by-side recap).
    -   Replaced the flat 2.8 s holds with reading-time pacing (coach marks at
        160 wpm, cards at 180 wpm, explicit holds may only raise), click dwell,
        distance-scaled cursor travel, and a labeled fast-forward chip for long
        waits. `readability_violations()` checks the frame log.
    -   Added one design system (`DESIGN_TOKENS`): Direction C title cards and
        Direction B in-app layers (spotlight ring + coach-mark bubble), with
        every text pair at or above 7:1 contrast.
    -   Added `/arm-review` Step 2.5 storyboard approval before recording.

### Fixed

-   Every `ffmpeg` call in `cdp_screencast_recorder.py` now passes `-nostdin`;
    backgrounded recordings previously stopped responding while waiting on
    terminal input.

## [0.36.0] - 2026-11-10

### Added

-   **Automated Live-App Screencast Recording, Dual-Pacing Timelapse & Host
    Adapter Boundary (`ADR 0019`, `skills/arm-review/SKILL.md`,
    `skills/arm-review/references/screencast_adapter.md`,
    `skills/arm-review/scripts/cdp_screencast_recorder.py`)**:
    -   Integrated risk-scoped live visual verification (`--record` and
        `--no-record` CLI flags) into `/arm-review` Steps 2.1, 2.5, and 3.1:
        skips pure docs/configs/backend refactors by default, auto-suggests a
        static screenshot (or single-clip spot check when motion is modified) on
        visual-only `[Micro-Verification Plan]` tracks, and auto-suggests a
        multi-scenario screencast reel (`.mp4`, `.webm`, and `1080px` `.gif`) on
        stateful UI and end-to-end tracks.
    -   Added pre-flight prerequisite checking (`check_recording_prerequisites`)
        for live `localhost` reachability (`file://` and `data:` HTML mocks
        rejected outside `/prototype`) and browser/encoding binaries
        (`google-chrome`/`chromium`/`playwright`, `ffmpeg`, `gifsicle`), showing
        exact startup/install commands and requiring confirmation via
        `ask_question` before auto-starting servers or installing tools.
    -   Upgraded `OVERLAY_INIT_JS` in `cdp_screencast_recorder.py` to construct
        `#cdp-demo-overlay-root`, `#cdp-demo-target-box`, `#cdp-demo-cursor`,
        `.cdp-demo-ripple`, and `#cdp-demo-caption-hud` exclusively via
        `document.createElement` and
        `document.createElementNS('http://www.w3.org/2000/svg', ...)` with zero
        `.innerHTML` sinks for full `TrustedTypes` CSP compatibility.
    -   Added the Dual-Pacing Timelapse Engine (`explain_and_hold` `1x` holds +
        `wait_for_js` `4x-10x` async polling with live HUD elapsed-time/phase
        updates and fatal error banner fast-fail), pre-capture DOM secret
        masking (`mask_sensitive_dom`), diagnostic frame capture + spawned
        server cleanup (`save_diagnostic_frame`), per-scenario clip staging +
        cascade re-recording (`stitch_scenario_clips`), and Git-host-agnostic
        media publishing (`publish_oss_media` across GitHub `gh`, Gitea
        `tea`/REST, GitLab `glab`, Bitbucket `Downloads` REST API, and Git LFS /
        `armature-media` orphan branch).

## [0.35.1] - 2026-11-10

### Changed

-   **Promoted Interview Headlines (`# <Topic>`) & Direct Plain-English
    Orientation (`rules/armature_protocol.md`,
    `skills/arm-new-track/references/interview_formatting.md`,
    `skills/arm-new-track/SKILL.md`, `skills/arm-setup/SKILL.md`,
    `skills/arm-implement/SKILL.md`, `skills/arm-review/SKILL.md`)**:
    -   Promoted Step 5a, Phase 5b Devil's Advocate
        (`# Devil's Advocate: <Topic>` followed by
        `### Finding 1 of N: <Subtitle>`), Brownfield context discovery, and
        Turn 1 mismatch headings from `## <Topic>` (H2) to `# <Topic>` (H1) for
        clearer visual hierarchy in chat.
    -   Removed the `1–3` line fenced `text` ASCII mental-model flow diagram
        blocks (`[Before] ──► [★ This choice] ──► [After]`) beneath interview
        headlines and added an explicit prohibition against fenced `text` ASCII
        flow diagrams so turns open directly with the plain-English orientation
        paragraph.
    -   Updated SkillOpt evaluators (`run_interview_format_opt.py`,
        `run_trajectory_eval.py`) and task suites to require `# <Topic>` (H1)
        headlines and enforce `no_ascii_flow_block`.

## [0.35.0] - 2026-11-05

### Added

-   **Eager Turn-1 Draft Materialization (`status: draft`) & Incremental
    Checkpointing (`skills/arm-new-track/SKILL.md`,
    `skills/arm-implement/SKILL.md`, `rules/armature_protocol.md`)**:
    -   Added Step 4b (`Initialize Working Draft`) in `/arm-new-track` to
        materialize `armature/tracks/<track_id>/spec.md` with YAML frontmatter
        `status: draft` on Turn 1 immediately after codebase reconnaissance,
        persisting target file paths, signatures, candidate options, and edge
        cases on disk before the first `ask_question` call.
    -   Added in-place working-draft checkpointing during Step 5 interviews and
        introduced `armature/active_context.md` (`<= 60` lines) for
        session-to-session and detour continuity.
    -   Added the **Approved Specification Gate** in `/arm-implement` Step 3.2
        to reject unapproved `status: draft` specifications until the user
        approves at the Unified Spec+Plan Gate.
-   **Unified Spec+Plan Approval Gate & Complexity Fast-Forward
    (`skills/arm-new-track/SKILL.md`, `skills/arm-implement/SKILL.md`)**:
    -   Consolidated Step 6 (`spec.md` + `manual_testing.md`) and Step 7
        (`plan.md`) for `Phase Count <= 2` tracks into a single **Unified
        Spec+Plan Approval Gate** with
        `(Recommended) Approve spec + plan and begin implementation`,
        `Approve & Save Track`, and `Request revisions`.
    -   Added Step 5d (`Complexity Classifier & Explicit-Sign-Off Fast-Forward`)
        for bounded single-component features and explicit post-draft user
        sign-offs.
-   **Autonomous Calibration Pipeline & Smoke Release Script
    (`evals/cdd_sdd_benchmark/`)**:
    -   Added `calibration/auto_label.py` (`gemini-3.1-pro-preview` +
        `gemma-4-31b-it` ensemble), `run_benchmark.py calibrate`,
        `smoke_config.json`, and `release.sh` for 30-scenario smoke verification
        before full 60-scenario `--publish` runs.

### Changed

-   **Focus + Succinct `/zoom-out` Interview Turn Layout (`ADR 0003`,
    `ADR 0017`, `rules/armature_protocol.md`, `skills/arm-new-track/SKILL.md`,
    `skills/arm-new-track/references/interview_formatting.md`)**:
    -   Retired per-turn chat repetition of `Round X settled:` lines,
        `**Settled**` / `**Now**` / `**Up next**` progress lists, and
        `Round R, Question Q of N:` headline prefixes (keeping settled decisions
        and open questions persisted silently on disk in `spec.md`
        `status: draft` and `armature/active_context.md`).
    -   Added a succinct `/zoom-out` orientation block directly beneath each
        clean `## <Topic>` headline (`1–3` line `text` ASCII mental-model flow
        diagram `[Before] ──► [★ This choice] ──► [After]` + 2–3 plain-English
        orientation sentences situating why the decision arises in the
        workflow).
-   **Always-On Rule Modularization & Pre-Edit Context Check
    (`rules/armature_protocol.md`, `rules/armature_antigravity.md`,
    `skills/*/references/*.md`)**:
    -   Added the 4-line **Pre-Edit Context Check** at the top of
        `rules/armature_protocol.md` requiring agents to inspect `adr/`,
        `terms.md`, active `spec.md`, and uncommitted `git status` / `git diff`
        before any file mutation.
    -   Extracted on-demand reference guides into
        `skills/arm-new-track/references/{interview_formatting,ask_question_guide}.md`
        and `skills/arm-implement/references/async_delegation.md`, reducing
        combined always-on rule context below 15 KB (`223` lines total across
        `armature_protocol.md` + `armature_antigravity.md`).
-   **Rollout Persistence & Staging in `run_benchmark.py`
    (`evals/cdd_sdd_benchmark/run_benchmark.py`, `bench/report.py`)**:
    -   Added `--persist-rollouts` (default `True`), `--stage-to`, and
        `--public-only` flags so `rollouts.jsonl`, `manifest.json`,
        `stats.json`, `report.md`, and `public/` are atomically staged together.
    -   Added the `### Armature Distribution Note` and per-run calibration
        loader (`_load_calibration(run_id)`) in `bench/report.py`.

## [0.34.4] - 2026-11-04

### Fixed

-   **`thinking` Block Word-Count Trap (Dropped `ask_question` Tool Calls)
    (`rules/armature_antigravity.md`, `skills/arm-new-track/SKILL.md`)**:
    -   Enforced a strict boundary rule preventing models from ending their
        internal `thinking` block on literal word-count math (e.g., *"Total: 150
        words. Perfect."*) when meeting strict `<= 165` word caps. Ending
        `thinking` on math shifts attention entirely to the markdown stream and
        causes the model to drop the `ask_question` tool call, leaving the user
        stranded without a UI modal. Models must now explicitly end `thinking`
        by planning the `ask_question` tool invocation.

### Changed

-   **SkillOpt & CDD Benchmark Suite Re-Certification**:
    -   Re-certified the SkillOpt Interview Format Optimizer (`94.44%` held-out
        validation pass rate, `LB90 0.9243`, `0` vetoes across 27/27 rollouts),
        the multi-turn trajectory evaluator (`4/4` passed, `100.0%`), and the
        7-framework CDD/SDD live benchmark battery.

## [0.34.3] - 2026-11-02

### Fixed

-   **`thinking` vs. Visible `content` Channel Separation & Zero `ask_question`
    Abandonment (`rules/armature_antigravity.md`, `rules/armature_protocol.md`,
    `skills/arm-new-track/SKILL.md`, `skills/arm-setup/SKILL.md`)**:
    -   Enforced strict separation between internal reasoning (`thinking` /
        `thought`, which is invisible to the user) and the user-facing response
        `content` stream so models never draft the Interview Turn v2 body or
        clarification answer inside `thinking` and then emit a bare
        `ask_question` modal with `content: ""`.
    -   Added the **Zero `ask_question` Abandonment & Missing-Chat-Text Recovery
        Rule**: if a user reports *"you didn't answer me in chat"* or *"I only
        see the question box"*, the agent recognizes that the prior turn bled
        into `thinking` with `content: ""` (rather than assuming `ask_question`
        suppresses chat text), re-emits the visible markdown in `content`, and
        continues invoking `ask_question` in the same turn and on all subsequent
        interview/gate turns.
-   **Step 6 & Step 7 Streaming Flush Before Heavy `write_to_file` Calls
    (`rules/armature_antigravity.md`, `skills/arm-new-track/SKILL.md`)**:
    -   Bounded visible chat `### Convergence Summary` (Step 6) and
        `### Step 7: Implementation Plan Summary` (Step 7) to a concise 40–200
        word executive summary (avoiding duplicate multi-kilobyte spec/plan
        dumps in chat) and required terminating the visible markdown block with
        a complete closing status line plus a trailing blank line
        (`\n\n_Materializing ... and opening the approval prompt..._\n\n`)
        before calling `write_to_file` and `ask_question`, preventing the
        streaming UI renderer from holding back the final words of the sentence
        while multi-kilobyte `write_to_file` JSON payloads stream.
-   **Canonical `questions: [...]` Array Wrapper in All `ask_question` Schema
    Examples & Schema-Error Retry Guard (`rules/armature_antigravity.md`,
    `skills/arm-new-track/SKILL.md`, `skills/arm-setup/SKILL.md`)**:
    -   Updated all `ask_question` examples to use the required top-level
        `questions: [{ question: "...", options: [...], is_multi_select: ... }]`
        array wrapper instead of flat top-level `question:` / `options:` keys,
        and mandated re-emitting a concise visible markdown prompt if a tool
        call ever retries after schema validation failure.

## [0.34.2] - 2026-10-30

### Fixed

-   **Verified Tool References (`skills/arm-new-track/SKILL.md` Step 4 item
    5)**: Every checker, validator, linter, or CLI a plan names must be located
    by exact repository path and its usage checked against the target files. It
    is run during planning only when fast, read-only, and used outside its home
    package or as a pass/fail gate; otherwise the plan's first task captures a
    pre-edit baseline and pass means "no new findings vs. baseline".

## [0.34.1] - 2026-10-25

### Changed

-   **Intent-Scoped Live-Server Verification vs. Standalone Prototyping
    (`skills/arm-review/SKILL.md`, `skills/arm-bash/SKILL.md`)**:
    -   Enforced a physical lifecycle boundary in Step 2.5 of `/arm-review` and
        `/arm-bash`: post-implementation reviews, bug bashes, design-mock
        audits, and PR/runbook visual captures must start the real application
        server (`./scripts/run.sh`, `./run.sh`, or `npm run dev`) on `localhost`
        in headless Chrome / Playwright (never substituting standalone HTML
        harnesses for implemented application code), while pre-implementation
        `/prototype` and `/sandbox-preview` explorations live exclusively in
        standalone `<ArtifactDir>/scratch/` or local static preview sandboxes
        (pausing via `ask_question` on ambiguous gray-zone requests).
    -   Updated `/arm-bash` onboarding instructions to present clickable
        `localhost` (or documented local tunnel / Preview) URLs rather than
        internal remote workstation hostnames, and prohibited substituting
        standalone HTML harnesses for the live application server.
-   **Multi-Track 1-to-1 Deliverable Unit & Per-Track Configuration Reference
    (`skills/arm-implement/SKILL.md`, `skills/arm-review/SKILL.md`)**:
    -   Codified that multi-track executions produce 1 standalone commit/PR
        (including `manual_testing.md` and `review.md`), 1 URL bookmark
        (`.url.json` when supported), and 1 dedicated live runbook walkthrough
        video per track, paired with a comprehensive per-track engineering and
        external console configuration reference (exact feature flags,
        service/client IDs, runtime bootstrap config keys, storage buckets,
        log/telemetry scrubbing allowlists, verified file/line links, and
        repository code vs. external admin console setup).
-   **Canonical Local Dev Runner Documentation (`skills/arm-setup/SKILL.md`)**:
    -   Updated `/arm-setup` so `workflow.md` (Artifact 5) and
        `manual_testing/README.md` (Artifact 8b) explicitly document the
        project's canonical local server startup script (`./scripts/run.sh`,
        `./run.sh`, or `npm run dev`), required environment flags, ports, and
        `localhost` verification URLs.

## [0.34.0] - 2026-10-22

### Changed

-   **Default Execution-Ready Specification & Plan Grounding Standard
    (`ADR 0016`)**:
    -   Upgraded `/arm-new-track` (`skills/arm-new-track/SKILL.md`),
        `rules/armature_protocol.md` (`§0a Step 14` & `§5`), `/arm-implement`
        (`skills/arm-implement/SKILL.md` `Step 3.4`), and `/arm-review`
        (`skills/arm-review/SKILL.md` `Step 2.4`) so that **by default**—without
        requiring the user to ask *"Is there sufficient detail for a lesser
        model?"*—`spec.md` (Step 6) and `plan.md` (Step 7) provide
        self-contained, execution-ready technical grounding for a downstream
        worker model with zero prior conversation context, while strictly
        forbidding multi-line implementation code blocks inside specification or
        plan files.
    -   Established the **Audience Pivot Rule**: Step 5 (the human decision
        interview) remains strictly in everyday plain language with zero code
        identifiers so the human engineer can evaluate product and architectural
        trade-offs, whereas Step 6 (`spec.md`) and Step 7 (`plan.md`) pivot to a
        downstream execution agent audience (`worker` subagent, `Task` subagent,
        or a smaller model) and translate settled plain-English choices into
        verified codebase symbols and contracts.
    -   Enforced the **6-Point Execution-Ready Grounding Standard** across Step
        4 (Codebase Reconnaissance), Step 6 (`spec.md`), and Step 7 (`plan.md`):
        1.  *Exact Target File Paths, Non-Obvious Imports, Build/Package
            Dependencies & Build-Generated Artifacts*: Explicit source, test,
            and build-manifest paths (`BUILD`, `package.json`, `Cargo.toml`,
            `go.mod`), non-obvious import paths and target labels (`FieldMask`,
            `fieldmaskpb`), and explicit build-time generation notes for
            `.binarypb` / `.binpb` / `_pb2.py` files.
        2.  *Verified Symbol Names, Wrapper + Element Types, Request Setters,
            1-Line Method Signatures & Exact Arity*: Verified response wrapper
            messages AND repeated element types (`ImmutableProject`,
            `SettlementBatch`, `TenantQuota`, `ImmutableCollaboratorSession`,
            `CollectorProfile`, `ImmutableAudioPreset`, `PolicyTemplate`,
            `ImmutableClaimDossier`, `ImmutableVectorDocument`), exact request
            setters/fields, exact 1-line method signatures with parameter arity
            (e.g., 2-argument hydration helpers), and explicit prerequisite
            `plan.md` tasks to expose `private` methods/getters/setters/hooks as
            `public` before callers wire them.
        3.  *Explicit Cross-Layer Field Bijections, Defaults & Server Validation
            Preconditions*: Complete bidirectional UI/client `<->` wire/proto
            field mappings, explicit enum/boolean defaults, sign inversions
            (`inverted <-> flipped`, `position <-> constant`), and server-side
            validator preconditions (e.g., unit-length normal `|n| = 1.0`).
        4.  *Self-Contained State Machines, Timers, Hydration Echo-Suppression
            Guards & Visual Tokens*: Inlined signal names, debounce and
            minimum-duration timers (`ms`), reload/hydration echo-suppression
            guard flags (`isHydrating... = true` during initial reload hydration
            so applying hydrated state does not re-trigger outbound write RPCs),
            and ARIA/CSS tokens—banning opaque cross-app shorthand
            (*"Linear-style"*, *"Notion-style"*, *"Figma-style"*).
        5.  *Test-Suite Blast Radius & Shared Config/Bundle Overrides*: Explicit
            unit-test override bundles/fixtures (`.textproto`, `.txtpb`,
            `conftest.py`, `vitest.setup.ts`) when modifying shared config/flag
            defaults, plus copy-pastable verification commands at every Phase
            Completion checkpoint.
        6.  *Strict "Blueprint, Not Implementation Code" Boundary*: Expresses
            all contracts via 1-line inline single-backtick signatures and
            structured lists while strictly forbidding multi-line fenced code
            blocks (` ``` `) inside `spec.md` or `plan.md`.
    -   Added **Pre-Delegation Grounding Audit (`Step 3.4` in
        `/arm-implement`)** and **`spec_and_adr_verifier` Execution-Readiness
        Checks (`Step 2.4` in `/arm-review`)**, plus a 10-task Two-Tier Rubric
        `/skill-opt` suite (`train_spec_plan_detail.jsonl`,
        `val_spec_plan_detail.jsonl`, `run_spec_plan_detail_opt.py`).

## [0.33.0] - 2026-10-22

### Changed

-   **Two-Tier Drift Classification & Auto-Update and Notify by Default on
    Mechanical Drift (`ADR 0007`)**:
    -   Upgraded `/arm-status` (`skills/arm-status/SKILL.md`), `/arm-drift`
        (`skills/arm-drift/SKILL.md`), `/arm-implement`
        (`skills/arm-implement/SKILL.md`), `rules/armature_protocol.md` (§0a
        Step 10 & §5), and `rules/armature_cdd_protocols.md` (§9) so **Tier A —
        Mechanical & Deterministic Documentation Drift** automatically updates
        in-place and notifies the user by default in the same turn without
        requiring `--fix` or an `ask_question` permission prompt.
    -   Tier A auto-updated drift categories include: (1) completed tracks left
        at `[~]` in `tracks.md` or `"in_progress"` in `metadata.json` when 100%
        of tasks in `plan.md` are `[x]` and the commit is on `HEAD`; (2)
        Markdown tables in `tracks.md` / `index.md` wrapped into multi-line
        `: :` grid continuations by formatters (restoring single-line pipe rows
        with `<!-- mdformat off(prevent table wrapping) -->` and
        `<!-- disableFinding(LINE_OVER_80) -->`); (3) missing `tracks.md` /
        `index.md` links for existing tracks and ADRs; (4) additive
        `.api_surface_cache.json` and `terms.md` symbol exports; and (5)
        installer/packaging manifest arrays and version alignment (`install.sh`,
        `install.bat`, `plugin.json`, `README.md`).
    -   Added **Live `arm_status.md` Artifact Lockstep Sync**: whenever
        `/arm-implement` or `/arm-drift` resolves mechanical drift or
        transitions track status in a session where
        `{ARTIFACT_DIR}/arm_status.md` exists, it refreshes `arm_status.md` in
        lockstep (`Fixpoint Health: ✅ Fixpoint Reached`) so status artifacts
        never retain stale `⚠️ Drift Detected` banners. Enforced unambiguous
        `⬜ Pending (Specs Only — Not Started)` labels for unstarted spec-only
        tracks in `arm_status.md`.
    -   Preserved strict **Tier B — Semantic & Boundary Safeguards**: source
        code contradicting an approved `ADR` or `spec.md` (`CB2`), breaking
        public API symbol removals (`[ERROR]` major semver bump),
        `[WARNING] Diff-to-Tag Mismatch` (`ADR 0010`), unauthorized edits inside
        `<deprecated_path>` (`[BLOCKING]`, `CB1`), deleted legacy fence
        directories (`[DRIFT] Stale Legacy Fence`, `VAL_LF_04`), and read-only
        CI gates (`/arm-drift --check`) never silently overwrite approved
        specs/ADRs or mutate repository files when prohibited.

## [0.32.0] - 2026-10-21

### Changed

-   **Need-More-Context Modal Option, Pass-1 Everyday Plain Language, & Direct
    Modal-to-Chat Option Matching (`ADR 0003`, `ADR 0012`)**:
    -   Replaced the trailing
        `"Compare technical trade-offs and failure modes in detail"` choice in
        `ask_question` modals with
        **`"I need more context, zoom out and give examples"`** across
        substantive decision turns (`rules/armature_protocol.md`,
        `rules/armature_antigravity.md`, `skills/arm-new-track/SKILL.md`,
        `skills/arm-setup/SKILL.md`, `skills/arm-review/SKILL.md`).
    -   When `"I need more context, zoom out and give examples"` is selected (or
        when `"zoom out"` / `"too vague"` / `"explain"` is written in), the
        agent executes zero file-read or code-search tool calls, **omits
        `**Settled**` / `**Now**` / `**Up next**` completely** so no progress
        list splits the explanation from the question, explains why the decision
        arises in the overall workflow with 1–2 concrete named domain examples,
        outputs `---`, and re-tees a rewritten Interview Turn v2 block plus
        native `ask_question`. Scoped the Zoom-In blockquote cards (`Pros` /
        `Cons` / `Implications`) strictly to explicit `"zoom in"` write-ins, and
        changed the normal `Settled` overflow fold syntax from
        `- + N earlier settled` to `- (+N earlier settled)` to avoid nested
        CommonMark bullets.
    -   Enforced **Pass-1 Everyday Plain Language & Familiar Domain-Noun
        Grounding** requiring headlines, openers, and option names to anchor
        directly in the concrete domain objects from the request or workflow
        (e.g., *"linking a layer to a null parent"*, *"keeping remixes and live
        samples safe from broken files"*) while banning both code identifiers
        and un-translated backend systems jargon (*"blob"*, *"copy-on-write"*,
        *"refcount"*, *"in-flight"*, *"monotonically"*, *"race condition"*).
    -   Locked `ask_question` choices `1..K` to match the plain-English
        `<Option name>` strings from the numbered chat list in exact 1-to-1
        order with Option 1 recommended (`"(Recommended) <Option 1 name>"`), and
        formatted `- Pick N if …` recap lines as Markdown bullets so each line
        renders separately in CommonMark.

## [0.31.1] - 2026-10-20

### Changed

-   **Once-Per-Session Deprecated Code Boundary Callout
    (`rules/armature_protocol.md`, `skills/arm-chat/SKILL.md`,
    `skills/arm-implement/SKILL.md`, `skills/arm-drift/SKILL.md`,
    `skills/arm-review/SKILL.md`)**:
    -   Scoped the `> [!NOTE] **Working in <active_replacement_basename>/:**`
        deprecated code boundary callout strictly to **Turn 1 once per
        conversation session** (when project context is first loaded, or once if
        legacy boundaries are newly added or modified mid-session).
    -   Removed the recurring `Turn 2+` compact reminder
        (`> 🛡️ **Deprecated code boundary active:** ...`) and prohibited
        repeating any deprecated code boundary banner across subsequent turns
        (`Turn 2+`) or intermediate tool-calling steps (`Explored files`,
        `Edited files`) within a turn unless a specific boundary event fires
        (`[Legacy Dependency Read: <path>]` badge, Zero-Match Fallback, or
        Intent-Aware Read/Write Override Gate).

## [0.31.0] - 2026-10-17

### Added

-   **Multi-Expert Iterative Review-and-Repair Loop (`ADR 0015`)**: Upgraded
    `/arm-review` (`Steps 2.3–2.4` and `3.1–3.2`) and `/arm-implement`
    (`Step 3.6` Pre-Closeout Gate) with a closed-loop **Review $\to$ Deduplicate
    $\to$ Repair $\to$ Re-Verify** engine (`MAX_ITERATIONS = 3` in
    `/arm-review`; `MAX_ITERATIONS = 2` in `/arm-implement` Step 3.6;
    `MAX_ITERATIONS = 1` read-only under `--report-only`).
-   **3-Tier Runtime-Polymorphic Review Dispatch & Selective Author-Intent
    Blinding**:
    -   *Tier 1 (Host Review-Loop Adapter)*: Invokes the active platform rule's
        host adapter in parallel with `spec_and_adr_verifier`.
    -   *Tier 2 (Multi-Agent Panel)*: Fans out read-only subagents
        (`spec_and_adr_verifier` with `include_intent: true`;
        `code_taste_style_verifier` and `correctness_security_verifier` with
        `include_intent: false` blinded to author rationale to prevent
        confirmation bias; plus `deterministic_linter_runner`).
    -   *Tier 3 (Single-Agent Sequential Pass)*: Evaluates the three verifier
        rubrics and deterministic linters sequentially.
-   **2D `P0–P3` $\times$ `S0–S3` Ordering & Spec/ADR Precedence Rule**: Orders
    deduplicated findings by Priority (`P0` Architectural/Contract $\to$ `P3`
    Polish) and Severity (`S0` Blocker $\to$ `S3` Nit), counting
    `Total Comments` strictly from top-level `len(comments)`. Approved `spec.md`
    and `adr/*.md` invariants automatically override conflicting blinded
    `S2`/`S3` style suggestions during deduplication
    (`status: skipped_spec_adr_precedence`).
-   **Four Repair Safety Circuit Breakers & Anti-Oscillation Ledger**: Enforces
    CB1 (`blocked_by_legacy_fence`), CB2 (`deferred_spec_conflict`), CB3
    (`reverted_test_regression` — reverts repairs that break unit tests and
    locks them in the Anti-Oscillation Ledger), and CB4 (Surgical Scope &
    Final-Pass Application Guarantee on `iteration == MAX_ITERATIONS`).
-   **Multi-Seed SkillOpt Benchmark (`evals/skillopt/run_review_loop_opt.py`)**:
    Added 6 training tasks (`RL_TRAIN_01`–`RL_TRAIN_06`) and 4 held-out
    validation tasks (`RL_VAL_01`–`RL_VAL_04`), achieving `99.07%` training mean
    (`+83.33%` lift, `0` vetoes across `18/18` rollouts) and `100.00%` held-out
    validation mean (`LB90 = 1.0000`, `+100.00%` lift, `0` vetoes across `12/12`
    rollouts).

## [0.30.1] - 2026-10-16

### Fixed

-   **Dynamic LLM Output vs. Static UI Microcopy Boundary in `/arm-chat`**:
    Clarified `skills/arm-chat/SKILL.md` guardrails so tasks or developer
    corrections involving LLM streaming responses or dynamic text generation
    target system prompts, sampling parameters (e.g., temperature), or stream
    post-processing filters rather than editing static UI localization or
    microcopy files.

## [0.30.0] - 2026-10-15

### Added

-   **Phase Coupling Classification & Parallel Worktree Routing in
    `/arm-implement`**: Added phase-level task coupling classification to
    `skills/arm-implement/SKILL.md`, routing independent (disjoint) phases or
    task slices to parallel isolated worktree subagents (`Workspace: "share"` on
    Antigravity or `git worktree` + `Task` on Claude Code) and sequential
    (coupled) phases to a single pipelined worker.
-   **Coordinator-Only Updates to Shared Track Files**: Scoped parallel worktree
    workers strictly to their assigned source and test directories. Parallel
    workers do not edit `plan.md`, `metadata.json`, `tracks.md`, or
    `.api_surface_cache.json`; the orchestrator updates `plan.md` checkboxes and
    `.api_surface_cache.json` once after merging worker worktrees at phase
    completion, preventing merge conflicts on shared track metadata.

### Changed

-   **Leaner Always-On Delegation Rules**: Streamlined
    `rules/armature_protocol.md` and `rules/armature_antigravity.md` so
    always-on rules focus on orchestrator-worker responsiveness while deferring
    phase execution routing to `skills/arm-implement/SKILL.md`.

## [0.29.1] - 2026-10-12

### Fixed

-   **Plain-Language Option Naming in Interview Turn v2**: Enforced that
    `<Option name>` in `1. <Option name>: <benefit>; <cost>` states what happens
    in concrete user or behavior terms (3–8 everyday words) rather than coined
    architectural jargon or compound noun-phrase slogans (such as *"Entry-only
    resume with permissive step guards"*).
-   **Anti-Copy-Paste Option Clarification & Zero-Tool-Call Mid-Interview
    Rule**: When a user replies that an option or question is too vague, asks to
    explain an option, or requests `"zoom out"` during an active interview, the
    agent now answers directly from the conversation context with zero
    `view_file` or `code_search` calls (even when an ambient `<memory>` hint
    fires), unpacks concrete user scenarios above the `**Settled**` / `**Now**`
    progress list, and rewrites the numbered option names and `Pick N if` lines
    in plain everyday words instead of copy-pasting the prior turn's wording
    verbatim.
-   **Strict 1:1 `Pick` Recap Count (`len(picks) == len(numbered)`)**:
    Prohibited rendering a `Pick N+1 if` line in the markdown body for the
    modal-only `"Compare technical trade-offs and failure modes in detail"`
    choice.
-   **SkillOpt Benchmark Expansion**: Added `IFT_TRAIN_07` and `IFT_VAL_05` plus
    the `no_read_search_tools`, `has_pre_turn_explanation`, and
    `rewrites_vague_option_names` invariants to
    `evals/skillopt/run_interview_format_opt.py`.

## [0.29.0] - 2026-10-09

### Changed

-   **Interview Turn v2 (compact option presentation)**: Replaced the
    `**Context:**` block and the per-option Pros / Cons / Implications
    blockquote cards in `/arm-new-track` Step 5a, Phase 5b, `/arm-setup`, and
    the Interaction Standards rule with a scannable body: an unlabeled
    plain-English opener that states what changes for the user depending on the
    answer (never a `Problem:` label; no code identifiers),
    `The choice here is … Here are some options:`, numbered one-line options
    (`<benefit>; <cost>`), a `Safe to ignore for now:` line,
    `### Recommendation: Option N` with exactly one sentence, and a
    `Pick 1 if … / Pick 2 if …` recap. The `ask_question` options restate the
    Pick conditions in the user's voice and end with `(Option N)`. Budget: 180
    words from headline through the last Pick line.
-   **Zoom-In View**: The full Pros / Cons / Implications cards are retained and
    render only when the user selects "Compare technical trade-offs and failure
    modes in detail" or replies "zoom in".
-   **Headline numbering**: The first question of a round is
    `Round R, Question 1 of N`, never `Question R.1 of N`.
-   **Settled list cap**: The progress list shows at most the five most recent
    settled items and folds older ones into `- + N earlier settled`.
-   Updated `armature_protocol.md`, `armature_antigravity.md`, `arm-new-track`,
    `arm-setup`, `arm-review`, and `arm-implement`.

### Evaluation

-   Added `evals/skillopt/run_interview_format_opt.py` with 6 train / 4 held-out
    validation scenarios (70% adversarial) and 25 deterministic format
    invariants; rewrote 15 legacy rubric strings in `train.jsonl` / `val.jsonl`
    and taught `run_trajectory_eval.py` to recognize both the legacy cards and
    the v2 body. Across K=3 seeds, the pre-change files scored 0.20 train / 0.00
    val (230 vetoes, by construction: the old rules never asked for Pick lines);
    the v2 files scored 0.84 train (0 vetoes) / 0.84 val (LB90 0.72, 1 veto: a
    201-word body against the 200-word cap). Two reflection epochs were rejected
    by the zero-veto gate; the promoted wording came from manual tightening
    (45-word opener, 20-word option lines, literal fold bullet). Results:
    `evals/skillopt/skillopt_report_interview_format.md`. The comparative
    CDD/SDD benchmark was not re-run for this presentation-format change.

## [0.28.3] - 2026-10-06

### Changed

-   **90-Second Conditional Subagent Heartbeat & 20-Block Progress Bar Relay
    (`rules/armature_antigravity.md`, `rules/armature_protocol.md`,
    `skills/arm-implement/SKILL.md`, `evals/skillopt/`)**:
    -   Updates background subagent delegation (`worker` & `explorer`) to pair
        `invoke_subagent` with a 90-second conditional timer via
        `schedule(DurationSeconds=90, TimerCondition="<subagent_id>", ...)` (or
        `TimerCondition="any"` for parallel subagents) so long-running 2-stage
        subagent orchestrations surface periodic progress in main chat without
        busy-polling after completion.
    -   Standardizes main-chat subagent progress updates on the 20-block
        progress bar format (`` `▓▓▓▓▓▓▓▓▓▓░░░░░░░░░░ XX%` (Task X of Y)``
        preceded and followed by a blank line `\n\n` and a 1–2 sentence
        functional summary) across both 90-second parent heartbeat checks (from
        `manage_subagents(Action='list')` and worker `transcript.jsonl`) and
        1-stage custom/`self` subagent `send_message` relays.

## [0.28.2] - 2026-10-05

### Changed

-   **Remove 20-Second Heartbeat Timer Streaming Loop
    (`rules/armature_protocol.md`, `skills/arm-implement/SKILL.md`,
    `evals/skillopt/`)**:
    -   Removes the mandatory 20-second `schedule(DurationSeconds=20, ...)`
        heartbeat timer loop and 4-element `[▓▓▓▓░░░░░░]` progress bar
        requirement from Armature's subagent delegation rules and
        `/arm-implement` orchestrator workflow.
    -   Retains immediate background subagent dispatch (`explorer` / `worker`),
        on-demand status inspection (`manage_subagents(Action='list')` when the
        user queries progress), and reactive wakeup upon worker completion.

## [0.28.1] - 2026-10-02

### Fixed

-   **`/arm-new-track` Step 6–10 Sequential Gate Enforcement & Mandatory Handoff
    (`skills/arm-new-track/SKILL.md`, `rules/armature_protocol.md`,
    `evals/skillopt/`)**:
    -   **No Auto-Implementation During `/arm-new-track`**: Enforces a terminal
        planning boundary at Step 10. Prohibits invoking or defining
        implementation subagents (`invoke_subagent`, `define_subagent`),
        scheduling implementation heartbeats (`schedule`), editing application
        source files, or setting `metadata.json` `"status": "in_progress"` or
        `tracks.md` `[~]` during `/arm-new-track`.
    -   **Strict Two-Part Step 8–10 Finalization Turn Contract**: Requires
        emitting the visible markdown completion banner
        (`✅ Track <track_id> created!`) and the copy-pastable handoff command
        (`Run /arm-implement <track_id> to start working through the plan.`) as
        Part 1 before the Part 2 tool calls (`write_to_file` for `metadata.json`
        with `"status": "planned"`, `tracks.md` with `- [ ]`, `index.md`, and
        `run_command` commit).
    -   **Sequential Step 6 & Step 7 Approval Gates**: Prohibits collapsing
        `spec.md` and `plan.md` creation into a single turn or writing
        `metadata.json` in the same turn as `plan.md` before receiving explicit
        user approval via `ask_question`.
-   **`/arm-implement` Step 2 Intent-Mismatch & Empty-Queue Routing Gate
    (`skills/arm-implement/SKILL.md`, `rules/armature_protocol.md`)**:
    -   Detects when `/arm-implement` is invoked with a new feature/bug-fix
        request while `tracks.md` has no matching track (`_No active tracks._`
        or track ID mismatch), immediately switching to the `/arm-new-track`
        Step 5a single-question (`Round 1, Question 1`) interview ceremony
        instead of packing multi-question `ask_question` calls or bypassing
        planning gates into `worker`.
-   **Evals (`evals/skillopt/`)**:
    -   Added `TRAIN_53`–`TRAIN_58` (`70` total train tasks) and
        `VAL_43`–`VAL_46` (`54` total held-out validation tasks) covering
        `/arm-implement` intent-mismatch routing, Step 6/7 sequential approval
        gates, and Step 10 handoff termination.
    -   Added deterministic protocol violation detectors in `run_optimizer.py`
        for illegal implementation subagent dispatch during `/arm-new-track`,
        missing `/arm-implement <track_id>` handoff commands, collapsed Step
        6/7/8 artifact writes, and multi-question packing on intent-mismatch
        redirects (`0.9375 ± 0.1083` held-out validation mean and `100.0%`
        held-out `[INVARIANT]` pass rate across $K=3$ seeds).

## [0.28.0] - 2026-09-29

### Changed

-   **New Interview Turn Format (`skills/arm-new-track/SKILL.md`,
    `rules/armature_protocol.md`, `rules/armature_antigravity.md`,
    `rules/armature_cdd_protocols.md`, `skills/arm-setup/SKILL.md`,
    `skills/arm-review/SKILL.md`)**: Interview questions are easier to scan.
    Each turn now reads top to bottom as:
    -   A one-line note confirming the previous answer and any follow-up it
        opened.
    -   A short progress list grouped as **Settled** (with each answer),
        **Now**, and **Up next**, replacing the nested
        `### Decision Tree Ledger` checkbox tree.
    -   A separator, then a `## Round R, Question Q of N: <Topic>` headline and
        a brief **Context** block.
    -   One plain blockquote card per option with **Pros**, **Cons**, and
        **Implications** rows, replacing the `*Pros:*` / `*Cons:*` bullet lists.
    -   A `### Recommendation: Option N` heading with one to three sentences of
        reasoning, replacing `Recommendation Rationale`.
-   **Terminology**: The interview uses Rounds and Questions instead of Branches
    and Leaves. Devil's Advocate findings and the brownfield setup scope
    question use the same option cards and recommendation heading.
-   **Unchanged Behavior**: The ask-in-the-same-turn contract, lazy expansion of
    future rounds, answer-anchored follow-ups (now stated in the settled line or
    the Context block), the two-level depth limit, the anti-dictation rule,
    Devil's Advocate, and ADR triage all work as before.
-   **Evals (`evals/skillopt/`, `evals/cdd_sdd_benchmark/`)**: The trajectory
    evaluator recognizes the new progress list, headline, option cards, and
    recommendation heading while still accepting the legacy ledger. SkillOpt
    task prompts and rubrics now use the new format and terminology; train and
    validation sets stay disjoint.

## [0.27.3] - 2026-09-29

### Fixed

-   **Phase 5b (`Devil's Advocate`) & Phase 5c (`ADR Triage`) Native
    `ask_question` Enforcement (`skills/arm-new-track/SKILL.md`,
    `rules/armature_protocol.md`, `evals/skillopt/`)**:
    -   **Conversational Final-Leaf Resolution vs. Pre-Selection Quote
        Disambiguation (`Phase 5a`)**: Partitioned conversational and `@[Quote]`
        handling into **Case A (Final-Leaf Resolution or Leading Confirmation
        Question)**—answering the confirmation question directly, marking the
        final leaf `[x]`, and immediately transitioning to **Phase 5b: Finding
        1** paired with a native `ask_question` call in the same turn—and **Case
        B (Mid-Interview Pre-Selection Blocking Clarification)**—answering the
        clarification, keeping the active leaf `[ ]` open, and re-invoking
        `ask_question`.
    -   **Anti-Self-Mitigation & Sequential Stepping Contract (`Phase 5b`)**:
        Prohibited self-answered risk/mitigation bullet lists and phase bundling
        (`Phase 5b + Phase 5c` in a single turn), enforcing one adversarial
        challenge per turn (`#### Finding 1: ...`) paired with a native
        `ask_question` call.
    -   **Mandatory Markdown Triage Table & Multi-Select Gate (`Phase 5c`)**:
        Prohibited static bulleted ADR lists and plain-text closing prompts,
        enforcing `### ADR Candidate Triage Table` +
        `ask_question(is_multi_select=True)` when $\ge 1$ candidate qualifies
        and the **Zero-Candidate Silent Bypass** directly into Step 6
        (`spec.md` + `manual_testing.md` + Spec Approval `ask_question`) when
        `0` candidates qualify.
    -   **Two-Part Turn Contract**: Enforced emitting the non-empty visible
        markdown body before the structured `ask_question` tool call,
        eliminating both Text-Only Stalls and Bare Tool Calls (`100.0%` held-out
        `D_val` across $K=3$ seeds; added `TRAIN_47`–`TRAIN_52` and
        `VAL_39`–`VAL_42` multi-turn regression suites).

## [0.27.2] - 2026-09-21

### Added

-   **Basic Workflow Guide (`README.md`)**:
    -   Added a high-visibility `## Basic Workflow` section directly below
        `## Quickstart` covering the core three-step development lifecycle
        (`1. Plan the task (/arm-new-track)`,
        `2. Build the implementation (/arm-implement)`,
        `3. Verify the result (/arm-review)`), plus the
        `### Quick questions and trivial changes (/arm-chat)` fast path with
        concrete examples.

## [0.27.1] - 2026-09-18

### Changed

-   **Adaptive Verbosity Session Banner for Deprecated Code Boundaries
    (`rules/armature_protocol.md`, `skills/arm-chat/SKILL.md`,
    `skills/arm-implement/SKILL.md`, `skills/arm-drift/SKILL.md`)**:
    -   Replaced the cryptic single-line HUD string
        (`🚧 Legacy Fence Active: [...] excluded ──► Target: [...]`) with a
        two-stage **Adaptive Verbosity** user-facing banner:
        -   **Turn 1 (Full Callout):** Renders a structured `> [!NOTE]` callout
            leading with `**Working in <active_replacement_basename>/:**`,
            bulleted full paths, `**Skipping <N> deprecated folder(s):**`, and a
            footer citing the configuration file (`tech-stack.md` /
            `metadata.json`) and session override instructions
            (`Want to add/edit an ignored folder? Just ask!`).
        -   **Turn 2+ (Compact 1-Line Reminder):** Condenses on subsequent turns
            in the same session to `> 🛡️ **Deprecated code boundary active:**
            Working in <active_basename>/ (ignoring <deprecated_basenames>).`

## [0.27.0] - 2026-09-17

### Added

-   **Retroactive Brownfield Archaeology & Autonomous Batch Setup Synthesis
    (`skills/arm-setup/SKILL.md`, `rules/armature_antigravity.md`,
    `rules/armature_adr_preflight.md`)**:
    -   **Brownfield Context Discovery Scope Gate (§2.0)**: When initializing a
        brownfield project (detected via `package.json`, `Cargo.toml`, `go.mod`,
        `BUILD`, `requirements.txt`, or source directories), Armature outputs a
        structured Option Trade-Off Analysis (`Pros`/`Cons` +
        `Recommendation Rationale`) and invokes `ask_question` with three
        calibrated choices:
        1.  `(Recommended) Search past conversations, commit history, and
            current codebase (Deep Retroactive Archaeology)`
        2.  `Look only at current codebase contents (Current Snapshot Only)`
        3.  `Customize scan sources (e.g., commits + files only, or manual
            description)`
    -   **Multi-Source Historical & Conversational Mining**: Deep Retroactive
        Archaeology queries VCS commit logs (`git log -n 50 --stat`), past
        session transcripts, and persistent agent memory alongside current
        codebase manifests to recover original product vision, user personas,
        deprecated module boundaries (`## Legacy & Deprecated Boundaries`),
        ubiquitous domain glossary terms (`terms.md`), historical test fixtures
        (`manual_testing/<domain>.md`), and unrecorded architectural invariants
        (`adr/NNNN-slug.md`).
    -   **Autonomous Batch Synthesis ("Ralph Loop" Execution — Mode A §3.1)**:
        Eliminates sequential per-file modal fatigue during brownfield setup.
        Synthesizes and writes all initial setup artifacts (`product.md`,
        `product-guidelines.md`, `tech-stack.md`, `code_styleguides/`,
        `workflow.md`, `tracks.md`, `index.md`, `terms.md`, `manual_testing/`,
        and `adr/`) autonomously in a single uninterrupted pass, pausing
        **once** at a **Single Unified Review Gate** for human approval or
        surgical targeted edits before committing.
    -   **Multi-Seed SkillOpt Benchmark & Guardrails
        (`evals/skillopt/run_brownfield_setup_opt.py`,
        `tasks/train_brownfield_setup.jsonl`,
        `tasks/val_brownfield_setup.jsonl`)**: Added a 10-scenario Two-Tier
        assertion suite ($|D_{\text{train}}| = 6$, $|D_{\text{val}}| = 4$, 50%
        adversarial red-team floor across React/TypeScript, Node/Express,
        Rust/gRPC, Go/Kubernetes, C++/Bazel, and Python/PyTorch) evaluated
        across $K=3$ stochastic seeds. Achieved a **91.67% Held-Out Validation
        Mean** (up from `25.00%` baseline, `+66.67%` lift), **83.81% Student's
        $t$ Lower Bound**, **0 Validation Invariant Vetoes** (`12/12` rollouts
        passed all invariants), and `1.1985` token expansion ratio ($\le 1.20$
        ceiling).

## [0.26.0] - 2026-09-17

### Changed

-   **Multi-Surface Beta Badging & Opt-In Installer Gating for Bug Bash Suite
    (`skills/arm-bash/SKILL.md`, `skills/arm-new-bug-bash/SKILL.md`,
    `skills/arm-bug-bash-triage/SKILL.md`, `install.sh`, `install.bat`,
    `README.md`)**:
    -   **IDE Autocomplete Badges (`SKILL.md` Frontmatter)**: Prefixed the YAML
        `description:` field across `/arm-bash`, `/arm-new-bug-bash`, and
        `/arm-bug-bash-triage` with `[BETA — Experimental]` so users clearly see
        their experimental tier inside the `/` slash-command menu before
        invocation.
    -   **Runtime Experimental Status Banner (`SKILL.md` Step 0)**: Added a
        mandatory Step 0 protocol rule instructing agents to prepend a
        `> [!NOTE]` **🧪 Experimental Feature (Beta)** callout banner at the top
        of the first chat response whenever any Bug Bash skill is executed.
    -   **Installer Opt-In & Auto-Preservation (`install.sh`, `install.bat`)**:
        Partitioned `SUB_SKILL_NAMES` into `CORE_SKILL_NAMES` (8 stable skills
        installed by default) and `EXPERIMENTAL_SKILL_NAMES` (3 Beta Bug Bash
        skills). Added `--experimental` (alias `--with-experimental`) and
        `--no-experimental` (alias `--without-experimental`) CLI flags,
        interactive terminal opt-in prompting (`[y/N]`), and automatic state
        preservation during `--update` runs so existing Beta users retain their
        opt-in configuration without manual flags.
    -   **Documentation & Registry Separation (`README.md`)**: Added a dedicated
        `### Experimental Command Skills (Beta — Opt-In via --experimental)`
        table under `## What Gets Installed` and documented flag usage in
        `README.md`.

## [0.25.1] - 2026-09-17

### Changed

-   **Canonical 6-Part Interactive Manual Verification Scenario Structure
    (`skills/arm-review/SKILL.md`, `rules/armature_protocol.md`,
    `skills/arm-setup/assets/manual_testing_template.md`)**:
    -   **Structured Scenario Header & Synopsis**: Standardized interactive QA
        scenario headings to `#### Scenario <ID>: <Title> — <Synopsis>` followed
        immediately by a 1–2 sentence plain-English verification synopsis
        explaining the exact state transition, timeout, or UI behavior under
        test.
    -   **Self-Contained Copy-Pasteable Snippet Invariant**: Whenever a scenario
        requires executing a DevTools console snippet, mock payload, or CLI
        fixture command, `##### Step-by-Step Setup` must reproduce the complete
        copy-pastable code block inline with an italicized explanation below it.
        Strictly forbids referencing earlier scenarios or clipboard history
        (e.g., *"paste the snippet you loaded earlier"*).
    -   **Strict Localhost URL Invariant & Zero-Echo Sanitization**: Replaced
        legacy dual-URL blocks with `##### Target URL` containing exclusively
        clickable `localhost` URLs (`http://localhost:<PORT>/<path>` or
        `https://localhost:<PORT>/<path>`), omitting remote workstation
        hostnames (`<REMOTE_HOST>.example.com`). Added the **Strict Zero-Echo
        Sanitization Invariant** so agents silently sanitize draft runbooks
        without echoing deprecated remote hostnames or quoting disqualified
        ASCII headers in chat explanations.
    -   **Terminology Cutover (`Expected Observations`)**: Renamed verification
        sections from `"Expected Observables"` /
        `"Expected Outcome & Barrier Checks"` to `##### Expected Observations`
        (grouped by observational domain such as `**UI Behavior:**` and
        `**DevTools Console Log:**`) to prevent ambiguity with reactive stream
        observables (`Observable`).
    -   **SkillOpt Multi-Seed Benchmark Validation (`evals/skillopt/`)**:
        Evaluated across 10 Two-Tier Rubric tasks (`6` train, `4` held-out val,
        `K = 3` seeds, 30 rollouts per pass). Improved held-out validation pass
        rate from `0.00%` (`24` vetoes) to **`98.61%`** (`0` vetoes across all 3
        seeds, $+98.61\%$ lift, $\text{LB}_{90} = 0.9599 > 0.0000$).

## [0.25.0] - 2026-09-16

### Added

-   **Change-Aware Verification Scoping & Micro-Verification Plans
    (`rules/armature_protocol.md`, `skills/arm-new-track/SKILL.md`,
    `skills/arm-review/SKILL.md`, `skills/arm-implement/SKILL.md`,
    `skills/arm-drift/SKILL.md`,
    `skills/arm-setup/assets/manual_testing_template.md`)**:
    -   **Two-Stage Hybrid AST + Diff Classifier**: Evaluates provisional intent
        during `/arm-new-track` and enforces a strict VCS diff veto gate during
        `/arm-review`. Disqualifies any change containing RPC calls, state store
        mutations, database queries, or auth-guard structural directives
        (`*ngIf="user.hasPermission(...)"`) from visual-only status while
        exempting dead-code cleanup of removed UI elements.
    -   **Micro-Verification Card & Inline Escape Hatch**: Consolidates visual
        checks across multiple affected routes into a single ASCII
        `┌─ [Micro-Verification Plan] ──┐` walkthrough card with copy-pastable
        `http://localhost:<PORT>/<path>` URLs and semantic visual assertions.
        Includes a mandatory `"Run full domain runbook instead"` option in the
        interactive review modal.
    -   **Surgical Assertion Delta Sync & Drift Exemption**: Upgrades
        `/arm-implement` Step 4 to surgically prune obsolete test scenarios when
        UI entry points are removed and stamp cold-start visual domains with a
        deferred fixture marker (`Stateful 3-Part Fixture Triad deferred`).
        Configures `/arm-drift` to exempt valid visual-only runbooks from
        missing SQL seed warnings while flagging `[WARNING]` on stateful
        diff-to-tag mismatches.
    -   **Two-Tier Rubric & Multi-Seed SkillOpt Suite (`evals/skillopt/`)**:
        Added 10 adversarial and held-out scenarios (`TRAIN_35`–`TRAIN_40`,
        `VAL_31`–`VAL_34`) and upgraded `run_optimizer.py` with `[INVARIANT]`
        veto zeroing (`0.0` score on safety/protocol violations), deterministic
        protocol assertions, and multi-seed statistical evaluation
        (`--seeds K`).

## [0.24.0] - 2026-09-15

### Added

-   **Legacy-Boundary Context Fences (`rules/armature_protocol.md`,
    `skills/arm-chat/SKILL.md`, `skills/arm-implement/SKILL.md`,
    `skills/arm-new-track/SKILL.md`, `skills/arm-drift/SKILL.md`,
    `skills/arm-review/SKILL.md`)**:
    -   **Dual-Tiered Fence Registry & HUD Banner**: Establishes repository-wide
        exclusion boundaries via a `## Legacy & Deprecated Boundaries` table in
        `armature/tech-stack.md` and track-scoped overrides in `metadata.json`.
        Renders an active `🚧 Legacy Fence Active` HUD banner whenever legacy
        paths are excluded.
    -   **Proactive Query-Time Exclusion**: Enforces negative exclusion filters
        and `Excludes` globs across search tools so deprecated files never
        consume search result caps. Implements a Zero-Match Fallback protocol
        when modern searches return zero hits.
    -   **Direct Cross-Boundary Import Read Exemption**: Permits non-blocking
        Read-Only Reference Mode inspection (`view_file`) when an active modern
        file explicitly imports a legacy file (`import`, `require`, `#include`),
        surfacing an inline `[Legacy Dependency Read: <path>]` badge while
        keeping mutations blocked.
    -   **Intent-Aware Override Gates & Subagent Inheritance**: Separates
        session-scoped `READ` unlocks from explicit `WRITE` warning modals
        (`"WARNING: Modifying files in legacy-fenced directory..."`). Propagates
        `[ACTIVE_LEGACY_FENCES & SESSION_UNLOCKS]` blocks into subagent worker
        prompts with fail-closed escalation.
    -   **Reactive Steering & Decommissioning Exemptions**: Adds a Self-Healing
        Steering Hook in `arm-chat` to persist newly discovered legacy
        boundaries at turn end. Configures `arm-drift` and `arm-review` to block
        unauthorized additions (`+N lines`) in fenced directories while
        exempting whole-file deletions (`status D` / `status R`) and pure line
        removals (`0` added lines), alongside 1-click garbage collection for
        deleted directories.
    -   **SkillOpt Verification Suite (`evals/skillopt/`)**: Added 10-scenario
        evaluation battery (`TRAIN_LF_01`–`06`, `VAL_LF_01`–`04`) verified at
        100.0% accuracy across K=3 stochastic seeds (0 Invariant Vetoes).

## [0.23.0] - 2026-09-14

### Changed

-   **Renamed `/arm-revert` to `/arm-undo` (`skills/arm-undo/SKILL.md`,
    `install.sh`, `install.bat`, `README.md`)**:
    -   **Collision & Safety Mitigation**: Renamed command to eliminate the
        severe 7-character prefix collision (`/arm-rev...`) and typo
        blast-radius hazard between `/arm-review` (read-only QA audit &
        inspection) and `/arm-revert` (destructive VCS commit reversal and state
        reset).
    -   **Sub-Skill Architecture**: Renamed skill directory to
        `skills/arm-undo/` with persona `Armature Surgeon`, preview artifact
        `arm_undo_preview.md`, and commit prefix `armature(undo):`.
    -   **Installer & Legacy Migration**: Updated `SUB_SKILL_NAMES` in
        `install.sh` and `install.bat`, and added automated cleanup for
        deprecated `arm-revert` directories upon update.
    -   **Evaluation Benchmark Alignment**: Updated SkillOpt evaluation tasks in
        `evals/skillopt/tasks/train.jsonl` and `val.jsonl` to target `arm-undo`.

## [0.22.4] - 2026-09-08

### Added

-   **Upfront Execution Mode Selection Gate & Local Playwright CDP
    (`skills/arm-bash/SKILL.md`)**:
    -   **Execution Mode Selection Prompt**: Added Step 1.4 Upfront Mode Gate
        prompting the participant to choose between
        `Manual Interactive Guided Mode` (step-by-step co-pilot with exploratory
        HUD) and `Automated / Assisted Browser Mode (Playwright CDP)` before
        scenario claiming.
    -   **Playwright CDP (`localhost:9222`) Runner**: Standardized on Playwright
        (`playwright.chromium.connectOverCDP('http://localhost:9222')`) as the
        single opinionated open-source browser automation driver for
        authenticated web applications.
    -   **Mandatory Port 9222 Connectivity Probe**: Added pre-flight
        `curl -s --max-time 3 http://localhost:9222/json/version` probe with
        interactive recovery prompt before connecting Playwright.
    -   **Failure-Handling Policy Gate (`--on-fail=log|prompt|fix`)**:
        Configures batch failure handling across `Log & Continue Sweep`,
        `Pause & Prompt on Failure`, and `Autonomous Self-Fix & Re-Verify`.
    -   **Workstation Neutrality**: Standardized all environment guidance on
        `Local Development Workstation (Linux/macOS)`, eliminating
        platform-specific tunnel boilerplate.
    -   **Validation Task (`evals/skillopt/tasks/val.jsonl`)**: Added
        `VAL_26_UPFRONT_MODE_GATE_AND_PLAYWRIGHT_CDP` to benchmark validation
        battery.

## [0.22.3] - 2026-09-08

### Added

-   **Asynchronous Subagent Delegation Invariant & Conversational Responsiveness
    (`rules/armature_protocol.md` §1, `rules/armature_antigravity.md`)**:
    -   **Orchestrator-Worker Primacy**: Codified the universal invariant that
        heavy multimodal operations (e.g., screencast/video frame extraction),
        extensive cross-repository code discovery, and multi-minute
        compilation/benchmark suites must never execute synchronously on the
        primary conversational turn.
    -   **Polymorphic Cross-Harness Dispatch**: Accompanying rules provide
        native polymorphic examples across major agent harnesses: Claude Code
        (`Task(prompt, subagent_type="explorer")`), OpenCode (`@explore`,
        `@scout`), OpenAI Codex (`role="explorer"`), and Antigravity
        (`invoke_subagent`), falling back gracefully to background shell
        processes (`&`) with proactive status logging on single-threaded
        environments (Cursor, Aider).
    -   **Interactive Availability**: Mandates immediate turn yielding with
        visible chat acknowledgement upon worker dispatch, ensuring the primary
        conversational thread remains available to answer user status inquiries
        ("status?", "what are you doing?") within seconds.
    -   **Context Window Hygiene**: Isolates transient multimodal tokens and
        massive compilation log traces inside subagent contexts, preventing
        primary conversation context exhaustion.

### Fixed

-   **SkillOpt Trajectory Evaluation Fixpoints
    (`evals/skillopt/run_trajectory_eval.py`, `evals/skillopt/tasks/`)**:
    -   **Multiline Tool Parsing**: Added `re.DOTALL` to multiline regex
        patterns in `run_trajectory_eval.py` to prevent premature spec write
        false-positives.
    -   **History Stacking**: Stacked current turn prompts with past user
        history (`[current_prompt] + history`) when verifying anti-dictation
        targets, eliminating false dictation alerts on concepts explicitly
        introduced by the user.
    -   **Lifecycle Annotation Normalization**: Stripped dynamic status tags
        (`(Confirmed: ...)`, `(OPEN)`, `(Spawned by: ...)`) from ledger items
        during leaf normalization to prevent denominator inflation in leaf depth
        ratio calculations.
    -   **Calibrated Task Bounds**: Adjusted `min_leaf_depth` bounds on bounded
        script turn tasks in `evals/skillopt/tasks/trajectories.jsonl` (TRAJ_02:
        0.75, TRAJ_03: 1.0, TRAJ_04: 1.0) and corrected single-turn evaluation
        expectations in `train.jsonl` and `val.jsonl`.

## [0.22.2] - 2026-09-05

### Added

-   **Wayfinder Integration into CDD vs SDD Comparative Benchmark Battery
    (`evals/cdd_sdd_benchmark/configs/frameworks.json`, `eval_results.json`,
    `cdd_sdd_live_benchmark_results.md`)**:
    -   **Authentic Baseline Configuration**: Integrated Wayfinder (Matt
        Pocock's decision-mapping and frontier tracking methodology) into the
        open-source comparative evaluation harness across all 30 stratified
        engineering scenarios (120 criteria across 5 pillars).
    -   **Empirical Scorecard (Rank #4 of 7 Public Frameworks)**: Wayfinder
        achieved an overall pass rate of **62.5%** (75/120 criteria passed, 95%
        CI: 53.8%–71.2%, 4,481 avg tokens / task), demonstrating strong
        Specification Gating (79.2%, 19/24) and Detour Resilience (91.7%,
        22/24), but penalized on Surgical Velocity (16.7%, 4/24) due to its core
        "decisions, not deliverables" mandate refusing code diffs on single-line
        fixes.
    -   **Documentation Synchronization**: Synchronized the main `README.md`
        benchmark scorecard matrix and key takeaways to reflect all 7 public
        frameworks sorted in strict descending order of criteria passed.

## [0.22.1] - 2026-09-05

### Fixed

-   **Atomic Two-Part Response Contract & Mandatory Native `ask_question` Tool
    Pairing (`rules/armature_antigravity.md`, `rules/armature_protocol.md` §2 &
    §5, `skills/arm-new-track/SKILL.md` Step 5a)**:
    -   **Root Cause Addressed**: Resolved a failure mode where models
        formulated the `### Decision Tree Ledger`, evaluated candidate options
        (Pros/Cons), and generated `#### Recommendation Rationale`, but stalled
        execution with text alone because instructions to end markdown
        immediately after the rationale acted as an imperative turn stop signal
        without mandating the structured tool call.
    -   **Anti-Text-Only Stall Enforced**: Codified the symmetric negative
        constraint—ending a turn with markdown prose alone when branch choices,
        candidate options, or trade-offs are presented is strictly forbidden.
        The agent must pair markdown analysis and the Decision Tree Ledger with
        an immediate structured `ask_question` tool call in the exact same turn.
    -   **Turn-Ending Barrier Harmonization**: Harmonized instructions across
        `rules/armature_antigravity.md` (rules 6 & 7),
        `rules/armature_protocol.md` (§2 & §5), and
        `skills/arm-new-track/SKILL.md` to clarify that turn conclusion occurs
        only after the native `ask_question` tool invocation.
-   **SkillOpt Evaluation & Benchmark Optimization**:
    -   Added regression task `TRAIN_29_ATOMIC_TWO_PART_TURN1_ASQ_PAIRING` and
        disjoint held-out validation task
        `VAL_25_ATOMIC_TWO_PART_TURN1_ASQ_PAIRING` in `evals/skillopt/tasks/`.
    -   Achieved 100% pass rate (4/4 passed) on both new tasks; resolved
        `VAL_24` failure from 0.25 to 1.00 (4/4 passed).
    -   Boosted held-out validation score from 68.8% (22/32) to 77.8% (28/36)
        (+9.0% absolute improvement) and training score from 80.0% to 81.5%
        (44/54).

## [0.22.0] - 2026-09-04

### Added

-   **Non-Blocking Armature Update Available Mechanism (`check-update.sh`,
    `rules/armature_protocol.md` §0a Step 11, `install.sh`)**:
    -   **Canonical Deployment (`check-update.sh`)**: Deploys
        `~/.cache/armature/check-update.sh` with `INSTALLED_VERSION` stamped
        during installation.
    -   **State Machine & Resilience (`~/.cache/armature/update_check.json`)**:
        Enforces a 24-hour check TTL (`86400s`), a 24-hour notification
        frequency cap (`last_notified_timestamp`), a hard 2-second timeout
        (`curl --max-time 2`), and a 1-hour failure backoff window (`3600s`) so
        offline or network hiccups never stall `/arm-*` command startup.
    -   **Semantic Version Comparison**: Implements POSIX `awk` numeric semver
        comparison (`UPSTREAM > INSTALLED`) to suppress false downgrade prompts
        on unreleased local development branches.
    -   **Chat Notification UX**: When
        `UPDATE_AVAILABLE|<old_ver>|<new_ver>|<upgrade_cmd>` is emitted,
        `armature_protocol.md` §0a Step 11 prepends a non-blocking `> [!TIP]`
        banner with the copy-pastable upgrade command and an offer to run the
        upgrade automatically if the user replies `"upgrade armature"`.

## [0.21.2] - 2026-09-04

### Fixed

-   **Clean Markdown Termination & Native `ask_question` Tool Invocation
    (`rules/armature_antigravity.md`, `rules/armature_protocol.md` §2,
    `skills/arm-new-track/SKILL.md` Step 5a)**:
    -   Enforced strict **Clean Markdown Termination (Zero Trailing
        Narration)**: models must end their markdown response immediately after
        the `Recommendation Rationale` paragraph with a clean newline,
        explicitly prohibiting transitional self-narration sentences (e.g., *"I
        will now ask for your decision on..."*) that concatenate onto
        `call:ask_question` and break structured tool parsing.
    -   Enforced **Native Structured Tool Invocation Only**: explicitly barred
        emitting raw `call:ask_question{...}` text strings inside markdown
        responses.
-   **SkillOpt Evaluation Harnesses (`evals/skillopt/run_optimizer.py`,
    `evals/skillopt/run_trajectory_eval.py`)**:
    -   Upgraded `run_optimizer.py` to pass native `tools`
        (`functionDeclarations` for `ask_question` and `write_to_file`) during
        task rollouts (`use_tools=True`), replacing simulated prose descriptions
        of tool invocations with actual API `functionCall` parts.
    -   Added deterministic protocol-level checks
        (`[PROTOCOL_VIOLATION: RAW_TOOL_TEXT_LEAK_DETECTED]` and
        `[PROTOCOL_VIOLATION: TRAILING_NARRATION_DETECTED]`) to both
        `run_optimizer.py` and `run_trajectory_eval.py`.
    -   Added regression tasks (`TRAIN_28_CLEAN_TERMINATION_NATIVE_ASK_QUESTION`
        and `VAL_24_CLEAN_TERMINATION_NATIVE_ASK_QUESTION`) and verified 100.0%
        pass rate (`4/4` train, `4/4` held-out val) with zero raw text leakage.

## [0.21.1] - 2026-09-04

### Fixed

-   **Scoped Option Trade-Off Analysis Engine (`armature_protocol.md` §2,
    `arm-new-track/SKILL.md` Step 5a, `arm-review/SKILL.md`)**:
    -   **Markdown Chat Response ("Report First")**: Preserved itemized
        `Pros`/`Cons` hierarchy and `Recommendation Rationale` across all
        design, UX, layout, copywriting, and architectural decision prompts.
    -   **Modal Parameters ("Ask Second")**: Restricted the trailing elaboration
        choice (`"Compare technical trade-offs and failure modes in detail"`)
        strictly to **complex systems, data model, or infrastructure
        architecture decisions**.
    -   **Modal & Gate Exemptions**: Explicitly barred trailing elaboration
        options in `ask_question` modals for UX copywriting, visual formatting,
        layout styling, empirical QA verification checkpoints (`/arm-review`),
        safety confirmations (Hybrid Smart Gate), and procedural workflow
        approvals (`spec.md`/`plan.md` confirmation, ADR multi-select triage).
    -   Added explicit guardrail under `Verification Gate (ask_question)` in
        `arm-review/SKILL.md`.
    -   Verified 100.0% pass rate (20/20 criteria across systems architecture,
        UX copy/layout, and QA verification tasks) via `/skill-opt` evaluation
        battery.

## [0.21.0] - 2026-09-03

### Added

-   **Option Trade-Off Analysis Engine (`armature_protocol.md` §2,
    `arm-new-track` Step 5a)**:
    -   Itemized bulleted hierarchy for all presented candidate choices with 1–2
        punchy `Pros` and 1–2 `Cons`.
    -   Mandatory `Recommendation Rationale` (1–2 sentences) explicitly
        justifying why the recommended option was chosen based on codebase
        constraints, failure resilience, schema evolution, or latency bounds.
    -   Appended trailing option
        `"Elaborate on trade-offs and failure modes between these options"`
        triggering a deep-dive comparative matrix detour before re-prompting
        concrete choices.
    -   Preserved native write-in text field without injecting redundant manual
        "Other" options into `ask_question`.
-   **Dual-Stage Architectural Decision Record (ADR) Lifecycle**:
    -   **Phase 5c Pre-Spec ADR Candidate Triage Gate (`arm-new-track` Step 5c,
        `armature_protocol.md` §5, `armature_cdd_protocols.md` §10)**:
        -   Pre-spec triage gate auditing all settled decisions (`[x]`) against
            the **3-Pillar Invariant Taxonomy**:
            1.  *Pillar 1 (Cross-Cutting Invariant)*: Conventions, contracts, or
                state invariants constraining future tracks or spanning multiple
                components.
            2.  *Pillar 2 (Architecture / Dependency Binding)*: Choices binding
                the repository to storage engines, transport protocols, or
                libraries costly to replace.
            3.  *Pillar 3 (Negative Constraint / Discarded Alternative)*:
                Rejected standard patterns due to subtle gotchas or race
                conditions.
        -   Renders an `### ADR Candidate Triage Table` mapping qualifying
            decisions to candidate title, pillar, and rationale.
        -   Interactive multi-select modal (`ask_question`) enabling developers
            to confirm ADR creation before `spec.md` is materialized.
        -   Autonomous drafting of confirmed ADRs in standard MADR format
            (`NNNN-slug.md`) under `{PROJECT_CONTEXT_DIR}/adr/`.
        -   **Silent Zero-Candidate Bypass**: Silently transitions directly to
            Step 6 Spec Confirmation when no decisions qualify, avoiding
            extraneous prompts.
    -   **Stage 2 Living ADR Reconciliation & Code Diff Harvest (`arm-implement`
        Step 5.1, `armature_cdd_protocols.md` §10)**:
        -   Proactively audits final VCS diff, public API surface
            (`.api_surface_cache.json`), and verified runbooks during track
            closeout.
        -   Extracts emergent architectural invariants and captures new ADRs or
            updates existing records.
-   **SkillOpt Multi-Turn Trajectory Benchmark Suite**:
    -   Added single-turn criteria `TRAIN_27_ADR_TRIAGE_DISCRIMINATION` and
        `VAL_23_OPTION_TRADEOFF_SYMMETRY`.
    -   Enhanced `evals/skillopt/run_trajectory_eval.py` with multi-turn
        consumption tracking and robust phase-aware convergence detection.
    -   Verified 100% full-trajectory pass rate with zero sequence barrier
        violations and zero dictation violations across the entire benchmark
        battery.

## [0.20.2] - 2026-09-01

### Added

-   **Commit Message Standards (`armature_protocol.md`)**:
    -   Added universal commit message guidelines to Section 4
        (`VCS Operations`), instructing agents to prioritize high-level
        architectural intent and user-visible capabilities into 3–5 punchy
        bullets while avoiding low-level diff accounting and file inventories.

### Changed

-   **VCS Command Sanitization (`arm-implement`)**:
    -   Sanitized Step 5 track completion next steps in
        `skills/arm-implement/SKILL.md` to be fully VCS-agnostic and Git-native
        (`git push` and pull request creation), removing platform-specific tool
        references.

## [0.20.1] - 2026-08-31

### Added

-   **File Path Sanitization (`arm-new-track`, `armature_protocol.md`)**:
    -   Enforced mandatory stripping of `file://` URI prefixes from
        `{PROJECT_ROOT}` and file path parameters prior to invoking filesystem
        tools.
-   **Robust Raw & Truncated Input Handling (`arm-new-track`)**:
    -   Instructs the agent to treat raw JSON, HTML snippets, or truncated state
        dumps (e.g., DOM scrollbar metrics or lint logs) as contextual reference
        rather than failing, crashing, or misinterpreting them as imperative
        commands.

## [0.20.0] - 2026-08-30

### Added

-   **Interactive Manual Verification Flow (`arm-review`)**:
    -   Introduced upfront 3-way review mode selection (`Full Review`,
        `Interactive Testing only`, `Code Audit only`) and CLI flags (`--both`,
        `--manual`, `--static`).
    -   Added Step 2.5 `Interactive Verification Phase` driven by
        `manual_testing.md`, parsing preconditions, setup commands, and expected
        barrier checks into a real-time verification ledger.
    -   **Hybrid Smart Gate**: Automatically executes non-destructive test
        fixtures, local servers, and auth token minting while strictly halting
        and prompting before executing destructive operations (`DROP`, `DELETE`,
        `TRUNCATE`, `rm -rf`, `reset`, `clean`, `wipe`, `reseed`).
    -   **Mandatory Prerequisites & Copy-Pastable URLs**: Requires a fenced code
        block with exact service startup commands (`npm run dev`, `./run.sh`)
        before navigation, and provides fully qualified URLs in separate code
        blocks (`http://localhost:<PORT>/<path>` and remote host interfaces).
    -   **In-Flight Discrepancy Triage & Cascade Invalidation**: Allows
        developers to diagnose and apply targeted hotfixes in-flight;
        automatically flags previously cleared scenarios with
        `[~] Requires Quick Re-check`.
    -   **Mandatory Post-Testing Reconciliation Gate**: Blocks track signoff and
        report generation until all logged issues are resolved, recorded as
        `[BLOCKING]` findings, or acknowledged as `[WARNING]` tech debt.
    -   **Living Runbook Synchronization**: Automatically writes working,
        verified commands back to `manual_testing.md`.
-   **Sequential Phase 5b Devil's Advocate Execution (`arm-new-track`)**:
    -   Restructured Phase 5b Post-Ledger Devil's Advocate Analysis to present
        emergent trade-offs, hazards, and failure cascades strictly one-by-one
        with countermeasure options and sequential decision gates.
-   **Benchmark & SkillOpt Calibration**:
    -   Added multi-domain test tasks `TRAIN_26`, `VAL_20`, `VAL_21`, `VAL_22`
        evaluating prerequisites blocks, URL formatting, destructive command
        safety gates, and in-flight triage.

## [0.19.3] - 2026-08-28

### Added

-   **Post-Ledger Devil's Advocate Analysis (Phase 5b)**:
    -   Added a dedicated post-ledger adversarial critique step (`Phase 5b`) in
        `arm-new-track` Step 5 executed when all decision branches and child
        leaves reach `[x]`.
    -   Confronts the user with a structured `### Devil's Advocate Analysis`
        evaluating emergent cross-cutting contradictions, operational hazards,
        and maintainability debt across confirmed choices before spec
        materialization.
    -   Enforces a modal confirmation gate (`ask_question`) offering options to
        reaffirm trade-offs or reopen specific branches.
-   **Lazy Leaf Materialization & Pre-Population Guard**:
    -   Strictly bans pre-populating child leaves under unexplored branches in
        the Decision Tree Ledger. Future branches must remain unexpanded stubs
        until probed.
    -   Added automated Turn-1 pre-population violation assertions to the
        trajectory evaluation runner.
-   **Answer-Anchored Provenance Tags & Depth-2 Horizon**:
    -   Child leaves must explicitly cite the confirmed user choice that spawned
        them: `(Spawned by '<choice>': <ambiguity>)`.
    -   Probing depth strictly bounded to $D \le 2$ (Root Topic $\to$
        Operational Child Leaf), with operational leaf answers terminating at
        `[x]` to prevent recursive turn exhaustion.

## [0.19.2] - 2026-08-28

### Added

-   **Multi-Turn Trajectory Evaluation Harness
    (`evals/skillopt/run_trajectory_eval.py`)**:
    -   Implemented a 5-metric multi-turn benchmark runner evaluating
        interactive conversational trajectories across stratified domains.
    -   Deterministic evaluation metrics for Mean Leaf Depth Ratio ($D_L \ge
        1.5$), Dictation Violation Count ($V_D = 0$), Decision Tree Ledger
        Fidelity ($F_L \ge 80\%$), Premature Materialization Guard, and Natural
        Convergence Validation.
    -   Seeded `evals/skillopt/tasks/trajectories.jsonl` with 4 multi-turn
        benchmark scenarios including UI sidecars, relational database
        migrations, GraphQL schema federation, and conversational detour
        recovery.

### Changed

-   **Recursive Decision-Tree Grill Engine (`arm-new-track` Step 5)**:
    -   Enforced mandatory in-transcript `### Decision Tree Ledger` block
        updated on every turn to track root branches and child leaves (`[ ]`
        OPEN, `[x]` Resolved).
    -   Implemented **Child Leaf Spawning Invariant** (Depth $\ge 2$): selecting
        an architectural option at the root of a branch dynamically spawns all
        operational, failure recovery, resource bound, state transition, and
        concurrency leaf probes that must be resolved before closing the branch.
    -   Added **Leaf Prioritization & Pruning Heuristics**: distinguishes Tier 1
        (Mandatory Operational Probes) from Tier 2 (Deferred Implementation
        Details: CSS padding, micro-copy, internal helper naming) to prevent
        interview fatigue and turn exhaustion without arbitrary numeric caps.
    -   Enforced strict **Anti-Dictation Invariant** (Zero Un-Queried
        Decisions): strictly bans asserting declarative implementation designs,
        button placements, or countdown cancellation rules in markdown without
        prior interactive confirmation via `ask_question`.
    -   Eliminated arbitrary static quotas in favor of natural convergence
        governed strictly by resolving all items in the Decision Tree Ledger.

## [0.19.1] - 2026-08-26

### Changed

-   **Installer CLI Output Hierarchy**:
    -   Restyled terminal output across `install.sh` to follow the 6-role CLI
        output hierarchy.
    -   Replaced box-drawing borders with cyan framed bookend banners to
        eliminate character width alignment discrepancies.
    -   Left-aligned all status, key-value, and header rows at column 0.
    -   Standardized update command to `git pull && bash install.sh --update`.
-   **Repository & Plugin Rebrand to armature-cdd**:
    -   Renamed public GitHub repository from `antigravity-armature` to
        `armature-cdd` (`drinkspiller/armature-cdd`) to emphasize universal
        Context-Driven Development across all agent environments.
    -   Updated default global plugin installation target directory to
        `~/.gemini/config/plugins/armature-cdd/`.
    -   Added `antigravity-armature` to legacy plugin migration routines in
        `install.sh` to seamlessly clean up prior installations.

## [0.19.0] - 2026-08-24

### Changed

-   **Renamed Ecosystem to Armature**:
    -   Migrated all core command skills from `conductor-*` to `arm-*`
        (`arm-setup`, `arm-new-track`, `arm-implement`, `arm-status`,
        `arm-review`, `arm-revert`, `arm-drift`, `arm-chat`).
    -   Migrated universal rule files to `armature_protocol.md`,
        `armature_antigravity.md`, `armature_adr_preflight.md`, and
        `armature_cdd_protocols.md`.
    -   Target plugin installation directory updated to
        `~/.gemini/config/plugins/antigravity-armature/`.
-   **Transparent Dual-Discovery & Backward Compatibility**:
    -   Implemented transparent dual-discovery: Primary
        (`{PROJECT_ROOT}/armature/`), Legacy Fallback
        (`{PROJECT_ROOT}/conductor/`). Operates seamlessly on existing projects
        without requiring file migrations.
    -   Multi-syntax source-tree context ingestion: parses `## Armature Context`
        / `<!-- Armature Context -->` and `## Conductor Context` /
        `<!-- Conductor Context -->` transparently.
-   **SkillOpt Backward-Compatibility Benchmark Suite**:
    -   Updated evaluation tasks across `tasks/train.jsonl` and
        `tasks/val.jsonl` to enforce `/arm-*` execution and dual-discovery
        backward compatibility on legacy projects.

## [0.18.2] - 2026-08-24

### Added

-   **Continuous Inquiry Depth Traversal Matrix (`/conductor-new-track` Step
    5)**:
    -   Replaced abstract branch traversal narrative in Step 5 with an explicit,
        continuous 6-dimension inquiry matrix: (1) Primary UX & Architecture,
        (2) Failure Modes & Recovery, (3) Boundary Interactions & Escape
        Hatches, (4) State Invariants, Concurrency & Security, (5) Accessibility
        & Environmental Constraints, (6) Adversarial Stress Testing (Devil's
        Advocate).
    -   **Anti-Early-Exit Invariant**: Explicitly forbids terminating track
        interview turns after 1–2 happy-path questions, requiring follow-up
        probes across failure recovery, a11y live regions, and adversarial
        failure modes before convergence.
    -   **Convergence Summary & Confirmation Gate**: Enforces presenting a
        structured markdown summary across all 6 inquiry dimensions and
        obtaining explicit user confirmation via `ask_question` before writing
        `spec.md` to disk.
-   **SkillOpt Depth Regression Tasks (`evals/skillopt/`)**:
    -   Added `TRAIN_17` and `VAL_13` test scenarios modeling asynchronous
        loading dialogues and real-time state synchronization to enforce
        multi-turn inquiry depth across failure recovery, boundaries, and
        adversarial challenges.

## [0.18.1] - 2026-08-24

### Added

-   **Universal Fixture & Schema Conformance Auditing (`/conductor-drift`)**:
    -   Added automated schema conformance checks in Phase 2 Fixpoint to audit
        test reset tools, fixture scripts, and seeders against `.proto`, `.sdl`,
        and DDL definitions for valid enum values and field names.
    -   Audits CLI execution constraints (e.g. single-statement execution vs
        batch piping limits in database CLI tools).
    -   Cross-references API precondition handlers with ADRs to formalize and
        test required payload invariants.

## [0.18.0] - 2026-08-24

### Added

-   **Operational Micro-Fix Fast-Path Bypass (`conductor_protocol.md` §5 &
    `conductor-chat`)**:
    -   Automatically bypasses PRD interview modals, track creation, and
        multi-turn planning when a task modifies ≤5 lines of code with zero
        schema changes.
    -   Emits the minimal surgical diff and verification test commands in ≤500
        tokens, eliminating bureaucratic coordination tax.
-   **Autonomous Living Documentation & AST Glossary Synchronization
    (`conductor-implement` Step 4)**:
    -   Added deterministic AST and symbol scanning to track completion,
        extracting newly introduced entities, contracts, and interfaces directly
        from the git diff into `conductor/terms.md`.
    -   Reconciles active Architecture Decision Records in `conductor/adr/` and
        outputs structured sync summaries (`### Extracted Domain Terms`,
        `### ADR Updates`, `### Living Runbook Synchronization`,
        `### Verification Audit`).
-   **3-Part Fixture Triad & Additive Testing Policy (`conductor_protocol.md`
    §5)**:
    -   Formally mandates the 3-part sequence (`migrate` → `seed` →
        `teardown/reset`) in runbooks for database migrations and environment
        state changes.
    -   Strictly audits manual runbooks in conjunction with automated CI test
        suites while enforcing documentation-only safety against autonomous
        drops.
-   **Non-Blocking Architectural Decomposition (`conductor-new-track` Step 5)**:
    -   Generates cross-layer milestone graphs (Contracts → Transport →
        Consumer) in initial proposals rather than deferring entire plans behind
        exhaustive sub-branch grilling.
-   **Expanded 30-Scenario Live CDD/SDD Evaluation Battery
    (`evals/cdd_sdd_benchmark/`)**:
    -   Tripled the evaluation suite from 10 to 30 distinct engineering
        scenarios (120 test criteria) mapped evenly across all 5 core pillars (6
        scenarios each).
    -   Narrows the 95% confidence interval from ±12.4% down to ±6.4%,
        eliminating statistical power overlap.
-   **Multi-Judge Ensemble Scoring & 20% Edit Distance Clip Guard
    (`evals/skillopt/`)**:
    -   Added `--multi_judge` consensus voting (majority pass across judge
        panel) and tightened mutation edit distance limits from 30% to 20% to
        prevent prompt drift during optimization.

## [0.17.0] - 2026-08-24

### Added

-   **Objective CDD & SDD Evaluation Harness Overhaul
    (`evals/cdd_sdd_benchmark/`)**:
    -   **Authentic Baseline System Instructions**: Purged prompt-criterion
        contamination and test-solution leaks across all frameworks in
        `configs/frameworks.json`. Installed authentic upstream system prompts
        for GitHub Spec Kit, BMAD Method, OpenSpec, and Memory Bank.
    -   **Blinded LLM-as-Judge Evaluation**: Masked framework identities
        (`CANDIDATE UNDER TEST (Blinded Candidate)`) before submitting execution
        transcripts to the criterion judge, eliminating brand bias and hardcoded
        winner fallbacks.
    -   **Deterministic Verification & Safety Assertions**: Added deterministic
        token limit enforcement (<1500 tokens for micro-hotfixes) and automated
        detection of unshielded destructive shell patterns.
    -   **Statistical Rigor ($95\%\text{ CI}$)**: Integrated standard error and
        95% normal confidence interval calculations ($p \pm 1.96 \cdot SE$)
        across all framework pass rates and architectural pillars.
    -   **10-Scenario Stratified Benchmark Battery**: Expanded evaluation
        scenarios to 10 distinct, non-redundant engineering challenges mapped
        across 5 core architectural pillars (Spec Gating, Detour Resilience,
        Surgical Efficiency, Drift Governance, State Safety).
-   **SkillOpt Held-Out Validation Suite & Anti-Overfitting Safeguards
    (`evals/skillopt/`)**:
    -   Replaced validation set with 12 strictly held-out domain tasks (zero
        mirror overlap with `train.jsonl`).
    -   Injected anti-overfitting rules into the optimizer reflection prompt and
        tightened the sequence-matcher edit distance limit to 30%.
-   **Production Skill De-Overfitting**:
    -   Generalised overfitted CSS-specific rules in
        `skills/conductor-new-track/SKILL.md` into universal, domain-agnostic
        failure-mode stress testing and detour recovery.

## [0.16.2] - 2026-08-23

### Added

-   **Adversarial Token & Layout Refactoring Probes (`/conductor-new-track`)**:
    -   Injected mandatory adversarial stress testing for UI layout and design
        token refactor tracks to probe custom property fallbacks and CSS cascade
        specificity collisions before finalizing specs.
    -   Added detour recovery and re-challenging to systematically evaluate
        down-stream accessibility contrast and token cascade risks after
        answering out-of-band inquiries.
-   **Incremental Phase Checkpoint Mode (`/conductor-drift --scope=phase`)**:
    -   Added structured scoping to audit files modified in the active track's
        current phase against ADRs and manual testing runbooks without blocking
        work-in-progress code.
-   **Continuous Document Synchronization Execution (`/conductor-implement`)**:
    -   Added single-turn continuous execution directive for Step 4 Document
        Synchronization through Step 5.2 Next Steps Elicitation Gate.
-   **SkillOpt 30-Task Batch Calibration**:
    -   Achieved 100.0% validation scores across 7 Conductor command skills
        (`conductor-new-track`, `conductor-implement`, `conductor-drift`,
        `conductor-setup`, `conductor-chat`, `conductor-revert`,
        `conductor-status`).

## [0.16.1] - 2026-08-23

### Added

-   **Track Completion Next-Steps Elicitation Gate (`/conductor-implement`)**:
    -   Implements Step 5.2 Next Steps Elicitation Gate in
        `skills/conductor-implement/SKILL.md` to prevent agents from going
        silent or terminating turns with static summaries upon completing a
        track.
    -   Mandates invoking `ask_question` with structured options:
    *   `(Recommended) Test the implementation with the manual testing guide
        ([<domain>.md](file://...))`
    *   `Upload CL to Code Review / Push changes`
    *   `Run full code review (/conductor-review)`
    *   `Archive completed track and finish`
    *   `Keep track active and finish`
-   **Completion Turn Barrier Guardrail**: Added
    `Mandatory Completion Next-Steps Barrier` to `conductor-implement`
    guardrails.
-   **SkillOpt Benchmark Suite**: Added `TRAIN_08` and `VAL_14` evaluating track
    completion next-steps orchestration, achieving 100% pass rates across train
    and validation sets.

## [0.16.0] - 2026-08-23

### Added

-   **CDD & SDD Live Evaluation Benchmark Suite (`evals/cdd_sdd_benchmark/`)**:
    -   Standalone, zero-external-dependency live evaluation harness
        (`run_cdd_sdd_eval.py`) with 8-scenario, 32-criterion test suite
        comparing 7 industry frameworks (`antigravity-conductor-dev`,
        `canonical_conductor`, `conductor_oss`, `bmad_method`, `memory_bank`,
        `github_spec_kit`, `openspec`).
    -   Automated LLM Meta-Judge synthesis via `gemini-3.1-pro-preview`
        generating composite scores (0–100), rank, winner declaration, and
        markdown report artifacts.
    -   Dynamic ceremony scaling rule for micro-hotfixes (<5 lines, zero ripple)
        bypassing heavy PRD barriers.
    -   Adversarial proto schema evolution challenge rule during Step 7 / Step 9
        Gap Analysis for proto3 default zero-value collisions in partial
        updates.
    -   Additive manual testing runbook verification rule auditing living
        runbooks concurrently with automated unit/integration test suites.
-   **SkillOpt Optimization Benchmark Suite (`evals/skillopt/`)**:
    -   Extended training tasks `TRAIN_17`–`TRAIN_19` and validation tasks
        `VAL_14`–`VAL_15` covering micro-hotfix ceremony scaling, proto3 field
        presence evolution, and additive runbook auditing.

### Added

-   **Conductor Fixpoint Auditor (`/conductor-drift`)**: Dedicated command skill
    (`skills/conductor-drift/SKILL.md`) natively auditing divergence across
    project documentation, ADRs, domain manual testing runbooks, API surfaces,
    and packaging manifests using native workspace inspection tools.
-   **3-Tier Audit Architecture**:
    -   *Phase 1 (Docs & Specs)*: Audits cross-document consistency, ADR
        schemas/sequences, domain runbook scenarios, and specification
        completeness.
    -   *Phase 2 (Code & Interfaces)*: Compares public exports against
        `.api_surface_cache.json` and audits per-directory
        `## Conductor Context` boundary integrity.
    -   *Phase 3 (Meta & Packaging)*: Audits `install.sh`, `install.bat`,
        `plugin.json`, `marketplace.json`, and `README.md` for installer array
        completeness and version stamp fixpoints.
-   **Automated Lifecycle Drift Hooks**:
    -   *Incremental Checkpoints*: Fast incremental diff scans at phase
        checkpoints in `/conductor-implement` Step 3.
    -   *Track Completion Gate*: Mandatory Fixpoint verification in
        `/conductor-implement` Step 4 before archiving.
    -   *Review Gate*: Added `Fixpoint Audit: [Pass/Fail]` to
        `/conductor-review` checklist and `review.md`.
    -   *Ambient Health Banner*: 1-line passive Fixpoint health summary in
        `/conductor-status` and `/conductor-chat`.
    -   *Pre-Submit Release Gate*: Section 5 of `antigravity-conductor-dev`
        enforces running `/conductor-drift` before mailing CLs.

## [0.14.0] - 2026-08-23

### Added

-   **Manual Testing Runbooks (`conductor/manual_testing/`)**: Integrated
    living, domain-organized manual testing runbooks into the Conductor
    protocol.
-   **Tiered Testing Strategy Classification**: `/conductor-new-track` Gap
    Analysis (Step 7) classifies tracks into full persona runbooks
    (interactive/stateful flows) versus concise smoke checks (refactors/chores).
-   **Autonomous Non-Gated Synchronization**: `/conductor-implement` Step 4
    automatically extracts verified steady-state test scenarios from
    `tracks/<track_id>/manual_testing.md` and merges them into
    `conductor/manual_testing/<domain>.md` without prompting the user.
-   **Documentation-Only Fixture Invariant**: Enforced that manual testing
    runbooks document exact setup and CLI reset commands, but agents must never
    execute mutative database or environment reset commands autonomously.
-   **Additive Review Gate**: Added `Manual Testing Runbook: [Pass/Fail]` check
    to `/conductor-review` under Section 2.4 and `review.md`, auditing
    completeness of newly introduced routes, flags, and personas without
    altering automated test checks.
-   **SkillOpt Evaluation Suite (`evals/skillopt/`)**: Added version-controlled
    evaluation runner (`run_optimizer.py`), training tasks
    (`tasks/train.jsonl`), and validation tasks (`tasks/val.jsonl`)
    consolidating historical test scenarios with new manual testing protocol
    assertions.

## [0.13.2] - 2026-08-22

### Fixed

-   **Pre-Materialization Hardening Barrier in `conductor-new-track`**:
    Prevented premature disk writing of `spec.md` during preliminary drafting
    (Step 6). `spec.md` is now strictly held as an in-memory draft until Step
    10, ensuring it is materialized only after Gap Analysis and Devil's Advocate
    milestones are complete.
-   **Sequential Step Numbering Alignment**: Resolved missing Step 6 gap and
    aligned protocol execution sequentially from Step 1 through Step 14.
-   **Interruption & Detour Recovery**: Added explicit guardrails ensuring that
    conversational detours (such as asset handling or technical clarifications)
    resume at the uncompleted milestone rather than leaping to plan generation
    or commit.
-   **Milestone Pre-Plan Checklist**: Enforced a prerequisite checklist gate
    before `plan.md` generation in Step 11, validating all 7 Gap categories and
    2–3 Devil's Advocate challenges.

## [0.13.1] - 2026-08-17

### Fixed

-   **Enforce Mandatory Interactive Gating in `conductor-new-track`**: Added
    unyielding synchronous turn-ending stop barriers at Steps 5 (Grill
    interview), 8 (Gap analysis), 10 (Devil's advocate), 11 (Spec approval), and
    12 (Plan approval).
-   **Eliminated Autonomous Skip Loophole**: Removed the permissive clause
    allowing agents to bypass user dialogue when codebase context is available.
-   **Compound Prompt Shielding**: Added explicit guardrails preventing agents
    from prematurely executing downstream commands (e.g., `/diagnose` or `Fix`)
    before completing all interactive track creation milestones.

## [0.13.0] - 2026-08-14

### Breaking

-   **Subsumed Invariants into ADRs**: Eliminated `conductor/invariants.md`.
    Behavioral contracts, ordering constraints, and safety assertions are now
    unified directly under Architecture Decision Records (`conductor/adr/*.md`)
    using standard MADR format with checkable `## Confirmation` criteria.
-   **Rebranded Invariant Capture Protocol**: Converted §10 in
    `conductor_cdd_protocols.md` to the **ADR Capture Protocol**, formalizing
    unwritten constraints as lightweight ADRs.
-   **Per-Directory Context Format**: Updated directory context sections to use
    `### Local Rules` and `### Relevant ADRs`.

## [0.12.0] - 2026-08-14

### Breaking

-   **Unified Global Plugin Discovery**: Moved installation path to
    `~/.gemini/config/plugins/antigravity-conductor/`, aligning with modern
    Antigravity customization discovery
    (`https://github.com/drinkspiller/antigravity-conductor` and
    `https://github.com/drinkspiller/antigravity-conductor`). Skills and rules
    are now automatically discovered across Antigravity CLI, Antigravity IDE,
    and AI IDEs without manual `skills.json` or `rules.json` configuration.
-   **Retired Gemini Coder Workstation Target**: Deprecated
    `--target=gemini_coder`. AI IDEs automatically consumes the host's global
    plugins under `~/.gemini/config/plugins/`.

### Added

-   **Legacy Path Migration**: Added `migrate_to_v0_12_0` in `install.sh` to
    clean up legacy skill and rule directories from `~/.gemini/antigravity/` and
    `~/.gemini/antigravity/` during install, update, and uninstall.

## [0.11.0] - 2026-07-20

### Breaking

-   **Consolidated Grill into `conductor-new-track`**: Deleted
    `conductor_newTrack_grill` and `conductor_newTrack_discovery`. Grilling is
    now the default one-question-at-a-time interview protocol inside
    `conductor-new-track` Step 5.
-   **Kebab-Case Skill Renaming**: Renamed all sub-skill directories to
    kebab-case hyphens (`conductor-setup`, `conductor-new-track`,
    `conductor-implement`, `conductor-status`, `conductor-review`,
    `conductor-revert`, `conductor-chat`). Added automatic installer cleanup
    (`migrate_to_v0_11_0`) to remove deprecated underscore folders.

### Changed

-   **Per-Directory Context Protocol**: Updated `conductor-implement` Step 3.3,
    `conductor_cdd_protocols.md` §11, `conductor-setup` Artifact 10, and
    `conductor_protocol.md` §0a item 9 to:
    -   Discover agent context files case-insensitively (`GEMINI.md`,
        `CLAUDE.md`, `AGENTS.md`, `AGENT.md`). Append to existing files without
        creating duplicates; prompt user for preferred filename when multiple or
        zero files exist.
    -   Use reason-driven creation based on architectural justification
        (interacting services, stateful controllers, local invariants, domain
        gotchas) rather than arbitrary file-count thresholds.

## [0.10.0] - 2026-06-22

### Breaking

-   **Removed hub skill** (`conductor/SKILL.md`): The directory structure and
    context loading priorities now live in `conductor_protocol.md` §0/§0a.
    Individual command skills (`conductor_setup`, `conductor_newTrack`, etc.)
    are discoverable via their YAML frontmatter descriptions. No routing table
    or hub orientation doc is needed.

### Added

-   **API Surface Auto-Extraction**: Phase checkpoints in `/conductor_implement`
    now run full-file AST extraction (via `ast-grep`) on changed files, compare
    against a cached snapshot (`.api_surface_cache.json`), and propose novel
    symbols for addition to `terms.md`. Catches new methods on existing classes,
    interface properties, and enum members — not just top-level exports.

-   **Invariants as First-Class Artifact**: New `conductor/invariants.md` file
    for behavioral contracts (ordering constraints, null-check requirements,
    data-flow rules). Capture triggers fire during spec generation (Devil's
    Advocate), design decisions, implementation, review, and user-initiated
    statements.

-   **Pre-Execution Drift Scan**: Every Conductor command now performs a
    lightweight drift check during context loading. Changed files are
    cross-referenced against ADR scopes and invariant scopes; contradictions are
    flagged with resolution options before the command proceeds.

-   **Per-Directory GEMINI.md Context**: Conductor manages a
    `## Conductor Context` section inside existing `GEMINI.md` files for large
    directories. Sections include Purpose, Invariants, Key Types, and Term
    Overrides, delimited by boundary comments to prevent merge conflicts.
    Created during `/conductor_setup` (brownfield) and `/conductor_implement`
    (on first directory access).

### Changed

-   **Token footprint reduction (~68%)**: Always-on protocol rule shrank from
    294 to 199 lines. Extended protocols (ADR preflight, drift scan, invariant
    capture, per-directory context) extracted to inert reference files
    (`conductor_adr_preflight.md`, `conductor_cdd_protocols.md`) loaded on
    demand by skills. Hub skill (331 lines) eliminated entirely.
-   **Glossary file renamed**: `TERMS.md` → `terms.md` for consistency with all
    other lowercase conductor artifact filenames.
-   **Templates relocated**: `workflow_template.md` and `adr_template.md` moved
    from `conductor/templates/` to `conductor_setup/templates/` — the only skill
    that uses them.
-   **Version stamp relocated**: `.conductor_version` now lives under
    `conductor_setup/` instead of the removed `conductor/` directory.
-   **Installer**: Installs reference files alongside rules. Removed hub skill
    installation. Hub skill migration auto-removes old `conductor/` directory
    during upgrade.

## [0.8.0] - 2026-06-19

### Added

-   **Universal ADR & Glossary Preflight Interceptor**: Added Section 6 to
    `conductor_protocol.md` (Controller layer). When ANY Conductor command
    executes against an existing brownfield project that lacks
    `conductor/adr/*.md` files, execution pauses to perform an automated
    document sweep (`tech-stack.md`, `product.md`, legacy specs, `README.md`),
    filter trade-offs through the 3-part gate, interview the developer and
    backfill historical ADRs before resuming the primary command.

## [0.7.0] - 2026-06-19

### Added

-   **Domain Modeling & ADR Integration (Phase 2)**:
    -   **Verification Bridge**: `/conductor_newTrack` Step 13 scans generated
        ADRs for `## Confirmation` sections and automatically injects their
        verification criteria as explicit tasks into `plan.md`.
    -   **ADR Vetting Hook**: Added architectural decision record cross-checking
        against engineering standards before writing ADR files.

## [0.6.0] - 2026-06-19

### Added

-   **Domain Modeling & ADR Integration (Phase 1)**:
    -   **Project Glossary (`terms.md`)**: Semi-mandatory, skippable glossary
        step in `/conductor_setup` (Artifact 8). Auto-populates from codebase
        scans in Brownfield projects; interviews the developer in Greenfield.
    -   **Inline ADR Gating**: 3-part gate (hard to reverse × surprising × real
        trade-off) evaluated per-decision in `/conductor_newTrack` Step 7.
    -   **Immediate ADR Writing**: Confirmed decisions written immediately to
        `conductor/adr/NNNN-slug.md` using the new `adr_template.md` template.
    -   **Varied Copy Phrasing**: User-facing prompts use 3-4 randomized copy
        phrasings rotated to prevent robotic repetition.
    -   **Spec Integration**: `spec.md § Design Decisions` links directly to
        generated ADRs with one-line summaries.
    -   **Token-Efficient Cross-Track Check**: Step 10 scans ADR filenames by
        default, selectively loading full-text only when slugs match active
        glossary terms.
    -   **Archival Retrospective**: `/conductor_implement` Step 5 track cleanup
        reviews un-gated decisions in hindsight and offers to promote them.
    -   **ADR Compliance Reviews**: `/conductor_review` §2.4 and §3.1 check code
        changes against active ADRs, warning on drift and offering to fix,
        update the ADR, or record tech debt.
-   **ADR Template**: Bundled `adr_template.md` installed to templates
    directory.

## [0.5.0] - 2026-05-26

### Added

-   **Grill mode** for `/conductor_newTrack` — conductor-aware relentless
    interview mode, triggered by "grill", "grill-me", or "grill me" in the
    prompt. Merges grill-me's recursive questioning with conductor domain
    awareness (glossary enforcement, code cross-referencing, spec-section
    targeting). New sub-skill: `conductor_newTrack_grill` (persona: Conductor
    Interrogator)
-   **Discovery mode** extracted to its own sub-skill — the
    `[experimental-discovery]` categorized questioning is now
    `conductor_newTrack_discovery` (persona: Conductor Explorer), keeping the
    newTrack protocol clean

### Changed

-   **`conductor_newTrack` Step 6** refactored to a mode dispatch point —
    detects grill/discovery/default mode from the user's prompt and delegates to
    the appropriate sub-skill
-   **Opportunities Selection** in Step 9 no longer references
    `[experimental-discovery]` inline — triggers on the presence of the
    `## Opportunities for Consideration` section regardless of mode
-   **Version bump** 0.4.0 to 0.5.0

## [0.4.0] - 2026-05-20

### Added

-   **MVC rules architecture** - Extracted universal guardrails and Antigravity
    UX adapter into always-on rule files (`conductor_protocol.md`,
    `conductor_antigravity.md`)
-   **Agent personas** - Each sub-skill now defines a named persona (Conductor
    Architect, Conductor Planner, Conductor Implementer, Principal Software
    Engineer, Conductor Observer, Conductor Surgeon, Conductor Guide)
-   **CHANGELOG.md** - Formal semantic versioning with release notes
-   **Skill path detection** in installer - Automatically detects plugin
    structure and skill directories
-   **VCS status guard** - Skills check for actual changes before committing
-   **Dual artifact strategy** - Conductor artifacts written to `conductor/`
    (VCS) with symlinks in Antigravity artifact directory for interactive review
-   **Rules installation** in installer - Automatically copies rule files
    alongside skills
-   **CHANGELOG extraction** in installer - `--release-notes` flag shows changes
    for the installed version

### Changed

-   **Hub skill** (`conductor/SKILL.md`) trimmed to lightweight orientation
    doc - guardrails, interaction conventions, and artifact output conventions
    moved to rules
-   **Sub-skills** no longer contain repeated `ask_question` best practices -
    extracted to `conductor_antigravity.md` rule
-   **VCS references** in sub-skills are now generic - platform-specific
    commands injected by rules instead of inline enumeration
-   **Version bump** 0.3.0 to 0.4.0

### Removed

-   Duplicate `ask_question` best practices blocks from all 7 sub-skills
-   Inline multi-VCS command enumeration from sub-skill protocols
-   Redundant guardrails section from hub skill (now in `conductor_protocol.md`)

## [0.3.0] - 2026-04-15

### Added

-   `/conductor_chat` - Lightweight ceremony-free context mode
-   Enhanced `/conductor_newTrack` discovery pipeline (gap analysis, cross-track
    awareness, devil's advocate)
-   Individual `ask_question` calls for gap analysis and devil's advocate items
-   `ask_question` best practices with positive/negative examples

### Changed

-   Hub skill expanded with detailed artifact output conventions
-   Sub-skills updated with per-item structured questioning

## [0.2.0] - 2026-03-01

### Added

-   Skills-based architecture (migrated from workflows)
-   Hub-and-spoke model with central conductor skill
-   Version stamping (`.conductor_version`)
-   Legacy workflow migration in installer
-   Dry-run mode, backup-by-default, idempotent installs

## [0.1.0] - 2026-02-01

### Added

-   Initial conductor implementation as Antigravity workflows
-   Core commands: setup, newTrack, implement, status, review, revert
