"""Read an uploaded project, compute its digest and extract its sections."""
from __future__ import annotations

import hashlib
import posixpath
import zipfile
from dataclasses import dataclass, field
from typing import BinaryIO, Iterable

from .analyzer import analyze_python
from .languages import EXTENSIONS, analyze_tree_sitter

SOURCE_EXTENSIONS = {".py", *EXTENSIONS}
IGNORED_DIRECTORIES = {
    "__pycache__", "__MACOSX", ".git", ".hg", ".svn", ".venv", "venv", "env",
    "node_modules", "site-packages", ".tox", ".mypy_cache", ".pytest_cache",
}
MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_TOTAL_BYTES = 50 * 1024 * 1024
MAX_FILES = 5000


class UploadError(ValueError):
    """The upload cannot be used. The message is safe to show to the user."""


@dataclass
class AnalyzedProject:
    digest: str
    file_count: int
    sections: list[dict]
    skipped_files: list[dict] = field(default_factory=list)
    partly_parsed: list[str] = field(default_factory=list)
    files: list[dict] = field(default_factory=list)


def _clean_path(raw: str) -> str | None:
    """Returns a safe relative path, or None for anything that is not project source."""
    path = raw.replace("\\", "/")
    parts = path.split("/")
    if path.startswith("/") or ".." in parts or (parts and ":" in parts[0]):
        return None
    path = posixpath.normpath(path)
    if any(part in IGNORED_DIRECTORIES for part in path.split("/")):
        return None
    if posixpath.splitext(path)[1].lower() not in SOURCE_EXTENSIONS:
        return None
    return path


def _strip_common_root(files: dict[str, bytes]) -> dict[str, bytes]:
    """Drops a shared top folder, so re-zipping under a new name keeps the digest."""
    tops = {path.split("/")[0] for path in files}
    if len(tops) == 1 and all("/" in path for path in files):
        return {path.split("/", 1)[1]: data for path, data in files.items()}
    return files


def read_zip(stream: BinaryIO) -> dict[str, bytes]:
    """Reads source files from a ZIP in memory. Nothing is extracted to disk."""
    files: dict[str, bytes] = {}
    total = 0
    try:
        with zipfile.ZipFile(stream) as archive:
            infos = [info for info in archive.infolist() if not info.is_dir()]
            for info in infos:
                path = _clean_path(info.filename)
                if path is None:
                    continue
                if len(files) >= MAX_FILES:
                    raise UploadError(f"The ZIP has more than {MAX_FILES} source files.")
                # Read one byte past the limit: the size in the ZIP header can lie.
                with archive.open(info) as member:
                    data = member.read(MAX_FILE_BYTES + 1)
                if len(data) > MAX_FILE_BYTES:
                    raise UploadError(f"{path} is larger than the 2 MB per-file limit.")
                total += len(data)
                if total > MAX_TOTAL_BYTES:
                    raise UploadError("The project is larger than the 50 MB limit.")
                files[path] = data
    except (zipfile.BadZipFile, EOFError) as error:
        raise UploadError("That file is not a valid ZIP.") from error
    except RuntimeError as error:
        raise UploadError("Password-protected ZIP files are not supported.") from error
    except NotImplementedError as error:
        raise UploadError("That ZIP uses a compression method we can't read.") from error
    return _strip_common_root(files)


def read_loose_files(uploads: Iterable[tuple[str, BinaryIO]]) -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    total = 0
    for name, stream in uploads:
        path = _clean_path(name)
        if path is None:
            continue
        if path in files:
            raise UploadError(f"{path} was uploaded twice.")
        data = stream.read(MAX_FILE_BYTES + 1)
        if len(data) > MAX_FILE_BYTES:
            raise UploadError(f"{path} is larger than the 2 MB per-file limit.")
        total += len(data)
        if total > MAX_TOTAL_BYTES:
            raise UploadError("The project is larger than the 50 MB limit.")
        files[path] = data
    return _strip_common_root(files)


def content_hash(data: bytes) -> bytes:
    # Line endings are normalized so the same code digests the same on any OS.
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).digest()


def leaf_hash(path: str, content: bytes) -> bytes:
    """A file's leaf in the Merkle tree, from its path and its content hash."""
    return hashlib.sha256(b"\x00" + path.encode("utf-8") + b"\x00" + content).digest()


