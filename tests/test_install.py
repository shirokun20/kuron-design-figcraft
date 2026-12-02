"""Safe installation and project initialization.

Covers install.sh (dry run, repeat install, spaces, missing python3, failed
upgrade restores the previous version, --harness mapping, refusal to replace
unrecognized directories) and scripts/init_design.py (exclusive creation,
init-twice preservation, symlink and in-package refusal). Everything runs in
temporary directories; the real HOME and the source tree are never written.
"""

import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INSTALL = os.path.join(ROOT, "install.sh")
INIT = os.path.join(ROOT, "scripts", "init_design.py")
SKILL_NAME = "kuron-design-figcraft"


def run_install(*args, home=None, path=None):
    """Run install.sh with an isolated HOME; return the CompletedProcess."""
    environ = dict(os.environ)
    if home is not None:
        environ["HOME"] = home
    if path is not None:
        environ["PATH"] = path
    return subprocess.run(
        ["bash", INSTALL] + list(args),
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=300,
        env=environ,
    )


def run_init(project_dir, *args):
    """Run init_design.py with cwd in a consuming project."""
    return subprocess.run(
        [sys.executable, "-B", INIT] + list(args),
        cwd=project_dir,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=120,
    )


def read_version(dest):
    with open(os.path.join(dest, "VERSION"), encoding="utf-8") as handle:
        return handle.read().strip()


def page_names(archive_path):
    with zipfile.ZipFile(archive_path, "r") as archive:
        document = json.loads(archive.read("document.json"))
    nodes = document.get("nodes", {})
    return [nodes.get(str(page_id), {}).get("name")
            for page_id in document.get("pages", [])]


class InstallTests(unittest.TestCase):
    def setUp(self):
        self.work = tempfile.mkdtemp(prefix="install test ")
        self.addCleanup(shutil.rmtree, self.work, True)
        self.home = os.path.join(self.work, "home")
        os.makedirs(self.home)

    def dest(self, *parts):
        return os.path.join(self.home, *parts)

    def test_dry_run_changes_nothing(self):
        dest = os.path.join(self.work, "dest dir", SKILL_NAME)
        proc = run_install(dest, "--dry-run", home=self.home)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn(dest, proc.stdout)
        self.assertFalse(os.path.exists(dest))

    def test_fresh_install_smoke_checks_and_repeated_install_is_stable(self):
        dest = os.path.join(self.work, "skills dir", SKILL_NAME)
        first = run_install(dest, home=self.home)
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertIn("install: OK", first.stdout)
        self.assertIn(dest, first.stdout)
        self.assertTrue(os.path.isfile(os.path.join(dest, "SKILL.md")))
        self.assertTrue(os.path.isfile(os.path.join(dest, "scripts",
                                                     "quick_design.py")))
        skill_before = (Path(dest) / "SKILL.md").read_text(encoding="utf-8")
        second = run_install(dest, home=self.home)
        self.assertEqual(second.returncode, 0, second.stderr)
        skill_after = (Path(dest) / "SKILL.md").read_text(encoding="utf-8")
        self.assertEqual(skill_before, skill_after)

    def test_harness_shortcut_selects_a_documented_root(self):
        proc = run_install("--harness", "codex", home=self.home)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        dest = os.path.join(self.home, ".codex", "skills", SKILL_NAME)
        self.assertTrue(os.path.isfile(os.path.join(dest, "SKILL.md")),
                        proc.stdout)

    def test_harness_shortcut_rejects_unknown_names(self):
        proc = run_install("--harness", "no-such-harness", home=self.home)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("--harness", proc.stderr)

    def test_dest_and_harness_cannot_combine(self):
        proc = run_install(os.path.join(self.work, "x"), "--harness",
                           "codex", home=self.home)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("--harness", proc.stderr)

    def test_refuses_the_source_tree_as_destination(self):
        with open(os.path.join(ROOT, "VERSION"), encoding="utf-8") as handle:
            before = handle.read()
        proc = run_install(ROOT, home=self.home)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("source tree", proc.stderr)
        self.assertTrue(os.path.isfile(os.path.join(ROOT, "SKILL.md")))
        with open(os.path.join(ROOT, "VERSION"), encoding="utf-8") as handle:
            self.assertEqual(handle.read(), before)

    def test_refuses_to_replace_an_unrecognized_directory(self):
        dest = os.path.join(self.work, "some dir")
        os.makedirs(dest)
        sentinel = os.path.join(dest, "my-notes.txt")
        with open(sentinel, "w", encoding="utf-8") as handle:
            handle.write("user data\n")
        proc = run_install(dest, home=self.home)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("not a skill installation", proc.stderr)
        self.assertEqual(Path(sentinel).read_text(encoding="utf-8"), "user data\n")
        self.assertFalse(os.path.exists(os.path.join(dest, "SKILL.md")))

    def test_failed_upgrade_restores_the_previous_version(self):
        dest = os.path.join(self.work, "upgrade dir", SKILL_NAME)
        first = run_install(dest, home=self.home)
        self.assertEqual(first.returncode, 0, first.stderr)
        sentinel = os.path.join(dest, "VERSION")
        version_before = read_version(dest)
        self.assertTrue(version_before)
        # Corrupt a *copy* of the source tree so staging verification fails
        # after the destination was already installed.
        broken_src = os.path.join(self.work, "broken-src")
        shutil.copytree(ROOT, broken_src,
                        ignore=shutil.ignore_patterns(".git", "__pycache__",
                                                      "docs"))
        harness = os.path.join(broken_src, "scripts", "agent_terminal.py")
        with open(harness, "a", encoding="utf-8") as handle:
            handle.write("\nraise SystemExit('injected verification failure')\n")
        proc = subprocess.run(
            ["bash", os.path.join(broken_src, "install.sh"), dest],
            cwd=broken_src,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            timeout=300, env=dict(os.environ, HOME=self.home),
        )
        self.assertNotEqual(proc.returncode, 0, proc.stdout)
        self.assertIn("restored", proc.stderr)
        self.assertEqual(read_version(dest), version_before)
        self.assertTrue(os.path.isfile(os.path.join(dest, "SKILL.md")))
        leftovers = [name for name in os.listdir(os.path.dirname(dest))
                     if "stage" in name or "backup" in name]
        self.assertEqual(leftovers, [], leftovers)

    def test_missing_python3_fails_with_requirements_message(self):
        bindir = os.path.join(self.work, "bin")
        os.makedirs(bindir)
        for tool in ("bash", "cp", "mkdir", "rm", "mv", "mktemp", "tr",
                     "grep", "cat", "dirname", "basename"):
            target = shutil.which(tool)
            if target is not None and tool != "python3":
                os.symlink(target, os.path.join(bindir, tool))
        dest = os.path.join(self.work, "dest", SKILL_NAME)
        proc = run_install(dest, home=self.home, path=bindir)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("python3", proc.stderr)
        self.assertFalse(os.path.exists(dest))

    def test_smoke_check_reports_requirements_destination_and_example(self):
        dest = os.path.join(self.work, "dest", SKILL_NAME)
        proc = run_install(dest, home=self.home)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("requirements", proc.stdout)
        self.assertIn(dest, proc.stdout)
        self.assertIn("quick_design.py", proc.stdout)


