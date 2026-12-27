# Static Code Analysis (Module B)

## Problem it solves

To build an architectural graph and study its evolution, CodeDNA needs a uniform, language-independent
description of every supported source file at any commit: which modules it imports, which symbols it
declares, how complex its control flow is, and how many lines of code it contains. Parsing must never
execute analyzed code and must be resilient to syntax errors, huge files, and binary blobs.

## How it works internally

```
Sources (dict or Git tree snapshot)
        │  detect_language(path) → ParserRegistry
        ├── PythonParser     (stdlib ast + explicit McCabe walk)
        └── TreeSitterJSParser (tree-sitter javascript / typescript / tsx)
        │
        ▼
ParsedFile IR: path, module, language, imports[], symbols[], metrics, parse_warnings, parser_version
```

`StaticAnalysisService` offers two entry points: `analyze_sources(mapping)` for text dictionaries and
`analyze_repository(git_repository, commit_sha)` for historical trees read directly from Git blobs
without checkout. Both return `AnalysisResult` with parsed files, aggregated warnings, and an explicit
`skipped_files` reason map (`unsupported language`, `binary or symlink`, `file exceeds size limit`,
`parser failure`, `unreadable blob`).

## Algorithms and decisions

1. **One IR, many parsers.** All downstream modules consume `ParsedFile`. Adding a language means
   registering a `LanguageParser` in `ParserRegistry`, not modifying graph or evolution code.
2. **Canonical module keys.** `pkg/sub/service.py` and `src/lib/api.ts` become `pkg.sub.service`
   and `src.lib.api`. Relative imports are resolved against the containing directory, so
   `from ..core.config import Settings` inside `pkg/modules/example.py` resolves to
   `pkg.core.config.Settings` and `../lib/helper.js` inside `src/components/Button.jsx` resolves to
   `src.lib.helper`.
3. **Confidence-typed relations.** `ImportRecord.relation` distinguishes `confirmed` static imports
   (`import`, `from ... import`, `require("literal")`, `export ... from`) from `inferred` dynamic
   imports (`importlib.import_module("literal")`, `import("literal")`). Non-literal dynamic imports
   emit a warning rather than inventing a target.
4. **Explicit McCabe complexity.** Python complexity is computed by walking AST decision nodes
   (`If`, loops, `ExceptHandler`, `IfExp`, `match_case`, boolean operands, comprehension filters)
   excluding nested function/class bodies, and verified against Radon's `cc_visit` in tests.
   JS/TS complexity uses the same decision-node model over Tree-sitter syntax trees
   (`if`, loops, ternary, `catch`, `switch` cases, `&&`/`||`/`??`).
5. **Documented metric definitions.** `loc` counts source lines; `sloc` excludes blank and comment
   lines; `cyclomatic` is the maximum function/method complexity in the file (1 when none);
   `function_count` counts callable definitions (functions and methods); `class_count` counts classes.
6. **Graceful degradation.** Syntax errors set `parse_warnings` while preserving whatever structure
   could be extracted; file-level parser exceptions are isolated and recorded in `skipped_files`.
   Configurable `max_file_bytes` and `max_files` bound memory and runtime.

## Security and robustness decisions

- Sources are parsed strictly as text/AST — no `eval`, `exec`, `import`, Node execution, or IDE
  language-server invocation.
- Historical blobs are read through the hardened Git `--git-dir` plumbing from M1; symlinks and
  submodules are skipped via tree mode checks.
- A failing parser or unreadable blob never aborts a repository analysis; the reason is recorded.

## How to test it

```powershell
Push-Location backend
.\.venv\Scripts\python -m pytest -q tests/test_python_parser.py tests/test_js_ts_parser.py tests/test_static_analyzer.py
Pop-Location
```

Tests cover Python relative imports, `__all__` exports, AST complexity equivalence with Radon,
dynamic imports, syntax errors, JS/TS/TSX imports and symbols, registry selection, file limits,
and end-to-end analysis of a historical Git tree.

## What to understand before an interview

- **Why a common IR?** Downstream graph and evolution modules should not care whether a symbol came
  from Python's AST or Tree-sitter; the IR is the contract boundary and simplifies testing.
- **Why Tree-sitter instead of regex?** Regular expressions cannot reliably distinguish imports
  inside strings/comments from real import statements, nor recover from syntax errors. Tree-sitter
  produces a concrete syntax tree with error recovery, and its grammars are pinned.
- **Why separate confirmed vs inferred relations?** Architectural metrics and risk evidence must not
  silently treat a dynamic `require(variable)` as a verified dependency; analysts need to know which
  edges are backed by static evidence.
- **Why maximum function complexity for file complexity?** Summing complexity across a file mostly
  measures file length; the maximum captures the hardest reasoning unit while remaining comparable
  across files of different sizes.
- **Trade-off:** relative import resolution assumes canonical module paths from repository roots;
  monorepos with non-root package roots may need explicit package-root configuration later.
