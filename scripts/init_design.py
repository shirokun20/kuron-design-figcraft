#!/usr/bin/env python3
"""Create a project's DESIGN.md from the bundled starter, exclusively.

Runs from the consuming project with the installed skill path::

    python3 <skill>/scripts/init_design.py

The starter is validated before anything is written. ``DESIGN.md`` is
created with exclusive creation: an existing contract — file, symlink, or
anything else at that path — is left intact and the command fails with
instructions instead of overwriting it. This command never touches the
skill package itself; run it from the project that should own the contract.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from design_manifest import DesignManifestError, load_design  # noqa: E402

MANIFEST_NAME = "DESIGN.md"


def skill_root() -> str:
    """Return the skill package directory holding this script."""
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main() -> int:
    if "--help" in sys.argv[1:] or "-h" in sys.argv[1:]:
        print("Usage: python3 <skill>/scripts/init_design.py")
        print("Creates ./DESIGN.md in the current project from the bundled "
              "starter. Refuses to overwrite an existing contract.")
        return 0
    if len(sys.argv) > 1:
        print("Error: init_design.py takes no arguments (got: %s). "
              "Run it from the project root; see --help."
              % " ".join(sys.argv[1:]), file=sys.stderr)
        return 2

    starter = os.path.join(skill_root(), "references", MANIFEST_NAME)
    try:
        load_design(starter)
    except DesignManifestError as exc:
        print("Error: bundled starter is invalid: %s" % exc, file=sys.stderr)
        return 2
    try:
        with open(starter, "rb") as handle:
            content = handle.read()
    except OSError as exc:
        print("Error: cannot read bundled starter %s: %s"
              % (starter, exc), file=sys.stderr)
        return 2

    target = os.path.join(os.getcwd(), MANIFEST_NAME)
    try:
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    except FileExistsError:
        print("Error: %s already exists — leaving it intact. To compare it "
              "with the starter, run: diff %s %s. To start over, move your "
              "contract aside first; this command never overwrites."
              % (target, target, starter), file=sys.stderr)
        return 1
    except OSError as exc:
        print("Error: cannot create %s: %s" % (target, exc), file=sys.stderr)
        return 2
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(content)
    except OSError as exc:
        print("Error: cannot write %s: %s" % (target, exc), file=sys.stderr)
        return 2
    print("Created %s from the bundled starter. Next: choose style_direction, "
          "map action-primary/data-technical, set a11y and states, then run "
          "quick_design.py from this project." % target)
    return 0


if __name__ == "__main__":
    sys.exit(main())
