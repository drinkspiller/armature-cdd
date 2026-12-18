# Automated Live-App Screencast Recording & Host Adapter (`ADR 0019`, `ADR 0020`)

This reference defines the risk-scoped live-application screencast and
screenshot capture protocol, variable-speed timelapse engine, TrustedTypes-safe
DOM overlay contract, prerequisite pre-flight checker, and Host Screencast
Adapter boundary used by `/arm-review` (`Steps 2.1, 2.5, 3.1, and 3.2`).

## 1. Risk-Scoped Trigger Matrix (`ADR 0010` + `ADR 0019`)

Recording behavior scales automatically with the Stage 2 Empirical VCS Diff
Classification (`ADR 0010`) unless overridden by `--record` (force enable) or
`--no-record` (force disable):

<!-- mdformat off(prevent table wrapping) -->
| Empirical Footprint Tier | Default `/arm-review` Behavior | Capture Artifact Scope |
| :--- | :--- | :--- |
| **Tier 0: Non-UI (Docs, Config, Backend Refactor, CLI)** | Skip recording prompt automatically (unless `--record` is passed) | None (`0` browser launches) |
| **Tier 2: Visual-Only (`[Micro-Verification Plan]`)** | Auto-suggest static screenshot capture (or single-clip spot check when CSS animations/transitions are modified) | High-resolution PNG screenshot (or single `1x` `.mp4`/`.gif` clip for motion tweaks) |
| **Tier 1: Stateful / Full-Stack UI & End-to-End Flows** | Auto-suggest full multi-scenario timelapse screencast reel | Per-scenario staged `.mp4` clips stitched into H.264 `.mp4`, VP9 `.webm`, and `1080px` Lanczos 2-pass `.gif` |
<!-- mdformat on -->

## 2. Prerequisite Pre-Flight Checks & Confirmation-Gated Setup

Before launching a recording or screenshot capture:

1.  **Run Pre-Flight Check (`check_recording_prerequisites`):**
    -   **Live Local Server Reachability:** Verify TCP/HTTP reachability of the
        target `http://localhost:<PORT>/<path>` or
        `https://localhost:<PORT>/<path>` endpoint. Reject `file://` and `data:`
        URLs during `/arm-review` (`allow_prototype_harness=False`).
    -   **Required Binaries & Libraries:**
        -   For `mode == "screenshot"`: Headless Chrome/Chromium or Playwright
            Chromium.
        -   For `mode == "screencast"`: Headless Chrome/Chromium or Playwright
            Chromium + `ffmpeg` (with `libx264`, `libvpx-vp9`, `palettegen`, and
            `paletteuse` filters) + optional `gifsicle` (`-O3 --lossy=80`) and
            `Pillow`.
2.  **Confirmation-Gated Auto-Install & Server Startup (`ask_question`):**
    -   If the local server is unreachable or any required binary/package is
        missing, write a one-line chat lead-in and invoke `ask_question` with
        the exact missing prerequisites and copy-ready setup or startup commands
        inside `question`:
        -   *Question:* `"Recording prerequisites are missing or the local
            server is not running. Proceed with setup?"`
        -   *Options:*
            1.  `"(Recommended) Install missing tools / start local server now
                and record"`
            2.  `"I will start the server / install tools manually, then retry"`
            3.  `"Skip recording and continue with interactive manual
                walkthrough"`
    -   When Option 1 is confirmed, install the missing binaries and/or start
        the local dev server in the background, recording `spawned_server_pid`
        so the session can clean it up on exit or timeout.

### 2.1 Authenticated Apps & Sign-In Prompt Ladder (Never Abort on Auth Gates)

Headless Chrome launched with an empty profile cannot complete interactive
sign-in on its own. **Never** abort recording or fall back to manual-only
testing solely because a target URL redirects to a login screen; walk this
host-neutral ladder first (with host-specific tooling in Section 4):