class InitDesignTests(unittest.TestCase):
    def setUp(self):
        self.project = tempfile.mkdtemp(prefix="init project ")
        self.addCleanup(shutil.rmtree, self.project, True)

    def contract_path(self):
        return os.path.join(self.project, "DESIGN.md")

    def test_init_creates_a_valid_contract(self):
        proc = run_init(self.project)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(os.path.isfile(self.contract_path()))
        sys.path.insert(0, os.path.join(ROOT, "scripts"))
        try:
            import design_manifest as dm
            dm.clear_cache()
            manifest = dm.load_design(self.contract_path())
        finally:
            sys.path.remove(os.path.join(ROOT, "scripts"))
        self.assertEqual(manifest.get("$schema"),
                         "kuron-design-figcraft/design-contract/v1")

    def test_init_twice_preserves_the_first_contract_byte_for_byte(self):
        first = run_init(self.project)
        self.assertEqual(first.returncode, 0, first.stderr)
        with open(self.contract_path(), "rb") as handle:
            before = handle.read()
        with open(self.contract_path(), "ab") as handle:
            handle.write(b"\n# project note\n")
        with open(self.contract_path(), "rb") as handle:
            edited = handle.read()
        second = run_init(self.project)
        self.assertNotEqual(second.returncode, 0)
        with open(self.contract_path(), "rb") as handle:
            self.assertEqual(handle.read(), edited)
        self.assertNotEqual(edited, before)

    def test_init_refuses_to_follow_an_existing_symlink(self):
        target = os.path.join(self.project, "real.md")
        with open(target, "w", encoding="utf-8") as handle:
            handle.write("project content\n")
        os.symlink(target, self.contract_path())
        proc = run_init(self.project)
        self.assertNotEqual(proc.returncode, 0)
        self.assertTrue(os.path.islink(self.contract_path()))
        self.assertEqual(Path(target).read_text(encoding="utf-8"),
                         "project content\n")

    def test_init_refuses_inside_the_skill_package_directory(self):
        before = (Path(ROOT) / "DESIGN.md").read_bytes()
        proc = run_init(ROOT)
        self.assertNotEqual(proc.returncode, 0)
        after = (Path(ROOT) / "DESIGN.md").read_bytes()
        self.assertEqual(after, before)


if __name__ == "__main__":
    unittest.main()
