"""--preview reports honestly and cleans up its live bridge."""

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import agent_terminal as at  # noqa: E402
import quick_design as qd  # noqa: E402


class FakeTerminal:
    instances = []

    def __init__(self, port=9880):
        self.stopped = False
        self.opened = []
        self.started_with = None
        self.instances.append(self)

    def is_port_listening(self):
        return False

    def start_server(self, file_path=None, wait_ready=True):
        self.started_with = file_path
        self.opened.append(file_path)
        return {"ok": True, "pid": 1}

    def open_file(self, path):
        self.opened.append(path)
        return {"ok": True}

    def stop_server(self):
        self.stopped = True
        return {"ok": True}


class FakeClient:
    instances = []
    fail_connect = False
    payload = None
    exported = []

    def __init__(self, port=9880):
        self.closed = False
        self.instances.append(self)

    def connect(self, timeout=2.0):
        return not self.fail_connect

    def document_inspect(self):
        if FakeClient.payload is not None:
            return FakeClient.payload
        return {"result": {"pages": [{"children": [{"id": 7}]}]}}

    def export_frame(self, node_id, out_path, format="png", scale=1.0):
        FakeClient.exported.append(node_id)
        with open(out_path, "wb") as handle:
            handle.write(b"\x89PNG\r\n\x1a\n")
        return {"ok": True}

    def close(self):
        self.closed = True


def three_page_payload():
    """Inspect payload mirroring the canonical three-page demo."""
    return {"result": {"pages": [
        {"name": "00_Foundations", "children": [{"id": 10}]},
        {"name": "01_Components", "children": [{"id": 20}]},
        {"name": "02_Screens", "children": [{"id": 30}]},
    ]}}


def write_three_page_archive(path):
    """Write a real three-page archive with one frame per page."""
    nodes = {}
    pages = []
    next_id = 1
    for name in ("00_Foundations", "01_Components", "02_Screens"):
        page_id = next_id
        next_id += 1
        frame_id = next_id
        next_id += 1
        pages.append(page_id)
        nodes[str(page_id)] = {
            "id": page_id, "type": "page", "name": name,
            "children": [frame_id],
        }
        nodes[str(frame_id)] = {
            "id": frame_id, "type": "frame", "name": name + "_Board",
            "parent": page_id, "children": [], "width": 1280, "height": 960,
        }
    document = {"name": "three-pages", "pages": pages, "nodes": nodes}
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as out:
        out.writestr("document.json", json.dumps(document))


class ProjectionAwareClient(FakeClient):
    """Emulates the engine faithfully: only pages[0] expands in inspect."""

    def document_inspect(self):
        opened = FakeTerminal.instances[-1].opened[-1]
        with zipfile.ZipFile(opened) as archive:
            document = json.loads(archive.read("document.json"))
        nodes = document.get("nodes", {})
        pages = []
        for index, pid in enumerate(document.get("pages", [])):
            page = nodes.get(str(pid), {})
            children = []
            if index == 0:
                children = [{"id": cid}
                            for cid in page.get("children", [])]
            pages.append({"name": page.get("name"), "children": children})
        return {"result": {"pages": pages}}


class PreviewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        self.fig = os.path.join(self.tmp, "sample.figcraft")
        self.png = os.path.splitext(self.fig)[0] + "_preview.png"
        self.missing_binary = os.path.join(self.tmp, "no-such-figcraft")
        FakeTerminal.instances = []
        FakeClient.instances = []
        FakeClient.fail_connect = False
        FakeClient.payload = None
        FakeClient.exported = []

    def test_missing_binary_reports_no_png_instead_of_claiming_success(self):
        with mock.patch.object(qd, "preview_app_binary",
                               return_value=self.missing_binary), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            result = qd.export_preview(self.fig)
        self.assertFalse(result)
        self.assertIn("Preview not generated", output.getvalue())
        self.assertNotIn("Preview exported", output.getvalue())
        self.assertFalse(os.path.exists(self.png))

    def test_cli_preview_reports_honest_status_without_a_binary(self):
        with mock.patch.object(qd, "preview_app_binary",
                               return_value=self.missing_binary), \
                mock.patch.object(sys, "argv",
                                  ["quick_design.py", "-o", self.fig, "--preview"]), \
                contextlib.redirect_stdout(io.StringIO()) as output, \
                contextlib.redirect_stderr(io.StringIO()):
            qd.main()
        self.assertIn("Preview not generated", output.getvalue())
        self.assertNotIn("Preview exported:", output.getvalue())

    def test_preview_exports_png_and_closes_every_resource(self):
        with mock.patch.object(at, "FigcraftTerminal", FakeTerminal), \
                mock.patch.object(qd, "FigcraftClient", FakeClient), \
                mock.patch.object(qd, "preview_app_binary",
                                  return_value=sys.executable), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            result = qd.export_preview(self.fig)
        self.assertTrue(result)
        self.assertTrue(os.path.exists(self.png))
        self.assertIn("Preview exported", output.getvalue())
        self.assertTrue(FakeTerminal.instances[0].stopped)
        self.assertTrue(FakeClient.instances[0].closed)

    def test_preview_failed_launch_stops_the_spawned_process(self):
        class FailingTerminal(FakeTerminal):
            def start_server(self, file_path=None, wait_ready=True):
                return {"ok": False, "error": "port never responded"}

        with mock.patch.object(at, "FigcraftTerminal", FailingTerminal), \
                mock.patch.object(qd, "preview_app_binary",
                                  return_value=sys.executable), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            result = qd.export_preview(self.fig)
        self.assertFalse(result)
        self.assertIn("port never responded", output.getvalue())
        self.assertTrue(FailingTerminal.instances[0].stopped)
        self.assertFalse(os.path.exists(self.png))

    def test_preview_render_error_still_cleans_up(self):
        FakeClient.fail_connect = True
        with mock.patch.object(at, "FigcraftTerminal", FakeTerminal), \
                mock.patch.object(qd, "FigcraftClient", FakeClient), \
                mock.patch.object(qd, "preview_app_binary",
                                  return_value=sys.executable), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            result = qd.export_preview(self.fig)
        self.assertFalse(result)
        self.assertIn("Preview not generated", output.getvalue())
        self.assertTrue(FakeTerminal.instances[0].stopped)
        self.assertTrue(FakeClient.instances[0].closed)

    def test_page_name_selector_exports_the_requested_screen(self):
        write_three_page_archive(self.fig)
        with mock.patch.object(at, "FigcraftTerminal", FakeTerminal), \
                mock.patch.object(qd, "FigcraftClient", ProjectionAwareClient), \
                mock.patch.object(qd, "preview_app_binary",
                                  return_value=sys.executable), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            result = qd.export_preview(self.fig, page_name="02_Screens")
        # The 02_Screens frame is id 6; the engine only expands pages[0], so
        # the bridge must have opened a single-page projection, not the source.
        self.assertTrue(result, output.getvalue())
        self.assertIn("Preview exported", output.getvalue())
        self.assertEqual(ProjectionAwareClient.exported, [6])
        opened = FakeTerminal.instances[0].opened
        self.assertEqual(len(opened), 1)
        self.assertNotEqual(opened[0], os.path.abspath(self.fig))
        self.assertFalse(os.path.exists(opened[0]))

    def test_default_preview_selects_the_first_page(self):
        write_three_page_archive(self.fig)
        with mock.patch.object(at, "FigcraftTerminal", FakeTerminal), \
                mock.patch.object(qd, "FigcraftClient", ProjectionAwareClient), \
                mock.patch.object(qd, "preview_app_binary",
                                  return_value=sys.executable), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            result = qd.export_preview(self.fig)
        self.assertTrue(result, output.getvalue())
        self.assertEqual(ProjectionAwareClient.exported, [2])
        opened = FakeTerminal.instances[0].opened
        self.assertEqual(opened, [os.path.abspath(self.fig)])

    def test_explicit_first_page_needs_no_projection(self):
        write_three_page_archive(self.fig)
        with mock.patch.object(at, "FigcraftTerminal", FakeTerminal), \
                mock.patch.object(qd, "FigcraftClient", ProjectionAwareClient), \
                mock.patch.object(qd, "preview_app_binary",
                                  return_value=sys.executable), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            result = qd.export_preview(self.fig, page_index=0)
        self.assertTrue(result, output.getvalue())
        self.assertEqual(ProjectionAwareClient.exported, [2])
        self.assertEqual(FakeTerminal.instances[0].opened,
                         [os.path.abspath(self.fig)])

    def test_unknown_page_name_reports_no_png(self):
        write_three_page_archive(self.fig)
        with mock.patch.object(at, "FigcraftTerminal", FakeTerminal), \
                mock.patch.object(qd, "FigcraftClient", ProjectionAwareClient), \
                mock.patch.object(qd, "preview_app_binary",
                                  return_value=sys.executable), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            result = qd.export_preview(self.fig, page_name="No Such Page")
        self.assertFalse(result)
        self.assertIn("Preview not generated", output.getvalue())
        self.assertIn("available pages", output.getvalue())
        self.assertNotIn("Preview exported", output.getvalue())
        self.assertEqual(ProjectionAwareClient.exported, [])
        self.assertFalse(os.path.exists(self.png))


if __name__ == "__main__":
    unittest.main()
