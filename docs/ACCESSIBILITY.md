# Accessibility by design

Use the [plain language review](PLAIN-LANGUAGE.md) across installation, terminal interactions, drafts and online guides. Verify comprehension and recovery in reading order. Keep human testing open until intended readers have tried the final formats.

Measure success from intent through completion. Compare commands, prompts, decisions, recall, repeated information, technical steps, task switches, premature shell returns and recovery with equivalent inputs. Preserve effort or reduce it unless the owner explicitly approves a trade-off. Offer continuation within an unfinished task and an exit at each saved checkpoint.

For a [guided task](JOURNEYS.md), verify the first screen, number and name selection, More, filtering, correction, visible defaults, Enter, cancellation, EOF, and interruption at 60 and 80 columns. Read prompts and errors in order without colour. Confirm that private text stays out of the overview. Review the outcome from a fresh terminal without copying identifiers. Independent keyboard and assistive technology observations remain required.

Exercise the entire [return and recovery journey](REFRESH.md) from the overview and direct daily commands. Require warnings before interpretation, dates per incident, explicit recovery types independent of wording, a way back to the original task and no additional prompts in non-interactive use.

These permanent acceptance requirements apply to installation, setup, everyday commands, maintenance and generated reports. They describe the expected outcome. Existing behaviour may fall short.

## Functional access

- Provide meaningful plain text in logical reading order. Give links descriptive names and retain usable references when styling is removed. Pair symbols, colour, animation and position with words.
- Support predictable keyboard navigation, clearly labelled prompts and safe cancellation. Preserve labels and values when lines wrap or tables become lists.
- Follow [CLI progress and feedback](CLI-PROGRESS.md). Announce slow stages before work starts, report meaningful progress, and distinguish success, partial completion and failure. Keep redirected text readable and structured output valid.

## Cognitive access

- Make `pm` the recognizable starting point. Keep `pm today` available to collect and number actions. Show scope and freshness, a short prioritized result and the next action in a predictable order. State what was omitted and how to see more.
- Hold context for the user. Retain decisions, reasons and review dates across runs. Support quick capture without forcing immediate filing. Resume longer workflows from a safe point where applicable.
- Explain what will change before confirmation. On cancellation or error, say what was saved, what remains and how to recover without duplicating work. On success, identify the result and its location.

## Technical access

Ordinary installation, updates, setup and use must be achievable without development or system administration expertise. Basic setup must require no YAML editing, JQL, technical identifier lookup, prompt engineering or model tuning. Accept familiar inputs and explain permission problems in everyday language. Offer a deterministic path when optional inference is unavailable.

## Acceptance checks

Use synthetic data. Record platform, terminal, assistive technology where used, task outcome, assistance required and gaps. Automate stable output checks and observe representative users for tasks that depend on comprehension.

| Task | Evidence of success |
|---|---|
| Install and maintain | On a clean supported machine, a non-technical user follows published steps, verifies installation, updates and finds existing settings intact without developer assistance. |
| Configure | Using a sample project URL and mocked access, complete basic setup without a model or manual file edits. Recover from denied access, review a redacted preview and cancel without losing prior settings. |
| Operate | Use keyboard alone at narrow and typical widths, with plain output and redirection. Check reading order with a screen reader. Identify scope, next action and omitted items without visual cues. Interrupt and resume a longer task. Verify progress and failure with delayed mock responses. |
| Read a report | Inspect plain text and each supported rendered format. Navigate headings, read table headers with values, follow descriptive citations and identify period, limitations and required decisions without colour or layout. Record conversion losses. |

## Guidance and limits

Use [W3C WCAG2ICT](https://www.w3.org/TR/wcag2ict-22/) to interpret [WCAG 2.2](https://www.w3.org/TR/WCAG22/) for non-web software and documents. Relevant criteria include meaningful sequence (1.3.2), use of colour (1.4.1), keyboard (2.1.1), link purpose (2.4.4), error identification (3.3.1) and status messages (4.1.3). [W3C cognitive accessibility guidance](https://www.w3.org/TR/coga-usable/) informs predictable steps and memory support.

WCAG targets web content. WCAG2ICT and the cognitive guidance are informative. Terminals, screen readers and document converters control some behaviour. Test the actual combinations and resulting documents. These checks establish no formal compliance claim.

## Routine cognitive acceptance

**Every question presented to the user must justify the interruption.** Review the journey as part of design, implementation and acceptance. Use WCAG principles of perceivable information, operable controls, understandable feedback and robust semantics as guidance for terminals and generated documents. Check reading order, selectable text, meaningful headings, labelled table columns and equivalent explanations without colour. A terminal transcript alone cannot establish conformance.

- Start from an intention and record recalled commands, help visits, concurrent decisions, copied IDs, edits, assistance and time. Prefer recognizable choices with safe defaults. Keep expert commands available. Label effects before approval.
- Test plain output, narrow and resized displays, redirected streams, structured output, keyboard-only navigation, cancellation and interrupted recovery. Verify prompts with assistive technology where available. No inferred obligations.
- Stop before approval, after saving, during collection and after a failed output. Confirm what persists, which action resumes and how the user can recognize verified recovery. Test a degraded source with zero matches and one with misleadingly plausible matches.
- Inspect scope, provenance and limits separately for the private user and each report audience. Include config selection failures, concurrent writes, stale permissions, missed automation and provider-specific uncertainty. Record what needs workplace or independent participant observation. Include a regression and an end-to-end example with the change.
