"""The CodeProof website: accounts, upload, reports, registration and verification."""
from __future__ import annotations

import hmac
import json
import os
import re
import secrets
import sqlite3
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timezone
from functools import wraps

import segno
from flask import (
    Blueprint, abort, current_app, flash, g, jsonify, redirect, render_template, request,
    session, url_for,
)
from markupsafe import Markup
from web3 import Web3
from werkzeug.exceptions import RequestEntityTooLarge
from werkzeug.security import check_password_hash, generate_password_hash

from . import ai
from .chain import ChainError, RegistrationError, commitment_for
from .db import get_db
from .github import download_repo
from .project import (
    MAX_FILE_BYTES, UploadError, analyze_project, content_hash, leaf_hash, merkle_proof,
    preview_snippet, read_loose_files, read_zip, root_from_proof,
)
from .similarity import compare_projects

bp = Blueprint("web", __name__)

MAX_NAME_LENGTH = 100
WARNING_LEVEL = 0.5
# Allows a full name ("Sinchana D") or an email address as the username.
USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9 _.@-]{3,40}$")
DIGEST_PATTERN = re.compile(r"^(0x)?[0-9a-fA-F]{64}$")
TX_HASH_PATTERN = re.compile(r"^0x[0-9a-fA-F]{64}$")


def registry():
    return current_app.extensions["registry"]


@bp.app_template_filter("utc")
def format_utc(timestamp: int | None) -> str:
    if timestamp is None:
        return ""
    return datetime.fromtimestamp(timestamp, timezone.utc).strftime("%d %b %Y, %H:%M UTC")


@bp.app_template_filter("short")
def short_address(address: str | None) -> str:
    """0x2771C6Eb…688A40b → 0x2771…8A40b, for display; the full one goes in a tooltip."""
    if not address or len(address) < 14:
        return address or ""
    return f"{address[:6]}…{address[-5:]}"


@bp.app_template_filter("percent")
def format_percent(value: float) -> str:
    return f"{value * 100:.0f}%"


# --- Security plumbing -------------------------------------------------------------


def csrf_token() -> str:
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(32)
    return session["csrf"]


@bp.app_context_processor
def template_globals():
    return {"csrf_token": csrf_token, "user": g.get("user")}


@bp.before_app_request
def load_user_and_check_csrf():
    user_id = session.get("user_id")
    g.user = None
    if user_id is not None:
        g.user = get_db().execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()

    if request.method == "POST":
        sent = request.headers.get("X-CSRF-Token") or request.form.get("csrf", "")
        expected = session.get("csrf", "\0")
        if not hmac.compare_digest(sent.encode("utf-8"), expected.encode("utf-8")):
            abort(400, "Your session expired. Reload the page and try again.")


@bp.after_app_request
def security_headers(response):
    response.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@bp.app_errorhandler(RequestEntityTooLarge)
def upload_too_large(_error):
    flash("That upload is larger than the 50 MB limit.", "error")
    return redirect(url_for("web.index"))


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            return redirect(url_for("web.login"))
        return view(*args, **kwargs)
    return wrapped


def own_project(project_id: int) -> sqlite3.Row:
    """The signed-in user's project. Other people's projects look like they don't exist."""
    project = get_db().execute(
        "SELECT * FROM projects WHERE id = ? AND user_id = ?", (project_id, g.user["id"])
    ).fetchone()
    if project is None:
        abort(404)
    return project


# --- Accounts ----------------------------------------------------------------------

MAX_LOGIN_FAILURES = 5
LOCKOUT_SECONDS = 10 * 60


