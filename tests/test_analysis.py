import io
import zipfile

import pytest

from codeproof.analyzer import analyze_python as analyze_file
from codeproof.project import (
    UploadError, analyze_project, merkle_root, project_digest, read_loose_files, read_zip,
)
from codeproof.similarity import compare_projects

from .conftest import sample_files, zip_bytes

FUNCTION = b"""
def total(items, rate):
    '''Add things up.'''
    result = 0
    for item in items:
        if item.quantity > 0:
            result += item.quantity * item.price * rate
    return round(result, 2)
"""


def sections(name):
    return analyze_project(sample_files(name)).sections


def test_comments_and_formatting_do_not_change_exact_hash():
    reformatted = FUNCTION.replace(b"result = 0", b"result   =   0  # start")
    assert analyze_file("a.py", FUNCTION)[0]["exact_hash"] == analyze_file("a.py", reformatted)[0]["exact_hash"]


def test_renaming_changes_exact_hash_but_not_structure():
    renamed = (
        FUNCTION.replace(b"result", b"sum_").replace(b"items", b"rows").replace(b"item", b"row")
        .replace(b"def total", b"def compute").replace(b"quantity", b"count")
    )
    a, b = analyze_file("a.py", FUNCTION)[0], analyze_file("b.py", renamed)[0]
    assert a["exact_hash"] != b["exact_hash"]
    assert a["structural_hash"] == b["structural_hash"]


def test_how_names_are_used_still_matters():
    a = b"def f(x, y):\n    total = x + y + x + y + x + y + x + y + x + y + x + y\n    return total\n"
    b = a.replace(b"x + y", b"x + x")
    assert analyze_file("a.py", a)[0]["structural_hash"] != analyze_file("b.py", b)[0]["structural_hash"]


def test_methods_and_module_code_become_sections():
    source = FUNCTION.replace(b"def total(items", b"def total(self, items").replace(b"\n", b"\n    ")
    code = b"class Cart:" + source + b"\n\nfor n in range(10):\n    if n % 2 == 0:\n        print(n, n * n, n + 1, n - 1)\n"
    names = [section["name"] for section in analyze_file("a.py", code)]
    assert names == ["Cart.total", "<module>"]


def test_tiny_functions_are_ignored():
    assert analyze_file("a.py", b"def get(self):\n    return self.x\n") == []


@pytest.mark.parametrize("bad", [b"def broken(:\n", b"x = 1\x00", b"\xff\xfe\x00bad"])
def test_unparseable_file_is_reported_not_fatal(bad):
    project = analyze_project({"good.py": FUNCTION, "bad.py": bad})
    assert [file["path"] for file in project.skipped_files] == ["bad.py"]
    assert len(project.sections) == 1


def test_identical_project_scores_100():
    result = compare_projects(sections("original"), sections("original"))
    assert result["score"] == 1.0
    assert {match["kind"] for match in result["matches"]} == {"exact"}


def test_renamed_project_scores_100():
    result = compare_projects(sections("renamed"), sections("original"))
    assert result["score"] == 1.0
    assert {match["kind"] for match in result["matches"]} == {"renamed"}


def test_partly_edited_project_matches_every_function():
    result = compare_projects(sections("modified"), sections("original"))
    assert len(result["matches"]) == len(sections("original"))
    assert 0.3 < result["score"] < 1.0
    assert result["containment"] > 0.5
    assert {match["kind"] for match in result["matches"]} == {"modified"}


def test_line_added_at_the_top_does_not_break_partial_match():
    edited = FUNCTION.replace(b"    result = 0", b"    log.info('start', items)\n    result = 0")
    a, b = analyze_file("a.py", edited), analyze_file("b.py", FUNCTION)
    result = compare_projects(a, b)
    assert result["matches"][0]["kind"] == "modified"
    assert result["matches"][0]["score"] > 0.5


def test_unrelated_project_has_no_matches():
    result = compare_projects(sections("unrelated"), sections("original"))
    assert result == {"score": 0.0, "containment": 0.0, "matches": []}


def test_matches_are_one_to_one():
    copy = sections("original")
    result = compare_projects(copy + copy, copy)
    assert len(result["matches"]) == len(copy)


def test_containment_shows_small_project_copied_into_large_one():
    small, large = sections("original")[:2], sections("original") + sections("unrelated")
    result = compare_projects(small, large)
    assert result["containment"] == 1.0
    assert result["score"] < 0.5


