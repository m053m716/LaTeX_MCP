"""``latex-mcp-install`` — register the LaTeX MCP server at user scope.

Upserts a single ``latex`` server entry into the global user configuration for
both clients:

- ``%USERPROFILE%\\.claude.json``       under ``mcpServers``.
- ``%USERPROFILE%\\.codex\\config.toml`` under ``[mcp_servers.latex]``.

Both writers reconcile an existing file in place, replacing any prior ``latex``
entry rather than producing a duplicate. Unrelated servers and settings are
preserved.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import latex_mcp_config as cfg


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="latex-mcp-install",
        description="Register the LaTeX MCP server in the global user Claude and Codex config.",
    )
    parser.add_argument("--python", help="interpreter that launches the server")
    parser.add_argument("--server", help="path to server.py")
    parser.add_argument(
        "--home",
        help="user home directory to write into (default: the current user's home)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="report what would change without writing files",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    home = Path(args.home).expanduser() if args.home else Path.home()
    if not home.is_dir():
        print(f"error: home directory does not exist: {home}", file=sys.stderr)
        return 2

    try:
        python = cfg.resolve_python(args.python)
        server = cfg.resolve_server(args.server)
    except cfg.ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    # User scope is global, so the server's own repository is the natural cwd.
    cwd = cfg.repo_root()

    claude_json = home / ".claude.json"
    codex_toml = home / ".codex" / "config.toml"

    if args.dry_run:
        print(f"home:   {home}")
        print(f"python: {python}")
        print(f"server: {server}")
        print("would reconcile:")
        print(f"  {claude_json}")
        print(f"  {codex_toml}")
        return 0

    try:
        claude_changed = cfg.upsert_json_server(
            claude_json, cfg.claude_entry(python, server, cwd), container_key="mcpServers"
        )
        codex_changed = cfg.upsert_toml_server(
            codex_toml, cfg.codex_entry(python, server, cwd)
        )
    except cfg.ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print("Registered latex MCP server at user scope")
    print(f"  [{'updated' if claude_changed else 'unchanged'}] {claude_json}")
    print(f"  [{'updated' if codex_changed else 'unchanged'}] {codex_toml}")
    print("Reload Claude Code and restart the Codex extension to pick up the change.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
