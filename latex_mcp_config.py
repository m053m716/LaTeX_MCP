"""Shared configuration helpers for the LaTeX MCP registration scripts.

This module resolves the server's stable invocation (interpreter plus
``server.py``) and reconciles that entry into the JSON and TOML files that
Claude Code, OpenAI Codex, and VS Code read. Every writer here upserts a
single ``latex`` server entry: it merges into an existing document and
replaces the prior ``latex`` entry in place rather than appending a duplicate.
"""

from __future__ import annotations

import json
import os
import re
import sys
import tomllib
from pathlib import Path
from typing import Any

SERVER_NAME = "latex"

# Values Codex reads for a local stdio server. They match the documented
# user-level entry in README.md and are reused for the project-local file.
CODEX_STARTUP_TIMEOUT_SEC = 15
CODEX_TOOL_TIMEOUT_SEC = 300


class ConfigError(RuntimeError):
    """A resolvable configuration problem worth reporting to the user."""


def repo_root() -> Path:
    """Directory holding ``server.py`` and this module."""
    return Path(__file__).resolve().parent


def resolve_server(server: str | None = None) -> Path:
    """Locate ``server.py``.

    Prefers an explicit path, then the copy beside this module (the installed
    or source tree). The result must be an existing file.
    """
    if server:
        candidate = Path(server).expanduser()
    else:
        candidate = repo_root() / "server.py"
    try:
        resolved = candidate.resolve(strict=True)
    except OSError as exc:
        raise ConfigError(f"server.py not found: {exc}") from exc
    if not resolved.is_file():
        raise ConfigError(f"server.py is not a file: {resolved}")
    return resolved


def resolve_python(python: str | None = None) -> Path:
    """Locate the interpreter that should launch the server.

    Prefers an explicit path, then this repository's ``.venv`` (the intended
    isolated environment), then the interpreter currently running. The result
    must be an existing file so the generated config is directly usable.
    """
    candidates: list[Path] = []
    if python:
        candidates.append(Path(python).expanduser())
    else:
        # A virtual environment uses Scripts/python.exe on Windows and
        # bin/python on POSIX (including macOS). Keep both fallbacks so a
        # copied configuration remains diagnosable if it is run elsewhere.
        venv_root = repo_root() / ".venv"
        if os.name == "nt":
            candidates.append(venv_root / "Scripts" / "python.exe")
            candidates.append(venv_root / "bin" / "python")
        else:
            candidates.append(venv_root / "bin" / "python")
            candidates.append(venv_root / "Scripts" / "python.exe")
        candidates.append(Path(sys.executable))
    for candidate in candidates:
        try:
            resolved = candidate.resolve(strict=True)
        except OSError:
            continue
        if resolved.is_file():
            return resolved
    raise ConfigError(
        "could not resolve a Python interpreter; pass --python with the path "
        "to this repository's .venv interpreter (bin/python on macOS, "
        "Scripts\\python.exe on Windows)"
    )


def claude_entry(python: Path, server: Path, cwd: Path) -> dict[str, Any]:
    """Claude Code ``mcpServers.latex`` entry (used for both scopes)."""
    return {
        "type": "stdio",
        "command": str(python),
        "args": [str(server)],
        "cwd": str(cwd),
    }


def vscode_entry(python: Path, server: Path, cwd: Path) -> dict[str, Any]:
    """VS Code ``servers.latex`` entry for ``.vscode/mcp.json``."""
    return {
        "type": "stdio",
        "command": str(python),
        "args": [str(server)],
        "cwd": str(cwd),
    }


def codex_entry(python: Path, server: Path, cwd: Path) -> dict[str, Any]:
    """Codex ``mcp_servers.latex`` table."""
    return {
        "command": str(python),
        "args": [str(server)],
        "cwd": str(cwd),
        "startup_timeout_sec": CODEX_STARTUP_TIMEOUT_SEC,
        "tool_timeout_sec": CODEX_TOOL_TIMEOUT_SEC,
        "enabled": True,
    }


# --- JSON upsert -----------------------------------------------------------


