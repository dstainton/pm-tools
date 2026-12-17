# Verification, storage and ownership decisions

[Extended corrective report and IR01 through IR14](corrective/README.md) supersede the earlier operational descriptions where they differ. The original review record follows.

## Source dependencies and migration

A scan is eligible only in the matching configured source, with a completed generation and age of at most 86,400 seconds measured from **start**. The scan and retrieval paths check the loaded settings revision at verification boundaries. A change detected during the command invalidates that invocation. A later invocation recomputes the boundary. Credentials are included in a digest, never copied to the health summary. Treat all local data as sensitive.

| Source | Inputs that still invalidate | Changes independently proved unrelated | Additional checks |
|---|---|---|---|
| Jira | Complete Jira block including site, credential and project, membership and query settings, products and workstreams except the five fields below | Confluence top-level configuration, registers, file roots and five wiki entry fields | Rescan issue visibility, memberships, comments and field history. Check issue key and ID uniqueness across pages including continuation, hydrate changed records only with matching identity. |
| Confluence | Complete wiki block, team, independent scopes, labels, products, streams, registers, Jira, queries and membership | File roots | Verify current ID, space, hierarchy, selected inventory and applicable memberships. Recheck comments. Explicit inventory limits collection even when a register is configured. Duplicate authorized paths may contribute distinct memberships to one revision. |
| Each file root | Its own path, name, formats, exclusions, limits and assigned context, plus products and workstreams except the five fields | Other roots, wiki settings, registers and five wiki entry fields | Verify current file identity, availability, path containment, stamp and bytes again on retrieval. Excluded folders have unknown contents. No organizational leadership evidence from file leads. |

The five product and workstream keys are `confluence_space`, `confluence_page`, `confluence_page_id`, `confluence_cql` and `confluence_labels`. The Jira membership builder uses Jira projects, component and query settings. File membership comes from the authorized root. Neither consumes these wiki fields. Unknown entry fields remain in both signatures. New dependency edges require fresh review. User-facing names and selectors remain significant. Operational fetch caches never verify knowledge access.

Remote format 3 forces one verification of earlier inventories, including old continuations lacking duplicate or lineage checks. An old file digest matches only when its inputs equal the projected inputs. Otherwise recheck the root. Do not restamp unknown generations. Rolling back code requires restoring a matching protected backup or rebuilding indexes, then checking access again. Do not rely on an older executable to enforce new integrity checks.

Authorization of a question or meeting bookmark is rechecked at use. A saved reference identifies a revision, never a permission. Removal invalidates exact references and cascades to linked vectors. Embedding consent is separate from source authorization. ADR 0003 still requires explicit local consent, fingerprint matching and authorized retrieval during ranking. A reviewed report selection remains subject to its separate audience, scope, revision and sharing checks. No new source-to-report route was added.

### Why the wiki remains one unit

Two trees can overlap at a page, share a register and imply different memberships. A failed parent could remove an apparent authority or move an evidence item out of scope. A passing sibling alone cannot prove that the membership union, negative evidence or competing decisions are complete. The current schema associates one generation and merged memberships with an item. Independent release would require reviewed unit identities, a per-revision support set, deletion and revocation rules for overlaps, scoped absence semantics and derivative invalidation. Retain withholding pending a separate governance decision. No change to the discovery freeze.

## Which commands can run together

| Concurrent work | Behaviour |
|---|---|
| Read a verified source while another syncs | The active generation is withheld. Unrelated verified sources remain usable. A second knowledge writer is refused. |
| Capture notes or record decisions | Short locks cover the full local read, validation, modification and replacement. An exclusive reservation protects uncertain Jira filing. Check Jira and the audit log before retiring such a note. |
| Edit settings while guided approval is pending | Prompts and network probes hold no commit lock. A changed file is refused. Review again. Review metadata is checked before committing answers. |
| Update, edit and schedule | Installation operations guard the interpreter. Settings writers guard the destination. Schedule changes own their schedule file through registration. Registration failure remains visible. |
| Run reports, briefs or catch-ups | Check the comparison revision before replacing output. Finish required writes and flush before saving comparison state. Conflicts require a fresh run. An output can exist after a later step fails. A group of files is not a single filesystem transaction. |
| Save the same investigation or meeting name | Only one create succeeds. Forget is a separate operation. Daily action numbers remain monotonic. An older daily run cannot supersede a later start. |
| Write the same model response or summary | Per-key replacement and unique local temporary files. Independent cache keys can proceed. Audit appends are guarded. |

These are cooperating processes for one local account. Different machines syncing independent replicas, external editors ignoring locks, storage without reliable atomic replacement and managed network shares need separate validation. The local guard is released on process exit. A conflict calls for waiting and re-reading, never deleting a lock file. A hard kill can leave an uncommitted temporary file. Preserve the last committed copy. JSON and review sidecars are separate atomic replacements and may need review after a crash between them.

## Windows provider decision

Microsoft documents [enumeration flags](https://github.com/MicrosoftDocs/win32/blob/docs/desktop-src/FileIO/file-attribute-constants.md) and [reparse tags](https://github.com/MicrosoftDocs/win32/blob/docs/desktop-src/FileIO/reparse-point-tags.md). Recall-on-open can appear only in directory enumeration. A pin is intent. [Cloud Files state](https://github.com/MicrosoftDocs/sdk-api/blob/docs/sdk-api-src/content/cfapi/ne-cfapi-cf_placeholder_state.md) distinguishes incomplete presence and content pending validation. [Range queries](https://learn.microsoft.com/windows/win32/api/cfapi/nf-cfapi-cfgetplaceholderrangeinfo) alone cannot guarantee continued residency or permission. [Python lstat](https://docs.python.org/3/library/os.html#os.lstat) may resolve some non-surrogate reparse points. Checking only the eventual target is insufficient.

The Windows path checks exact component enumeration, including the alternate name returned by Windows, before separate file status queries. It rejects all unproved availability, unpinned, offline, link and reparse states. For an ordinary file it requests [no recall and open reparse point](https://learn.microsoft.com/windows/win32/api/fileapi/nf-fileapi-createfilew), denies concurrent delete/write sharing and queries the open handle's attribute and tag data before reading. Identity uses [file index and device](https://learn.microsoft.com/windows/win32/api/fileapi/ns-fileapi-by_handle_file_information), with checks before and after reading. This is defence in depth. An ancestor can change, a remote server may cache access and providers may interpret flags differently. No provider-specific reparse exception is enabled. A synchronized ordinary copy remains subject to all local checks and organizational authorization.

Repeat the [workplace procedure](../FILES.md#windows-folder-validation) on local NTFS, LAN/UNC, OneDrive and synchronized SharePoint. Add partially resident and recently unpinned files, directory-only placeholders, junctions and swaps between enumeration and open. Record file and volume identity, before/after availability, bytes transferred, client version, status counts, original citation and whether stale references were refused. Stop on hydration or scope escape. No provider should be approved from hosted CI alone.
