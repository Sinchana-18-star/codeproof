import json

from .conftest import (
    COMMIT_TX, NEW_OWNER, REVEAL_TX, TRANSFER_TX, WALLET, Browser, sample_files, zip_bytes,
)


def html(response):
    return response.get_data(as_text=True)


def test_home_page_loads(browser):
    assert "Prove who wrote the code first" in html(browser.client.get("/"))


def test_signup_rejects_bad_input_and_duplicates(browser):
    assert "at least 8" in html(browser.post("/signup", {"username": "sinchana", "password": "short"}))
    assert "Usernames are" in html(browser.post("/signup", {"username": "a!b", "password": "long enough"}))
    assert "Usernames are" in html(browser.post("/signup", {"username": "ab", "password": "long enough"}))
    browser.signup("sinchana")
    assert "taken" in html(browser.post("/signup", {"username": "SINCHANA", "password": "long enough"}))


def test_login_and_wrong_password(app, browser):
    browser.signup("sinchana")
    other = Browser(app)
    assert "Wrong username" in html(other.post("/login", {"username": "sinchana", "password": "nope nope"}))
    assert other.post("/login", {"username": "sinchana", "password": "correct horse"}).status_code == 302


def test_passwords_are_not_stored_in_plain_text(app, browser):
    import sqlite3
    browser.signup("sinchana")
    stored = sqlite3.connect(app.config["DATABASE"]).execute("SELECT password_hash FROM users").fetchone()[0]
    assert "correct horse" not in stored


def test_post_without_csrf_token_is_rejected(browser):
    assert browser.client.post("/login", data={"username": "a", "password": "b"}).status_code == 400
    assert browser.client.post("/login", data={"csrf": "é"}).status_code == 400


def test_check_requires_login(browser):
    response = browser.post("/check", {"name": "x"})
    assert response.status_code == 302 and "/login" in response.headers["Location"]


def test_first_project_has_no_matches(browser):
    browser.signup("sinchana")
    page = html(browser.client.get(browser.check("original", sample_files("original"))))
    assert "No similar registered code" in page
    assert "Register with MetaMask" in page


def test_unregistered_projects_are_not_compared(app, browser):
    browser.signup("sinchana")
    browser.check("original", sample_files("original"))
    other = Browser(app).signup("sanidhya")
    assert "No similar registered code" in html(other.client.get(other.check("copy", sample_files("renamed"))))


def test_renamed_copy_of_registered_project_is_flagged(app, browser):
    browser.signup("sinchana")
    browser.register(browser.check("original", sample_files("original")))

    other = Browser(app).signup("sanidhya")
    page = html(other.client.get(other.check("copy", sample_files("renamed"))))
    assert "100%" in page and "Possible reuse" in page and "Renamed copy" in page
    assert "Digest verified on chain" in page
    assert WALLET in page
    assert "Human review required" in page


def test_unrelated_project_is_not_flagged(app, browser):
    browser.signup("sinchana")
    browser.register(browser.check("original", sample_files("original")))
    other = Browser(app).signup("sanidhya")
    page = html(other.client.get(other.check("stats", sample_files("unrelated"))))
    assert "No similar registered code" in page and "Possible reuse" not in page


def test_source_code_is_not_stored(app, browser):
    import sqlite3
    browser.signup("sinchana")
    browser.check("original", sample_files("original"))
    row = sqlite3.connect(app.config["DATABASE"]).execute("SELECT sections, report FROM projects").fetchone()
    assert "item[\"quantity\"]" not in "".join(row)
    assert all("source" not in section for section in json.loads(row[0]))


def test_other_users_cannot_see_or_register_a_project(app, browser):
    browser.signup("sinchana")
    location = browser.check("original", sample_files("original"))
    other = Browser(app).signup("sanidhya")
    assert other.client.get(location).status_code == 404
    for step, body in [
        ("register/prepare", {"wallet": WALLET}), ("commit/confirm", {"tx_hash": COMMIT_TX}),
        ("register/reveal", {"wallet": WALLET}), ("register/confirm", {"tx_hash": REVEAL_TX}),
        ("transfer/prepare", {"new_owner": NEW_OWNER}), ("transfer/confirm", {"tx_hash": TRANSFER_TX}),
    ]:
        assert other.post_json(f"{location}/{step}", body).status_code == 404, step


def test_project_name_is_escaped(browser):
    browser.signup("sinchana")
    page = html(browser.client.get(browser.check("<script>alert(1)</script>", sample_files("original"))))
    assert "<script>alert(1)" not in page


def test_upload_errors_are_shown(browser):
    browser.signup("sinchana")
    response = browser.post(
        "/check", {"name": "x", "files": (zip_bytes({"a.txt": b"hi"}), "x.zip")},
        content_type="multipart/form-data", follow_redirects=True,
    )
    assert "No supported source files" in html(response)