def test_empty_projects_do_not_divide_by_zero():
    assert compare_projects([], [])["score"] == 0.0


def test_digest_ignores_order_top_folder_and_line_endings():
    files = sample_files("original")
    base = project_digest(files)
    assert project_digest(dict(reversed(list(files.items())))) == base
    assert project_digest({p: d.replace(b"\n", b"\r\n") for p, d in files.items()}) == base
    assert project_digest(read_zip(zip_bytes({f"any-name/{p}": d for p, d in files.items()}))) == base


def test_digest_changes_with_content_and_path():
    base = project_digest({"a.py": b"x = 1\n", "b.py": b"y = 2\n"})
    assert project_digest({"a.py": b"x = 2\n", "b.py": b"y = 2\n"}) != base
    assert project_digest({"a.py": b"x = 1\n", "c.py": b"y = 2\n"}) != base


def test_merkle_root_has_no_duplicate_leaf_collision():
    a, b, c = bytes(32), bytes([1]) * 32, bytes([2]) * 32
    assert merkle_root([a, b, c]) != merkle_root([a, b, c, c])


def test_zip_ignores_traversal_and_non_source_paths():
    files = read_zip(zip_bytes({
        "../evil.py": b"x = 1", "/abs.py": b"x = 1", "C:/win.py": b"x = 1",
        "venv/lib.py": b"x = 1", "pkg/__pycache__/a.py": b"x = 1", "notes.txt": b"hi",
        "pkg/app.py": b"x = 1", "pkg/sub/util.py": b"y = 2",
    }))
    assert sorted(files) == ["app.py", "sub/util.py"]


def test_zip_bomb_is_rejected_by_real_size():
    with pytest.raises(UploadError, match="2 MB"):
        read_zip(zip_bytes({"big.py": b"#" * (2 * 1024 * 1024 + 1)}))


def test_invalid_zip_is_rejected():
    with pytest.raises(UploadError, match="valid ZIP"):
        read_zip(io.BytesIO(b"not a zip"))


def test_empty_project_is_rejected():
    with pytest.raises(UploadError, match="No supported"):
        analyze_project(read_zip(zip_bytes({"readme.md": b"hi"})))


def test_loose_file_too_large_is_rejected():
    with pytest.raises(UploadError, match="2 MB"):
        read_loose_files([("a.py", io.BytesIO(b"#" * (2 * 1024 * 1024 + 1)))])


