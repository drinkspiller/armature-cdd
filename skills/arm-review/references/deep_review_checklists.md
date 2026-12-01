# Deep Code Review Checklists (Adversarial & Architectural Audits)

Loaded by `/arm-review` during the **3-Arm Cross-Family Tournament** (and the
`TINY` fast-path direct audit) to catch defects that standard linters and
single-pass style reviewers routinely miss. Always trace **beyond the diff
hunk** into callers, callees, validators, sibling repositories, and companion
changes.

## A. Adversarial State-Machine, Concurrency & Security Checks (Arm B)

### 1. End-to-End State Machines & UI Concurrency

-   **Double-Click & Concurrent In-Flight Races:** When a handler skips setting
    a busy/submitting flag, verify whether the trigger control stays enabled
    during an in-flight RPC, allowing duplicate optimistic UI updates or
    concurrent RPCs that fail with precondition errors.
-   **Optimistic UI Partial-Payload Loss:** When client state is optimistically
    overwritten with a partial edit payload (relying on server merge to preserve
    sibling fields), verify existing fields are not blanked out while refresh is
    in flight, or permanently if refresh fails.
-   **Stale Affordances & Retry on Earlier Turns:** When older error cards or
    bubbles remain interactive in history, verify clicking `Retry` after
    advancing to another workflow gate checks the original turn's gate/kind
    rather than assuming the current gate.
-   **Hidden / Collapsed UI Anchoring:** When an effect records "anchored" or
    "seen" state on DOM measurement, verify it does not fire and lock the key
    while the container, sidebar, or tab is collapsed or inactive
    (`height === 0`).
-   **Suppressed Auto-Advance & Tab-Gated Mounts:** When a completion event
    suppresses tab switching to keep focus on the current view, trace whether
    downstream flows or E2E probes wait for a component that only mounts on the
    other tab.
-   **Dual-Purpose Flag Reuse Across Phases:** When one boolean/field gates two
    behaviors, verify whether a subsequent action in the same turn or lifecycle
    phase should clear or split the flag.

### 2. Server / Client / Repository Parity & Error Semantics

-   **Client vs. Server Predicate Drift:** Compare client-side gate/visibility
    predicates against the server's authoritative state-machine predicate
    (including across companion/stacked changes).
-   **Storage vs. Fake/In-Memory Parity:** Whenever a change updates state
    clearing, cancellation, or reconciliation in a persistent repository, check
    the corresponding in-memory/fake implementation so unit tests do not mask
    production divergence.
-   **Lease / Timestamp Ordering on Reclaim:** Trace exact read-after-write
    order during lease acquisition or reclaim; bumping `expires_at` before a
    reconcile helper checks `expired_or_absent` turns the reconcile branch into
    unreachable dead logic.
-   **Silent Failure & Empty-Success Exits:** Audit every broad `catch` /
    `except Exception` block. Flag paths that swallow import or execution errors
    and exit `0` or return blank/empty valid artifacts.

### 3. Validators, Schemas, Parsers & Merge Hygiene

-   **Schema & Validator Field-Name Mismatches:** Whenever code reads, scrubs,
    or transforms a structured object/proto/block, open its validator and verify
    every field name exists and every mutated value satisfies `required`
    constraints (e.g. scrubbing an invalid URL to `""` failing a required URL
    validator).
-   **Regex & String-Parsing Boundary Clipping:** Test regexes against normal
    prose starting with the keyword (e.g. optional separators clipping leading
    words out of descriptions). Require an explicit delimiter or end-of-string.
-   **Accidental Merge / Rebase Resurrection:** Watch for deleted helpers,
    constants, or dead code pulled back in by a merge/rebase resolution.

### 4. Security, Multi-Tenant Isolation & Build/Config Traps

-   **Cache-Key Scoping:** Every cache key storing per-user or per-tenant data
    must include the owner/tenant identifier to prevent cross-user collisions.
-   **Credential / Token Audience Scoping:** Verify token audience roles are not
    left empty/unscoped and check confused-deputy guards.
-   **Null / Anonymous Caller Conflation:** Do not conflate missing caller
    credentials with an empty or unavailable backend response.
-   **Non-Owner Sanitization & Redaction:** Trace every read path for shared or
    public links (including sync, background, and decline branches) to confirm
    non-owner PII and private tokens are scrubbed.
-   **Config Visibility, Image Pins & Compiler Safety:** Verify cross-package
    config visibility exports, verify container/sandbox image pins bundle any
    newly invoked scripts/tools, and check for unquoted `snake_case` JS/TS keys
    under optimizing compilers or strict name-casing linters.

## B. Architecture, Surgical Necessity & Test Adequacy Checks (Arm C)

### 1. Per-Hunk Surgical Necessity & Diff Attribution

-   **Cosmetic Churn & Leftovers:** Flag unrelated whitespace edits, drive-by
    refactorings, dead variables, unused imports, and temporary debug logs.
-   **Speculative Abstractions (YAGNI):** Flag premature generalization or
    single-use wrappers that add cognitive load without a concrete second
    caller.
-   **Boundary & Visibility Widening:** Flag accidental widening of `private`
    APIs, relaxed ACLs, or leaked internal types.
-   **Strict `INTRODUCED` vs. `PRE-EXISTING` Attribution:** Compare against the
    base revision before attributing any issue to the change; never claim the
    change "introduced" or "widened" unchanged baseline behavior.

### 2. Companion Changes, Rollout Skew & Claims-vs-Code Consistency

-   **Intermediate Rollout Skew:** When a change cites companion or stacked
    PRs/commits, trace the intermediate state if this change lands before its
    companion (e.g. a feature flag enabling a route before the client guard is
    deployed).
-   **Cross-Field Config & Manifest Consistency:** Verify imported templates,
    schemas, feature configs, alert levels, build/package manifests, and
    lockstep version strings stay consistent across sibling files.
-   **Stale Docs, Comments & Checklists:** Check whether the change invalidates
    adjacent comments, flag docstrings, module overviews, ADRs, or test
    checklists.

### 3. Test Adequacy & Anti-Pattern Detection

-   **Branch & Error-Path Coverage:** Confirm new branches, boundary conditions,
    and error paths (RPC failure, timeout, invalid input, anonymous caller) have
    dedicated tests.
-   **Anti-Patterns to Flag:**
    -   **Mock Echo:** Asserting mocks were invoked without asserting resulting
        state, return values, or side effects.
    -   **Happy-Path Only:** Missing tests for failures, retries, and invalid
        inputs.
    -   **Mirror Tests:** Duplicating implementation logic verbatim instead of
        testing behavioral contracts.
