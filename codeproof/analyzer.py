"""Split Python source into comparable sections, using Python's own AST."""
from __future__ import annotations

import ast
import io
import tokenize
import warnings

from .fingerprints import make_section

_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
_SKIPPED_FIELDS = {"annotation", "returns", "type_comment", "kind", "type_ignores"}


def _is_docstring(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, str)
    )


class _Tokenizer:
    """Turns an AST into tokens, numbering identifiers by first appearance.

    ``total = a + a`` and ``x = y + y`` give the same tokens, but ``a + b`` does not,
    so renaming is ignored while the way names are used still counts. Docstrings and
    type hints are left out, so adding or removing them doesn't hide a copy.
    """

    def __init__(self) -> None:
        self.tokens: list[str] = []
        self._names: dict[str, int] = {}

    def identifier(self, name: str) -> None:
        self.tokens.append(f"ID{self._names.setdefault(name, len(self._names))}")

    def constant(self, value: object) -> None:
        if value is None or isinstance(value, bool):
            self.tokens.append(f"CONST:{value}")
        else:
            self.tokens.append(f"CONST:{type(value).__name__}")

    def visit(self, node: ast.AST) -> None:
        if isinstance(node, ast.expr_context) or _is_docstring(node):
            return
        self.tokens.append(type(node).__name__)
        if isinstance(node, ast.Constant):
            self.constant(node.value)
            return
        for field, value in ast.iter_fields(node):
            if field not in _SKIPPED_FIELDS:
                self.value(value)

    def value(self, value: object) -> None:
        if isinstance(value, ast.AST):
            self.visit(value)
        elif isinstance(value, list):
            for item in value:
                self.value(item)
        elif isinstance(value, str):
            self.identifier(value)


def _tokens(node: ast.AST) -> list[str]:
    tokenizer = _Tokenizer()
    if isinstance(node, _FUNCTIONS):
        # The function's own name and decorators are not part of its logic.
        tokenizer.visit(node.args)
        tokenizer.value(node.body)
    else:
        tokenizer.value(node.body)
    return tokenizer.tokens


def _iter_named(body: list[ast.stmt], prefix: str = ""):
    """Yields functions and methods, leaving nested functions inside their parent."""
    for node in body:
        if isinstance(node, _FUNCTIONS):
            yield f"{prefix}{node.name}", node
        elif isinstance(node, ast.ClassDef):
            yield from _iter_named(node.body, f"{prefix}{node.name}.")


def _module_code(tree: ast.Module) -> list[ast.stmt]:
    """Top-level statements, so scripts without functions can still be compared."""
    skipped = (*_FUNCTIONS, ast.ClassDef, ast.Import, ast.ImportFrom)
    return [
        node for node in tree.body
        if not isinstance(node, skipped) and not _is_docstring(node)
    ]


def _decode(data: bytes) -> str:
    encoding, _ = tokenize.detect_encoding(io.BytesIO(data).readline)
    return data.decode(encoding)


def analyze_python(path: str, data: bytes) -> list[dict]:
    """Returns the file's sections. Raises ValueError if it cannot be parsed."""
    try:
        text = _decode(data)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            tree = ast.parse(text)

        sections = []
        for name, node in _iter_named(tree.body):
            sections.append(make_section(
                path=path, name=name, language="python", tokens=_tokens(node),
                exact_text=ast.dump(node), source=ast.get_source_segment(text, node) or "",
                start_line=node.lineno, end_line=node.end_lineno,
            ))

        module_code = _module_code(tree)
        if module_code:
            module = ast.Module(body=module_code, type_ignores=[])
            sections.append(make_section(
                path=path, name="<module>", language="python", tokens=_tokens(module),
                exact_text=ast.dump(module),
                source="\n".join(ast.get_source_segment(text, node) or "" for node in module_code),
                start_line=module_code[0].lineno, end_line=module_code[-1].end_lineno,
            ))
        return [section for section in sections if section]
    except (SyntaxError, ValueError, UnicodeError, RecursionError, MemoryError) as error:
        raise ValueError(f"{type(error).__name__}: {error}") from error