class LoginLimiter:
    """Locks a username for 10 minutes after 5 wrong passwords, so a password can't be
    guessed by trying thousands. Kept in memory: a restart clears it."""

    def __init__(self) -> None:
        self._failures: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def _recent(self, key: str, now: float) -> deque:
        failures = self._failures[key]
        while failures and now - failures[0] > LOCKOUT_SECONDS:
            failures.popleft()
        return failures

    def wait_seconds(self, key: str) -> int:
        """How long the username is still locked, or 0."""
        now = time.monotonic()
        with self._lock:
            failures = self._recent(key, now)
            if len(failures) < MAX_LOGIN_FAILURES:
                return 0
            return int(LOCKOUT_SECONDS - (now - failures[-MAX_LOGIN_FAILURES])) + 1

    def failed(self, key: str) -> None:
        with self._lock:
            self._recent(key, time.monotonic()).append(time.monotonic())

    def succeeded(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)



@bp.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        if not USERNAME_PATTERN.match(username):
            flash("Usernames are 3-40 characters: letters, numbers, spaces, and . _ - @", "error")
        elif len(password) < 8:
            flash("Use a password of at least 8 characters.", "error")
        else:
            db = get_db()
            try:
                cursor = db.execute(
                    "INSERT INTO users (username, password_hash) VALUES (?, ?)",
                    (username, generate_password_hash(password)),
                )
                db.commit()
            except sqlite3.IntegrityError:
                flash("That username is taken.", "error")
            else:
                session.clear()
                session["user_id"] = cursor.lastrowid
                return redirect(url_for("web.index"))
    return render_template("auth.html", mode="signup")


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        limiter = current_app.extensions["login_limiter"]
        key = username.lower()
        wait = limiter.wait_seconds(key)
        if wait:
            flash(f"Too many wrong passwords. Try again in {(wait + 59) // 60} minutes.", "error")
            return render_template("auth.html", mode="login"), 429

        row = get_db().execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        if row and check_password_hash(row["password_hash"], request.form.get("password", "")):
            limiter.succeeded(key)
            session.clear()
            session["user_id"] = row["id"]
            return redirect(url_for("web.index"))
        limiter.failed(key)
        flash("Wrong username or password.", "error")
    return render_template("auth.html", mode="login")


@bp.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("web.index"))


# --- Upload and originality check --------------------------------------------------


def read_upload() -> tuple[dict[str, bytes], str]:
    """The uploaded files, or a GitHub repository's, plus a name to suggest for it."""
    uploads = [item for item in request.files.getlist("files") if item.filename]
    repo_url = request.form.get("repo_url", "").strip()
    if uploads and repo_url:
        raise UploadError("Upload files or paste a GitHub link, not both.")
    if repo_url:
        name, archive = download_repo(repo_url)
        return read_zip(archive), name
    if not uploads:
        raise UploadError("Choose a ZIP or some source files, or paste a GitHub link.")
    if len(uploads) == 1 and uploads[0].filename.lower().endswith(".zip"):
        return read_zip(uploads[0].stream), uploads[0].filename[:-4]
    if any(item.filename.lower().endswith(".zip") for item in uploads):
        raise UploadError("Upload one ZIP on its own, or only source files.")
    return read_loose_files((item.filename, item.stream) for item in uploads), ""


def build_report(sections: list[dict], digest: str, user_id: int, ai_ran: bool) -> dict:
    """Compares the sections with every registered project."""
    rows = get_db().execute(
        "SELECT id, user_id, name, digest, sections, wallet, registered_at "
        "FROM projects WHERE tx_hash IS NOT NULL"
    ).fetchall()

    matches = []
    identical_to = None
    for row in rows:
        if row["digest"] == digest:
            identical_to = row["id"]
        comparison = compare_projects(sections, json.loads(row["sections"]))
        if comparison["matches"]:
            matches.append({
                **comparison,
                "name": row["name"],
                "digest": row["digest"],
                "wallet": row["wallet"],
                "registered_at": row["registered_at"],
                "is_own": row["user_id"] == user_id,
            })
    matches.sort(key=lambda match: -match["containment"])

    return {
        "ai_ran": ai_ran,
        "matches": matches,
        "identical_to": identical_to,
        "highest": matches[0]["containment"] if matches else 0.0,
    }


