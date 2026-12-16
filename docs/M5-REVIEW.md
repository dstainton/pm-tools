# M5 integration review

M5A was accepted in [#124](https://github.com/dstainton/pm-tools/pull/124). M5B covers M5.3 and the reporting part of M5.4. M5 remains open for independent review and owner acceptance. M1.3 human adoption remains pending.

## Director task

The director needs the routing target, the pending request, the pilot milestone and blocker status, and the authority for manual versus automatic routing. I ran the knowledge and report command handlers against accepted M5A `0529fa8` and M5B with equivalent synthetic inputs. The M4 Juniper records had the sharing label, a 2024 accepted decision and a 2025 proposal. Mocked operational reads supplied APP-1, a child Pilot milestone with a blocking link to an endpoint with missing status, and a 2020 pending review marked for leadership. The generated draft was held constant. Setup and sync were excluded.

| Step | M5A | M5B |
|---|---|---|
| Private review | `pm knowledge ask Juniper --lexical` found both records and explained proposal status. | Same command and source review. Copy the two references. |
| Prepare file | `pm report --audience leadership --json` showed the Epic target of 2027-01-31 and the pending review. | Same command with the two reviewed references and confirmation [shown here](EVERYDAY.md#add-a-reviewed-decision). The file also showed the request for leadership, Pilot target of 2027-01-01, uncertain link and cited comparison. |
| Additional manual reconstruction | Read the Jira child and register request field. Transfer those facts and the two decision citations into the draft. The JSON exposed APP-2. | No separate lookup for those two facts. Both shared formats omitted APP-2. No manual transcription of decision text or provenance. |

Both runs used two commands. The lookup comparison describes what was missing from the output, without timing or counting human actions as executed tests. Both require checking the two decision sources, distribution authority and the other endpoint before claiming an active blocker. Neither demonstrates a product outcome. The link to work outside the view stays anonymous. No private reminder or meeting notes are needed.

## Independent review corrections

Independent re-review at `7b9a376` accepted F01, F03 and F04. The remaining F02.1 correction awaits verification.

| Finding | Correction and remaining review |
|---|---|
| F01 | Check Confluence read restrictions separately for each page and ancestor. Withhold the whole comparison on any restriction or missing information. Resolve Jira project inheritance through the existing workstream helper. The approved label and human authorization remain necessary. |
| F02 | Apply audience exclusions to Jira issues and links, supporting Epic and delivery reads, SharePoint titles and alternate document paths before summaries. Keep register entries out of general page results. With configured leadership exclusions, unlabelled SharePoint responses and links outside the visible results may reduce coverage. |
| F02.1 | Preserve explicit source restrictions as a boolean through operational normalization, register catalogues and supporting Epic reads. Report cache writes omit restriction principal lists. Ordinary reporting uses supplied indicators without additional permission queries. Reviewed knowledge still requires separate affirmative checks. |
| F03 | Use Jira continuation and completeness checks before filtering. Reject missing final confirmation, repeated tokens and premature termination. Cache complete report searches separately so an older partial result cannot advance a checkpoint. The first run can need fresh reads. |
| F04 | Keep older outstanding risks with explicit leadership requests even below the highlight threshold. Ordinary risks keep the priority and period rules. |

The non-PM JSON interface change remains a decision for explicit owner acceptance. Reintroducing raw records would reopen the disclosure path. No legacy export mode was added.

## Stewardship and limits

- M5A already brings together daily obligations, private follow-ups and private meeting evidence. Use those views for individual tickets and broader investigation. The existing register catalogue keeps older open decisions and highlighted risks visible across periods. Its 200-entry bound, inaccessible records and unfamiliar statuses still require direct checks.
- M4 and M5B synthetic cases show the Quartz replacement with an effective date, an unconfirmed replacement when its predecessor is absent, competing Dune approvals without precedence, and the Juniper proposal. A stale scan, changed page or denied selection yields a gap. No automatic search can establish that the user included every relevant authority. Confirm missing relationships privately.
- I chose a five-reference, all-or-nothing comparison, one explicit source label plus authorization confirmation, short opening extracts and five additional items per category and stream. These choices reduce accidental disclosure and reading burden. Organizations without an approved label convention should keep the evidence private. The tool cannot establish recipient permissions or detect every name in prose. Cache, shell history, private state and previous exports need local protection.
- I retained model drafting, source adapters, M4 checks, grouping, profiles and publishing approval. Generated text still needs fact checking. The non-PM [JSON change](AUTOMATION.md) requires script review. No settings or stored data migration, new collector, retrieval system, background scan, model qualification or additional write authority was needed.

**Recommendation.** No separate M5C assignment is justified by these tasks. The practical gaps are source coverage, permission review and comprehension in use. Review the verification record in the accompanying pull request and resolve independent findings before requesting owner acceptance. For M1.3 observe colleagues installing, refining scope, preparing a private brief and checking a director file from the published instructions. Record assistance, missed uncertainties and barriers with narrow terminals, a screen reader and the actual document converter. Synthetic checks establish neither live organizational readiness nor formal accessibility compliance.
