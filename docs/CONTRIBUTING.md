# Working on pm-tools

Review every user-visible change against [our plain language standard](PLAIN-LANGUAGE.md), [output style guide](OUTPUT-STYLE-GUIDE.md) and the [command boundary](ARCHITECTURE.md#commands-and-guided-work). Check the README, online and role guides, help, installation examples, prompts, reports and recovery with the same version. Include before and after evidence for ordinary use and regression coverage for preserved outcomes. Test optional command learning both ways. Use only synthetic credentials and check stored and displayed output for leaks.

For substantial changes reproduce the same task before and after. Record [effort and completion](ACCESSIBILITY.md), including recovery. Preserve established outcome tests. Explain any replacement, show equivalent protection and obtain owner approval for additional effort. A passing parser or test count alone cannot show usability.

For journey changes, run `python -m unittest tests.test_journeys tests.test_task_safety tests.test_journey_corrections tests.test_outcomes` before the full suite. Verify the same outcomes from an installed wheel outside the checkout. Begin with `pm`, use disposable profiles and synthetic services, and inspect actual files, targets, and approvals. Record missing human or platform evidence separately.

[Guide index](README.md) · [Change history](../CHANGELOG.md)

Read the [North Star](../NORTH_STAR.md), [accepted decisions](decisions/README.md), [architecture](ARCHITECTURE.md), and [roadmap](../ROADMAP.md). Follow the [contribution and agent instructions](../AGENTS.md), [accessibility requirements](ACCESSIBILITY.md), [terminal feedback guidance](CLI-PROGRESS.md), and [information governance](KNOWLEDGE-INTEGRITY.md). Keep changes scoped to an approved assignment. Use synthetic examples. Keep credentials and workplace data out of the repository.

Use an isolated development environment. See the [licensing review](LICENSING.md) before contributing or redistributing material.

To work on pm-tools itself, clone the repository and install it in editable
mode:

```bash
python -m pip install -e .
```

Run the tests (local test services only):

```bash
python -m unittest discover -s tests
```

`pm update` does not upgrade an editable install. Pull the repository
yourself.

## Candidate build

Use a separate development environment with Python, pip, venv and pipx. Run from the checkout, with access to the approved Python index. On Linux the review used Python 3.12 and pipx 1.8.0. Use an empty build destination. Keep the baseline checkout outside the Python package directories.

```sh
python -m pip install pipx
python -m pip wheel --no-deps . -w build/candidate
git archive b8513148545061b2476053f577b1898a5e867304 -o build/base.zip
python -m zipfile -e build/base.zip build/base
python -m pip wheel --no-deps ./build/base -w build/before
python -m pip hash build/candidate/pm_tools-0.19.0rc1-py3-none-any.whl
python scripts/check_install.py --wheel build/candidate/pm_tools-0.19.0rc1-py3-none-any.whl
python scripts/check_install.py --wheel build/candidate/pm_tools-0.19.0rc1-py3-none-any.whl --baseline build/before/pm_tools-0.18.0-py3-none-any.whl
```

These checks use temporary pipx directories. Keep uv on PATH where available to exercise pip selection. The [installed-state probe](../scripts/check_retained.py) runs only through the [lifecycle check](../scripts/check_install.py), under the installed environment's isolated interpreter. It uses synthetic Jira replies, an explicit profile with spaces, a separate home template, real application readers and a disposable schedule file. It does not register a task. The checks reject an unsupported backend before replacement and recheck the working state after each transition. They perform real installs and package removal. Do not supply a live profile. Build timestamps and tooling can change the digest. Supply the reviewed wheel's digest separately. Bundle that wheel, `pm_install.py`, `install.ps1` and `try-pm.ps1` from the same reviewed tree. See [installation](../INSTALL.md) and the [review matrix](LEVEL2.md). No upload or release is part of this check.