def site_stats() -> dict:
    """Totals for the home page, from the database (the explorer reads the chain)."""
    row = get_db().execute(
        "SELECT COUNT(*) AS checks, "
        "COUNT(tx_hash) AS registered, "
        "SUM(CASE WHEN json_extract(report, '$.highest') >= ? THEN 1 ELSE 0 END) AS flagged, "
        "COALESCE(SUM(file_count), 0) AS files_checked, "
        "COALESCE(SUM(CASE WHEN tx_hash IS NOT NULL THEN file_count ELSE 0 END), 0) AS files_registered "
        "FROM projects", (WARNING_LEVEL,),
    ).fetchone()
    return {
        "checks": row["checks"],
        "registered": row["registered"],
        "flagged": row["flagged"] or 0,
        "files_checked": row["files_checked"] or 0,
        "files_registered": row["files_registered"] or 0,
    }


@bp.get("/")
def index():
    projects = []
    if g.user:
        projects = get_db().execute(
            "SELECT id, name, digest, created_at, tx_hash, report FROM projects "
            "WHERE user_id = ? ORDER BY id DESC", (g.user["id"],),
        ).fetchall()
        projects = [{**row, "report": json.loads(row["report"])} for row in map(dict, projects)]
    return render_template("index.html", projects=projects, stats=site_stats())


@bp.post("/check")
@login_required
def check():
    name = request.form.get("name", "").strip()
    try:
        if len(name.encode("utf-8")) > MAX_NAME_LENGTH:
            raise UploadError(f"Give the project a name of up to {MAX_NAME_LENGTH} characters.")
        files, suggested_name = read_upload()
        name = name or suggested_name.strip()[:MAX_NAME_LENGTH]
        if not name:
            raise UploadError("Give the project a name.")
        analyzed = analyze_project(files)
    except UploadError as error:
        flash(str(error), "error")
        return redirect(url_for("web.index"))

    ai_ran = ai.add_embeddings(analyzed.sections)
    for section in analyzed.sections:
        section.pop("source")

    report = build_report(analyzed.sections, analyzed.digest, g.user["id"], ai_ran)
    try:
        on_chain = registry().get_record(analyzed.digest)
    except ChainError:
        on_chain = None
    if on_chain is not None:
        report["highest"] = max(report["highest"], 1.0)
        report["chain_match"] = {
            "name": on_chain.project_name,
            "owner": on_chain.owner,
            "registered_at": on_chain.timestamp,
        }
    report["skipped_files"] = analyzed.skipped_files
    report["partly_parsed"] = analyzed.partly_parsed
    report["section_count"] = len(analyzed.sections)

    db = get_db()
    files_json = json.dumps(analyzed.files)
    cursor = db.execute(
        "INSERT INTO projects (user_id, name, digest, file_count, sections, report, files) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (g.user["id"], name, analyzed.digest, analyzed.file_count,
         json.dumps(analyzed.sections), json.dumps(report), files_json),
    )
    # Projects registered before file proofs existed get them when re-checked.
    db.execute(
        "UPDATE projects SET files = ? WHERE user_id = ? AND digest = ? AND files IS NULL",
        (files_json, g.user["id"], analyzed.digest),
    )
    db.commit()
    return redirect(url_for("web.project_report", project_id=cursor.lastrowid))


def digest_check(digest: str, wallet: str | None) -> str:
    """Compares a stored registration with the chain, which is the source of truth."""
    try:
        record = registry().get_record(digest)
    except ChainError:
        return "offline"
    if record is None:
        return "missing"
    return "verified" if wallet is None or record.owner == wallet else "mismatch"


@bp.get("/projects/<int:project_id>")
@login_required
def project_report(project_id: int):
    project = own_project(project_id)
    report = json.loads(project["report"])
    for match in report["matches"]:
        match["digest_check"] = digest_check(match["digest"], match["wallet"])

    existing = None
    chain_error = None
    own_check = None
    try:
        existing = registry().get_record(project["digest"])
    except ChainError as error:
        chain_error = str(error)
    if project["tx_hash"]:
        own_check = digest_check(project["digest"], project["wallet"])
    effective_highest = 1.0 if (existing and not project["tx_hash"]) else report["highest"]

    return render_template(
        "report.html", project=project, report=report, existing=existing,
        chain_error=chain_error, own_check=own_check, warning_level=WARNING_LEVEL,
        effective_highest=effective_highest,
        files=json.loads(project["files"] or "[]"),
    )


