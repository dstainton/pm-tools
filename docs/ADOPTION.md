# M1.3 independent adoption check

**Pending human observation.** Automated tests cannot establish whether colleagues can complete these tasks independently. No participant outcomes have been recorded.

Invite consenting non-technical colleagues to use a clean account on a supported machine and an approved training project. Provide the [installation instructions](../INSTALL.md) and [setup guide](../README.md#set-it-up). Keep credentials, private notes and project content out of observation records.

For a pre-merge trial, use a disposable environment and install the reviewed checkout with `pipx install .` from its root. Leave the checkout before running `pm init` so its sample configuration cannot override personal settings. Use `pm update --config-only` for this trial. Repeat installation from the published instructions and the normal `pm update` after the reviewed version is available. A configuration check alone leaves software updating unverified.

1. Observe installation and opening help from a new terminal. Record prerequisite and PATH problems.
2. Ask the participant to connect a project, cancel the preview and try again. Check redaction and recovery from an invalid link or denied access.
3. Ask them to check access, run an assessment and identify the scope, omissions and report location.
4. Ask them to add a workstream, review the day, capture a synthetic note and find it again. Check keyboard use and readable feedback with their preferred display or assistive technology.
5. Observe updating, reopening the note and repeating the assessment. Verify saved settings and scope.

For each attempt record an anonymous session code, date, platform, version, task, completion, assistance required and unresolved barriers. Distinguish independent completion from assisted completion. Review barriers with the product owner before wider adoption.
