"""Java, JavaScript, C and C++ support, parsed with tree-sitter.

This is the approach the Dolos plagiarism detector takes (Maertens et al., SoftwareX
2024): one generic tokenizer over tree-sitter syntax trees, so adding a language only
needs its grammar and a list of which nodes are functions.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import tree_sitter
import tree_sitter_c
import tree_sitter_cpp
import tree_sitter_java
import tree_sitter_javascript

from .fingerprints import make_section


@dataclass(frozen=True)
class Grammar:
    language: tree_sitter.Language
    functions: frozenset[str]
    # Nodes whose name is added in front of the functions inside them: "Cart.total".
    containers: frozenset[str] = field(default_factory=frozenset)


GRAMMARS = {
    "java": Grammar(
        tree_sitter.Language(tree_sitter_java.language()),
        frozenset({"method_declaration", "constructor_declaration"}),
        frozenset({"class_declaration", "interface_declaration", "enum_declaration", "record_declaration"}),
    ),
    "javascript": Grammar(
        tree_sitter.Language(tree_sitter_javascript.language()),
        frozenset({"function_declaration", "generator_function_declaration", "method_definition"}),
        frozenset({"class_declaration", "class"}),
    ),
    "c": Grammar(
        tree_sitter.Language(tree_sitter_c.language()),
        frozenset({"function_definition"}),
    ),
    "cpp": Grammar(
        tree_sitter.Language(tree_sitter_cpp.language()),
        frozenset({"function_definition"}),
        frozenset({"class_specifier", "struct_specifier", "namespace_definition"}),
    ),
}

EXTENSIONS = {
    ".java": "java",
    ".js": "javascript", ".mjs": "javascript", ".cjs": "javascript", ".jsx": "javascript",
    ".c": "c",
    # Headers are parsed as C++, which also reads almost all C headers.
    ".h": "cpp", ".hpp": "cpp", ".hh": "cpp", ".cpp": "cpp", ".cc": "cpp", ".cxx": "cpp",
}

# Brackets and separators only reflect formatting choices such as optional braces.
_PUNCTUATION = {";", ",", "(", ")", "{", "}", "[", "]", ".", "::", ":"}
# Brace blocks are optional around a single statement, so `if (x) a;` and
# `if (x) { a; }` must give the same tokens. Their contents are still read.
_TRANSPARENT = {"statement_block", "block", "compound_statement"}
_LITERAL_WORDS = ("string", "number", "char", "literal", "regex")
_FUNCTION_VALUES = {"arrow_function", "function_expression", "function", "generator_function"}
_MODULE_SKIPPED = {
    "function_declaration", "generator_function_declaration", "class_declaration",
    "import_statement", "comment",
}


def _is_literal(node: tree_sitter.Node) -> bool:
    return node.is_named and (
        node.type in {"true", "false", "null", "undefined", "template_string"}
        or any(word in node.type for word in _LITERAL_WORDS)
    )


class _Tokenizer:
    """The tree-sitter version of the Python tokenizer: node types, with identifiers
    numbered by first appearance and literal values hidden. Comments are dropped."""

    def __init__(self, skip: tree_sitter.Node | None = None) -> None:
        self.tokens: list[str] = []
        self.exact: list[str] = []
        self._names: dict[bytes, int] = {}
        self._skip = (skip.start_byte, skip.end_byte) if skip else None

    def visit(self, root: tree_sitter.Node) -> None:
        # Iterative, because deeply nested code would overflow Python's recursion limit.
        stack = [root]
        while stack:
            node = stack.pop()
            if "comment" in node.type:
                continue
            if self._skip and (node.start_byte, node.end_byte) == self._skip:
                continue
            if node.child_count == 0 or _is_literal(node):
                self._leaf(node)
                continue
            if node.is_named and node.type not in _TRANSPARENT:
                self.tokens.append(node.type)
            stack.extend(reversed(node.children))

    def _leaf(self, node: tree_sitter.Node) -> None:
        self.exact.append(node.text.decode("utf-8", "replace"))
        if node.type.endswith("identifier") or node.type == "this":
            self.tokens.append(f"ID{self._names.setdefault(node.text, len(self._names))}")
        elif _is_literal(node):
            self.tokens.append(f"CONST:{node.type}")
        elif node.type not in _PUNCTUATION:
            self.tokens.append(node.type)


def _function_name(node: tree_sitter.Node) -> tree_sitter.Node | None:
    name = node.child_by_field_name("name")
    if name is not None:
        return name
    # C and C++ nest the name: function_definition > function_declarator > declarator.
    declarator = node.child_by_field_name("declarator")
    while declarator is not None and declarator.type != "function_declarator":
        declarator = declarator.child_by_field_name("declarator")
    return declarator.child_by_field_name("declarator") if declarator is not None else None


def _iter_functions(node: tree_sitter.Node, grammar: Grammar, prefix: str = ""):
    """Yields (qualified name, function node, name node). Doesn't look inside functions,
    so nested functions stay part of their parent."""
    for child in node.named_children:
        if child.type in grammar.functions:
            name = _function_name(child)
            label = name.text.decode("utf-8", "replace") if name is not None else "<anonymous>"
            yield f"{prefix}{label}", child, name
        elif child.type == "variable_declarator":
            value = child.child_by_field_name("value")
            name = child.child_by_field_name("name")
            if value is not None and value.type in _FUNCTION_VALUES and name is not None:
                yield f"{prefix}{name.text.decode('utf-8', 'replace')}", value, None
        elif child.type in grammar.containers:
            name = child.child_by_field_name("name")
            inner = f"{prefix}{name.text.decode('utf-8', 'replace')}." if name is not None else prefix
            yield from _iter_functions(child, grammar, inner)
        elif child.type not in _FUNCTION_VALUES:
            yield from _iter_functions(child, grammar, prefix)


def _is_module_statement(node: tree_sitter.Node) -> bool:
    if node.type in _MODULE_SKIPPED:
        return False
    if node.type == "export_statement":
        declaration = node.child_by_field_name("declaration")
        return declaration is None or _is_module_statement(declaration)
    if node.type in {"lexical_declaration", "variable_declaration"}:
        declarators = [c for c in node.named_children if c.type == "variable_declarator"]
        return not all(
            (value := c.child_by_field_name("value")) is not None and value.type in _FUNCTION_VALUES
            for c in declarators
        )
    return True


def analyze_tree_sitter(path: str, data: bytes, language: str) -> tuple[list[dict], bool]:
    """Returns the file's sections and whether the parser had to skip broken code."""
    grammar = GRAMMARS[language]
    tree = tree_sitter.Parser(grammar.language).parse(data)
    text = data.decode("utf-8", "replace")

    sections = []
    for name, node, name_node in _iter_functions(tree.root_node, grammar):
        tokenizer = _Tokenizer(skip=name_node)
        tokenizer.visit(node)
        sections.append(make_section(
            path=path, name=name, language=language, tokens=tokenizer.tokens,
            exact_text=" ".join(tokenizer.exact), source=node.text.decode("utf-8", "replace"),
            start_line=node.start_point[0] + 1, end_line=node.end_point[0] + 1,
        ))

    # JavaScript files often do their work at the top level, outside any function.
    if language == "javascript":
        statements = [c for c in tree.root_node.named_children if _is_module_statement(c)]
        if statements:
            tokenizer = _Tokenizer()
            for statement in statements:
                tokenizer.visit(statement)
            sections.append(make_section(
                path=path, name="<module>", language=language, tokens=tokenizer.tokens,
                exact_text=" ".join(tokenizer.exact),
                source="\n".join(text[s.start_byte : s.end_byte] for s in statements),
                start_line=statements[0].start_point[0] + 1, end_line=statements[-1].end_point[0] + 1,
            ))
    return [section for section in sections if section], tree.root_node.has_error
