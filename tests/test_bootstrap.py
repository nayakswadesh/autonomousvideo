import importlib.util
from pathlib import Path


def bootstrap_module():
    path = Path(__file__).resolve().parents[1] / "bootstrap.py"
    spec = importlib.util.spec_from_file_location("studio_bootstrap", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_setup_preserves_existing_operator_configuration(tmp_path):
    bootstrap = bootstrap_module()
    (tmp_path / ".env.example").write_text("OPENAI_API_KEY=\n", encoding="utf-8")
    existing = "OPENAI_API_KEY=private-local-value\n"
    (tmp_path / ".env").write_text(existing, encoding="utf-8")
    bootstrap.initialize_files(tmp_path)
    assert (tmp_path / ".env").read_text(encoding="utf-8") == existing
    assert all((tmp_path / path).is_dir() for path in ("music/inbox", "secrets", "projects/live"))


def test_fresh_setup_copies_template_and_can_be_repeated(tmp_path):
    bootstrap = bootstrap_module()
    example = "OPENAI_API_KEY=\nGEMINI_API_KEY=\n"
    (tmp_path / ".env.example").write_text(example, encoding="utf-8")
    bootstrap.initialize_files(tmp_path)
    bootstrap.initialize_files(tmp_path)
    assert (tmp_path / ".env").read_text(encoding="utf-8") == example
