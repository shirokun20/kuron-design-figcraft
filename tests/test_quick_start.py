"""Installed-style quick start: explicit presets win, starter builds clean.

Runs the documented CLI from a temporary consuming project (path contains a
space) with the bundled starter as its DESIGN.md, exactly as the README quick
start instructs. Every assertion goes through the real subprocess and the
saved .figcraft archive; nothing is mocked.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLI = os.path.join(ROOT, "scripts", "quick_design.py")
STARTER = os.path.join(ROOT, "references", "DESIGN.md")

START_MARKER = "<!-- design-contract:v1:start -->"
END_MARKER = "<!-- design-contract:v1:end -->"


def read_contract_block(path):
    """Return the raw JSON contract block text from a project DESIGN.md."""
    import re
    with open(path, "r", encoding="utf-8") as handle:
        text = handle.read()
    start = text.find(START_MARKER)
    end = text.find(END_MARKER)
    block = text[start + len(START_MARKER):end].strip()
    if block.startswith("```"):
        block = re.sub(r"^```[A-Za-z0-9_-]*\s*", "", block, count=1)
        block = re.sub(r"\s*```$", "", block, count=1).strip()
    return block


def write_contract_block(path, manifest):
    """Rewrite the JSON contract block inside a copied starter DESIGN.md."""
    import re
    with open(path, "r", encoding="utf-8") as handle:
        text = handle.read()
    start = text.find(START_MARKER) + len(START_MARKER)
    end = text.find(END_MARKER)
    fence_match = re.match(r"\s*```[A-Za-z0-9_-]*\s*(.*)\s*```\s*$",
                           text[start:end], re.S)
    assert fence_match, "starter contract block must stay fenced"
    new_block = "\n```json\n" + json.dumps(manifest, indent=2) + "\n```\n"
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text[:start] + new_block + text[end:])

PRESETS = ("workbench", "dashboard", "ledger", "drawer", "three-board",
           "three-pages")
BOARD_NAMES = ("00_Foundations", "01_Components", "02_Screens")


def run_cli(project_dir, *args, env=None):
    """Run the CLI in a consuming project; return the CompletedProcess."""
    environ = dict(os.environ)
    if env:
        environ.update(env)
    return subprocess.run(
        [sys.executable, "-B", CLI] + list(args),
        cwd=project_dir,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=300,
        env=environ,
    )


AUDIT_CLI = os.path.join(ROOT, "scripts", "audit_render.py")


def run_audit(project_dir, *args):
    """Run the render audit on a generated archive."""
    return subprocess.run(
        [sys.executable, "-B", AUDIT_CLI] + list(args),
        cwd=project_dir,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=300,
    )


def page_names(archive_path):
    """Read page names in order from a saved .figcraft archive."""
    with zipfile.ZipFile(archive_path, "r") as archive:
        document = json.loads(archive.read("document.json"))
    nodes = document.get("nodes", {})
    return [nodes.get(str(page_id), {}).get("name")
            for page_id in document.get("pages", [])]


def node_names(archive_path):
    """Read every node name from a saved .figcraft archive."""
    with zipfile.ZipFile(archive_path, "r") as archive:
        document = json.loads(archive.read("document.json"))
    return [node.get("name") for node in
            document.get("nodes", {}).values()
            if isinstance(node, dict)]


class QuickStartTests(unittest.TestCase):
    def setUp(self):
        self.project = tempfile.mkdtemp(prefix="quick start project ")
        shutil.copy(STARTER, os.path.join(self.project, "DESIGN.md"))

    def tearDown(self):
        shutil.rmtree(self.project, ignore_errors=True)

    def test_all_six_presets_exit_zero_with_starter(self):
        for preset in PRESETS:
            with self.subTest(preset=preset):
                out = os.path.join(self.project, preset + ".figcraft")
                proc = run_cli(self.project, "sample brief", "-p", preset,
                               "-o", out)
                self.assertEqual(
                    proc.returncode, 0,
                    "preset %r failed:\nSTDOUT:\n%s\nSTDERR:\n%s"
                    % (preset, proc.stdout, proc.stderr))
                self.assertNotIn("Traceback", proc.stderr)
                self.assertTrue(os.path.isfile(out),
                                "preset %r wrote no archive" % preset)
                self.assertGreaterEqual(len(page_names(out)), 1)

    def test_readme_three_page_command_yields_boards_in_order(self):
        out = os.path.join(self.project, "system.figcraft")
        proc = run_cli(self.project, "three-page design system",
                       "-p", "three-pages", "-o", out)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(page_names(out), list(BOARD_NAMES))

    def test_explicit_preset_wins_over_contradictory_keywords(self):
        out = os.path.join(self.project, "conflict.figcraft")
        proc = run_cli(
            self.project,
            "Project dashboard with a ledger table and a mobile drawer sheet",
            "-p", "three-pages", "-o", out)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(page_names(out), list(BOARD_NAMES))

    def test_dashboard_preset_uses_dashboard_route(self):
        out = os.path.join(self.project, "dash.figcraft")
        proc = run_cli(self.project, "three-page design system with ledger",
                       "-p", "dashboard", "-o", out)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(page_names(out), ["Page 1"])
        self.assertIn("Project Dashboard", node_names(out))

    def test_canonical_three_page_demo_has_zero_lint_warnings(self):
        out = os.path.join(self.project, "system.figcraft")
        proc = run_cli(self.project, "three-page design system",
                       "-p", "three-pages", "-o", out)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("[lint]", proc.stderr + proc.stdout)

    def test_manifest_without_content_still_builds(self):
        block = read_contract_block(
            os.path.join(self.project, "DESIGN.md"))
        manifest = json.loads(block)
        manifest.pop("content", None)
        manifest.pop("lint", None)
        write_contract_block(
            os.path.join(self.project, "DESIGN.md"), manifest)
        for preset in ("workbench", "dashboard", "ledger"):
            with self.subTest(preset=preset):
                out = os.path.join(self.project, preset + ".figcraft")
                proc = run_cli(self.project, "sample brief", "-p", preset,
                               "-o", out)
                self.assertEqual(
                    proc.returncode, 0,
                    "preset %r failed:\nSTDOUT:\n%s\nSTDERR:\n%s"
                    % (preset, proc.stdout, proc.stderr))
                self.assertNotIn("Traceback", proc.stderr)
                self.assertTrue(os.path.isfile(out))

    def test_missing_manifest_fails_with_actionable_message(self):
        empty = tempfile.mkdtemp(prefix="empty project ")
        self.addCleanup(shutil.rmtree, empty, True)
        proc = run_cli(empty, "three-page design system",
                       "-p", "three-pages", "-o", "out.figcraft")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("DESIGN.md", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)

    def test_preview_with_page_selector_reports_honestly_without_renderer(self):
        out = os.path.join(self.project, "system.figcraft")
        proc = run_cli(
            self.project, "three-page design system",
            "-p", "three-pages", "-o", out,
            "--preview", "--page-name", "02_Screens",
            env={"FIGCRAFT_APP": os.path.join(self.project, "no-such-app")})
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("Created .figcraft file", proc.stdout)
        self.assertIn("Preview not generated", proc.stdout)
        self.assertNotIn("Preview exported", proc.stdout)
        self.assertFalse(os.path.exists(
            os.path.splitext(out)[0] + "_preview.png"))

    def test_audit_passes_on_canonical_three_page_demo(self):
        out = os.path.join(self.project, "system.figcraft")
        proc = run_cli(self.project, "three-page design system",
                       "-p", "three-pages", "-o", out)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        audit = run_audit(self.project, out)
        self.assertEqual(audit.returncode, 0, audit.stdout + audit.stderr)
        self.assertIn("PASS", audit.stdout)

    def test_invalid_manifest_fails_with_actionable_message(self):
        with open(os.path.join(self.project, "DESIGN.md"),
                  "w", encoding="utf-8") as handle:
            handle.write("{ this is not a manifest }\n")
        proc = run_cli(self.project, "three-page design system",
                       "-p", "three-pages", "-o", "out.figcraft")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("DESIGN.md", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)


if __name__ == "__main__":
    unittest.main()