# --- Blockchain registration -------------------------------------------------------
#
# Registration is commit-reveal (see contracts/CodeProofRegistry.sol): the wallet first
# sends a hidden commitment, then reveals the digest in a later transaction. The salt
# that hides the commitment stays on the server until the reveal.


def json_field(name: str) -> str:
    value = (request.get_json(silent=True) or {}).get(name, "")
    return value if isinstance(value, str) else ""


def json_tx_hash() -> str | None:
    tx_hash = json_field("tx_hash")
    return tx_hash if TX_HASH_PATTERN.match(tx_hash) else None


def json_address(name: str) -> str | None:
    address = json_field(name)
    if not Web3.is_address(address) or int(address, 16) == 0:
        return None
    return Web3.to_checksum_address(address)


def chain_call(action):
    """Runs a chain action, turning failures into JSON errors."""
    try:
        return action()
    except RegistrationError as error:
        return jsonify(error=str(error)), 400
    except ChainError as error:
        return jsonify(error=str(error)), 503


@bp.post("/projects/<int:project_id>/register/prepare")
@login_required
def prepare_registration(project_id: int):
    project = own_project(project_id)
    wallet = json_address("wallet")
    if project["tx_hash"]:
        return jsonify(error="This project is already registered."), 409
    if wallet is None:
        return jsonify(error="That is not a valid wallet address."), 400

    def prepare():
        existing = registry().get_record(project["digest"])
        if existing:
            return jsonify(error=f"This exact code is already registered to {existing.owner}."), 409
        registry().top_up_if_local(wallet)
        if project["commit_tx"] and project["pending_wallet"] == wallet:
            return jsonify(stage="reveal")

        salt = secrets.token_bytes(32)
        commitment = commitment_for(project["digest"], wallet, salt)
        request_data = registry().commit_request(commitment)
        db = get_db()
        db.execute(
            "UPDATE projects SET pending_wallet = ?, salt = ?, commitment = ?, commit_tx = NULL "
            "WHERE id = ?", (wallet, salt.hex(), commitment, project_id),
        )
        db.commit()
        return jsonify(stage="commit", **request_data)

    return chain_call(prepare)


@bp.post("/projects/<int:project_id>/commit/confirm")
@login_required
def confirm_commit(project_id: int):
    project = own_project(project_id)
    tx_hash = json_tx_hash()
    if tx_hash is None:
        return jsonify(error="That is not a valid transaction hash."), 400
    if not project["commitment"]:
        return jsonify(error="Start the registration first."), 409

    def confirm():
        result = registry().confirm_commit(tx_hash, project["commitment"])
        if result["sender"] != project["pending_wallet"]:
            return jsonify(error="That commitment came from a different wallet."), 400
        db = get_db()
        db.execute("UPDATE projects SET commit_tx = ? WHERE id = ?", (tx_hash, project_id))
        db.commit()
        return jsonify(ok=True)

    return chain_call(confirm)


@bp.post("/projects/<int:project_id>/register/reveal")
@login_required
def reveal_registration(project_id: int):
    project = own_project(project_id)
    if project["tx_hash"]:
        return jsonify(error="This project is already registered."), 409
    if not project["commit_tx"]:
        return jsonify(error="The commitment hasn't been confirmed yet."), 409
    if json_address("wallet") != project["pending_wallet"]:
        # The commitment includes the wallet, so only that wallet can reveal it.
        return jsonify(error=f"Switch MetaMask back to {project['pending_wallet']} to finish."), 409
    return chain_call(lambda: jsonify(registry().reveal_request(
        project["digest"], bytes.fromhex(project["salt"]), project["name"],
    )))


