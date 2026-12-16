# Start here

Start with [installation and configuration](../INSTALL.md). Start with `pm setup --guided` and `pm assess` for Jira alone. The daily workflow below needs a workstream. See [everyday limits](EVERYDAY.md) before using notes or reports.

| | Command | What you get |
|---|---|---|
| 1 | `pm setup` | Help with individual settings. `pm init` is still there if you would rather edit the file. |
| 2 | `pm today` | The morning screen. Check the Sprint Goal, numbered actions and read-only current matters. |
| 3 | `pm do N` | The action numbered N. You see the write, then you confirm it once. |
| 4 | `pm note "..."` | Capture a thought without leaving what you were doing. |
| 5 | `pm daily` | The Daily Scrum snapshot, written to a file. `--print` also shows it on screen. |

Then one step further, when you need it: `pm brief --for "Monthly portfolio review"` before a meeting, and `pm report` on a Friday. `role` in the settings file chooses that file. `--audience leadership`, `--audience work`, or `--audience partner` overrides it for one run, on `pm report`, `pm brief`, `pm release-notes`, and `pm metrics` (which has no partner view). `pm me` is your own open tickets. `pm warm` fills the model cache overnight (review, page summaries, report, inbox).

`pm today --all` adds detail, private follow-up text, mentions and new bugs. See [current matters and meeting preparation](EVERYDAY.md#current-matters).

Setup can look for local model servers. The model drafts for `pm report`, `pm brief`, `pm release-notes`, `pm refine`, `pm inbox --suggest`, `pm inbox create`, and `pm ready --deep`. Check that your model endpoint is approved before sending content. `pm setup --section model` looks for a local server, recommends a model that fits this machine, and can install Ollama or Lemonade when you type `yes`. `model.api_key` is optional. `pm setup --section confluence` records the shared Confluence space and your team page, and shows the product and workstream folders it found under it. `pm doctor` shows how each folder was found.
