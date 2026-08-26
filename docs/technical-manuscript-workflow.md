# Technical manuscript workflow

Use this workflow selectively when an implementation contains a substantive mathematical, algorithmic, state-flow, or architectural concept whose rationale is difficult to recover from source files alone. Routine fixes and straightforward application code do not warrant a manuscript.

<!-- graphviz:docs/technical-manuscript-workflow.dot -->
![Selective technical manuscript synthesis workflow](technical-manuscript-workflow.svg)
<!-- /graphviz:docs/technical-manuscript-workflow.dot -->

The implementation, tests, configuration, and existing documentation are the source of truth. Keep manuscript material under the implementation repository's existing `manuscript/` directory, preserving its conventions. If none exists and synthesis is warranted, prefer `manuscript/main.tex`, section sources, and `manuscript/figures/`.

Use the `latex` MCP server for package lookup, compilation, validation, and bounded diagnostics. Use the `graphviz` MCP server for state transitions, directed data flow, processing pipelines, and architecture. Retain `.tex` and `.dot` as editable sources; render publication-compatible figures for LaTeX and SVG for Markdown. Generated PDF and SVG contents should remain on disk rather than being copied into agent context.

Manuscript work remains secondary to implementation and validation. When later code changes materially alter a documented equation, assumption, dimension, state transition, parameter, or data flow, update only the affected manuscript text and figures.