1.  **Attach to an Existing Signed-In Browser CDP Session (`attach_port`):**
    -   If a signed-in browser is already exposing a local CDP debugging port,
        attach via `attach_port` and probe the target URL. Note that v2
        `ReelRecorder` (`instructional_reel.py`) records each scenario in a
        fresh temporary tab (still applying viewport metrics to the initial
        attached tab on connect and bringing tabs to front), whereas v1
        `CDPRecorder` reuses the first existing `page` target unless a dedicated
        tab is opened first.
2.  **Use a Host Test-Account Adapter When Available:**
    -   If the host environment provides a zero-touch test-account browser
        adapter with access to the target app, use it to obtain an authenticated
        CDP port and pass `attach_port`, remembering to shut down that external
        browser session after encoding completes.
3.  **Prompt the User to Sign In via `ask_question`:**
    -   When the target URL requires the user's real session, open the exact
        target URL in a headed browser session (never asking the user to type a
        password into a proxied or embedded preview stream) and invoke
        `ask_question` with the exact URL so the user can complete sign-in and
        confirm before recording resumes. When reusing a headed scratch profile
        headlessly, wait for the headed browser to exit cleanly after `SIGTERM`
        (releasing `SingletonLock`), launch headless Chrome externally with
        `--headless=new --user-data-dir=<profile>
        --remote-debugging-port=<port>` plus GPU/password-store flags, attach
        via `attach_port=<port>`, and terminate that external Chrome process
        after encoding.

### 2.2 Non-Interactive / Headless Mode (`--batch` / `--non-interactive`)

Interactive prompts remain the default for `/arm-review`. Automated and headless
runners can opt in with `--batch` or `--non-interactive` to prevent unattended
hangs across the four `ask_question` pauses:

<!-- mdformat off(prevent table wrapping) -->
| Interactive Pause | Default Interactive Behavior | `--batch` / `--non-interactive` Behavior |
| :--- | :--- | :--- |
| **1. Review Mode Gate** (`SKILL.md` §2.1) | Prompt via `ask_question` when no mode flag is passed | Use supplied mode flag (`--both` / `--comprehensive` map to `--automated`; `--manual` / `--interactive` fail with a usage error; default is `--automated` if `--record` / `--screencast` is set, otherwise `--static --report-only`) |
| **2. Server Startup / Prerequisite Gate** (§2 above) | Prompt before starting server or installing missing binaries | Run `check_recording_prerequisites`; use an already-running `localhost` server (or explicitly configured runner, tracking `spawned_server_pid`). Never auto-install packages unattended; fail closed with diagnostic output if binaries, server, or auth session are missing |
| **3. Storyboard Approval** (`SKILL.md` §2.5) | Show `reel` recipe in chat and wait for `ask_question` confirmation | Run `instructional_reel.py --spec <recipe> --validate_only` (halt on validation `errors`), default all scenarios to current-only unless explicitly marked `compare`, log storyboard and copy-hygiene warnings, and capture directly |
| **4. Pre-Upload Inspection Gate** (§3.6 below) | Show local previews and pause for confirmation before uploading | Default strictly to **`--local-only`**: keep `.mp4`/`.webm`/`.gif`/`.png`, extracted keyframes, and `<name>_frame_log.json` on local disk (`<track_dir>/recordings/` or scratch/`/tmp`; see section 4). **Never** execute remote uploads unless explicitly configured and authorized |
<!-- mdformat on -->

-   **Recommended Batch Recorder Flags:** For faster, lower-disk unattended runs
    pass `--formats mp4,gif --cleanup_scratch` (detailed in §3.6) to skip slow
    VP9 `.webm` encoding and delete intermediate `*_frames/` PNG directories
    after a successful encode while retaining segment `.mp4` clips.
-   **Always-On Safety Invariants:** `--batch` / `--non-interactive` NEVER
    relaxes `allow_prototype_harness=False` (live `localhost` server only),
    `mask_sensitive_dom` secret/token masking, `readability_violations()`
    verification, `spawned_server_pid` cleanup on exit/timeout, the Destructive
    Safety Filter (`DROP`, `DELETE`, or shared-host mutations), or
    legacy-boundary write firewalls.
