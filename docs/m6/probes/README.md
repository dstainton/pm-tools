## Reproduce the observations

The scripts in probes are disposable Linux assessment instruments for 70dec40eea281ec0694d1108b7476991ce620974. They are outside the product and test suite. The recorded output uses Python 3.13.5 and SQLite 3.46.1. They demonstrate behaviours, including failures. A script exiting successfully does not mean the product passed its proposed acceptance tests.

Use a disposable Linux checkout with the existing pm-tools test environment, no organizational data, and no live connections. Start from that checkout with the test environment active. Set PROBES to the absolute path of the extracted probes directory. All inputs are synthetic. The writer death probe terminates only its own disposable child. The timing probes replace clocks. The race trial in additional.py needs Linux fork support.

```bash
profile=$(mktemp -d)
python_bin=$(command -v python)
for trial in probes additional widths
do
  env -i HOME="$profile" TMPDIR="$profile" PATH="/usr/bin:/bin" LANG=C.UTF-8 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD" "$python_bin" "$PROBES/$trial.py"
done
```

Compare with the adjacent .log files. J, C, F, H, P, R and T in probes.log label Jira, Confluence, files, health, profile, races and terminal runs. Supplementary checks appear in additional.log and widths.log. The repository suite was run separately as described in the verification report.
