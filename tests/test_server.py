from __future__ import annotations

import inspect
from pathlib import Path

import pytest

import server


SMOKE_DIR = Path(__file__).parents[1] / "testdata" / "ieee_smoke"
TEMPLATE_PATH = Path(__file__).parents[1] / "templates" / "ieeetran-journal-preamble.tex"


def test_server_instructions_describe_selective_manuscript_workflow() -> None:
    instructions = server.SERVER_INSTRUCTIONS
    assert "technical manuscript workflows" in instructions
    assert "implementation-derived synthesis" in instructions
    assert "repository-local manuscript/" in instructions
    assert "graphviz MCP server" in instructions
    assert "does not create one automatically" in instructions
    assert "latex://templates/ieeetran-journal-preamble.tex" in instructions


def test_ieeetran_preamble_resource_matches_checked_in_template() -> None:
    text = server.ieeetran_journal_preamble_impl()
    assert text == TEMPLATE_PATH.read_text(encoding="utf-8")
    assert r"\documentclass[10pt,journal]{IEEEtran}" in text
    assert r"\usepackage{siunitx}" in text
    assert r"\usetikzlibrary" in text
    assert r"\DeclareMathOperator{\clipop}{clip}" in text
    assert r"\begin{document}" not in text


def test_environment_detection_uses_tex_live_2025() -> None:
    result = server.latex_environment_impl()
    if server.IS_WINDOWS:
        assert result["success"] is True
        assert result["tex_distribution"] == "TeX Live 2025"
        assert result["binary_directory"] == r"C:\texlive\2025\bin\windows"
        assert "TeX Live 2025" in result["pdflatex"]["version"]
    else:
        assert result["binary_directory"] == "/Library/TeX/texbin"
        assert result["tex_distribution"] == "MacTeX (TeX Live)"


