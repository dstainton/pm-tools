# Working on pm-tools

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
