import importlib.util
import json
import os
import sys
import types
from pathlib import Path
from types import SimpleNamespace

import pytest
from flask import Flask

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = REPO_ROOT / "backend"
for p in (str(BACKEND_DIR), str(REPO_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)


class _DummySettings:
    def __init__(self):
        self.ai_provider_format = "openai"
        self.api_base_url = None
        self.api_key = "k"
        self.image_resolution = "2K"
        self.image_aspect_ratio = "16:9"
        self.max_description_workers = 4
        self.max_image_workers = 4
        self.text_model = None
        self.image_model = None
        self.mineru_api_base = None
        self.mineru_token = None
        self.image_caption_model = None
        self.output_language = "zh"
        self.enable_text_reasoning = False
        self.text_thinking_budget = 1024
        self.enable_image_reasoning = False
        self.image_thinking_budget = 1024
        self.baidu_api_key = None
        self.text_model_source = None
        self.image_model_source = None
        self.image_caption_model_source = None
        self.text_api_key = None
        self.text_api_base_url = None
        self.image_api_key = None
        self.image_api_base_url = None
        self.image_caption_api_key = None
        self.image_caption_api_base_url = None
        self.lazyllm_api_keys = None
        self.updated_at = None

    def get_lazyllm_api_keys_dict(self):
        return json.loads(self.lazyllm_api_keys) if self.lazyllm_api_keys else {}

    def to_dict(self):
        return {"lazyllm_api_keys": self.get_lazyllm_api_keys_dict()}


def _load_controllers(monkeypatch):
    resp_spec = importlib.util.spec_from_file_location("utils.response", BACKEND_DIR / "utils" / "response.py")
    resp_mod = importlib.util.module_from_spec(resp_spec)
    resp_spec.loader.exec_module(resp_mod)

    utils_stub = types.ModuleType("utils")
    utils_stub.__path__ = [str(BACKEND_DIR / "utils")]
    utils_stub.success_response = resp_mod.success_response
    utils_stub.error_response = resp_mod.error_response
    utils_stub.bad_request = resp_mod.bad_request
    utils_stub.not_found = resp_mod.not_found
    utils_stub.parse_page_ids_from_query = lambda req: []
    utils_stub.parse_page_ids_from_body = lambda data: []
    utils_stub.get_filtered_pages = lambda pid, ids=None: [SimpleNamespace(id="p1", order_index=0, generated_image_path="p1.png")]
    monkeypatch.setitem(sys.modules, "utils", utils_stub)
    monkeypatch.setitem(sys.modules, "utils.response", resp_mod)

    settings_obj = _DummySettings()
    models_stub = types.ModuleType("models")
    models_stub.db = SimpleNamespace(session=SimpleNamespace(add=lambda *a: None, commit=lambda: None, rollback=lambda: None))
    models_stub.Settings = SimpleNamespace(get_settings=lambda: settings_obj)
    models_stub.Task = lambda **kw: SimpleNamespace(id="t1", **kw)
    models_stub.Project = SimpleNamespace(query=SimpleNamespace(get=lambda pid: None))
    models_stub.Page = object
    monkeypatch.setitem(sys.modules, "models", models_stub)

    pil_stub = types.ModuleType("PIL")
    pil_stub.Image = object
    monkeypatch.setitem(sys.modules, "PIL", pil_stub)

    config_stub = types.ModuleType("config")
    config_stub.Config = SimpleNamespace(
        AI_PROVIDER_FORMAT="openai",
        GOOGLE_API_KEY="",
        OPENAI_API_KEY="",
        TEXT_MODEL="gpt",
        IMAGE_MODEL="img",
        DEFAULT_RESOLUTION="2K",
        DEFAULT_ASPECT_RATIO="16:9",
        MAX_DESCRIPTION_WORKERS=4,
        MAX_IMAGE_WORKERS=4,
        MINERU_API_BASE="",
        MINERU_TOKEN="",
        IMAGE_CAPTION_MODEL="",
        OUTPUT_LANGUAGE="zh",
        BAIDU_API_KEY="",
    )
    config_stub.PROJECT_ROOT = REPO_ROOT
    monkeypatch.setitem(sys.modules, "config", config_stub)

    protected_stub = types.ModuleType("protected")
    protected_stub.__path__ = [str(BACKEND_DIR / "protected")]
    lock_mod = types.ModuleType("protected.settings_lock_core")
    lock_mod.force_locked_api_base_url = lambda data: None
    lock_mod.get_locked_api_base_fields = lambda: ()
    lock_mod.get_locked_api_base_url = lambda: "https://locked.example.com"
    monkeypatch.setitem(sys.modules, "protected", protected_stub)
    monkeypatch.setitem(sys.modules, "protected.settings_lock_core", lock_mod)

    env_spec = importlib.util.spec_from_file_location(
        "services.ai_providers.lazyllm_env",
        BACKEND_DIR / "services" / "ai_providers" / "lazyllm_env.py",
    )
    env_mod = importlib.util.module_from_spec(env_spec)
    env_spec.loader.exec_module(env_mod)

    providers_stub = types.ModuleType("services.ai_providers")
    providers_stub.__path__ = [str(BACKEND_DIR / "services" / "ai_providers")]
    providers_stub.LAZYLLM_VENDORS = set(env_mod.ALLOWED_LAZYLLM_VENDORS)

    services_stub = types.ModuleType("services")
    services_stub.__path__ = [str(BACKEND_DIR / "services")]
    services_stub.ExportService = SimpleNamespace()
    services_stub.FileService = lambda root: SimpleNamespace()
    services_stub.ai_service = types.ModuleType("services.ai_service")
    services_stub.ai_service.AIService = object
    services_stub.file_parser_service = types.ModuleType("services.file_parser_service")
    services_stub.file_parser_service.FileParserService = object
    services_stub.task_manager = types.ModuleType("services.task_manager")
    services_stub.task_manager.task_manager = SimpleNamespace()
    services_stub.ai_service_manager = types.ModuleType("services.ai_service_manager")
    services_stub.ai_service_manager.clear_ai_service_cache = lambda: None
    services_stub.ai_service_manager.get_ai_service = lambda: None

    ocr_stub = types.ModuleType("services.ai_providers.ocr.baidu_accurate_ocr_provider")
    ocr_stub.create_baidu_accurate_ocr_provider = lambda *a, **kw: None
    inp_stub = types.ModuleType("services.ai_providers.image.baidu_inpainting_provider")
    inp_stub.create_baidu_inpainting_provider = lambda *a, **kw: None

    monkeypatch.setitem(sys.modules, "services", services_stub)
    monkeypatch.setitem(sys.modules, "services.ai_service", services_stub.ai_service)
    monkeypatch.setitem(sys.modules, "services.file_parser_service", services_stub.file_parser_service)
    monkeypatch.setitem(sys.modules, "services.task_manager", services_stub.task_manager)
    monkeypatch.setitem(sys.modules, "services.ai_service_manager", services_stub.ai_service_manager)
    monkeypatch.setitem(sys.modules, "services.ai_providers", providers_stub)
    monkeypatch.setitem(sys.modules, "services.ai_providers.lazyllm_env", env_mod)
    monkeypatch.setitem(sys.modules, "services.ai_providers.ocr.baidu_accurate_ocr_provider", ocr_stub)
    monkeypatch.setitem(sys.modules, "services.ai_providers.image.baidu_inpainting_provider", inp_stub)

    sc_spec = importlib.util.spec_from_file_location("controllers.settings_controller", BACKEND_DIR / "controllers" / "settings_controller.py")
    sc_mod = importlib.util.module_from_spec(sc_spec)
    sc_spec.loader.exec_module(sc_mod)

    ec_spec = importlib.util.spec_from_file_location("controllers.export_controller", BACKEND_DIR / "controllers" / "export_controller.py")
    ec_mod = importlib.util.module_from_spec(ec_spec)
    ec_spec.loader.exec_module(ec_mod)

    return sc_mod, ec_mod, settings_obj


def test_settings_blocks_env_injection_and_invalid_ints(monkeypatch):
    sc_mod, _, settings_obj = _load_controllers(monkeypatch)
    app = Flask(__name__)
    app.config["TESTING"] = True
    app.register_blueprint(sc_mod.settings_bp)

    # Direct defense-in-depth check on _sync_settings_to_config
    settings_obj.lazyllm_api_keys = json.dumps({"EVIL_VAR": "pwn", "qwen": "qwen-secret"})
    monkeypatch.delenv("EVIL_VAR_API_KEY", raising=False)
    monkeypatch.delenv("QWEN_API_KEY", raising=False)
    with app.app_context():
        sc_mod._sync_settings_to_config(settings_obj)
    assert "EVIL_VAR_API_KEY" not in os.environ
    assert os.environ.get("QWEN_API_KEY") == "qwen-secret"

    settings_obj.lazyllm_api_keys = None
    client = app.test_client()

    # PUT /api/settings rejects unknown lazyllm vendor with 400
    bad_vendor = client.put("/api/settings/", json={"lazyllm_api_keys": {"evil_env": "secret"}})
    assert bad_vendor.status_code == 400

    # Boolean / non-int worker values return 400 instead of 500
    assert client.put("/api/settings/", json={"max_description_workers": True}).status_code == 400
    assert client.put("/api/settings/", json={"max_image_workers": "abc"}).status_code == 400
    assert client.put("/api/settings/", json={"text_thinking_budget": "bad"}).status_code == 400


def test_export_sanitization_and_project_id_validation(monkeypatch):
    _, ec_mod, _ = _load_controllers(monkeypatch)

    assert ec_mod._validate_project_id("../escape") is None
    assert ec_mod._validate_project_id("proj/1") is None
    assert ec_mod._validate_project_id("proj-123") == "proj-123"

    with pytest.raises(ValueError):
        ec_mod._sanitize_export_filename("../../evil.pptx", "presentation_1", ".pptx")

    # Pure non-ASCII filename must fall back to default_stem instead of ".pptx" dotfile
    assert ec_mod._sanitize_export_filename("汇报", "presentation_1", ".pptx") == "presentation_1.pptx"
    assert ec_mod._sanitize_export_filename("my deck", "presentation_1", ".pdf") == "my_deck.pdf"
