from pathlib import Path

from permitsignal.api import resolve_static_dir


def test_static_assets_resolve_from_container_working_directory(tmp_path: Path, monkeypatch) -> None:
    static = tmp_path / "static"
    static.mkdir()
    (static / "index.html").write_text("dashboard", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("PERMITSIGNAL_STATIC_DIR", raising=False)

    assert resolve_static_dir() == static


def test_configured_static_directory_takes_precedence(tmp_path: Path, monkeypatch) -> None:
    configured = tmp_path / "custom-static"
    configured.mkdir()
    (configured / "index.html").write_text("dashboard", encoding="utf-8")
    monkeypatch.setenv("PERMITSIGNAL_STATIC_DIR", str(configured))

    assert resolve_static_dir() == configured


def test_static_assets_resolve_from_installed_wheel_data_directory(tmp_path: Path, monkeypatch) -> None:
    from permitsignal import api

    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("PERMITSIGNAL_STATIC_DIR", raising=False)
    static = tmp_path / "share" / "permitsignal" / "static"
    static.mkdir(parents=True)
    (static / "index.html").write_text("packaged dashboard", encoding="utf-8")
    monkeypatch.setattr(api.sys, "prefix", str(tmp_path))

    assert resolve_static_dir() == static
