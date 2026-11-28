"""Single-file proofs, GitHub import and login limiting."""
import io
import json
import os
import sqlite3

import pytest

from codeproof import github
from codeproof.project import (
    UploadError, content_hash, leaf_hash, merkle_proof, merkle_root, project_digest, root_from_proof,
)

from .conftest import Browser, sample_files, zip_bytes


def html(response):
    return response.get_data(as_text=True)


# --- Merkle proofs --------------------------------------------------------------------

@pytest.mark.parametrize("count", [1, 2, 3, 4, 5, 7, 8, 9, 16, 17, 33])
def test_every_file_proof_rebuilds_the_digest(count):
    files = {f"src/f{i}.py": os.urandom(30) for i in range(count)}
    leaves = [leaf_hash(path, content_hash(files[path])) for path in sorted(files)]
    root = merkle_root(leaves)
    assert root.hex() == project_digest(files)
    for index, leaf in enumerate(leaves):
        assert root_from_proof(leaf, merkle_proof(leaves, index)) == root


def test_proof_fails_for_a_changed_file_or_path():
    files = {"a.py": b"x = 1\n", "b.py": b"y = 2\n", "c.py": b"z = 3\n"}
    leaves = [leaf_hash(path, content_hash(files[path])) for path in sorted(files)]
    proof = merkle_proof(leaves, 1)
    root = merkle_root(leaves)
    assert root_from_proof(leaf_hash("b.py", content_hash(b"y = 3\n")), proof) != root
    assert root_from_proof(leaf_hash("d.py", content_hash(b"y = 2\n")), proof) != root


# --- Proofs on the website ------------------------------------------------------------

def registered(app):
    owner = Browser(app).signup("owner")
    location = owner.check("inventory", sample_files("original"))
    owner.register(location)
    return owner, location


def download_proof(browser, location, path="inventory.py"):
    response = browser.client.get(f"{location}/proof", query_string={"path": path})
    assert response.status_code == 200, response.status_code
    assert "attachment" in response.headers["Content-Disposition"]
    return response.get_data()


def check_file(app, source: bytes, proof: bytes):
    visitor = Browser(app)
    return html(visitor.post(
        "/verify/file",
        {"source": (io.BytesIO(source), "inventory.py"), "proof": (io.BytesIO(proof), "proof.json")},
        content_type="multipart/form-data",
    ))


def test_file_proof_shows_the_file_is_registered(app):
    owner, location = registered(app)
    proof = download_proof(owner, location)
    assert json.loads(proof)["path"] == "inventory.py"
    source = sample_files("original")["inventory.py"]
    page = check_file(app, source, proof)
    assert "Part of a registered project" in page and "inventory" in page


def test_changed_file_does_not_match_its_proof(app):
    owner, location = registered(app)
    proof = download_proof(owner, location)
    page = check_file(app, sample_files("original")["inventory.py"] + b"\n# edited\n", proof)
    assert "Doesn&#39;t match" in page or "Doesn't match" in page
    assert "Part of a registered project" not in page


@pytest.mark.parametrize("proof", [
    b"not json",
    b"[]",
    json.dumps({"format": "other", "digest": "ab" * 32, "path": "a.py", "proof": []}).encode(),
    json.dumps({"format": "codeproof-file-proof/1", "digest": "xyz", "path": "a.py", "proof": []}).encode(),
    json.dumps({"format": "codeproof-file-proof/1", "digest": "ab" * 32, "path": "a.py",
                "proof": [{"side": "up", "hash": "ab" * 32}]}).encode(),
])
def test_bad_proof_files_are_rejected(app, proof):
    assert "isn&#39;t a CodeProof file proof" in check_file(app, b"x = 1\n", proof) \
        or "isn't a CodeProof file proof" in check_file(app, b"x = 1\n", proof)


def test_proofs_are_only_for_the_owner_and_registered_projects(app):
    owner, location = registered(app)
    other = Browser(app).signup("other")
    assert other.client.get(f"{location}/proof", query_string={"path": "inventory.py"}).status_code == 404
    assert owner.client.get(f"{location}/proof", query_string={"path": "missing.py"}).status_code == 404

    unregistered = owner.check("draft", sample_files("unrelated"))
    assert owner.client.get(f"{unregistered}/proof", query_string={"path": "textstats.py"}).status_code == 404


def test_report_lists_file_proofs_once_registered(app):
    owner, location = registered(app)
    page = html(owner.client.get(location))
    assert "Prove a single file" in page and "Download proof" in page


def test_rechecking_fills_in_proofs_for_an_older_registration(app):
    owner, location = registered(app)
    sqlite3.connect(app.config["DATABASE"]).execute("UPDATE projects SET files = NULL").connection.commit()
    assert "Check this same code again" in html(owner.client.get(location))
    owner.check("again", sample_files("original"))
    assert "Download proof" in html(owner.client.get(location))


# --- GitHub import --------------------------------------------------------------------

@pytest.fixture
def fake_github(monkeypatch):
    calls = []

    def fetch(url, limit):
        calls.append(url)
        if url.startswith("https://api.github.com/repos/owner/missing"):
            import urllib.error
            raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
        if url.startswith("https://api.github.com/"):
            return json.dumps({"default_branch": "main"}).encode()
        return zip_bytes({f"shop-main/{p}": d for p, d in sample_files("original").items()}).getvalue()

    monkeypatch.setattr(github, "_fetch", fetch)
    return calls