def test_confirm_rejects_bad_and_wrong_transactions(browser):
    browser.signup("sinchana")
    location = browser.check("original", sample_files("original"))
    assert browser.post_json(f"{location}/register/confirm", {"tx_hash": "nope"}).status_code == 400
    assert browser.post_json(f"{location}/register/confirm", {"tx_hash": 5}).status_code == 400
    assert browser.post_json(f"{location}/register/confirm", {"tx_hash": "0x" + "cd" * 32}).status_code == 400


def test_prepare_and_register_flow(browser):
    browser.signup("sinchana")
    location = browser.check("original", sample_files("original"))
    browser.register(location)
    page = html(browser.client.get(location))
    assert "Digest verified on chain" in page and "Register with MetaMask" not in page
    assert browser.post_json(f"{location}/register/prepare", {"wallet": WALLET}).status_code == 409


def test_exact_code_cannot_be_registered_twice(app, browser):
    browser.signup("sinchana")
    browser.register(browser.check("original", sample_files("original")))
    other = Browser(app).signup("sanidhya")
    location = other.check("same", sample_files("original"))
    page = html(other.client.get(location))
    assert "already registered" in page and "Register with MetaMask" not in page
    assert other.post_json(f"{location}/register/prepare", {"wallet": WALLET}).status_code == 409


def test_chain_offline_still_gives_a_report(browser, chain):
    browser.signup("sinchana")
    location = browser.check("original", sample_files("original"))
    chain.online = False
    page = html(browser.client.get(location))
    assert "Is Ganache running" in page and "Register with MetaMask" not in page
    assert browser.post_json(f"{location}/register/prepare", {"wallet": WALLET}).status_code == 503


def test_stored_record_that_differs_from_chain_is_flagged(app, browser, chain):
    browser.signup("sinchana")
    browser.register(browser.check("original", sample_files("original")))
    chain.records.clear()
    other = Browser(app).signup("sanidhya")
    assert "Not found on chain" in html(other.client.get(other.check("copy", sample_files("renamed"))))


def test_public_verify_by_upload_and_digest(app, browser):
    browser.signup("sinchana")
    location = browser.check("original", sample_files("original"))
    visitor = Browser(app)

    upload = {"files": (zip_bytes(sample_files("original")), "original.zip")}
    assert "Not registered" in html(visitor.post("/verify", upload, content_type="multipart/form-data"))

    browser.register(location)
    upload = {"files": (zip_bytes(sample_files("original")), "original.zip")}
    page = html(visitor.post("/verify", upload, content_type="multipart/form-data"))
    assert "Registered on chain" in page and WALLET in page

    changed = {**sample_files("original"), "inventory.py": sample_files("original")["inventory.py"] + b"\n# edit\n"}
    upload = {"files": (zip_bytes(changed), "changed.zip")}
    assert "Not registered" in html(visitor.post("/verify", upload, content_type="multipart/form-data"))


def test_verify_rejects_bad_digest(browser):
    assert "64-character" in html(browser.post("/verify", {"digest": "abc"}))


def test_commitment_hides_the_digest_and_salt(app, browser, chain):
    import sqlite3
    browser.signup("sinchana")
    location = browser.check("original", sample_files("original"))
    response = browser.post_json(f"{location}/register/prepare", {"wallet": WALLET}).get_json()
    assert response["stage"] == "commit"
    digest, salt = sqlite3.connect(app.config["DATABASE"]).execute(
        "SELECT digest, salt FROM projects").fetchone()
    assert chain.commitments[-1] != digest
    assert digest not in str(response) and salt not in str(response)


def test_each_registration_gets_a_new_salt(browser, chain):
    browser.signup("sinchana")
    location = browser.check("original", sample_files("original"))
    browser.post_json(f"{location}/register/prepare", {"wallet": WALLET})
    browser.post_json(f"{location}/register/prepare", {"wallet": WALLET})
    assert chain.commitments[0] != chain.commitments[1]


def test_reveal_needs_a_confirmed_commitment_and_the_same_wallet(browser):
    browser.signup("sinchana")
    location = browser.check("original", sample_files("original"))
    browser.post_json(f"{location}/register/prepare", {"wallet": WALLET})
    assert browser.post_json(f"{location}/register/reveal", {"wallet": WALLET}).status_code == 409

    assert browser.post_json(f"{location}/commit/confirm", {"tx_hash": "0x" + "00" * 32}).status_code == 400
    assert browser.post_json(f"{location}/commit/confirm", {"tx_hash": COMMIT_TX}).status_code == 200
    response = browser.post_json(f"{location}/register/reveal", {"wallet": NEW_OWNER})
    assert response.status_code == 409 and "Switch MetaMask back" in response.get_json()["error"]
    assert browser.post_json(f"{location}/register/reveal", {"wallet": WALLET}).status_code == 200


def test_unfinished_registration_resumes_at_the_reveal(browser):
    browser.signup("sinchana")
    location = browser.check("original", sample_files("original"))
    browser.post_json(f"{location}/register/prepare", {"wallet": WALLET})
    browser.post_json(f"{location}/commit/confirm", {"tx_hash": COMMIT_TX})
    assert "Finish registration" in html(browser.client.get(location))
    assert browser.post_json(f"{location}/register/prepare", {"wallet": WALLET}).get_json() == {"stage": "reveal"}