-   **On-Failure Behavior:** If `wait_for_js` times out, hits
    `fatal_error_selector`, or encounters an interactive login wall with no
    attached authenticated CDP session (`attach_port` / test-account adapter),
    capture `<name>_diagnostic.png`, terminate `spawned_server_pid` if spawned,
    record the failure in `review.md`, and exit cleanly instead of blocking on
    `ask_question`.

## 3. Core Recording Mechanics (Instructional Reels, `ADR 0020`)

v2 recordings use `scripts/instructional_reel.py` (`run_reel`, or
`cdp_screencast_recorder.py --spec` with a top-level `reel` object). The
authoritative tokens, pacing, and content limits are `DESIGN_TOKENS`,
`PACING`, and `CONTENT_LIMITS` in `scripts/instructional_reel.py`. v1 recipes (top-level `steps`) still
run through the legacy `CDPRecorder` path unchanged.

### 3.1 Reel Structure & Scenario Modes

-   Intro card → for each scenario: numbered scenario card (Direction C) →
    narrated footage → fade to black → outro checklist card.
-   **Current-only (default):** one footage segment of the current
    implementation. No BEFORE/AFTER labels, interstitial, recap, or second
    server.
-   **Compare (opt-in per scenario via `compare`):** BEFORE footage (baseline
    server) → "Now the new version" interstitial → AFTER footage → side-by-side
    recap card with the takeaway line. Propose it only when the old behavior is
    needed to understand the change.
-   Each footage variant starts in a fresh tab, and cards render in a dedicated
    card tab, so the recording tab never shares app state across scenarios.

### 3.2 TrustedTypes / CSP-Safe Overlays (Warm Amber System, Zero `.innerHTML`)

-   In-app overlays (`#armature-rec-root`, `#armature-rec-spot`,
    `#armature-rec-coach` and its eyebrow/badge/primary/secondary/steps
    children, `#armature-rec-beat`, `#armature-rec-cursor`,
    `#armature-rec-ff-chip`) are built only with
    `document.createElement`, `document.createElementNS`, `.textContent`, and
    `.style.cssText`.
-   **Strict Ban:** Never use `.innerHTML`, `.outerHTML`, or
    `insertAdjacentHTML` in overlay or card scripts.
-   **Warm Amber Visual System & Referent Rule:** Direction C black cards use
    `#FDD663` accents (`15.0:1`). In-app Step Cards (`#armature-rec-coach`),
    compact Beat Hints (`#armature-rec-beat`), and the timelapse-only
    fast-forward pill (`#armature-rec-ff-chip`) share the Warm Amber Note
    palette (`#FDD663` bg, `#181200` ink, `13.3:1`) paired with a matching
    `#FDD663` spotlight ring (`getBoundingClientRect()` at render time). No
    persistent `"Scenario X of Y"` chip overlays the live application (scenario
    numbering appears only on the black transition title cards). Setting
    `selector` shows the spotlight ring and attaches a directional pointer tail;
    omitting `selector` drops both ring and tail so stage-narrative Step Cards
    float in the bottom-center margin.
-   **Real Hover Dispatch & Tooltip-Aware Spotlights:** `move_to()` dispatches a
    real CDP `Input.dispatchMouseEvent("mouseMoved")` at the destination, and
    `beat` waits `hover_delay_s` (default `0.45` s; override per step with
    `"hover_delay_s"` or disable the dimming ring with `"spotlight": false`)
    before measuring the spotlight and capturing frames so CSS `:hover` rules and
    delayed JS tooltips render. Both the spotlight ring and coach/beat bubble
    placement use `spotRectOf(selector)`, which expands the target rect to the
    union of the target and any visible `[role="tooltip"]` (linked via
    `aria-describedby` or within `48px` edge-to-edge) so hovered tooltips stay
    undimmed and are never covered by the Beat Hint.
