"""Local MCP tools for a deterministic Windows TeX Live 2025 installation."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from typing import Any

from mcp.server import MCPServer


TEX_LIVE_ROOT = Path(r"C:\texlive\2025")
TEX_BIN = TEX_LIVE_ROOT / "bin" / "windows"
PDFLATEX = TEX_BIN / "pdflatex.exe"
LATEXMK = TEX_BIN / "latexmk.exe"
KPSEWHICH = TEX_BIN / "kpsewhich.exe"
TLMGR = TEX_BIN / "tlmgr.bat"
BIBTEX = TEX_BIN / "bibtex.exe"
BIBER = TEX_BIN / "biber.exe"
BUILD_WRAPPER = Path(r"C:\tools\latex\build-latex.ps1")
POWERSHELL = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
SUPPORT_TEXMF = Path(__file__).resolve().parent / "texmf"
TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"
IEEE_JOURNAL_PREAMBLE = TEMPLATES_DIR / "ieeetran-journal-preamble.tex"

PROCESS_TIMEOUT_SECONDS = 300
MAX_OUTPUT_CHARS = 16_000
MAX_LOG_CHARS = 128_000
SAFE_FILENAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.+@-]*$")

SERVER_INSTRUCTIONS = (
    "Use this server for LaTeX compilation, validation, package lookup, and technical manuscript workflows. "
    "For repositories with substantive mathematical, algorithmic, geometric, signal-processing, control, "
    "or related technical concepts, it can support an implementation-derived synthesis in the repository-local "
    "manuscript/ directory. Agent judgment determines when such a manuscript is warranted; the server does not "
    "create one automatically. Coordinate with the graphviz MCP server for state/data-flow and architecture "
    "diagrams when available. For new IEEEtran journal manuscripts, use the "
    "latex://templates/ieeetran-journal-preamble.tex resource as the preferred starting point unless repository "
    "or venue guidance overrides it; do not retrofit existing documents solely because the resource exists. "
    "Builds use the pinned TeX Live 2025 installation, require an explicit project "
    "directory, and always disable shell escape."
)


def _tex_env() -> dict[str, str]:
    """Return an environment that always selects TeX Live 2025."""
    env = os.environ.copy()
    if not env.get("SystemRoot"):
        env["SystemRoot"] = r"C:\Windows"
    if not env.get("WINDIR"):
        # TeX Live's Windows runscript.tlu uses WINDIR unconditionally when
        # constructing Ghostscript's font path. Some MCP hosts omit it.
        env["WINDIR"] = env["SystemRoot"]
    env["PATH"] = str(TEX_BIN) + os.pathsep + env.get("PATH", "")

    # This installation is read-only and may lack its root ls-R database.
    # Removing the !! database-only markers makes Kpathsea search on disk.
    if not (TEX_LIVE_ROOT / "texmf-dist" / "ls-R").is_file():
        home = Path.home().as_posix()
        env["TEXMF"] = (
            "{" + ",".join(
                [
                    f"{home}/.texlive2025/texmf-config",
                    f"{home}/.texlive2025/texmf-var",
                    f"{home}/texmf",
                    "C:/texlive/texmf-local",
                    "C:/texlive/2025/texmf-config",
                    "C:/texlive/2025/texmf-var",
                    "C:/texlive/2025/texmf-dist",
                ]
            ) + "}"
        )
        dist = (TEX_LIVE_ROOT / "texmf-dist").as_posix()
        user_var = (Path.home() / ".texlive2025" / "texmf-var").as_posix()
        env.update(
            {
                "TEXINPUTS": f"{SUPPORT_TEXMF.as_posix()}/tex//;{dist}/tex//;",
                "TFMFONTS": f"{dist}/fonts/tfm//;",
                "MFINPUTS": f"{dist}/fonts/source//;",
                "VFFONTS": f"{dist}/fonts/vf//;",
                "T1FONTS": f"{dist}/fonts/type1//;",
                "AFMFONTS": f"{dist}/fonts/afm//;",
                "TTFONTS": f"{dist}/fonts/truetype//;",
                "OPENTYPEFONTS": f"{dist}/fonts/opentype//;",
                "ENCFONTS": f"{dist}/fonts/enc//;",
                "TEXFONTMAPS": f"{user_var}/fonts/map//;{dist}/fonts/map//;",
            }
        )
    return env


def _run(
    command: list[str],
    *,
    cwd: Path | None = None,
    timeout: int = PROCESS_TIMEOUT_SECONDS,
) -> subprocess.CompletedProcess[str]:
    """Run a fixed executable without a command shell."""
    return subprocess.run(
        command,
        cwd=str(cwd) if cwd else None,
        env=_tex_env(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
        shell=False,
    )


def _bounded(text: str, limit: int = MAX_OUTPUT_CHARS) -> str:
    if len(text) <= limit:
        return text
    return f"[... {len(text) - limit} characters omitted ...]\n{text[-limit:]}"


def _version(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {"available": False, "path": str(path), "version": None}
    try:
        result = _run([str(path), "--version"], timeout=30)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"available": True, "path": str(path), "version": None, "error": str(exc)}
    combined = "\n".join(part for part in (result.stdout, result.stderr) if part).strip()
    lines = [line.strip() for line in combined.splitlines() if line.strip()]
    if path == LATEXMK:
        version_line = next((line for line in lines if line.startswith("Latexmk,")), None)
    elif path == TLMGR:
        version_line = next((line for line in lines if line.startswith("tlmgr revision")), None)
    else:
        version_line = lines[0] if lines else None
    return {
        "available": True,
        "path": str(path),
        "version": version_line,
        "exit_code": result.returncode,
    }


def latex_environment_impl() -> dict[str, Any]:
    """Implementation behind the MCP environment tool."""
    return {
        "success": PDFLATEX.is_file() and LATEXMK.is_file() and KPSEWHICH.is_file(),
        "tex_live_root": str(TEX_LIVE_ROOT),
        "binary_directory": str(TEX_BIN),
        "tex_distribution": "TeX Live 2025",
        "pdflatex": _version(PDFLATEX),
        "latexmk": _version(LATEXMK),
        "tlmgr": _version(TLMGR),
        "kpsewhich_path": str(KPSEWHICH),
        "bibtex": {"available": BIBTEX.is_file(), "path": str(BIBTEX)},
        "biber": {"available": BIBER.is_file(), "path": str(BIBER)},
        "build_wrapper": {"available": BUILD_WRAPPER.is_file(), "path": str(BUILD_WRAPPER)},
        "filename_database_available": (TEX_LIVE_ROOT / "texmf-dist" / "ls-R").is_file(),
        "path_policy": "Explicit TeX Live 2025 executables; TeX Live bin prepended for child processes",
    }


def latex_find_file_impl(filename: str) -> dict[str, Any]:
    """Resolve one TeX filename with the pinned kpsewhich executable."""
    if not isinstance(filename, str) or not SAFE_FILENAME.fullmatch(filename):
        return {
            "success": False,
            "found": False,
            "filename": filename,
            "error": "filename must be a simple TeX filename, not a path or option",
        }
    if not KPSEWHICH.is_file():
        return {"success": False, "found": False, "filename": filename, "error": f"kpsewhich not found at {KPSEWHICH}"}
    try:
        result = _run([str(KPSEWHICH), filename], timeout=30)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"success": False, "found": False, "filename": filename, "error": str(exc)}
    resolved = result.stdout.strip().splitlines()
    path = resolved[0] if resolved else None
    found = result.returncode == 0 and bool(path)
    return {
        "success": found,
        "found": found,
        "filename": filename,
        "path": path,
        "kpsewhich_path": str(KPSEWHICH),
        "exit_code": result.returncode,
        "error": None if found else f"TeX file not found: {filename}",
        "stderr": _bounded(result.stderr.strip()),
    }


def _resolve_project(project_dir: str) -> tuple[Path | None, str | None]:
    candidate = project_dir.strip() if isinstance(project_dir, str) else ""
    if not candidate:
        candidate = os.environ.get("CLAUDE_PROJECT_DIR", "").strip()
    if not candidate:
        return None, "project_dir is required (or set CLAUDE_PROJECT_DIR)"
    try:
        project = Path(candidate).expanduser().resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        return None, f"project_dir does not resolve to an existing directory: {exc}"
    if not project.is_dir():
        return None, f"project_dir is not a directory: {project}"
    return project, None


def _resolve_main(project: Path, main_tex: str, *, must_exist: bool = True) -> tuple[Path | None, str | None]:
    if not isinstance(main_tex, str) or not main_tex.strip():
        return None, "main_tex must be a non-empty relative path"
    supplied = Path(main_tex)
    if supplied.is_absolute() or main_tex.lstrip().startswith("-"):
        return None, "main_tex must be a relative path inside project_dir"
    try:
        resolved = (project / supplied).resolve(strict=must_exist)
    except (OSError, RuntimeError) as exc:
        return None, f"main_tex does not exist: {exc}"
    try:
        resolved.relative_to(project)
    except ValueError:
        return None, "main_tex escapes project_dir"
    if must_exist and not resolved.is_file():
        return None, f"main_tex is not a file: {resolved}"
    if resolved.suffix.lower() != ".tex":
        return None, "main_tex must name a .tex file"
    return resolved, None


def _read_log_tail(log_path: Path) -> str:
    if not log_path.is_file():
        return ""
    with log_path.open("rb") as handle:
        size = handle.seek(0, os.SEEK_END)
        handle.seek(max(0, size - MAX_LOG_CHARS))
        data = handle.read()
    return data.decode("utf-8", errors="replace")


def _diagnostics(log_text: str, process_text: str) -> tuple[list[str], list[str]]:
    lines = (log_text or process_text).splitlines()
    errors: list[str] = []
    warnings: list[str] = []
    for line in lines:
        clean = line.strip()
        if not clean:
            continue
        lower = clean.lower()
        if clean.startswith("!") or re.search(r"\.tex:\d+:\s", clean) or "latex error:" in lower:
            if clean not in errors:
                errors.append(clean)
        elif re.search(r"(?:^|\b)(?:latex|package|class|pdftex|font)?\s*warning:", lower) and clean not in warnings:
            warnings.append(clean)
    return errors[:50], warnings[:50]


def _wrapper_command(project: Path, main_relative: str, action: str) -> list[str]:
    return [
        str(POWERSHELL),
        "-NoLogo",
        "-NoProfile",
        "-NonInteractive",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(BUILD_WRAPPER),
        "-ProjectDir",
        str(project),
        "-Main",
        main_relative,
        "-Action",
        action,
    ]


def latex_build_impl(project_dir: str, main_tex: str = "main.tex", clean_first: bool = False) -> dict[str, Any]:
    project, error = _resolve_project(project_dir)
    if error or project is None:
        return {"success": False, "exit_code": None, "project_dir": project_dir, "main_tex": main_tex, "error": error}
    main, error = _resolve_main(project, main_tex)
    if error or main is None:
        return {"success": False, "exit_code": None, "project_dir": str(project), "main_tex": main_tex, "error": error}
    if not BUILD_WRAPPER.is_file():
        return {"success": False, "exit_code": None, "project_dir": str(project), "main_tex": str(main), "error": f"build wrapper not found at {BUILD_WRAPPER}"}
    relative = str(main.relative_to(project))
    if clean_first:
        try:
            clean_result = _run(_wrapper_command(project, relative, "clean"), cwd=project)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return {"success": False, "exit_code": None, "project_dir": str(project), "main_tex": relative, "error": f"clean_first failed: {exc}"}
        if clean_result.returncode != 0:
            return {
                "success": False,
                "exit_code": clean_result.returncode,
                "project_dir": str(project),
                "main_tex": relative,
                "error": "clean_first failed",
                "stdout": _bounded(clean_result.stdout),
                "stderr": _bounded(clean_result.stderr),
            }
    try:
        result = _run(_wrapper_command(project, relative, "build"), cwd=project)
        timed_out = False
    except subprocess.TimeoutExpired as exc:
        result = None
        timed_out = True
        stdout = exc.stdout.decode(errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        stderr = exc.stderr.decode(errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
    except OSError as exc:
        return {"success": False, "exit_code": None, "project_dir": str(project), "main_tex": relative, "error": str(exc)}

    pdf_path = main.with_suffix(".pdf")
    log_path = main.with_suffix(".log")
    if result is not None:
        stdout, stderr, exit_code = result.stdout, result.stderr, result.returncode
    else:
        exit_code = None
    log_text = _read_log_tail(log_path)
    errors, warnings = _diagnostics(log_text, stdout + "\n" + stderr)
    success = not timed_out and exit_code == 0 and pdf_path.is_file()
    return {
        "success": success,
        "exit_code": exit_code,
        "timed_out": timed_out,
        "project_dir": str(project),
        "main_tex": relative,
        "pdf_path": str(pdf_path) if pdf_path.is_file() else None,
        "log_path": str(log_path) if log_path.is_file() else None,
        "backend": str(BUILD_WRAPPER),
        "latexmk_path": str(LATEXMK),
        "pdflatex_path": str(PDFLATEX),
        "stdout": _bounded(stdout.strip()),
        "stderr": _bounded(stderr.strip()),
        "errors": errors,
        "warnings": warnings,
        "error": "build timed out" if timed_out else (None if success else "LaTeX build failed or produced no PDF"),
    }


def latex_clean_impl(project_dir: str, main_tex: str = "main.tex") -> dict[str, Any]:
    project, error = _resolve_project(project_dir)
    if error or project is None:
        return {"success": False, "exit_code": None, "project_dir": project_dir, "main_tex": main_tex, "error": error}
    main, error = _resolve_main(project, main_tex)
    if error or main is None:
        return {"success": False, "exit_code": None, "project_dir": str(project), "main_tex": main_tex, "error": error}
    if not BUILD_WRAPPER.is_file():
        return {"success": False, "exit_code": None, "project_dir": str(project), "main_tex": main_tex, "error": f"build wrapper not found at {BUILD_WRAPPER}"}
    relative = str(main.relative_to(project))
    try:
        result = _run(_wrapper_command(project, relative, "clean"), cwd=project)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"success": False, "exit_code": None, "project_dir": str(project), "main_tex": relative, "error": str(exc)}
    return {
        "success": result.returncode == 0,
        "exit_code": result.returncode,
        "project_dir": str(project),
        "main_tex": relative,
        "backend": str(BUILD_WRAPPER),
        "stdout": _bounded(result.stdout.strip()),
        "stderr": _bounded(result.stderr.strip()),
        "error": None if result.returncode == 0 else "LatexMk clean failed",
    }


mcp = MCPServer(
    "latex",
    version="0.2.0",
    instructions=SERVER_INSTRUCTIONS,
)


def ieeetran_journal_preamble_impl() -> str:
    """Return the checked-in preferred IEEEtran journal preamble."""
    return IEEE_JOURNAL_PREAMBLE.read_text(encoding="utf-8")


@mcp.resource(
    "latex://templates/ieeetran-journal-preamble.tex",
    name="ieeetran_journal_preamble",
    title="Preferred IEEEtran journal preamble",
    description="Preferred baseline for new IEEEtran journal manuscripts; extend it for repository and venue needs.",
    mime_type="text/x-tex",
)
def ieeetran_journal_preamble() -> str:
    """Read the preferred IEEEtran journal preamble template."""
    return ieeetran_journal_preamble_impl()


@mcp.tool()
def latex_environment() -> dict[str, Any]:
    """Report exact TeX Live 2025 binaries, versions, and supporting tools."""
    return latex_environment_impl()


@mcp.tool()
def latex_find_file(filename: str) -> dict[str, Any]:
    """Resolve a simple TeX package or class filename with TeX Live kpsewhich."""
    return latex_find_file_impl(filename)


@mcp.tool()
def latex_build(project_dir: str = "", main_tex: str = "main.tex", clean_first: bool = False) -> dict[str, Any]:
    """Build a project with pdfLaTeX/LatexMk, no shell escape, and bounded diagnostics."""
    return latex_build_impl(project_dir, main_tex, clean_first)


@mcp.tool()
def latex_clean(project_dir: str = "", main_tex: str = "main.tex") -> dict[str, Any]:
    """Remove only normal LatexMk-generated products for the selected main file."""
    return latex_clean_impl(project_dir, main_tex)


def main() -> None:
    """Console entry point: run the stdio MCP server."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