@bp.post("/projects/<int:project_id>/register/confirm")
@login_required
def confirm_registration(project_id: int):
    project = own_project(project_id)
    if project["tx_hash"]:
        return jsonify(error="This project is already registered."), 409
    tx_hash = json_tx_hash()
    if tx_hash is None:
        return jsonify(error="That is not a valid transaction hash."), 400

    def confirm():
        result = registry().confirm_registration(tx_hash, project["digest"])
        db = get_db()
        try:
            db.execute(
                "UPDATE projects SET wallet = ?, tx_hash = ?, block_number = ?, chain_id = ?, "
                "registered_at = ?, salt = NULL WHERE id = ?",
                (result["owner"], result["tx_hash"], result["block_number"], result["chain_id"],
                 result["timestamp"], project_id),
            )
            db.commit()
        except sqlite3.IntegrityError:
            return jsonify(error="This code has already been registered by another project."), 409
        return jsonify(ok=True)

    return chain_call(confirm)


@bp.post("/projects/<int:project_id>/transfer/prepare")
@login_required
def prepare_transfer(project_id: int):
    project = own_project(project_id)
    new_owner = json_address("new_owner")
    if not project["tx_hash"]:
        return jsonify(error="Register the project before transferring it."), 409
    if new_owner is None:
        return jsonify(error="Enter a valid wallet address for the new owner."), 400
    if new_owner == project["wallet"]:
        return jsonify(error="That wallet already owns this project."), 400
    return chain_call(lambda: jsonify(registry().transfer_request(project["digest"], new_owner)))


@bp.post("/projects/<int:project_id>/transfer/confirm")
@login_required
def confirm_transfer(project_id: int):
    project = own_project(project_id)
    tx_hash = json_tx_hash()
    if tx_hash is None:
        return jsonify(error="That is not a valid transaction hash."), 400

    def confirm():
        result = registry().confirm_transfer(tx_hash, project["digest"])
        db = get_db()
        db.execute("UPDATE projects SET wallet = ? WHERE id = ?", (result["to"], project_id))
        db.commit()
        return jsonify(ok=True)

    return chain_call(confirm)


# --- Public verification -----------------------------------------------------------


@bp.route("/verify", methods=["GET", "POST"])
def verify():
    digest = None
    record = None
    chain_error = None

    try:
        if request.method == "POST":
            uploads = [item for item in request.files.getlist("files") if item.filename]
            typed = request.form.get("digest", "").strip()
            if uploads or request.form.get("repo_url", "").strip():
                digest = analyze_project(read_upload()[0]).digest
            elif DIGEST_PATTERN.match(typed):
                digest = typed.removeprefix("0x").lower()
            else:
                raise UploadError("Upload the project, or paste a 64-character digest.")
        elif DIGEST_PATTERN.match(request.args.get("digest", "")):
            digest = request.args["digest"].removeprefix("0x").lower()
    except UploadError as error:
        flash(str(error), "error")

    if digest:
        try:
            record = registry().get_record(digest)
        except ChainError as error:
            chain_error = str(error)

    return render_template("verify.html", digest=digest, record=record, chain_error=chain_error)


# --- Single-file proofs ------------------------------------------------------------
#
# The project digest is a Merkle root, so one file plus the sibling hashes on its path
# to the root is enough to show that file belongs to a registered project. The other
# files stay private: only their hashes appear in the proof.

FILE_PROOF_FORMAT = "codeproof-file-proof/1"
MAX_PROOF_BYTES = 256 * 1024
HEX64 = re.compile(r"^[0-9a-f]{64}$")