-   **Copy Hygiene (Visible-on-Screen Plain Language):** Keep intro/scenario
    cards and callouts oriented on user goals and what is visibly happening on
    screen; avoid code identifiers (`snake_case`, `ALL_CAPS`, internal paths),
    backend/test jargon (`mesh`, `GLB`, `read-only`, `latches`, `unmatched`,
    `status stays at none`), or AI filler (`cleanly`, `seamlessly`,
    `effortlessly`); `validate_reel_spec` warns when these appear.

### 3.3 Reading-Time Pacing & Timelapse

-   Coach marks hold for `max(2.0, 0.65 + words / 240 × 60)` s, compact Beat
    Hints (`beat` / `click.beat` / `type.beat`) hold for
    `max(1.3, 0.5 + words / 240 × 60)` s, and cards hold for
    `max(2.7, 1.0 + words / 270 × 60)` s (kicker excluded). Explicit
    `hold_seconds` may only raise these values.
-   Clicks: distance-scaled cursor travel (0.4–0.75 s), 0.55 s dwell on the
    spotlighted target, click ripple, then the result coach after 0.35 s.
-   Extended async waits (`wait_for_js`) capture one frame per `0.5-1.0s`
    interval (default `0.9s`, `9x` timelapse) behind a `Fast-forward ×N` chip
    with elapsed seconds, with 0.7 s real-time holds before and after.
-   Capture at 10 fps, encode segments at 30 fps with fades (0.35 s in, 0.4 s
    out, 0.25 s per side through black), then stitch.
-   After recording, `readability_violations(frame_log)` must return no entries.

### 3.4 Before/After Baseline Sourcing (Compare Scenarios Only)

-   Start the baseline ("before") server from the change's base revision on
    `PORT+1`, alongside the current dev server on `PORT`. Host recipes are in
    Section 4.
-   Fallbacks: a feature-flag or query-param toggle on one server, then
    after-only with a still "before" screenshot.
-   Starting the baseline server is confirmation-gated like any other
    review-spawned server.

### 3.5 Browser Environment Notes

-   Every `ffmpeg` call passes `-nostdin` (and `stdin=DEVNULL`); without it a
    backgrounded run blocks forever waiting on terminal input.
-   Headless Chrome does not paint background tabs, so the card tab is brought
    to the front before each card capture.
-   Some managed Chrome builds reject a later cross-origin `Page.navigate` in a
    tab that already handled input (`net::ERR_BLOCKED_BY_ADMINISTRATOR`).
    Starting every variant in a fresh tab keeps each load a first navigation.

### 3.6 Stalled-Wait Recovery, Secret Scrubbing & Per-Scenario Staging

-   **Pre-Capture Secret & Token Masking (`mask_sensitive_dom`):**
    -   Automatically mask `input[type="password"]`, `[data-secret]`,
        `[name*="token" i]`, `[name*="secret" i]`, `[name*="key" i]`, and
        `[name*="password" i]` elements (`-webkit-text-security: disc` / blurred
        text replacement) and scrub sensitive URL query and hash parameters
        (`token`, `key`, `secret`, `password`, `auth`, `session`) via
        `history.replaceState` before capturing frames.
-   **Stalled-Wait Diagnostic Frame & Server Cleanup
    (`save_diagnostic_frame`):**
    -   If server startup or `wait_for_js` exceeds `timeout_s` or matches
        `fatal_error_selector`, immediately capture `<name>_diagnostic.png` with
        the error state visible, terminate `spawned_server_pid` if started by
        the review session, and prompt via `ask_question` to apply an in-flight
        fix and retry or continue manually.
-   **Per-Scenario Clip Staging & Cascade Re-Recording
    (`stitch_scenario_clips`):**
    -   Record each scenario into a separate staged clip (`scenario_<id>.mp4`)
        in scratch storage.
    -   If an in-flight code fix during Scenario $M$ flags an earlier Scenario
        $K < M$ as `[~] Requires Quick Re-check` (Cascade Invalidation
        Tracking), re-record **only** `scenario_<K>.mp4` and stitch all passing
        scenario clips (`ffmpeg -f concat`) at the end of Step 2.5.