def _load_json_object(path: Path) -> dict[str, Any]:
    """Load a JSON object, tolerating a missing or empty file."""
    if not path.is_file():
        return {}
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        return {}
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ConfigError(f"{path} is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"{path} does not contain a JSON object")
    return data


def upsert_json_server(
    path: Path, entry: dict[str, Any], *, container_key: str
) -> bool:
    """Merge ``entry`` under ``container_key -> latex`` in a JSON file.

    Returns True if the file changed. The rest of the document is preserved.
    """
    data = _load_json_object(path)
    container = data.get(container_key)
    if not isinstance(container, dict):
        container = {}
    changed = container.get(SERVER_NAME) != entry
    container[SERVER_NAME] = entry
    data[container_key] = container
    if not changed and path.is_file():
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return True


# --- TOML upsert -----------------------------------------------------------


def _toml_escape(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _toml_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, str):
        return _toml_escape(value)
    if isinstance(value, list):
        items = ", ".join(_toml_value(item) for item in value)
        return f"[{items}]"
    raise ConfigError(f"unsupported TOML value type: {type(value)!r}")


def _dump_toml(data: dict[str, Any]) -> str:
    """Serialize a nested dict to TOML.

    Handles the shapes these configs use: top-level scalars/arrays and nested
    tables (including dotted tables such as ``mcp_servers.latex``). Comments
    in the source file are not preserved; the document is otherwise rebuilt
    faithfully.
    """
    lines: list[str] = []

    def scalars_first(items: dict[str, Any]) -> tuple[list, list]:
        scalar = [(k, v) for k, v in items.items() if not isinstance(v, dict)]
        table = [(k, v) for k, v in items.items() if isinstance(v, dict)]
        return scalar, table

    def emit_table(prefix: str, table: dict[str, Any]) -> None:
        scalar, subtables = scalars_first(table)
        # Emit a header only when the table carries scalar keys of its own, or
        # is an empty leaf table. A pure super-table (subtables only) is fully
        # expressed by its children's dotted headers, so skip its header.
        if prefix and (scalar or not subtables):
            if lines and lines[-1] != "":
                lines.append("")
            lines.append(f"[{prefix}]")
        for key, value in scalar:
            lines.append(f"{key} = {_toml_value(value)}")
        for key, value in subtables:
            child = f"{prefix}.{key}" if prefix else key
            emit_table(child, value)

    emit_table("", data)
    text = "\n".join(lines).strip("\n")
    return text + "\n" if text else ""


def _toml_server_block(entry: dict[str, Any]) -> str:
    """Render the managed LaTeX server table for text-preserving updates."""
    lines = [
        "[mcp_servers.latex]",
        f"command = {_toml_value(entry['command'])}",
        f"args = {_toml_value(entry['args'])}",
        f"cwd = {_toml_value(entry['cwd'])}",
        f"startup_timeout_sec = {_toml_value(entry['startup_timeout_sec'])}",
        f"tool_timeout_sec = {_toml_value(entry['tool_timeout_sec'])}",
        f"enabled = {_toml_value(entry['enabled'])}",
    ]
    return "\n".join(lines) + "\n"


def _strip_toml_table(text: str, header: str) -> str:
    """Remove one table while preserving all other source text."""
    pattern = re.compile(
        r"(?m)^\[" + re.escape(header) + r"\][^\n]*\n"
        r"(?:(?!^\[).*(?:\n|$))*"
    )
    return pattern.sub("", text)


def _upsert_legacy_toml(path: Path, original: str, entry: dict[str, Any]) -> bool:
    """Upsert into a Codex file containing a legacy multiline inline table."""
    remainder = _strip_toml_table(original, "mcp_servers.latex").rstrip()
    block = _toml_server_block(entry)
    rendered = remainder + "\n\n" + block if remainder else block
    if original == rendered:
        return False
    print(
        f"warning: {path} uses a legacy multiline TOML inline table; preserving it "
        "and adding [mcp_servers.latex]",
        file=sys.stderr,
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(rendered, encoding="utf-8")
    return True


def upsert_toml_server(path: Path, entry: dict[str, Any]) -> bool:
    """Merge ``entry`` under ``[mcp_servers.latex]`` in a TOML file.

    Returns True if the file changed. Existing unrelated tables and keys are
    preserved; only the ``latex`` server table is replaced.
    """
    original = path.read_text(encoding="utf-8") if path.is_file() else ""
    if path.is_file():
        try:
            data = tomllib.loads(original)
        except tomllib.TOMLDecodeError as exc:
            if re.search(r"=\s*\{\s*\n", original):
                return _upsert_legacy_toml(path, original, entry)
            raise ConfigError(f"{path} is not valid TOML: {exc}") from exc
        except UnicodeDecodeError as exc:
            raise ConfigError(f"{path} is not valid UTF-8: {exc}") from exc
    else:
        data = {}
    servers = data.get("mcp_servers")
    if not isinstance(servers, dict):
        servers = {}
    changed = servers.get(SERVER_NAME) != entry
    servers[SERVER_NAME] = entry
    data["mcp_servers"] = servers
    if not changed and path.is_file():
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_dump_toml(data), encoding="utf-8")
    return True


# --- line-oriented text upsert (.gitignore) --------------------------------


def upsert_gitignore(path: Path, patterns: list[str]) -> bool:
    """Ensure each pattern appears once in a ``.gitignore``.

    Returns True if the file changed. Existing lines are left untouched;
    missing patterns are appended under a labeled section.
    """
    existing_lines: list[str] = []
    if path.is_file():
        existing_lines = path.read_text(encoding="utf-8").splitlines()
    present = {line.strip() for line in existing_lines}
    missing = [pattern for pattern in patterns if pattern not in present]
    if not missing:
        return False
    block: list[str] = list(existing_lines)
    if block and block[-1].strip():
        block.append("")
    block.append("# LaTeX MCP local machine-specific configuration")
    block.extend(missing)
    path.write_text("\n".join(block) + "\n", encoding="utf-8")
    return True