@bp.get("/projects/<int:project_id>/proof")
@login_required
def download_file_proof(project_id: int):
    project = own_project(project_id)
    files = json.loads(project["files"] or "[]")
    paths = [entry["path"] for entry in files]
    path = request.args.get("path", "")
    if not project["tx_hash"] or path not in paths:
        abort(404)

    leaves = [leaf_hash(entry["path"], bytes.fromhex(entry["hash"])) for entry in files]
    proof = {
        "format": FILE_PROOF_FORMAT,
        "project": project["name"],
        "digest": project["digest"],
        "path": path,
        "proof": merkle_proof(leaves, paths.index(path)),
    }
    filename = re.sub(r"[^A-Za-z0-9._-]", "_", path.rsplit("/", 1)[-1])
    response = jsonify(proof)
    response.headers["Content-Disposition"] = f'attachment; filename="proof-{filename}.json"'
    return response


def read_file_proof(upload) -> dict:
    """Parses and checks the shape of an uploaded proof. Raises UploadError."""
    try:
        proof = json.loads(upload.stream.read(MAX_PROOF_BYTES + 1)[:MAX_PROOF_BYTES])
    except (ValueError, UnicodeDecodeError) as error:
        raise UploadError("That isn't a CodeProof file proof.") from error
    steps = proof.get("proof") if isinstance(proof, dict) else None
    valid = (
        isinstance(proof, dict)
        and proof.get("format") == FILE_PROOF_FORMAT
        and isinstance(proof.get("digest"), str) and HEX64.match(proof["digest"])
        and isinstance(proof.get("path"), str) and 0 < len(proof["path"]) <= 1000
        and isinstance(steps, list) and len(steps) <= 64
        and all(
            isinstance(step, dict) and step.get("side") in ("left", "right")
            and isinstance(step.get("hash"), str) and HEX64.match(step["hash"])
            for step in steps
        )
    )
    if not valid:
        raise UploadError("That isn't a CodeProof file proof.")
    return proof


@bp.post("/verify/file")
def verify_file():
    proof_upload = request.files.get("proof")
    source_upload = request.files.get("source")
    result = None
    chain_error = None
    try:
        if not proof_upload or not proof_upload.filename or not source_upload or not source_upload.filename:
            raise UploadError("Choose the source file and its proof file.")
        proof = read_file_proof(proof_upload)
        data = source_upload.stream.read(MAX_FILE_BYTES + 1)
        if len(data) > MAX_FILE_BYTES:
            raise UploadError("That file is larger than the 2 MB limit.")
        root = root_from_proof(leaf_hash(proof["path"], content_hash(data)), proof["proof"]).hex()
        result = {"path": proof["path"], "digest": proof["digest"], "fits": root == proof["digest"], "record": None}
        if result["fits"]:
            try:
                result["record"] = registry().get_record(proof["digest"])
            except ChainError as error:
                chain_error = str(error)
    except UploadError as error:
        flash(str(error), "error")
    return render_template("verify.html", digest=None, record=None, chain_error=chain_error, file_result=result)


@bp.get("/explorer")
def explorer():
    """Every project registered on chain, read live from the contract's event log."""
    rows, chain_error = [], None
    try:
        rows = registry().registrations()
    except ChainError as error:
        chain_error = str(error)
    owners = {row["owner"] for row in rows}
    return render_template(
        "explorer.html", rows=rows, owners=owners, chain_error=chain_error,
        chain_id=_deployment_summary().get("chain_id"),
    )


@bp.get("/certificate/<digest>")
def certificate(digest: str):
    """A printable record of a registration, read from the chain."""
    if not DIGEST_PATTERN.match(digest):
        abort(404)
    digest = digest.removeprefix("0x").lower()
    try:
        record = registry().get_record(digest)
    except ChainError as error:
        return render_template("certificate.html", chain_error=str(error)), 503
    if record is None:
        abort(404)

    transaction = get_db().execute(
        "SELECT tx_hash, block_number, chain_id FROM projects WHERE digest = ? AND tx_hash IS NOT NULL",
        (digest,),
    ).fetchone()
    # Set CODEPROOF_PUBLIC_URL when hosting, so the QR code doesn't depend on the
    # Host header of whoever opened the page.
    base = os.environ.get("CODEPROOF_PUBLIC_URL", request.url_root).rstrip("/")
    verify_url = f"{base}{url_for('web.verify', digest=digest)}"
    qr = segno.make(verify_url, error="m").svg_inline(scale=4, dark="#0d0d1a", light="#ffffff")
    return render_template(
        "certificate.html", digest=digest, record=record, transaction=transaction,
        verify_url=verify_url, qr=Markup(qr),
    )