-   **Deterministic Post-Processing (`ffmpeg`):**
    -   **H.264 MP4:** `ffmpeg -nostdin -y -framerate 10 -i frame_%04d.png -c:v
        libx264 -pix_fmt yuv420p -preset fast -crf 20 -movflags +faststart
        <out>.mp4`
    -   **VP9 WebM:** `ffmpeg -nostdin -y -framerate 10 -i frame_%04d.png -c:v
        libvpx-vp9 -deadline realtime -cpu-used 6 -row-mt 1 -b:v 2M -pix_fmt
        yuv420p <out>.webm`
    -   **1080px 2-Pass Lanczos GIF:**
        `scale=1080:-1:flags=lanczos,split[s0][s1];[s0]palettegen=max_colors=128:stats_mode=diff[p];[s1][p]paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle`
-   **Shared Recorder CLI Flags & Spec Options (`cdp_screencast_recorder.py` &
    `instructional_reel.py`):**
    -   `--validate_only`: Validate the recipe and shared options without
        launching headless Chrome.
    -   `--formats <list>` (spec key `formats`, JSON array such as
        `["mp4", "gif"]`): Comma-separated CLI subset of `mp4,webm,gif`
        (default `mp4,webm,gif`). Only the CLI flag splits on commas; JSON
        recipes must pass an array (for example, `"formats": ["mp4", "gif"]`).
        Omit `webm` (for example, `--formats mp4,gif`) to skip slow VP9 `.webm`
        transcoding.
    -   `--gif_fps <int>` (spec key `gif_fps`): GIF output frame rate (default
        `10`, down from `15`, matching `PACING["fps.capture"]`).
    -   `--webgl` / `--no-webgl` (spec key `webgl`): Enables ANGLE/SwiftShader
        software WebGL flags (`--use-gl=angle`, `--use-angle=swiftshader`,
        `--enable-unsafe-swiftshader`, `--ignore-gpu-blocklist`) by default on
        standalone headless Chrome launches. Pass `--no-webgl` (or
        `"webgl": false`) to disable GPU rendering with `--disable-gpu`.
    -   `--cleanup_scratch` / `--no-cleanup_scratch` (spec key
        `cleanup_scratch`): Opt-in cleanup that removes intermediate `*_frames/`
        PNG directories after encoding succeeds while keeping staged segment
        `.mp4` clips intact. Recommended with `--formats mp4,gif` for batch
        runs.
-   **Mandatory Keyframe Visual Inspection Gate (Before Upload):**
    -   Before uploading or handing off any recording, extract representative
        keyframes from each recorded scenario segment with `ffmpeg -nostdin -i
        <segment>.mp4 -vf fps=0.4 <dir>/frame_%02d.png` and visually inspect
        them to confirm expected UI states, hovered tooltips, spotlight bounds,
        and non-overlapping callouts actually rendered on screen.
-   **Pre-Upload Manual Inspection Gate (`ask_question`):**
    -   Always surface local preview paths first and ask for explicit user
        confirmation via `ask_question` that the recording is free of sensitive
        data before executing any remote upload.
    -   In `--batch` / `--non-interactive` mode (§2.2), skip this prompt and
        stop after saving artifacts locally (`--local-only` default); never
        upload unapproved media remotely unless explicitly configured.

## 4. Host Screencast & Media Publishing Stack

-   **Browser & CDP Control:** **Playwright** (`playwright` Python/Node, Apache
    2.0) via `page.context().new_cdp_session(page)` (or `CDPRecorder` raw stdlib
    CDP client in `skills/arm-review/scripts/cdp_screencast_recorder.py`) for
    frame-accurate `Page.captureScreenshot` timelapse loops, native auto-waiting
    locators, Shadow DOM traversal, and TrustedTypes-safe
    `document.createElement` HUD injection (falling back to Playwright
    `record_video_dir` only when timelapse compression is disabled).
