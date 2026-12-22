# Focus + Succinct Zoom-Out Interview Turn Standard

This reference defines the visual layout and everyday plain-language rules for
interactive interview turns in `/arm-new-track` (Step 5) and `/arm-setup`.

## 1. Everyday Plain-Language Standard (All `ask_question` Turns)

On all user-facing `ask_question` turns (Step 5 design interviews, routine PR
status checks, bug diagnoses, and follow-ups), keep the locked layout and write
plain English that is relevant, findable, understandable, and usable:

-   **Brief Context and Tool Pairing:** Open with 2 to 3 short sentences
    covering what this is, why it matters now, and whether the action is
    temporary or reversible. Translate internal tags, RPC names, line numbers,
    and backend jargon (*"blob"*, *"copy-on-write"*, *"refcount"*,
    *"in-flight"*, *"idempotent"*, *"fan-out"*, *"mutex"*) into plain effects.
    Pair every needed tool, script, or job with its plain role and exact name,
    left unbackticked in prose (for example, `"the daily backup job
    (daily_backup)"`, dry-run, or force-push).
-   **Concrete Facts Only (Flat Factual Tone):** Keep sentences `<= 25` words,
    active voice, short plain words (*use*, *before*, *because*). Do not use
    vague status labels (`"is safe"`, `"is fine"`, `"looks good"`,
    `"is clean"`), even when followed by a colon; state the actual fact
    directly. Skip AI filler, magic adverbs, negative parallelism, and
    em-dashes.
-   **Zero-Loss Caveats:** Never omit risk-bearing qualifiers (for example,
    auto-merge off, uncommitted local edits, merge hold active) to save words.
-   **Silent On-Disk State Checkpointing (Zero Ledger Clutter):** Persist
    settled decisions and remaining open questions strictly on disk in `spec.md`
    (`status: draft`, under `## Settled Decisions` and `## Open Questions`) and
    `armature/active_context.md`. **Never** output `Round X settled:` lines or
    `**Settled**`, `**Now**`, or `**Up next**` lists in chat or in the question
    box so the user can focus entirely on the active question.
-   **Audience Pivot at Step 6/7 (`ADR 0016`):** Once the interview converges
    and drafts `spec.md` (Step 6) and `plan.md` (Step 7), pivot audience to the
    downstream execution agent and ground every settled decision into verified
    codebase symbols, 1-line method signatures, field bijections, and test
    commands.

## 2. Canonical Full-Context Question Box Structure (Default)

On every Step 5 decision turn (when Plain-Text Question Mode is not active),
write **only one short lead-in sentence in chat** naming the topic (no option
cards or `- Pick` bullets in chat), and put the full structured turn inside
`ask_question`'s `questions[0].question` field (**as short as needed to plainly
and adequately communicate**: hard max `<= 300` words normal, `<= 400` words on
single-turn mixed report-and-ask or follow-up cards keeping findings above the
divider up to ~150 words, unless a safety caveat needs more; omit redundant
option summaries when titles and `Pros:`/`Cons:` already explain the choice).

### Shared Content Model (All Harnesses)

1.  **Clean topic headline (`## <Topic>`):** `## <Topic>` (or
    `## Devil's Advocate: <Topic>` / `## Finding <F> of <N>: <Subtitle>` in
    Phase 5b). Omit `Round <R>, Question <Q> of <N>:` bookkeeping prefixes, and
    do **not** include fenced `text` ASCII flow diagram blocks.
2.  **Unlabeled brief-context overview (`2-3` short sentences or up to `3` short
    bullets + closing question):** directly beneath `## <Topic>`, state concrete
    facts in plain English covering what this is, why it matters now, and
    whether the action is temporary or reversible (weaving any prior settled
    choice naturally into the opening clause, without vague labels like
    `"is safe"`/`"is fine"`), and end with a direct closing question (e.g.,
    `"How would you like to proceed?"`; `"The choice here is <X>."` remains
    allowed). Do not add extra `Status`/`Problem`/`Decision` mini-headers.
