"""Local MCP tools for a deterministic TeX Live/MacTeX installation."""

from __future__ import annotations

import base64
import os
import platform
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import anyio
from mcp.server.fastmcp import FastMCP
from mcp.types import Icon


IS_WINDOWS = platform.system() == "Windows"

if IS_WINDOWS:
    TEX_LIVE_ROOT = Path(r"C:\texlive\2025")
    TEX_BIN = TEX_LIVE_ROOT / "bin" / "windows"
    PDFLATEX = TEX_BIN / "pdflatex.exe"
    LATEXMK = TEX_BIN / "latexmk.exe"
    KPSEWHICH = TEX_BIN / "kpsewhich.exe"
    TLMGR = TEX_BIN / "tlmgr.bat"
    BIBTEX = TEX_BIN / "bibtex.exe"
    BIBER = TEX_BIN / "biber.exe"
    BUILD_WRAPPER: Path | None = Path(r"C:\tools\latex\build-latex.ps1")
    POWERSHELL: Path | None = (
        Path(os.environ.get("SystemRoot", r"C:\Windows"))
        / "System32"
        / "WindowsPowerShell"
        / "v1.0"
        / "powershell.exe"
    )
    TEX_DISTRIBUTION = "TeX Live 2025"
else:
    # MacTeX exposes a stable command-line-tools link here, including when it
    # is installed with `brew install --cask mactex`. Do not depend on the
    # versioned directory behind the link.
    TEX_LIVE_ROOT = Path("/Library/TeX/Distributions")
    TEX_BIN = Path("/Library/TeX/texbin")
    PDFLATEX = TEX_BIN / "pdflatex"
    LATEXMK = TEX_BIN / "latexmk"
    KPSEWHICH = TEX_BIN / "kpsewhich"
    TLMGR = TEX_BIN / "tlmgr"
    BIBTEX = TEX_BIN / "bibtex"
    BIBER = TEX_BIN / "biber"
    BUILD_WRAPPER = None
    POWERSHELL = None
    TEX_DISTRIBUTION = "MacTeX (TeX Live)"
SUPPORT_TEXMF = Path(__file__).resolve().parent / "texmf"
SERVER_ROOT = Path(__file__).resolve().parent
TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"
IEEE_JOURNAL_PREAMBLE = TEMPLATES_DIR / "ieeetran-journal-preamble.tex"

PROCESS_TIMEOUT_SECONDS = 300
MAX_OUTPUT_CHARS = 16_000
MAX_LOG_CHARS = 128_000
SAFE_FILENAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.+@-]*$")
_ENVIRONMENT_CACHE: dict[str, Any] | None = None

SERVER_INSTRUCTIONS = (
    "Use this server for LaTeX compilation, validation, package lookup, and technical manuscript workflows. "
    "For repositories with substantive mathematical, algorithmic, geometric, signal-processing, control, "
    "or related technical concepts, it can support an implementation-derived synthesis in the repository-local "
    "manuscript/ directory. Agent judgment determines when such a manuscript is warranted; the server does not "
    "create one automatically. Coordinate with the graphviz MCP server for state/data-flow and architecture "
    "diagrams when available. For new IEEEtran journal manuscripts, use the "
    "latex://templates/ieeetran-journal-preamble.tex resource as the preferred starting point unless repository "
    "or venue guidance overrides it; do not retrofit existing documents solely because the resource exists. "
    "Builds use the platform's configured TeX Live installation, require an explicit project "
    "directory, and always disable shell escape."
)


def _mcp_icons() -> list[Icon]:
    """Advertise the packaged LaTeX MCP icon as a client-readable data URI."""
    candidates = (
        SERVER_ROOT / "skills" / "latex-mcp" / "assets" / "latex-mcp-96.png",
        Path(sys.prefix) / "share" / "latex-mcp" / "skill" / "assets" / "latex-mcp-96.png",
    )
    for path in candidates:
        try:
            encoded = base64.b64encode(path.read_bytes()).decode("ascii")
        except OSError:
            continue
        return [
            Icon(
                src=f"data:image/png;base64,{encoded}",
                mimeType="image/png",
                sizes=["96x96"],
            )
        ]
    return []


def _tex_env() -> dict[str, str]:
    """Return an environment that selects the configured TeX distribution."""
    env = os.environ.copy()
    if not IS_WINDOWS:
        env["PATH"] = str(TEX_BIN) + os.pathsep + env.get("PATH", "")
        return env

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