def test_tex_environment_restores_windir_for_tex_live_launcher(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    if not server.IS_WINDOWS:
        env = server._tex_env()
        assert env["PATH"].split(":", 1)[0] == "/Library/TeX/texbin"
        return
    monkeypatch.delenv("WINDIR", raising=False)
    monkeypatch.setenv("SystemRoot", r"C:\Windows")
    env = server._tex_env()
    assert env["WINDIR"] == r"C:\Windows"


@pytest.mark.parametrize("filename", ["IEEEtran.cls", "tikz.sty"])
def test_find_installed_file(filename: str) -> None:
    if not server.KPSEWHICH.is_file():
        pytest.skip("configured TeX distribution is not installed")
    result = server.latex_find_file_impl(filename)
    assert result["success"] is True
    assert result["found"] is True
    if server.IS_WINDOWS:
        assert result["path"].lower().startswith("c:/texlive/2025/")
    else:
        assert "/" in result["path"]


def test_find_missing_file() -> None:
    result = server.latex_find_file_impl("definitely-not-a-real-package-9f73.sty")
    assert result["success"] is False
    assert result["found"] is False


def test_rejects_option_and_shell_like_filename(monkeypatch: pytest.MonkeyPatch) -> None:
    called = False

    def fail_if_called(*args, **kwargs):
        nonlocal called
        called = True
        raise AssertionError("subprocess must not run")

    monkeypatch.setattr(server, "_run", fail_if_called)
    result = server.latex_find_file_impl("--version; whoami")
    assert result["success"] is False
    assert called is False


def test_invalid_project_path() -> None:
    result = server.latex_build_impl(str(SMOKE_DIR / "does-not-exist"))
    assert result["success"] is False
    assert "does not resolve" in result["error"]


def test_missing_main_tex(tmp_path: Path) -> None:
    result = server.latex_build_impl(str(tmp_path), "missing.tex")
    assert result["success"] is False
    assert "does not exist" in result["error"]


def test_path_traversal(tmp_path: Path) -> None:
    outside = tmp_path.parent / "outside.tex"
    outside.write_text("outside", encoding="utf-8")
    result = server.latex_build_impl(str(tmp_path), "../outside.tex")
    assert result["success"] is False
    assert "escapes project_dir" in result["error"]


MINIMAL_DOCUMENT = "\\documentclass{article}\n\\begin{document}\nNamed output.\n\\end{document}\n"


def test_auto_selects_main_tex_when_present(tmp_path: Path) -> None:
    (tmp_path / "main.tex").write_text(MINIMAL_DOCUMENT, encoding="utf-8")
    (tmp_path / "other.tex").write_text(MINIMAL_DOCUMENT, encoding="utf-8")
    project, main, error = server._resolve_target(str(tmp_path), "")
    assert error is None
    assert main is not None and main.name == "main.tex"


def test_auto_selects_single_documentclass_file(tmp_path: Path) -> None:
    (tmp_path / "transport_note.tex").write_text(MINIMAL_DOCUMENT, encoding="utf-8")
    (tmp_path / "section.tex").write_text("\\section{Body}\n", encoding="utf-8")
    project, main, error = server._resolve_target(str(tmp_path), "")
    assert error is None
    assert main is not None and main.name == "transport_note.tex"


def test_auto_selection_rejects_ambiguous_project(tmp_path: Path) -> None:
    (tmp_path / "a.tex").write_text(MINIMAL_DOCUMENT, encoding="utf-8")
    (tmp_path / "b.tex").write_text(MINIMAL_DOCUMENT, encoding="utf-8")
    result = server.latex_build_impl(str(tmp_path))
    assert result["success"] is False
    assert "several candidate main files" in result["error"]
    assert "a.tex, b.tex" in result["error"]


def test_auto_selection_rejects_project_without_document(tmp_path: Path) -> None:
    (tmp_path / "section.tex").write_text("\\section{Body}\n", encoding="utf-8")
    result = server.latex_build_impl(str(tmp_path))
    assert result["success"] is False
    assert "no top-level .tex file containing \\documentclass" in result["error"]


def test_main_tex_extension_is_optional(tmp_path: Path) -> None:
    (tmp_path / "transport_note.tex").write_text(MINIMAL_DOCUMENT, encoding="utf-8")
    project, main, error = server._resolve_target(str(tmp_path), "transport_note")
    assert error is None
    assert main is not None and main.name == "transport_note.tex"


def test_project_dir_may_name_the_main_file(tmp_path: Path) -> None:
    source = tmp_path / "transport_note.tex"
    source.write_text(MINIMAL_DOCUMENT, encoding="utf-8")
    (tmp_path / "main.tex").write_text(MINIMAL_DOCUMENT, encoding="utf-8")
    project, main, error = server._resolve_target(str(source), "")
    assert error is None
    assert project == tmp_path.resolve()
    assert main is not None and main.name == "transport_note.tex"


def test_project_dir_rejects_non_tex_file(tmp_path: Path) -> None:
    other = tmp_path / "notes.txt"
    other.write_text("notes", encoding="utf-8")
    result = server.latex_build_impl(str(other))
    assert result["success"] is False
    assert "directory or a .tex file" in result["error"]


def test_main_tex_rejects_option_like_value(tmp_path: Path) -> None:
    result = server.latex_build_impl(str(tmp_path), "-shell-escape")
    assert result["success"] is False
    assert "not an option" in result["error"]


def test_wrapper_receives_resolved_main_file(tmp_path: Path) -> None:
    command = server._wrapper_command(tmp_path, "transport_note.tex", "build")
    if server.IS_WINDOWS:
        assert command[command.index("-Main") + 1] == "transport_note.tex"
    else:
        assert command[-1] == "transport_note.tex"


def test_subprocess_is_never_shell_based() -> None:
    source = inspect.getsource(server._run)
    assert "shell=False" in source
    assert "shell=True" not in source


def test_build_and_clean_smoke_project() -> None:
    if not server.LATEXMK.is_file() or not server.PDFLATEX.is_file():
        pytest.skip("configured TeX distribution is not installed")
    smoke_source = (SMOKE_DIR / "main.tex").read_text(encoding="utf-8")
    assert r"\input{../../templates/ieeetran-journal-preamble.tex}" in smoke_source
    build = server.latex_build_impl(str(SMOKE_DIR), clean_first=True)
    assert build["success"] is True, build
    pdf = Path(build["pdf_path"])
    assert pdf.is_file()
    assert pdf.stat().st_size > 0

    clean = server.latex_clean_impl(str(SMOKE_DIR))
    assert clean["success"] is True, clean
    assert not pdf.exists()


def test_build_and_clean_non_main_document(tmp_path: Path) -> None:
    if not server.LATEXMK.is_file() or not server.PDFLATEX.is_file():
        pytest.skip("configured TeX distribution is not installed")
    (tmp_path / "transport_note.tex").write_text(MINIMAL_DOCUMENT, encoding="utf-8")
    build = server.latex_build_impl(str(tmp_path))
    assert build["success"] is True, build
    assert build["main_tex"] == "transport_note.tex"
    pdf = Path(build["pdf_path"])
    assert pdf.name == "transport_note.pdf"
    assert pdf.is_file()

    clean = server.latex_clean_impl(str(tmp_path), "transport_note")
    assert clean["success"] is True, clean
    assert not pdf.exists()