def test_prepare_rejects_bad_wallet(browser):
    browser.signup("sinchana")
    location = browser.check("original", sample_files("original"))
    for wallet in ["", "0x123", "0x" + "00" * 20, 7]:
        assert browser.post_json(f"{location}/register/prepare", {"wallet": wallet}).status_code == 400


def test_transfer_changes_owner(app, browser):
    browser.signup("sinchana")
    location = browser.check("original", sample_files("original"))
    browser.register(location)

    assert browser.post_json(f"{location}/transfer/prepare", {"new_owner": "nope"}).status_code == 400
    assert browser.post_json(f"{location}/transfer/prepare", {"new_owner": WALLET}).status_code == 400
    assert browser.post_json(f"{location}/transfer/prepare", {"new_owner": NEW_OWNER}).status_code == 200
    assert browser.post_json(f"{location}/transfer/confirm", {"tx_hash": TRANSFER_TX}).status_code == 200

    page = html(browser.client.get(location))
    assert NEW_OWNER in page and "Digest verified on chain" in page


def test_transfer_needs_registration_first(browser):
    browser.signup("sinchana")
    location = browser.check("original", sample_files("original"))
    assert browser.post_json(f"{location}/transfer/prepare", {"new_owner": NEW_OWNER}).status_code == 409


def test_certificate_shows_record_and_qr_code(app, browser):
    from codeproof.project import analyze_project
    browser.signup("sinchana")
    location = browser.check("original", sample_files("original"))
    digest = analyze_project(sample_files("original")).digest
    assert Browser(app).client.get(f"/certificate/{digest}").status_code == 404

    browser.register(location)
    page = html(Browser(app).client.get(f"/certificate/{digest}"))
    assert WALLET in page and digest in page and REVEAL_TX in page
    assert "<svg" in page and f"/verify?digest={digest}" in page


def test_certificate_rejects_bad_digest(browser):
    assert browser.client.get("/certificate/nope").status_code == 404


def test_certificate_when_chain_offline(app, browser, chain):
    chain.online = False
    assert Browser(app).client.get("/certificate/" + "ab" * 32).status_code == 503


def test_java_and_javascript_projects_are_checked(app, browser):
    browser.signup("sinchana")
    browser.register(browser.check("java", sample_files("java-original", "*.java")))
    other = Browser(app).signup("sanidhya")
    page = html(other.client.get(other.check("copy", sample_files("java-renamed", "*.java"))))
    assert "100%" in page and "Possible reuse" in page

    page = html(other.client.get(other.check("js", sample_files("js-original", "*.js"))))
    assert "No similar registered code" in page


def test_database_from_before_commit_reveal_is_upgraded(tmp_path, chain, monkeypatch):
    import sqlite3
    from codeproof import create_app
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.executescript("""
        CREATE TABLE users (id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE COLLATE NOCASE,
            password_hash TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT (datetime('now')));
        CREATE TABLE projects (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, name TEXT NOT NULL,
            digest TEXT NOT NULL, file_count INTEGER NOT NULL, sections TEXT NOT NULL, report TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT (datetime('now')), wallet TEXT, tx_hash TEXT,
            block_number INTEGER, chain_id INTEGER, registered_at INTEGER);
    """)
    old.close()
    monkeypatch.setenv("CODEPROOF_AI", "off")
    create_app({"TESTING": True, "SECRET_KEY": "x", "DATABASE": str(path), "REGISTRY": chain})
    columns = {row[1] for row in sqlite3.connect(path).execute("PRAGMA table_info(projects)")}
    assert {"pending_wallet", "salt", "commitment", "commit_tx"} <= columns


def test_names_with_spaces_and_emails_are_valid_usernames(app):
    for username in ["Sinchana D", "team.eclipse@example.com"]:
        Browser(app).signup(username)


def test_rejected_signup_keeps_the_username(browser):
    page = html(browser.post("/signup", {"username": "Sinchana D", "password": "short"}))
    assert "at least 8" in page and 'value="Sinchana D"' in page


def test_on_chain_duplicate_shows_100_percent_even_after_db_reset(app, browser):
    import sqlite3
    browser.signup("sinchana")
    browser.register(browser.check("original", sample_files("original")))
    # Simulate ephemeral DB reset (e.g. Render restart) where SQLite loses the row
    # while the blockchain still holds the registration.
    db = sqlite3.connect(app.config["DATABASE"])
    db.execute("DELETE FROM projects")
    db.commit()
    db.close()

    other = Browser(app).signup("sanidhya")
    page = html(other.client.get(other.check("same", sample_files("original"))))
    assert "100%" in page and "Exact match on chain" in page
    assert "result tilt reveal high" in page
    assert "No similar registered code" not in page
