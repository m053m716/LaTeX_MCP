from __future__ import annotations

import struct
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CANONICAL = ROOT / "skills" / "latex-mcp" / "SKILL.md"


def test_agent_skill_mirrors_match_canonical() -> None:
    source = CANONICAL.read_text(encoding="utf-8")
    for mirror in (
        ROOT / ".agents" / "skills" / "latex-mcp" / "SKILL.md",
        ROOT / ".claude" / "skills" / "latex-mcp" / "SKILL.md",
    ):
        assert mirror.is_file()
        assert mirror.read_text(encoding="utf-8") == source


def test_skill_metadata_and_assets_are_packaged() -> None:
    openai = ROOT / "skills" / "latex-mcp" / "agents" / "openai.yaml"
    assert openai.is_file()
    metadata = openai.read_text(encoding="utf-8")
    assert 'value: "latex"' in metadata
    assert 'icon_small: "./assets/latex-mcp-96.png"' in metadata
    assert 'icon_large: "./assets/latex-mcp.png"' in metadata

    for path, size in (
        (ROOT / "skills" / "latex-mcp" / "assets" / "latex-mcp.png", 512),
        (ROOT / "skills" / "latex-mcp" / "assets" / "latex-mcp-96.png", 96),
    ):
        payload = path.read_bytes()
        assert payload[:8] == b"\x89PNG\r\n\x1a\n"
        assert struct.unpack(">II", payload[16:24]) == (size, size)


def test_fastmcp_advertises_latex_icon() -> None:
    from mcp.server.fastmcp import FastMCP

    from server import _mcp_icons, mcp

    assert isinstance(mcp, FastMCP)
    icons = _mcp_icons()
    assert len(icons) == 1
    assert icons[0].mimeType == "image/png"
    assert icons[0].sizes == ["96x96"]
    assert icons[0].src.startswith("data:image/png;base64,")