-   **3D / WebGL Apps on GPU-Less Hosts:** Standalone headless runs of
    `cdp_screencast_recorder.py` and `instructional_reel.py` enable
    ANGLE/SwiftShader software WebGL by default (`--webgl`; pass `--no-webgl` to
    opt out to `--disable-gpu`). When **attaching to an existing Chrome
    instance** via `attach_port`, probe WebGL
    (`Boolean(c.getContext('webgl2') || c.getContext('webgl'))`) first. When
    WebGL is unavailable on a GPU-less Linux host, relaunch Chrome/Chromium with
    `--use-gl=angle --use-angle=swiftshader --enable-unsafe-swiftshader
    --ignore-gpu-blocklist` (in Chrome 159+, `enable-unsafe-swiftshader` is
    CLI-only and absent from `chrome://flags`). When relaunching a shared CDP
    browser that uses a persistent profile, check
    `http://127.0.0.1:<port>/json/list` for active sibling tabs first, send
    `SIGTERM`, and wait for exit so `SingletonLock` is released.
-   **Video & Palette-GIF Encoding:** `ffmpeg` (`libx264`, `libvpx-vp9`,
    `palettegen`+`paletteuse`), `Pillow` (MIT/HPND, optional crop/annotation
    checks), and `gifsicle` (`gifsicle -O3 --lossy=80` to keep animated GIFs
    under `10 MiB`).
-   **Local Default & Git-Host-Agnostic Publishing (`publish_oss_media`):**
    1.  **Local Gitignored Default (`<track_dir>/recordings/`):** Save `.mp4`,
        `.webm`, `.gif`, and `.png` artifacts to
        `{PROJECT_ROOT}/{PROJECT_CONTEXT_DIR}/tracks/<track_id>/recordings/` and
        ensure `**/recordings/*.mp4`, `**/recordings/*.webm`,
        `**/recordings/*.gif`, and `**/recordings/*.png` are listed in
        `.gitignore` unless Git LFS is active.
    2.  **Optional Git-Host Remote Publishing (After Pre-Upload Confirmation):**
        Auto-detect the repository's Git remote (`git remote get-url origin`) or
        configured host CLI:
        -   **GitHub (`gh` CLI):**
            `gh release upload armature-media <files> --clobber` (creating
            pre-release tag `armature-media` on first use).
        -   **Gitea / Forgejo (`tea` CLI or REST API):**
            `tea release asset create armature-media <files>` or
            `POST /api/v1/repos/<owner>/<repo>/releases/<id>/assets` using
            `GITEA_TOKEN`.
        -   **GitLab (`glab` CLI):**
            `glab release upload armature-media <files>`.
        -   **Bitbucket (`Downloads` REST API):** `curl -X POST
            https://api.bitbucket.org/2.0/repositories/<workspace>/<repo>/downloads
            -F files=@<file>`.
        -   **Universal Git Fallback (Git LFS or `armature-media` Orphan
            Branch):** Track `recordings/*` via `git lfs track` when Git LFS is
            enabled, or push media artifacts to an isolated
            `origin/armature-media` orphan branch so `main` commit history stays
            free of binary blobs.
        -   **GitHub Actions CI:** Emit `<track_dir>/recordings/` for
            `actions/upload-artifact@v4`.
    3.  **Runbook & Review Report Embedding:** Write verified media links into
        both
        `{PROJECT_ROOT}/{PROJECT_CONTEXT_DIR}/tracks/<track_id>/manual_testing.md`
        and `{PROJECT_ROOT}/{PROJECT_CONTEXT_DIR}/tracks/<track_id>/review.md`
        (`## Recorded Verification Media`).

#### Baseline Server (Compare Scenarios Only)

-   `git worktree add ../<repo>-baseline origin/main`, start its dev server on
    `PORT+1`, and point `compare.before.url` at it. Remove the worktree after
    recording (`git worktree remove ../<repo>-baseline`).
