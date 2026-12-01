import os
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from flask import Flask

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = REPO_ROOT / "backend"
for p in (str(BACKEND_DIR), str(REPO_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)


@pytest.fixture()
def file_client(tmp_path, monkeypatch):
    import importlib.util
    import types

    resp_spec = importlib.util.spec_from_file_location(
        "utils.response", BACKEND_DIR / "utils" / "response.py"
    )
    resp_mod = importlib.util.module_from_spec(resp_spec)
    resp_spec.loader.exec_module(resp_mod)

    path_spec = importlib.util.spec_from_file_location(
        "utils.path_utils", BACKEND_DIR / "utils" / "path_utils.py"
    )
    path_mod = importlib.util.module_from_spec(path_spec)
    path_spec.loader.exec_module(path_mod)

    utils_stub = types.ModuleType("utils")
    utils_stub.__path__ = [str(BACKEND_DIR / "utils")]
    utils_stub.error_response = resp_mod.error_response
    utils_stub.not_found = resp_mod.not_found
    monkeypatch.setitem(sys.modules, "utils", utils_stub)
    monkeypatch.setitem(sys.modules, "utils.response", resp_mod)
    monkeypatch.setitem(sys.modules, "utils.path_utils", path_mod)

    spec = importlib.util.spec_from_file_location(
        "file_controller",
        BACKEND_DIR / "controllers" / "file_controller.py",
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    file_bp = mod.file_bp

    upload_root = tmp_path / "uploads"
    (upload_root / "proj1" / "exports").mkdir(parents=True)
    (upload_root / "proj1" / "exports" / "deck.pptx").write_bytes(b"pptx-ok")
    (upload_root / "secret_outside.txt").write_text("secret", encoding="utf-8")

    (upload_root / "mineru_files" / "abc").mkdir(parents=True)
    (upload_root / "mineru_files" / "abc" / "note.md").write_text("ok-md", encoding="utf-8")
    (upload_root / "mineru_files" / "abc_sibling").mkdir(parents=True)
    (upload_root / "mineru_files" / "abc_sibling" / "leak.md").write_text(
        "sibling-secret", encoding="utf-8"
    )

    app = Flask(__name__)
    app.config["TESTING"] = True
    app.config["UPLOAD_FOLDER"] = str(upload_root)
    app.register_blueprint(file_bp)
    with app.test_client() as client:
        yield client


def test_file_controller_blocks_sibling_prefix_and_segment_traversal(file_client):
    # Valid project file works
    ok = file_client.get("/files/proj1/exports/deck.pptx")
    assert ok.status_code == 200
    assert ok.data == b"pptx-ok"

    # Valid mineru file works
    ok_mineru = file_client.get("/files/mineru/abc/note.md")
    assert ok_mineru.status_code == 200
    assert ok_mineru.data == b"ok-md"

    # Sibling directory prefix bypass (abc -> ../abc_sibling/leak.md) must be blocked with 403
    sibling = file_client.get("/files/mineru/abc/../abc_sibling/leak.md")
    assert sibling.status_code == 403

    # Segment traversal in extract_id / template_id / project_id
    assert file_client.get("/files/mineru/../proj1/exports/deck.pptx").status_code in (403, 404)
    assert file_client.get("/files/user-templates/../secret_outside.txt").status_code in (403, 404)


def test_create_fallback_svg_escapes_xml_special_characters():
    import web_app

    svg = web_app.create_fallback_svg(
        page_info={
            "title": 'R&D <Strategy> & "Growth"',
            "brief": "Cost < $100 & ROI > 20% <script>alert(1)</script>",
        },
        canvas={"width": 1280, "height": 720},
        colors={"background": '#fff" onload="alert(1)', "primary": "#2563EB", "text_dark": "#111"},
        typography={"title_size": 36, "body_size": 18},
    )
    # Must parse as valid XML and contain no <script> child element
    root = ET.fromstring(svg)
    assert all("script" not in el.tag.lower() for el in root.iter())
