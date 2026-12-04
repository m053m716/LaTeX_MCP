---
name: latex-mcp
description: Use the LaTeX MCP server to inspect the configured TeX toolchain, resolve TeX files, compile manuscript projects, and clean generated build products. Apply when an agent needs to validate or build LaTeX in a repository; keep the project directory explicit and inspect returned diagnostics before changing sources.
metadata:
  short-description: Compile and validate LaTeX projects with TeX Live or MacTeX
---

# LaTeX MCP

Use the `latex` MCP server over its stdio transport for deterministic LaTeX
environment inspection, package lookup, manuscript compilation, and cleanup.
The server uses the configured TeX Live installation on Windows or MacTeX on
macOS, and always disables shell escape.

## Workflow

1. Call `latex_environment` first when the TeX distribution, executable paths,
   versions, or availability are unknown.
2. Use `latex_find_file` to check whether a class or package is installed before
   diagnosing a manuscript error. Pass only a simple filename such as
   `IEEEtran.cls` or `amsmath.sty`.
3. Use `latex_build` with an explicit absolute `project_dir`. Pass `main_tex`
   when the main file is not `main.tex`, for example
   `main_tex="transport_technical_note"` (`.tex` is optional), or pass that
   `.tex` file itself as `project_dir`. With `main_tex` empty, the server uses
   `main.tex`, else the single top-level `.tex` file containing
   `\documentclass`. The PDF is named after the main file and returned as
   `pdf_path`. Set `clean_first=true` when stale generated products may affect
   the build.
4. Inspect `success`, `errors`, `warnings`, `stdout`, and `stderr`. If the build
   fails, open the complete log at the returned `log_path`; MCP output is
   intentionally bounded.
5. Use `latex_clean` only for the selected main file after the work is complete
   or when a clean rebuild is needed.

## Safety and project boundaries

- `project_dir` must be an existing directory or `.tex` file, and `main_tex`
  must resolve to a `.tex` file inside the project directory.
- Do not pass traversal paths or option-like values as `main_tex`.
- Do not assume package installation is available through MCP; maintain TeX
  packages separately with deliberate TeX distribution administration.
- Preserve repository and venue conventions. The IEEEtran preamble resource is
  a starting point for new IEEE journal manuscripts, not a reason to rewrite an
  existing document.
- Keep shell escape disabled. Documents that require external commands need a
  separately reviewed workflow.

## Available tools and resource

| Tool or resource | Purpose |
| --- | --- |
| `latex_environment` | Report platform paths, versions, and supporting tools. |
| `latex_find_file` | Resolve one installed TeX filename. |
| `latex_build` | Compile a project with bounded diagnostics and no shell escape. |
| `latex_clean` | Remove normal LatexMk products for one main file. |
| `latex://templates/ieeetran-journal-preamble.tex` | Preferred baseline preamble for new IEEEtran journal manuscripts. |

For technical manuscripts with substantive diagrams or data flow, coordinate
with the GraphViz MCP server and keep editable `.dot` sources alongside rendered
documentation according to the repository instructions.

## Typical requests

For a manuscript repository, ask the agent to find the main TeX file, call
`latex_environment`, compile with `latex_build`, inspect the returned errors and
full log, make only justified source fixes, and recompile until the build
succeeds. Use an explicit path when the current workspace is not the manuscript
project:

```text
Use latex_build with project_dir="C:\\MyRepos\\Papers\\MyPaper" and main_tex="main.tex".
Use latex_build with project_dir="C:\\MyRepos\\Papers\\MyPaper\\transport_technical_note.tex".
```

interface:
  display_name: "LaTeX MCP"
  short_description: "Compile and validate LaTeX projects with TeX Live or MacTeX"
  icon_small: "./assets/latex-mcp-96.png"
  icon_large: "./assets/latex-mcp.png"
  brand_color: "#6557E8"
  default_prompt: "Use $latex-mcp to inspect and compile the current LaTeX project."

dependencies:
  tools:
    - type: "mcp"
      value: "latex"
      description: "LaTeX MCP server for TeX environment inspection, package lookup, builds, and cleanup"
      transport: "stdio"

policy:
  allow_implicit_invocation: true