def _filename_database_available() -> bool:
    """Report whether Kpathsea can resolve an ``ls-R`` database."""
    if IS_WINDOWS:
        return (TEX_LIVE_ROOT / "texmf-dist" / "ls-R").is_file()
    if not KPSEWHICH.is_file():
        return False
    try:
        result = _run([str(KPSEWHICH), "ls-R"], timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0 and any(
        Path(line.strip()).is_file() for line in result.stdout.splitlines() if line.strip()
    )


def latex_environment_impl() -> dict[str, Any]:
    """Implementation behind the MCP environment tool."""
    return {
        "success": PDFLATEX.is_file() and LATEXMK.is_file() and KPSEWHICH.is_file(),
        "tex_live_root": str(TEX_LIVE_ROOT),
        "binary_directory": str(TEX_BIN),
        "tex_distribution": TEX_DISTRIBUTION,
        "pdflatex": _version(PDFLATEX),
        "latexmk": _version(LATEXMK),
        "tlmgr": _version(TLMGR),
        "kpsewhich_path": str(KPSEWHICH),
        "bibtex": {"available": BIBTEX.is_file(), "path": str(BIBTEX)},
        "biber": {"available": BIBER.is_file(), "path": str(BIBER)},
        "build_wrapper": {
            "available": BUILD_WRAPPER is not None and BUILD_WRAPPER.is_file(),
            "path": str(BUILD_WRAPPER) if BUILD_WRAPPER else None,
        },
        "filename_database_available": _filename_database_available(),
        "path_policy": f"Explicit {TEX_DISTRIBUTION} executables; TeX bin directory prepended for child processes",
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


DOCUMENTCLASS_LINE = re.compile(r"^\s*\\documentclass", re.IGNORECASE | re.MULTILINE)


def _resolve_project(project_dir: str) -> tuple[Path | None, str | None, str | None]:
    """Resolve ``project_dir`` to a directory.

    A ``.tex`` file is also accepted; it supplies both the project directory
    (its parent) and the main file (its name), matching ``build-latex.ps1``.
    Returns ``(project, implied_main, error)``.
    """
    candidate = project_dir.strip() if isinstance(project_dir, str) else ""
    if not candidate:
        candidate = os.environ.get("CLAUDE_PROJECT_DIR", "").strip()
    if not candidate:
        return None, None, "project_dir is required (or set CLAUDE_PROJECT_DIR)"
    try:
        project = Path(candidate).expanduser().resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        return None, None, f"project_dir does not resolve to an existing directory or .tex file: {exc}"
    if project.is_file():
        if project.suffix.lower() != ".tex":
            return None, None, f"project_dir must be a directory or a .tex file: {project}"
        return project.parent, project.name, None
    if not project.is_dir():
        return None, None, f"project_dir is not a directory: {project}"
    return project, None, None


def _detect_main(project: Path) -> tuple[Path | None, str | None]:
    """Select ``main.tex``, else the single top-level ``.tex`` with ``\\documentclass``."""
    default = project / "main.tex"
    if default.is_file():
        return default.resolve(), None
    candidates = []
    for path in sorted(project.glob("*.tex")):
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if DOCUMENTCLASS_LINE.search(text):
            candidates.append(path)
    if len(candidates) == 1:
        return candidates[0].resolve(), None
    if not candidates:
        return None, (
            f"No main.tex and no top-level .tex file containing \\documentclass in {project}. "
            "Pass main_tex=<file>.tex."
        )
    names = ", ".join(path.name for path in candidates)
    return None, f"No main.tex and several candidate main files in {project}: {names}. Pass main_tex=<file>.tex."


def _resolve_main(project: Path, main_tex: str, *, must_exist: bool = True) -> tuple[Path | None, str | None]:
    """Resolve the main file inside ``project``.

    An empty ``main_tex`` selects the main file automatically. A name without
    an extension gets ``.tex`` appended, so ``"paper"`` selects ``paper.tex``
    and builds ``paper.pdf``.
    """
    if main_tex is None or (isinstance(main_tex, str) and not main_tex.strip()):
        return _detect_main(project)
    if not isinstance(main_tex, str):
        return None, "main_tex must be a path to a .tex file inside project_dir"
    requested = main_tex.strip()
    if requested.startswith("-"):
        return None, "main_tex must be a path inside project_dir, not an option"
    supplied = Path(requested)
    if supplied.suffix == "":
        supplied = supplied.with_name(supplied.name + ".tex")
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


def _resolve_target(project_dir: str, main_tex: str) -> tuple[Path | None, Path | None, str | None]:
    """Resolve ``(project, main, error)`` from the tool arguments."""
    project, implied_main, error = _resolve_project(project_dir)
    if error or project is None:
        return None, None, error
    if implied_main is not None and (not isinstance(main_tex, str) or not main_tex.strip()):
        main_tex = implied_main
    main, error = _resolve_main(project, main_tex)
    if error or main is None:
        return project, None, error
    return project, main, None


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
    if not IS_WINDOWS:
        if action == "clean":
            return [str(LATEXMK), "-C", "-no-shell-escape", main_relative]
        return [
            str(LATEXMK),
            "-pdf",
            "-interaction=nonstopmode",
            "-file-line-error",
            "-halt-on-error",
            "-no-shell-escape",
            "-synctex=1",
            f"-pdflatex={PDFLATEX} %O %S",
            main_relative,
        ]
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


def latex_build_impl(project_dir: str, main_tex: str = "", clean_first: bool = False) -> dict[str, Any]:
    project, main, error = _resolve_target(project_dir, main_tex)
    if error or project is None or main is None:
        return {
            "success": False,
            "exit_code": None,
            "project_dir": str(project) if project else project_dir,
            "main_tex": main_tex,
            "error": error,
        }
    if IS_WINDOWS and (BUILD_WRAPPER is None or not BUILD_WRAPPER.is_file()):
        return {"success": False, "exit_code": None, "project_dir": str(project), "main_tex": str(main), "error": f"build wrapper not found at {BUILD_WRAPPER}"}
    if not LATEXMK.is_file() or not PDFLATEX.is_file():
        return {"success": False, "exit_code": None, "project_dir": str(project), "main_tex": str(main), "error": f"required TeX tools were not found under {TEX_BIN}"}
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
        "backend": str(BUILD_WRAPPER) if BUILD_WRAPPER else str(LATEXMK),
        "latexmk_path": str(LATEXMK),
        "pdflatex_path": str(PDFLATEX),
        "stdout": _bounded(stdout.strip()),
        "stderr": _bounded(stderr.strip()),
        "errors": errors,
        "warnings": warnings,
        "error": "build timed out" if timed_out else (None if success else "LaTeX build failed or produced no PDF"),
    }


def latex_clean_impl(project_dir: str, main_tex: str = "") -> dict[str, Any]:
    project, main, error = _resolve_target(project_dir, main_tex)
    if error or project is None or main is None:
        return {
            "success": False,
            "exit_code": None,
            "project_dir": str(project) if project else project_dir,
            "main_tex": main_tex,
            "error": error,
        }
    if IS_WINDOWS and (BUILD_WRAPPER is None or not BUILD_WRAPPER.is_file()):
        return {"success": False, "exit_code": None, "project_dir": str(project), "main_tex": main_tex, "error": f"build wrapper not found at {BUILD_WRAPPER}"}
    if not LATEXMK.is_file():
        return {"success": False, "exit_code": None, "project_dir": str(project), "main_tex": main_tex, "error": f"latexmk was not found under {TEX_BIN}"}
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
        "backend": str(BUILD_WRAPPER) if BUILD_WRAPPER else str(LATEXMK),
        "stdout": _bounded(result.stdout.strip()),
        "stderr": _bounded(result.stderr.strip()),
        "error": None if result.returncode == 0 else "LatexMk clean failed",
    }


