# Going further

- Use `pm setup --guided` to select a Jira component or set up label membership for a first workstream. Other membership rules are available. Check what they include with `pm workstreams check`.
- Run `pm doctor` for diagnostics. Use `pm doctor --discover-fields` for custom fields and `pm setup --section registers` for registers.
- [Local chat and embedding setup](../INSTALL.md#local-model) is optional. Keep a working server. Run `pm report --facts` to avoid drafting and `pm knowledge ask "APP-17" --lexical` to search by words and links. Neither command refreshes the [evidence snapshot](AUTOMATION.md#knowledge-refresh).

- `pm warm` fills the model cache in this order: review, page summaries (including changed register entries), the report, then the inbox. `pm warm --pages` is the right grain for Confluence: one summary per page version, not per report. `--audience pm,leadership` warms both levels. Any report profile can sit in that list. A plain `pm warm` uses `audiences.warm`, not `role`. When `pm` and a nameless shape are warmed together, each prompt is cached on its own.
- `pages.excerpt_chars` is the budget for a Confluence page. Issue details stay short. A decision page is not cut to 180 characters.
- `pm metrics` shows story points and the fiscal quarter. `metrics.year_end` defaults to 31 March. The fiscal year is the year of the next year-end, written F27 for fiscal 2027, and a quarter is written F27-Q3. Landing is the mean date plus or minus one standard deviation, and the same window in sprints at the open sprint's length. It stays hidden until three items have finished in the window.
- `--plain`, or the environment variable `NO_COLOR`, drops glyphs and terminal links, and prints each table row as labelled lines. A link then shows its address after the name.
- Screen output is not Markdown. `core/terminal.py` turns a report into terminal text. A Jira key, a Confluence page title, and a SharePoint file name are the link. OSC 8 goes to PowerShell, CMD, Windows Terminal, VS Code, and Unix terminals once the console accepts virtual-terminal mode. The address is not printed beside the name. `TERM=dumb`, a pipe, and `--plain` show the address after the name. `FORCE_HYPERLINK` overrides the link guess.
- An ended Sprint is printed under `ENDED SPRINT`, not as the current Sprint Goal.