3.  **`Options` section eyebrow + flush-left numbered options (`1..K`,
    recommended first):**
    -   Numbered short name flush left (`1. <Option name>`); **Option 1**
        carries the `Recommended` pill/tag.
    -   Omit indented option summary sentences whenever the option title and
        `Pros:`/`Cons:` already explain the choice (add one short sentence only
        for non-obvious operational impact or Option 1's rationale).
    -   Indented bold **`Pros:`** (single clause) and bold **`Cons:`** (single
        clause). Never use enclosing option card containers or `+`/`-` symbols.
    -   **Permanent Omissions:** Never emit `Implications:` lines, redundant
        bottom `Recommendation:` blocks/rails, or `Safe to ignore for now:`
        footers.
4.  **Modal option labels (`questions[0].options`):** match the `<Option name>`
    titles `1..K` in exact 1-to-1 order, prefixing Option 1 with
    `"(Recommended) "`. Append
    `"I need more context, zoom out and give examples"` on substantive decision
    turns; omit it on copywriting, styling, or procedural approval gates. Never
    insert unnumbered options into `options` alone—if reopening a prior decision
    is warranted in Phase 5b, include it as one of the `1..K` options inside
    `question` too.

### Surface Rendering Templates

-   **Antigravity GUI Panels (Antigravity IDE, Hub, Desktop — see
    `rules/armature_antigravity.md`):** Use the `15px` white overview `<span>`,
    `<div class="mt-5 mb-1 ...">Options</div>` eyebrow (`div`, not `p`),
    `text-lg font-semibold text-foreground` flush-left headings with the green
    `Recommended` pill on Option 1, `pl-5` hanging indent, and bold white
    `Pros:`/`Cons:` over `text-secondary-foreground` copy.
-   **Universal Pure CommonMark Twin (CLIs & Plain-Markdown Harnesses — see
    `rules/armature_protocol.md`):**

    ```markdown
    ## <Topic>

    <2-3 short plain-English sentences (or up to 3 short bullets) covering what this is, why it matters now, and whether it is temporary or reversible, ending with a direct closing question (e.g., How would you like to proceed?).>

    #### OPTIONS

    1. **<Option 1 name>** *(Recommended)*

       - **Pros:** <single-clause benefit>
       - **Cons:** <single-clause trade-off>

    2. **<Option 2 name>**

       - **Pros:** <single-clause benefit>
       - **Cons:** <single-clause trade-off>
    ```

These layout rules are defaults (`ADR 0022`): if following one literally would
hide a needed caveat or make the question harder to understand, say so and
adjust.

## 3. Plain-Text Question Mode Layout (Fallback Only)

When Plain-Text Question Mode applies (`rules/armature_antigravity.md`: the user
asked to stop using the box, `ask_question` is unavailable, or a recovery box
also failed), render the same content directly in chat without calling
`ask_question`: `# <Topic>` (H1), plain overview ending in a direct closing
question (e.g., `How would you like to proceed?`), `#### OPTIONS`, the pure
CommonMark nested ordered
list options above (no `Implications:`, no bottom `Recommendation:`, no
`Safe to ignore for now:`), and `- Pick N if <condition>.` bullets.

## 4. Follow-Up Questions, Zoom-Out & Zoom-In Handling

-   **Informational Follow-Up (No Open Decision):** Answer directly in chat
    starting with an `# <Topic>` H1 heading (never a bare numbered or H3
    heading) and do not call `ask_question`.
-   **Follow-Up Question While a Decision Remains Open:** Write a one-line
    lead-in in chat, and inside `ask_question`'s `question` field start with
    `## <Follow-Up Topic>` answering clearly in plain English, append
    `<div class="border-t border-border my-2"></div>` (GUI panels) or `---`
    (Pure Markdown), and follow with the re-teed `## <Decision Topic>`,
    overview, `Options`, and choices.
-   **Need More Context (`"I need more context, zoom out and give examples"` /
    `"too vague"` / `"zoom out"`):** Make zero read/search tool calls, write a
    one-line lead-in in chat, and inside `ask_question`'s `question` field open
    with `## <Topic>`, walk through 1–2 concrete named domain examples in plain
    paragraphs above the divider (no option lists above the divider), and
    rewrite the decision and option names in simpler everyday words below it.
-   **Zoom-In (`"zoom in"`):** Expand each option's indented summary, `Pros:`,
    and `Cons:` inside `ask_question`'s `question` field with deeper
    failure-mode and architectural detail when explicitly requested, and re-ask.
