from __future__ import annotations

import json
import tomllib
from pathlib import Path

import pytest

import latex_mcp_config as cfg
import latex_mcp_docs as docs
import latex_mcp_install
import latex_mcp_vscode


PY = Path("C:/python/python.exe")
SRV = Path("D:/repo/server.py")
CWD = Path("D:/repo")


# --- JSON upsert -----------------------------------------------------------


def test_json_upsert_preserves_siblings_and_replaces_latex(tmp_path: Path) -> None:
    path = tmp_path / ".mcp.json"
    path.write_text(
        json.dumps(
            {
                "mcpServers": {
                    "graphviz": {"command": "gv"},
                    "latex": {"command": "OLD"},
                },
                "top": True,
            }
        ),
        encoding="utf-8",
    )
    entry = cfg.claude_entry(PY, SRV, CWD)
    assert cfg.upsert_json_server(path, entry, container_key="mcpServers") is True
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["top"] is True
    assert data["mcpServers"]["graphviz"] == {"command": "gv"}
    assert data["mcpServers"]["latex"] == entry


def test_json_upsert_is_idempotent(tmp_path: Path) -> None:
    path = tmp_path / ".mcp.json"
    entry = cfg.claude_entry(PY, SRV, CWD)
    assert cfg.upsert_json_server(path, entry, container_key="mcpServers") is True
    assert cfg.upsert_json_server(path, entry, container_key="mcpServers") is False


def test_json_upsert_rejects_invalid_json(tmp_path: Path) -> None:
    path = tmp_path / ".mcp.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(cfg.ConfigError):
        cfg.upsert_json_server(path, cfg.claude_entry(PY, SRV, CWD), container_key="mcpServers")


# --- TOML upsert -----------------------------------------------------------


def test_toml_upsert_preserves_scalars_and_siblings(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_text(
        'model = "gpt-5"\n\n[mcp_servers.graphviz]\ncommand = "gv"\nenabled = true\n',
        encoding="utf-8",
    )
    entry = cfg.codex_entry(PY, SRV, CWD)
    assert cfg.upsert_toml_server(path, entry) is True
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    assert data["model"] == "gpt-5"
    assert data["mcp_servers"]["graphviz"]["command"] == "gv"
    assert data["mcp_servers"]["latex"] == entry


def test_toml_upsert_is_idempotent(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    entry = cfg.codex_entry(PY, SRV, CWD)
    assert cfg.upsert_toml_server(path, entry) is True
    assert cfg.upsert_toml_server(path, entry) is False


def test_toml_upsert_preserves_legacy_multiline_inline_table(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_text(
        '[mcp_servers.mudra]\n'
        'url = "https://mcp.example/mcp"\n'
        'env_http_headers = {\n'
        '  "X-Client" = "client"\n'
        '  "X-Secret" = "secret"\n'
        '}\n',
        encoding="utf-8",
    )

    entry = cfg.codex_entry(PY, SRV, CWD)
    assert cfg.upsert_toml_server(path, entry) is True
    text = path.read_text(encoding="utf-8")
    assert 'env_http_headers = {\n' in text
    assert "[mcp_servers.latex]" in text
    assert cfg.upsert_toml_server(path, entry) is False


def test_toml_output_has_no_empty_supertable_header(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    cfg.upsert_toml_server(path, cfg.codex_entry(PY, SRV, CWD))
    text = path.read_text(encoding="utf-8")
    assert "[mcp_servers]\n" not in text
    assert "[mcp_servers.latex]" in text


def test_toml_upsert_rejects_invalid_toml(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_text("this = = broken", encoding="utf-8")
    with pytest.raises(cfg.ConfigError):
        cfg.upsert_toml_server(path, cfg.codex_entry(PY, SRV, CWD))


# --- gitignore upsert ------------------------------------------------------


def test_gitignore_upsert_appends_missing_only(tmp_path: Path) -> None:
    path = tmp_path / ".gitignore"
    path.write_text(".venv/\n.codex/\n", encoding="utf-8")
    assert cfg.upsert_gitignore(path, [".codex/", ".vscode/mcp.json"]) is True
    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines.count(".codex/") == 1
    assert ".vscode/mcp.json" in lines
    assert cfg.upsert_gitignore(path, [".codex/", ".vscode/mcp.json"]) is False


# --- AGENTS.md upsert ------------------------------------------------------


def test_agents_upsert_creates_when_absent() -> None:
    out = docs.upsert_agents_md(None)
    assert docs.AGENTS_SECTION_MARKER in out
    assert "latex://templates/ieeetran-journal-preamble.tex" in out


def test_agents_upsert_replaces_block_in_place() -> None:
    existing = (
        "# Mine\n\nkeep me\n\n"
        f"{docs.AGENTS_SECTION_MARKER}\nSTALE\n{docs.AGENTS_SECTION_END}\n\ntrailer\n"
    )
    out = docs.upsert_agents_md(existing)
    assert out.count(docs.AGENTS_SECTION_MARKER) == 1
    assert "STALE" not in out
    assert "keep me" in out
    assert "trailer" in out


# --- end-to-end script runs ------------------------------------------------


def test_vscode_script_writes_all_artifacts(tmp_path: Path) -> None:
    rc = latex_mcp_vscode.main([str(tmp_path)])
    assert rc == 0
    for name in (".mcp.json", ".codex/config.toml", ".vscode/mcp.json", ".gitignore", "AGENTS.md", "LATEX_MCP.md"):
        assert (tmp_path / name).is_file(), name
    servers = json.loads((tmp_path / ".mcp.json").read_text(encoding="utf-8"))
    assert "latex" in servers["mcpServers"]


def test_install_script_writes_user_config(tmp_path: Path) -> None:
    rc = latex_mcp_install.main(["--home", str(tmp_path)])
    assert rc == 0
    claude = json.loads((tmp_path / ".claude.json").read_text(encoding="utf-8"))
    assert "latex" in claude["mcpServers"]
    codex = tomllib.loads((tmp_path / ".codex" / "config.toml").read_text(encoding="utf-8"))
    assert "latex" in codex["mcp_servers"]


def test_scripts_error_on_missing_target(tmp_path: Path) -> None:
    assert latex_mcp_vscode.main([str(tmp_path / "nope")]) == 2
