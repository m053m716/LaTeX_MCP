"""``latex-mcp-vscode`` — generate project-local MCP configuration.

Writes the artifacts a single VS Code repository needs to use the local
``latex`` MCP server:

- ``.mcp.json``            Claude Code project scope.
- ``.codex/config.toml``   Codex project-local scope.
- ``.vscode/mcp.json``     Native VS Code MCP client.
- ``.gitignore``           Ignore the machine-specific local config.
- ``AGENTS.md``            Agent usage guidance and preferred style.
- ``LATEX_MCP.md``         Human note describing what was generated.

Every writer upserts a single ``latex`` entry, reconciling an existing file in
place rather than producing a duplicate.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import latex_mcp_config as cfg
import latex_mcp_docs as docs


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="latex-mcp-vscode",
        description="Generate project-local LaTeX MCP configuration for a VS Code repository.",
    )
    parser.add_argument(
        "dir",
        nargs="?",
        default=".",
        help="target repository directory (default: current directory)",
    )
    parser.add_argument(
        "--dir",
        dest="dir_opt",
        help="target repository directory (overrides the positional argument)",
    )
    parser.add_argument("--python", help="interpreter that launches the server")
    parser.add_argument("--server", help="path to server.py")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="report what would change without writing files",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    target_raw = args.dir_opt or args.dir
    try:
        target = Path(target_raw).expanduser().resolve(strict=True)
    except OSError as exc:
        print(f"error: target directory does not exist: {exc}", file=sys.stderr)
        return 2
    if not target.is_dir():
        print(f"error: not a directory: {target}", file=sys.stderr)
        return 2

    try:
        python = cfg.resolve_python(args.python)
        server = cfg.resolve_server(args.server)
    except cfg.ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    # The server accepts an explicit project_dir per call, so cwd is a helpful
    # default rather than a constraint. Point it at the target repository.
    cwd = target

    mcp_json = target / ".mcp.json"
    codex_toml = target / ".codex" / "config.toml"
    vscode_json = target / ".vscode" / "mcp.json"
    gitignore = target / ".gitignore"
    agents_md = target / "AGENTS.md"
    note_md = target / "LATEX_MCP.md"

    actions: list[tuple[Path, bool]] = []

    if args.dry_run:
        planned = [mcp_json, codex_toml, vscode_json, gitignore, agents_md, note_md]
        print(f"target: {target}")
        print(f"python: {python}")
        print(f"server: {server}")
        print("would reconcile:")
        for path in planned:
            print(f"  {path.relative_to(target)}")
        return 0

    actions.append(
        (
            mcp_json,
            cfg.upsert_json_server(
                mcp_json, cfg.claude_entry(python, server, cwd), container_key="mcpServers"
            ),
        )
    )
    actions.append(
        (codex_toml, cfg.upsert_toml_server(codex_toml, cfg.codex_entry(python, server, cwd)))
    )
    actions.append(
        (
            vscode_json,
            cfg.upsert_json_server(
                vscode_json, cfg.vscode_entry(python, server, cwd), container_key="servers"
            ),
        )
    )
    actions.append(
        (
            gitignore,
            cfg.upsert_gitignore(gitignore, [".codex/", ".vscode/mcp.json", "LATEX_MCP.md"]),
        )
    )

    existing_agents = agents_md.read_text(encoding="utf-8") if agents_md.is_file() else None
    new_agents = docs.upsert_agents_md(existing_agents)
    agents_changed = new_agents != (existing_agents or "")
    if agents_changed:
        agents_md.write_text(new_agents, encoding="utf-8")
    actions.append((agents_md, agents_changed))

    artifacts = [".mcp.json", ".codex/config.toml", ".vscode/mcp.json", "AGENTS.md"]
    note = docs.registration_note(
        python=str(python), server=str(server), cwd=str(cwd), artifacts=artifacts
    )
    note_changed = (not note_md.is_file()) or note_md.read_text(encoding="utf-8") != note
    if note_changed:
        note_md.write_text(note, encoding="utf-8")
    actions.append((note_md, note_changed))

    print(f"Configured latex MCP server for {target}")
    for path, changed in actions:
        state = "updated" if changed else "unchanged"
        print(f"  [{state}] {path.relative_to(target)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
