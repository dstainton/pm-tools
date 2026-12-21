# Was the new route approved?

Type `pm` and choose **Investigate a decision**. Choose scope and ask your question privately. [Enter] skips bookmarking. Type y to save automatically or give a private name. Later choose **Return to saved work** and recognize the question by its wording. Reopening checks the current index and may produce a different answer. Compare source dates, revisions, authority, and explicit replacements. A live check is a separate choice under **Refresh sources**.

[Guide index](README.md) · [First session](START.md)

The fictional Juniper team is discussing **APP-17**. A design note suggests automatic routing.
The ticket says it is ready. You need to know whether anyone actually approved that change.
Substitute a real issue and a topic you are allowed to investigate.

## Check the issue in the meeting

After [connecting Jira](../README.md#set-it-up), choose **Refresh sources**, then **Read a current issue or page by key or link**. Type the issue key and optional words to find. This checks one original without adding it to local search. Here is the direct command for this example.

```text
pm knowledge sync --issue APP-17 --question "routing"
```

Check the returned wording and link. This reads the current issue. It can withhold an older
conflicting local copy. Only verify a wider collection after approval. A live read alone does not rebuild your searchable collection.

## Include the evidence you need

Jira works on its own. Only add other sources when permitted to keep the information locally.
Check existing schedules first. A future refresh can include a newly approved source.

1. In `pm setup --guided`, choose **Connect a Confluence page**.
   Copy the full link from the same approved site, for example
   `https://example.atlassian.net/wiki/spaces/DOC/pages/123/Plan`.
   Confirm the login, choose the right team, product, or workstream, and check the scope before saving.
   For a decision or risk register, use **Add a decision or risk register** with its parent link.
   Accept verification after saving only if the configured Confluence scope may be copied and indexed.
2. For approved research files, choose **More options**, then **Add or manage approved document folders**.
   Give a narrow folder a name such as **Plans**. Review its children, limits, and exclusions.
   Local files, authorized network drives, and eligible offline synchronized copies use the same [file checks](FILES.md).
   A SharePoint library on disk is a folder here. Direct Microsoft Graph access is separate and feeds operational reports.
3. Use **Check live access** in `pm doctor --guided` to review connections.
   With workstreams, this can also send a test prompt to the configured chat server.

## Build a searchable copy

In setup, choose **More options**, then **Collect or verify one approved source for search**.
Choose the source, review the prompt, and approve only the intended collection.
Repeat for each source. The equivalent Jira-only check is below.

```text
pm knowledge sync --source jira
pm knowledge status
```

Check the last successful verification, omissions, and deadline. Repeat a partial scan to resume it.
If access changes, stop and [review coverage](REFRESH.md#recover-after-an-interruption).
Use `pm knowledge sync` to refresh authorized sources later.

## Ask, check, and return

```text
pm knowledge ask "Who approved Juniper routing?" --lexical --save routing
```

Follow the citations. Compare the issue, the original decision, and any later replacement.
Check who had authority, the effective date, and which service the decision covers.
A proposed change, a recent file timestamp, or an issue marked ready cannot establish approval.
If two sources disagree and neither explicitly replaces the other, keep the question open.
A missing source can also explain an empty result.

```text
pm knowledge resume routing
pm knowledge resume routing --inspect 1
```

Use an actual citation number. A saved investigation keeps the question and references privately.
Reopening checks eligible evidence again. You can also run `pm knowledge resume`.

## Where local AI helps

The first search uses words and links. Searching by meaning can also find “automatic assignment”
when you ask about routing. In setup choose **More options**, then **Local AI**.
Choose a supported local server and an installed chat model for drafting, or **E** to set up
meaning-based search separately. Review what will be sent, stored, or downloaded before agreeing.
Verify the server’s routing and retention with your administrator. [Set up local AI](../INSTALL.md#local-model).

In `pm task investigate`, approved search by meaning runs automatically when available. Use `pm task investigate --lexical` to skip embeddings. Reopening a hybrid question checks current permission again. Older and lexical selections default to words only.

Try the question again without `--lexical`. Check which search method ran and any fallback.
An authorized chat model can suggest alternate terms after a miss with `--assist`.
For example, a record says Kestrel became Osprey. A second says Seabird became Albatross. Those records do not establish that Kestrel and Seabird are the same product. Check the numbered extracts, dates and sources. Even a documented rename may describe only a past relationship.

To see full technical references, including the record identifier, use structured output in a private terminal. For example, `pm knowledge ask "Was Kestrel renamed to Osprey?" --lexical --json` uses the local word search. The result includes a `reference` field for each citation. Keep the output private.

The answer still uses source extracts and [fixed comparison rules](decisions/0003-hybrid-knowledge.md).
For drafting, try `pm refine` with a workstream, or `pm inbox --suggest` only if your notes may go to that model.
Review suggestions before any changes. [Search controls and retention](REFERENCE.md#search-approved-evidence)