def test_github_repository_is_checked(browser, fake_github):
    browser.signup("sinchana")
    response = browser.post("/check", {"repo_url": "https://github.com/owner/shop"}, content_type="multipart/form-data")
    assert response.status_code == 302
    page = html(browser.client.get(response.headers["Location"]))
    assert "<h1>shop</h1>" in page
    assert fake_github == [
        "https://api.github.com/repos/owner/shop",
        "https://codeload.github.com/owner/shop/zip/refs/heads/main",
    ]


def test_github_import_gives_the_same_digest_as_a_zip(app, fake_github):
    from codeproof.project import analyze_project, read_zip
    _, archive = github.download_repo("https://github.com/owner/shop/tree/main")
    assert analyze_project(read_zip(archive)).digest == project_digest(sample_files("original"))


@pytest.mark.parametrize("url", [
    "https://evil.example/owner/shop", "https://github.com/owner", "file:///etc/passwd",
    "https://github.com/owner/shop/blob/main/a.py", "https://github.com/owner/..",
])
def test_unsafe_or_wrong_links_are_refused(url):
    with pytest.raises(UploadError):
        github.parse_repo_url(url)


def test_github_errors_are_explained(browser, fake_github):
    browser.signup("sinchana")
    page = html(browser.post("/check", {"repo_url": "https://github.com/owner/missing"},
                             content_type="multipart/form-data", follow_redirects=True))
    assert "wasn&#39;t found" in page or "wasn't found" in page

    both = {"repo_url": "https://github.com/owner/shop", "files": (zip_bytes(sample_files("original")), "x.zip")}
    page = html(browser.post("/check", both, content_type="multipart/form-data", follow_redirects=True))
    assert "not both" in page


# --- Login limiting -------------------------------------------------------------------

def test_login_locks_after_five_wrong_passwords(app, browser):
    browser.signup("sinchana")
    other = Browser(app)
    for _ in range(5):
        assert other.post("/login", {"username": "sinchana", "password": "wrong pass"}).status_code == 200
    locked = other.post("/login", {"username": "sinchana", "password": "correct horse"})
    assert locked.status_code == 429 and "Too many wrong passwords" in html(locked)
    # Other accounts aren't affected.
    Browser(app).signup("sanidhya")
    assert Browser(app).post("/login", {"username": "sanidhya", "password": "correct horse"}).status_code == 302


def test_successful_login_resets_the_count(app, browser):
    browser.signup("sinchana")
    other = Browser(app)
    for _ in range(4):
        other.post("/login", {"username": "sinchana", "password": "wrong pass"})
    assert other.post("/login", {"username": "sinchana", "password": "correct horse"}).status_code == 302
    for _ in range(4):
        other.post("/login", {"username": "sinchana", "password": "wrong pass"})
    assert other.post("/login", {"username": "sinchana", "password": "correct horse"}).status_code == 302


# --- Explorer, report export and statistics -----------------------------------------------

def test_explorer_lists_registrations_from_the_chain(app):
    owner, location = registered(app)
    page = html(Browser(app).client.get("/explorer"))
    assert "On-chain explorer" in page and "Certificate" in page
    assert "projects registered" in page


def test_explorer_explains_when_the_chain_is_down(app, chain):
    chain.online = False
    assert "Is Ganache running" in html(Browser(app).client.get("/explorer"))


def test_empty_explorer(app):
    assert "No projects are registered" in html(Browser(app).client.get("/explorer"))


def test_report_can_be_downloaded_as_pdf(app):
    owner, location = registered(app)
    page = html(owner.client.get(location))
    assert "Download report (PDF)" in page and "data-print" in page
    assert "CodeProof similarity report" in page and "print.js" in page


def test_home_page_shows_live_statistics(app):
    registered(app)
    copier = Browser(app).signup("copier")
    copier.check("copy", sample_files("renamed"))
    page = html(Browser(app).client.get("/"))
    assert 'data-count="2"' in page   # two checks run
    assert 'data-count="1"' in page   # one registered, one copy flagged
    assert "possible copies caught" in page


def test_certificate_print_button_still_works(app):
    from codeproof.project import project_digest
    registered(app)
    page = html(Browser(app).client.get(f"/certificate/{project_digest(sample_files('original'))}"))
    assert "data-print" in page and "print.js" in page


# --- Hosting configuration ----------------------------------------------------------------

def test_https_hosting_settings(tmp_path, chain, monkeypatch):
    from codeproof import create_app
    from werkzeug.middleware.proxy_fix import ProxyFix
    monkeypatch.setenv("CODEPROOF_AI", "off")
    monkeypatch.setenv("CODEPROOF_PUBLIC_URL", "https://codeproof.example")
    monkeypatch.setenv("CODEPROOF_BEHIND_PROXY", "1")
    monkeypatch.setenv("CODEPROOF_SECRET_KEY", "from-environment")
    monkeypatch.setenv("CODEPROOF_DATABASE", str(tmp_path / "hosted.db"))
    app = create_app({"TESTING": True, "REGISTRY": chain})
    assert app.config["SESSION_COOKIE_SECURE"] is True
    assert app.config["SECRET_KEY"] == "from-environment"
    assert app.config["DATABASE"] == str(tmp_path / "hosted.db")
    assert isinstance(app.wsgi_app, ProxyFix)


def test_local_settings_stay_as_before(app):
    assert app.config["SESSION_COOKIE_SECURE"] is False