def _deployment_summary() -> dict:
    """Public deployment metadata (address, chainId, startBlock) without exposing secrets."""
    path = getattr(registry(), "_deployment", None)
    if path is None:
        return {"address": "", "chain_id": getattr(registry(), "chain_id", ""), "start_block": 0}
    try:
        info = json.loads(path.read_text(encoding="utf-8"))
        return {
            "address": info.get("address", ""),
            "chain_id": info.get("chainId", ""),
            "start_block": info.get("startBlock", 0),
        }
    except (OSError, ValueError):
        return {"address": "", "chain_id": "", "start_block": 0}


@bp.get("/analysis")
def analysis():
    projects = []
    if g.user:
        rows = get_db().execute(
            "SELECT id, name, digest, created_at, tx_hash, report FROM projects "
            "WHERE user_id = ? ORDER BY id DESC LIMIT 5", (g.user["id"],),
        ).fetchall()
        projects = [{**row, "report": json.loads(row["report"])} for row in map(dict, rows)]
    return render_template("analysis.html", projects=projects, stats=site_stats())


@bp.get("/ast")
def ast_view():
    return render_template("ast.html")


@bp.get("/commit-reveal")
def commit_reveal_view():
    latest = None
    if g.user:
        row = get_db().execute(
            "SELECT id, name, digest, created_at, wallet, commit_tx, tx_hash, block_number, registered_at "
            "FROM projects WHERE user_id = ? ORDER BY id DESC LIMIT 1", (g.user["id"],),
        ).fetchone()
        if row:
            latest = dict(row)
    return render_template("commit_reveal.html", latest=latest, deployment=_deployment_summary())


@bp.get("/ownership")
def ownership_view():
    rows, chain_error = [], None
    try:
        rows = registry().registrations(limit=25)
    except ChainError as error:
        chain_error = str(error)
    transfers = [r for r in rows if r["owner"] != r["registrant"]]
    return render_template("ownership.html", rows=rows, transfers=transfers, chain_error=chain_error)


@bp.get("/models")
def models_view():
    ai_flag = os.environ.get("CODEPROOF_AI", "on").lower()
    return render_template("models.html", ai_enabled=ai_flag != "off")


@bp.get("/reports")
def reports_view():
    projects = []
    if g.user:
        rows = get_db().execute(
            "SELECT id, name, digest, file_count, created_at, tx_hash, report FROM projects "
            "WHERE user_id = ? ORDER BY id DESC", (g.user["id"],),
        ).fetchall()
        projects = [{**row, "report": json.loads(row["report"])} for row in map(dict, rows)]
    return render_template("reports.html", projects=projects, stats=site_stats())


@bp.post("/api/preview")
def api_preview():
    payload = request.get_json(silent=True) or {}
    language = payload.get("language", "python")
    code = payload.get("code", "")
    if not isinstance(language, str) or not isinstance(code, str) or len(code) > 32 * 1024:
        return jsonify(error="Invalid snippet input."), 400
    result = preview_snippet(language, code)
    if "error" in result:
        return jsonify(result), 400
    return jsonify(result)


@bp.get("/settings")
def settings_view():
    reg = registry()
    return render_template(
        "settings.html",
        deployment=_deployment_summary(),
        chain_name=reg.chain_name,
        display_url=reg.display_url,
        public_rpc_url=reg.public_rpc_url,
        ai_enabled=os.environ.get("CODEPROOF_AI", "on").lower() != "off",
        public_url=os.environ.get("CODEPROOF_PUBLIC_URL", request.url_root.rstrip("/")),
    )
