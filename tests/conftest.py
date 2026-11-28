import io
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path

import pytest

from codeproof import create_app
from codeproof.chain import ChainError, OnChainRecord, RegistrationError

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
WALLET = "0x90F8bf6A479f320ead074411a4B0e7944Ea8c9C1"


def sample_files(name: str, pattern: str = "*.py") -> dict[str, bytes]:
    folder = SAMPLES / name
    return {path.relative_to(folder).as_posix(): path.read_bytes() for path in folder.rglob(pattern)}


def zip_bytes(files: dict[str, bytes]) -> io.BytesIO:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for path, data in files.items():
            archive.writestr(path, data)
    buffer.seek(0)
    return buffer


COMMIT_TX = "0x" + "c1" * 32
REVEAL_TX = "0x" + "ab" * 32
TRANSFER_TX = "0x" + "7f" * 32
NEW_OWNER = "0x22d491Bde2303f2f43325b2108D26f1eAbA1e32b"


@dataclass
class FakeRegistry:
    """Stands in for the chain in web tests. tests/test_chain.py covers the real one."""
    online: bool = True

    def __post_init__(self):
        self.records = {}
        self.commitments = []
        self.transfer_to = None

    def _require_online(self):
        if not self.online:
            raise ChainError("Can't reach the blockchain. Is Ganache running?")

    def _request(self):
        self._require_online()
        return {"to": WALLET, "data": "0x00", "chainId": 1337, "rpcUrl": "http://127.0.0.1:8545"}

    def get_record(self, digest):
        self._require_online()
        return self.records.get(digest)

    def registrations(self, limit=100):
        self._require_online()
        return [
            {"digest": digest, "project_name": record.project_name, "owner": record.owner,
             "registrant": record.registrant, "timestamp": record.timestamp,
             "block_number": 7, "tx_hash": REVEAL_TX}
            for digest, record in list(self.records.items())[:limit]
        ]

    def top_up_if_local(self, wallet):
        self._require_online()
        return False

    def commit_request(self, commitment):
        self.commitments.append(commitment)
        return self._request()

    def reveal_request(self, digest, salt, name):
        return self._request()

    def transfer_request(self, digest, new_owner):
        self.transfer_to = new_owner
        return self._request()

    def confirm_commit(self, tx_hash, commitment):
        self._require_online()
        if tx_hash != COMMIT_TX or commitment not in self.commitments:
            raise RegistrationError("That transaction did not make this commitment.")
        return {"sender": WALLET, "block_number": 6}

    def confirm_registration(self, tx_hash, digest):
        self._require_online()
        if tx_hash != REVEAL_TX:
            raise RegistrationError("That transaction did not register this project.")
        self.records[digest] = OnChainRecord(WALLET, WALLET, 1_800_000_000, "project")
        return {
            "owner": WALLET, "timestamp": 1_800_000_000, "project_name": "project",
            "tx_hash": tx_hash, "block_number": 7, "chain_id": 1337,
        }

    def confirm_transfer(self, tx_hash, digest):
        self._require_online()
        if tx_hash != TRANSFER_TX:
            raise RegistrationError("That transaction did not transfer this project.")
        self.records[digest].owner = self.transfer_to
        return {"from": WALLET, "to": self.transfer_to}


@pytest.fixture
def chain():
    return FakeRegistry()


@pytest.fixture
def app(tmp_path, chain, monkeypatch):
    monkeypatch.setenv("CODEPROOF_AI", "off")
    return create_app({
        "TESTING": True,
        "SECRET_KEY": "test",
        "DATABASE": str(tmp_path / "test.db"),
        "REGISTRY": chain,
    })


class Browser:
    """A test client that sends the CSRF token, as the real pages do."""

    def __init__(self, app):
        self.client = app.test_client()

    def token(self):
        html = self.client.get("/login").get_data(as_text=True)
        return re.search(r'name="csrf-token" content="(\w+)"', html).group(1)

    def post(self, url, data=None, **kwargs):
        return self.client.post(url, data={**(data or {}), "csrf": self.token()}, **kwargs)

    def post_json(self, url, body=None):
        return self.client.post(url, json=body or {}, headers={"X-CSRF-Token": self.token()})

    def signup(self, username):
        response = self.post("/signup", {"username": username, "password": "correct horse"})
        assert response.status_code == 302
        return self

    def check(self, name, files):
        response = self.post(
            "/check",
            {"name": name, "files": (zip_bytes(files), f"{name}.zip")},
            content_type="multipart/form-data",
        )
        assert response.status_code == 302, response.get_data(as_text=True)
        return response.headers["Location"]

    def register(self, location):
        """The two-step registration, as register.js does it."""
        steps = [
            ("register/prepare", {"wallet": WALLET}),
            ("commit/confirm", {"tx_hash": COMMIT_TX}),
            ("register/reveal", {"wallet": WALLET}),
            ("register/confirm", {"tx_hash": REVEAL_TX}),
        ]
        for step, body in steps:
            response = self.post_json(f"{location}/{step}", body)
            assert response.status_code == 200, (step, response.get_data(as_text=True))


@pytest.fixture
def browser(app):
    return Browser(app)
