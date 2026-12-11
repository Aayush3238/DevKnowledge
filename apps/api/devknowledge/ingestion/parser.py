"""Tree-sitter based symbol and import extraction. Parsing never executes repository code."""

from __future__ import annotations

import re
from collections.abc import Callable

import tree_sitter as ts
import tree_sitter_cpp
import tree_sitter_go
import tree_sitter_java
import tree_sitter_javascript
import tree_sitter_python
import tree_sitter_typescript

from devknowledge.ingestion.types import ImportInfo, ParsedFile, SourceFile, SymbolInfo

LanguageBuilder = Callable[[], object]

LANGUAGE_BUILDERS: dict[str, LanguageBuilder] = {
    "python": tree_sitter_python.language,
    "javascript": tree_sitter_javascript.language,
    "typescript": tree_sitter_typescript.language_typescript,
    "java": tree_sitter_java.language,
    "cpp": tree_sitter_cpp.language,
    "go": tree_sitter_go.language,
}

SYMBOL_TYPES: dict[str, set[str]] = {
    "python": {"class_definition", "function_definition"},
    "javascript": {
        "class_declaration",
        "function_declaration",
        "method_definition",
        "generator_function_declaration",
    },
    "typescript": {
        "class_declaration",
        "function_declaration",
        "method_definition",
        "interface_declaration",
        "abstract_class_declaration",
        "generator_function_declaration",
    },
    "java": {
        "class_declaration",
        "method_declaration",
        "constructor_declaration",
        "interface_declaration",
    },
    "cpp": {"class_specifier", "function_definition", "struct_specifier"},
    "go": {"function_declaration", "method_declaration", "type_declaration"},
}

IMPORT_TYPES: dict[str, set[str]] = {
    "python": {"import_statement", "import_from_statement"},
    "javascript": {"import_statement"},
    "typescript": {"import_statement"},
    "java": {"import_declaration"},
    "cpp": {"preproc_include"},
    "go": {"import_declaration"},
}

_IMPORT_RE = re.compile(r"(?:from\s+)?['\"]([^'\"]+)['\"]")


def _text(node: ts.Node) -> str:
    return (node.text or b"").decode("utf-8", errors="replace")


def _module_of(raw: str) -> str:
    match = _IMPORT_RE.search(raw)
    return match.group(1) if match else raw.strip()


def _kind(node_type: str) -> str:
    if "class" in node_type or "interface" in node_type or "struct" in node_type or "type_" in node_type:
        return "class" if "interface" not in node_type else "interface"
    if "method" in node_type or "constructor" in node_type:
        return "method"
    return "function"


def parse_file(file: SourceFile) -> ParsedFile:
    parsed = ParsedFile(file=file)
    language = file.language
    if language not in LANGUAGE_BUILDERS:
        return parsed

    try:
        grammar = LANGUAGE_BUILDERS[language]()
        tree = ts.Parser(ts.Language(grammar)).parse(file.content)
    except Exception as exc:  # noqa: BLE001 - one bad file must not fail the job
        parsed.parse_errors.append(f"{type(exc).__name__}: {exc}")
        return parsed

    symbol_types = SYMBOL_TYPES[language]
    import_types = IMPORT_TYPES[language]

    def walk(node: ts.Node, parent_class: str | None) -> None:
        next_parent = parent_class
        if node.type in symbol_types:
            name_node = node.child_by_field_name("name")
            if name_node is not None:
                name = _text(name_node).strip()
                if name:
                    kind = _kind(node.type)
                    if parent_class and kind == "function":
                        kind = "method"
                    qualified = f"{parent_class}.{name}" if parent_class and kind == "method" else name
                    signature = _text(node).splitlines()[0][:200] if _text(node) else ""
                    parsed.symbols.append(
                        SymbolInfo(
                            name=name,
                            qualified_name=qualified,
                            kind=kind,
                            start_line=node.start_point.row + 1,
                            end_line=node.end_point.row + 1,
                            signature=signature,
                            parent_name=parent_class if kind == "method" else None,
                        )
                    )
                    if kind in {"class", "interface"}:
                        next_parent = name
        elif node.type in import_types:
            raw = _text(node).strip()
            parsed.imports.append(ImportInfo(raw=raw, module=_module_of(raw)))

        for child in node.children:
            walk(child, next_parent)

    walk(tree.root_node, None)
    return parsed