def _node(left: bytes, right: bytes) -> bytes:
    return hashlib.sha256(b"\x01" + left + right).digest()


def merkle_root(leaves: list[bytes]) -> bytes:
    """Merkle root. An odd node moves up as is: duplicating it would let two
    different file lists produce the same root."""
    level = leaves
    while len(level) > 1:
        parents = [_node(level[i], level[i + 1]) for i in range(0, len(level) - 1, 2)]
        if len(level) % 2:
            parents.append(level[-1])
        level = parents
    return level[0]


def merkle_proof(leaves: list[bytes], index: int) -> list[dict]:
    """The sibling hashes from one leaf up to the root. With them, anyone holding that
    one file can rebuild the root without seeing any other file."""
    proof = []
    level = leaves
    while len(level) > 1:
        if index % 2:
            proof.append({"side": "left", "hash": level[index - 1].hex()})
        elif index + 1 < len(level):
            proof.append({"side": "right", "hash": level[index + 1].hex()})
        # Otherwise this is the odd node that moves up unchanged: no step.
        parents = [_node(level[i], level[i + 1]) for i in range(0, len(level) - 1, 2)]
        if len(level) % 2:
            parents.append(level[-1])
        level, index = parents, index // 2
    return proof


def root_from_proof(leaf: bytes, proof: list[dict]) -> bytes:
    node = leaf
    for step in proof:
        sibling = bytes.fromhex(step["hash"])
        node = _node(sibling, node) if step["side"] == "left" else _node(node, sibling)
    return node


def file_hashes(files: dict[str, bytes]) -> list[dict]:
    """Each file's path and content hash, in Merkle-tree order. Enough to build file
    proofs later without keeping any source code."""
    return [{"path": path, "hash": content_hash(files[path]).hex()} for path in sorted(files)]


def project_digest(files: dict[str, bytes]) -> str:
    """The project's ID: a Merkle root over each file's path and contents."""
    leaves = [leaf_hash(path, content_hash(files[path])) for path in sorted(files)]
    return merkle_root(leaves).hex()


def analyze_project(files: dict[str, bytes]) -> AnalyzedProject:
    if not files:
        raise UploadError(
            "No supported source files were found. CodeProof reads Python, Java, "
            "JavaScript, C and C++."
        )

    sections: list[dict] = []
    skipped: list[dict] = []
    partly_parsed: list[str] = []
    for path in sorted(files):
        language = EXTENSIONS.get(posixpath.splitext(path)[1].lower())
        try:
            if language is None:
                sections.extend(analyze_python(path, files[path]))
            else:
                found, had_errors = analyze_tree_sitter(path, files[path], language)
                sections.extend(found)
                if had_errors:
                    partly_parsed.append(path)
        except (ValueError, RecursionError, MemoryError) as error:
            skipped.append({"path": path, "reason": str(error)})

    return AnalyzedProject(
        digest=project_digest(files),
        file_count=len(files),
        sections=sections,
        skipped_files=skipped,
        partly_parsed=partly_parsed,
        files=file_hashes(files),
    )


def preview_snippet(language: str, source: str) -> dict:
    """Tokenizes a single snippet for the live sandbox, even if shorter than MIN_TOKENS."""
    import ast
    from .analyzer import _tokens as py_tokens
    from .fingerprints import sha256, winnow
    from .languages import GRAMMARS, _Tokenizer as TsTokenizer
    import tree_sitter

    data = source.encode("utf-8", "replace")
    if language == "python":
        try:
            tree = ast.parse(source)
        except SyntaxError as error:
            return {"error": f"SyntaxError at line {error.lineno}: {error.msg}"}
        tokens = py_tokens(tree)
    elif language in GRAMMARS:
        tree = tree_sitter.Parser(GRAMMARS[language].language).parse(data)
        tok = TsTokenizer()
        tok.visit(tree.root_node)
        tokens = tok.tokens
    else:
        return {"error": "Unsupported language."}

    return {
        "language": language,
        "token_count": len(tokens),
        "tokens_preview": " ".join(tokens[:24]),
        "structural_hash": sha256(" ".join(tokens))[:16] if tokens else "",
        "kgram_count": len(winnow(tokens)) if tokens else 0,
    }
