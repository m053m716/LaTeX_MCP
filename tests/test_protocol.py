from __future__ import annotations

import json
import sys
from subprocess import PIPE, Popen
from pathlib import Path

import server


ROOT = Path(__file__).parents[1]


def test_stdio_initialize_list_and_call() -> None:
    messages = [
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "pytest", "version": "1"},
            },
        },
        {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        {"jsonrpc": "2.0", "id": 3, "method": "resources/list", "params": {}},
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "resources/read",
            "params": {"uri": "latex://templates/ieeetran-journal-preamble.tex"},
        },
        {
            "jsonrpc": "2.0",
            "id": 5,
            "method": "tools/call",
            "params": {"name": "latex_environment", "arguments": {}},
        },
    ]
    process = Popen(
        [sys.executable, str(ROOT / "server.py")],
        cwd=ROOT,
        stdin=PIPE,
        stdout=PIPE,
        stderr=PIPE,
        text=True,
        encoding="utf-8",
        errors="strict",
        shell=False,
    )
    assert process.stdin is not None
    assert process.stdout is not None
    assert process.stderr is not None
    responses = {}
    try:
        for message in messages:
            process.stdin.write(json.dumps(message) + "\n")
            process.stdin.flush()
            if "id" in message:
                response = json.loads(process.stdout.readline())
                responses[response["id"]] = response
        process.stdin.close()
        return_code = process.wait(timeout=30)
        stderr = process.stderr.read()
    finally:
        if process.poll() is None:
            process.kill()
    assert return_code == 0, stderr

    assert responses[1]["result"]["serverInfo"]["name"] == "latex"
    icons = responses[1]["result"]["serverInfo"]["icons"]
    assert len(icons) == 1
    assert icons[0]["mimeType"] == "image/png"
    assert icons[0]["sizes"] == ["96x96"]
    assert icons[0]["src"].startswith("data:image/png;base64,")
    instructions = responses[1]["result"]["instructions"]
    assert "technical manuscript workflows" in instructions
    assert "graphviz MCP server" in instructions
    names = {tool["name"] for tool in responses[2]["result"]["tools"]}
    assert names == {"latex_environment", "latex_find_file", "latex_build", "latex_clean"}
    resources = responses[3]["result"]["resources"]
    template = next(
        resource
        for resource in resources
        if resource["uri"] == "latex://templates/ieeetran-journal-preamble.tex"
    )
    assert template["name"] == "ieeetran_journal_preamble"
    assert template["mimeType"] == "text/x-tex"
    contents = responses[4]["result"]["contents"]
    assert contents[0]["uri"] == "latex://templates/ieeetran-journal-preamble.tex"
    assert contents[0]["mimeType"] == "text/x-tex"
    assert r"\documentclass[10pt,journal]{IEEEtran}" in contents[0]["text"]
    structured = responses[5]["result"]["structuredContent"]
    if server.IS_WINDOWS:
        assert structured["success"] is True
        assert structured["tex_distribution"] == "TeX Live 2025"
    else:
        assert structured["tex_distribution"] == "MacTeX (TeX Live)"
        tools_available = server.PDFLATEX.is_file() and server.LATEXMK.is_file() and server.KPSEWHICH.is_file()
        assert structured["success"] is tools_available