mcp = FastMCP("latex", instructions=SERVER_INSTRUCTIONS, icons=_mcp_icons())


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
async def latex_environment() -> dict[str, Any]:
    """Report the TeX environment snapshot captured when the server started."""
    if _ENVIRONMENT_CACHE is not None:
        return _ENVIRONMENT_CACHE
    return await anyio.to_thread.run_sync(latex_environment_impl)


@mcp.tool()
async def latex_find_file(filename: str) -> dict[str, Any]:
    """Resolve a simple TeX package or class filename with TeX Live kpsewhich."""
    return await anyio.to_thread.run_sync(latex_find_file_impl, filename)


@mcp.tool()
async def latex_build(project_dir: str = "", main_tex: str = "", clean_first: bool = False) -> dict[str, Any]:
    """Build a project with pdfLaTeX/LatexMk, no shell escape, and bounded diagnostics.

    project_dir is a directory, or a .tex file that names both the directory and
    the main file. main_tex is a path relative to the project (".tex" may be
    omitted); when empty, main.tex is used, else the single top-level .tex file
    containing \\documentclass. The PDF is named after the main file, for
    example paper.tex -> paper.pdf, and is returned as pdf_path.
    """
    return await anyio.to_thread.run_sync(latex_build_impl, project_dir, main_tex, clean_first)


@mcp.tool()
async def latex_clean(project_dir: str = "", main_tex: str = "") -> dict[str, Any]:
    """Remove only normal LatexMk-generated products for the selected main file.

    project_dir and main_tex select the main file the same way as latex_build.
    """
    return await anyio.to_thread.run_sync(latex_clean_impl, project_dir, main_tex)


def main() -> None:
    """Console entry point: run the stdio MCP server."""
    global _ENVIRONMENT_CACHE
    _ENVIRONMENT_CACHE = latex_environment_impl()
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
