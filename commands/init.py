"""`pm init` — create a starter config in the standard location.

On first run there's usually no config yet. This copies the bundled template
(the config.yaml shipped next to the code) to ~/.pm-tools/config.yaml — the tidy home
a globally-installed `pm` looks in — so you can fill it in and immediately run
`pm lint` from anywhere.

  pm init                 Create ~/.pm-tools/config.yaml (won't overwrite).
  pm init --force         Overwrite an existing ~/.pm-tools/config.yaml.
  pm init --path FILE     Write to a specific location instead.

This command deliberately does NOT load or validate config, so it works even
when nothing is set up yet. pm.py routes to it before config discovery.
"""

from core import resources
import os
import shutil
import sys

from core import config_template
from core.migrations import bundled_template_path
from core.paths import config_file


def run(args):
    """Entry point called by pm.py. Note: takes only args (no cfg)."""
    template = bundled_template_path()
    if not os.path.exists(template):
        sys.exit(f"Could not find the bundled template at {template}. "
                 "Reinstall or copy config.yaml manually.")

    # Decide where to write.
    if getattr(args, "path", None):
        dest = os.path.expanduser(args.path)
    else:
        dest = os.path.expanduser(config_file())

    with resources.guard(dest):
        # Don't clobber an existing config unless asked.
        if os.path.exists(dest) and not getattr(args, "force", False):
            print(f"A config already exists at:\n  {dest}\n\n"
                  f"Leaving it untouched. To add new settings, run:\n"
                  f"  pm update\n\n"
                  f"`pm init --force` is the only command that replaces this file.")
            return

        if os.path.exists(dest):
            print("Replacing the existing config. "
                  "`pm init --force` is the only command that does this.\n")

        os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
        resources.editable(dest)
        with open(template, encoding="utf-8") as source, resources.replacement(dest) as target:
            target.write(source.read())
        with open(template, "r", encoding="utf-8") as fh:
            config_template.write_record(dest, config_template.full_record(fh.read()))

    print(f"Created a starter config at:\n  {dest}\n")
    print("Next steps:")
    path = f' --path "{dest}"' if getattr(args, "path", None) else ""
    config = f' --config "{dest}"' if path else ""
    print(f"  1. Have your Jira Cloud project link ready and run pm setup --guided{path}")
    print(f"  2. Check access and choose the assessment in setup. For help, use pm doctor --guided{config}")
    print(f"  3. Return with pm today{config}. You can also run pm assess{config} directly.")
    print("Run guided setup again to add products, workstreams or documentation.")