def test_zip_has_no_files_on_disk_side_effects(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("a.py", "x = 1")
    buffer.seek(0)
    read_zip(buffer)
    assert list(tmp_path.iterdir()) == []


def _with_embedding(section, vector):
    return {**section, "embedding": vector}


def test_ai_match_needs_a_very_high_cosine():
    a = analyze_file("a.py", FUNCTION)[0]
    b = {**analyze_file("b.py", FUNCTION)[0], "exact_hash": "x", "structural_hash": "y", "kgrams": ["z"]}

    close = compare_projects([_with_embedding(a, [1.0, 0.0])], [_with_embedding(b, [1.0, 0.001])])
    assert close["matches"][0]["kind"] == "ai"
    assert 0.3 <= close["matches"][0]["score"] <= 1.0

    # 0.97 looks high, but most unrelated code reaches it with CodeBERT.
    far = compare_projects([_with_embedding(a, [1.0, 0.0])], [_with_embedding(b, [0.97, 0.243])])
    assert far["matches"] == []


# --- Winnowing ------------------------------------------------------------------------

def test_winnowing_keeps_fewer_fingerprints_than_kgrams():
    from codeproof.fingerprints import _kgram_hashes, winnow
    tokens = [f"T{i % 17}" for i in range(400)] + [f"U{i}" for i in range(200)]
    assert 0 < len(winnow(tokens)) < len(set(_kgram_hashes(tokens)))


def test_winnowing_guarantees_shared_runs_are_found():
    """Any run of GUARANTEE_THRESHOLD tokens shared by two sequences must give at least
    one shared fingerprint, however different the rest is."""
    import random
    from codeproof.fingerprints import GUARANTEE_THRESHOLD, winnow
    rng = random.Random(7)
    for _ in range(200):
        shared = [f"S{rng.randrange(50)}" for _ in range(GUARANTEE_THRESHOLD)]
        a = [f"A{rng.randrange(50)}" for _ in range(rng.randrange(0, 60))] + shared
        b = shared + [f"B{rng.randrange(50)}" for _ in range(rng.randrange(0, 60))]
        assert set(winnow(a)) & set(winnow(b))


# --- Java, JavaScript, C and C++ ------------------------------------------------------

from codeproof.languages import analyze_tree_sitter  # noqa: E402

JAVA = b"""
class Cart {
    // Adds up the value of all items in stock.
    double total(List<Item> items, double rate) {
        double result = 0;
        for (Item item : items) {
            if (item.quantity > 0) {
                result += item.quantity * item.price * rate;
            }
        }
        return Math.round(result * 100) / 100.0;
    }
}
"""


def tree_sections(data, language, path="A"):
    return analyze_tree_sitter(path, data, language)[0]


def test_java_methods_are_named_with_their_class():
    assert [s["name"] for s in tree_sections(JAVA, "java")] == ["Cart.total"]


def test_java_comments_and_formatting_do_not_matter():
    reformatted = JAVA.replace(b"// Adds up the value of all items in stock.\n", b"").replace(b"        ", b"  ")
    assert tree_sections(JAVA, "java")[0]["exact_hash"] == tree_sections(reformatted, "java")[0]["exact_hash"]


def test_java_rename_is_detected():
    renamed = (JAVA.replace(b"Item", b"Row").replace(b"item", b"row").replace(b"result", b"sum")
               .replace(b"total", b"compute").replace(b"quantity", b"count"))
    a, b = tree_sections(JAVA, "java")[0], tree_sections(renamed, "java")[0]
    assert a["exact_hash"] != b["exact_hash"] and a["structural_hash"] == b["structural_hash"]


def test_optional_braces_do_not_matter():
    with_braces = JAVA
    without = JAVA.replace(b"if (item.quantity > 0) {\n                result += item.quantity * item.price * rate;\n            }",
                           b"if (item.quantity > 0) result += item.quantity * item.price * rate;")
    assert without != with_braces
    assert tree_sections(with_braces, "java")[0]["structural_hash"] == tree_sections(without, "java")[0]["structural_hash"]


def test_javascript_functions_arrows_methods_and_module_code():
    code = b"""
function total(items) { let t = 0; for (const i of items) { if (i.q > 0) { t += i.q * i.p; } } return Math.round(t * 100) / 100; }
const low = (items, limit) => { const out = []; for (const [k, v] of Object.entries(items)) { if (v.q < limit) { out.push([k, v.q]); } } return out; };
class Shop { sell(items, k, n) { const it = items[k]; if (!it) { throw new Error("no " + k); } it.q -= n; return it.q * it.p * n + 1; } }
app.get("/", (req, res) => { res.send(total(req.query.items) + low(req.query.items, 5).length + "!" + req.query.name); });
"""
    names = [s["name"] for s in tree_sections(code, "javascript")]
    assert names == ["total", "low", "Shop.sell", "<module>"]


def test_c_and_cpp_functions_are_found():
    c_code = b"int sum(int *values, int n) { int total = 0; for (int i = 0; i < n; i++) { if (values[i] > 0) total += values[i] * 2 + 1; } return total; }"
    cpp_code = b"namespace shop { class Cart { public: int sum(int *v, int n) { int t = 0; for (int i = 0; i < n; i++) { if (v[i] > 0) t += v[i] * 2 + 1; } return t; } }; }"
    assert [s["name"] for s in tree_sections(c_code, "c")] == ["sum"]
    assert [s["name"] for s in tree_sections(cpp_code, "cpp")] == ["shop.Cart.sum"]


def test_broken_code_is_flagged_but_still_analyzed():
    sections, had_errors = analyze_tree_sitter("A.java", JAVA.replace(b"return", b"return )))"), "java")
    assert had_errors and len(sections) == 1


def test_different_languages_never_match():
    from codeproof.project import analyze_project
    java = analyze_project({"A.java": JAVA}).sections
    as_python = [{**java[0], "language": "python"}]
    assert compare_projects(java, as_python)["matches"] == []


def test_project_with_several_languages():
    project = analyze_project({
        "a.py": FUNCTION, "A.java": JAVA, "x.txt": b"ignored",
    })
    assert sorted(s["language"] for s in project.sections) == ["java", "python"]
