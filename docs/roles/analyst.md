# Business Analyst

To find gaps before the team estimates work, type `pm` and choose **Prepare for refinement**, then Routing. Use **Find another task** if needed.

Check **Refinement gaps** in Today against the number retrieved per workstream. In Changes, an issue missing both an estimate and an Epic counts in both groups. Check decision status before treating a proposal as approved.

## Prepare for refinement

Read the failed agreement beside each issue. For example, a two-point APP-17 exceeds a configured one-point maximum even if lint found nothing. An unreadable field needs verification. A suppressed lint recommendation can still leave a blocking criterion unmet. Check dependencies and estimates with the team.

Stop with the dated worksheet. `pm refine --workstream RT --facts` skips optional AI assistance. With approved local drafting, `pm refine --workstream RT` can supply suggestions. A past median is context for estimation.

## Reconcile a proposed edit

Keep the reference and issue headings. Type only intended changes in the editable fields. A blank field has no effect. Choose **Review a draft, apply edits, or distribute an update**, then match the scope, date, and file. Review the proposed values and approve only the actual payload. After temporary cover ends, reopen the edited worksheet in the original profile. You can also return early with `pm role back`. A competing title edit stops the proposal. Keep the worksheet, check the current issue, and reconcile against a fresh draft. After an uncertain send, consult Jira and the local audit before doing anything further. The selection shortcut is `pm task drafts`.

## Resolve a disputed requirement

Choose **Investigate a decision**. Select Routing, ask who approved the exception, and optionally save a private name. Compare cited decisions with proposals. When dates or authority conflict, take the question back to the owner. Reopen through **Return to saved work**. For an upcoming planning discussion choose **Prepare for Sprint Planning** for the grouped result, also available as `pm ready --workstream RT --plan`.

[Choose another outcome](../JOURNEYS.md) · [All roles](README.md)
