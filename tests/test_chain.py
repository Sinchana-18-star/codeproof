"""Runs against a real Ganache node with the real contract. Start Ganache first; these
tests are skipped if it isn't reachable at CODEPROOF_TEST_RPC_URL."""
import json
import os
import secrets

import pytest
from web3 import Web3
from web3.exceptions import ContractLogicError

from codeproof.chain import (
    ChainError, Registry, RegistrationError, commitment_for, deploy, digest_bytes,
)

RPC_URL = os.environ.get("CODEPROOF_TEST_RPC_URL", "http://127.0.0.1:8545")
DIGEST = "11" * 32


@pytest.fixture(scope="module")
def deployment(tmp_path_factory):
    if not Web3(Web3.HTTPProvider(RPC_URL)).is_connected():
        pytest.skip(f"No blockchain node at {RPC_URL}")
    path = tmp_path_factory.mktemp("chain") / "deployment.json"
    deploy(RPC_URL, path)
    return path


@pytest.fixture
def registry(deployment):
    # Redeployed for each test, so digests never clash between tests.
    deploy(RPC_URL, deployment)
    return Registry(RPC_URL, deployment)


@pytest.fixture
def accounts(registry):
    return registry.w3.eth.accounts


def send(registry, account, request):
    """Sends a prepared request the way MetaMask does."""
    return registry.w3.eth.send_transaction(
        {"from": account, "to": request["to"], "data": request["data"]}
    ).to_0x_hex()


def commit(registry, account, digest=DIGEST):
    salt = secrets.token_bytes(32)
    commitment = commitment_for(digest, account, salt)
    tx_hash = send(registry, account, registry.commit_request(commitment))
    return salt, commitment, tx_hash


def reveal(registry, account, salt, digest=DIGEST, name="my project"):
    return send(registry, account, registry.reveal_request(digest, salt, name))


def register(registry, account, digest=DIGEST, name="my project"):
    salt, _, _ = commit(registry, account, digest)
    return reveal(registry, account, salt, digest, name)


def test_python_commitment_matches_the_contract(registry, accounts):
    salt = secrets.token_bytes(32)
    on_chain = registry.contract.functions.commitmentFor(digest_bytes(DIGEST), accounts[1], salt).call()
    assert on_chain.hex() == commitment_for(DIGEST, accounts[1], salt)


def test_full_commit_reveal_registration(registry, accounts):
    owner = accounts[1]
    salt, commitment, commit_tx = commit(registry, owner)
    assert registry.confirm_commit(commit_tx, commitment)["sender"] == owner
    assert registry.get_record(DIGEST) is None  # Committing reveals nothing.

    result = registry.confirm_registration(reveal(registry, owner, salt), DIGEST)
    assert result["owner"] == owner
    assert result["project_name"] == "my project"

    record = registry.get_record(DIGEST)
    assert (record.owner, record.registrant, record.project_name) == (owner, owner, "my project")
    # The date is the commitment's, not the reveal's.
    commit_block = registry.w3.eth.get_transaction_receipt(commit_tx)["blockNumber"]
    assert record.timestamp == registry.w3.eth.get_block(commit_block)["timestamp"]


def test_earlier_commitment_beats_a_front_runner(registry, accounts):
    """The attack commit-reveal exists for: a copier sees the honest reveal in the
    mempool, commits the same digest and gets their reveal mined first."""
    honest, copier = accounts[1], accounts[2]
    honest_salt, _, _ = commit(registry, honest)

    copier_salt, _, _ = commit(registry, copier)
    reveal(registry, copier, copier_salt)
    assert registry.get_record(DIGEST).owner == copier

    reveal(registry, honest, honest_salt)
    record = registry.get_record(DIGEST)
    assert record.owner == honest and record.registrant == honest


def test_later_commitment_cannot_replace_a_registration(registry, accounts):
    register(registry, accounts[1])
    salt, _, _ = commit(registry, accounts[2])
    with pytest.raises(ContractLogicError):
        reveal(registry, accounts[2], salt)
    assert registry.get_record(DIGEST).owner == accounts[1]


def test_copied_commitment_is_useless(registry, accounts):
    honest, copier = accounts[1], accounts[2]
    salt, commitment, _ = commit(registry, honest)
    with pytest.raises(ContractLogicError):  # The same commitment can't be stored twice.
        send(registry, copier, registry.commit_request(commitment))
    with pytest.raises(ContractLogicError):  # It names the honest wallet, not the copier.
        reveal(registry, copier, salt)


def test_reveal_in_the_same_block_is_refused(registry, accounts):
    owner = accounts[1]
    salt = secrets.token_bytes(32)
    commit_request = registry.commit_request(commitment_for(DIGEST, owner, salt))
    reveal_request = registry.reveal_request(DIGEST, salt, "my project")
    w3 = registry.w3
    w3.provider.make_request("miner_stop", [])
    try:
        w3.eth.send_transaction({"from": owner, "to": commit_request["to"], "data": commit_request["data"]})
        reveal_tx = w3.eth.send_transaction(
            {"from": owner, "to": reveal_request["to"], "data": reveal_request["data"], "gas": 300_000}
        )
        w3.provider.make_request("evm_mine", [])
    finally:
        w3.provider.make_request("miner_start", [])
    assert w3.eth.get_transaction_receipt(reveal_tx)["status"] == 0
    assert registry.get_record(DIGEST) is None


@pytest.mark.parametrize("digest,name", [("00" * 32, "name"), (DIGEST, ""), (DIGEST, "x" * 101)])
def test_contract_rejects_invalid_input(registry, accounts, digest, name):
    salt, _, _ = commit(registry, accounts[1], digest)
    with pytest.raises(ContractLogicError):
        reveal(registry, accounts[1], salt, digest, name)


def test_reveal_without_commitment_is_refused(registry, accounts):
    with pytest.raises(ContractLogicError):
        reveal(registry, accounts[1], secrets.token_bytes(32))


def test_transfer_keeps_the_original_registrant(registry, accounts):
    owner, buyer = accounts[1], accounts[2]
    register(registry, owner)
    tx_hash = send(registry, owner, registry.transfer_request(DIGEST, buyer))
    assert registry.confirm_transfer(tx_hash, DIGEST) == {"from": owner, "to": buyer}
    record = registry.get_record(DIGEST)
    assert (record.owner, record.registrant) == (buyer, owner)


def test_only_the_owner_can_transfer(registry, accounts):
    register(registry, accounts[1])
    with pytest.raises(ContractLogicError):
        send(registry, accounts[2], registry.transfer_request(DIGEST, accounts[2]))
    assert registry.get_record(DIGEST).owner == accounts[1]


def test_transaction_for_another_digest_is_refused(registry, accounts):
    tx_hash = register(registry, accounts[1])
    with pytest.raises(RegistrationError, match="did not register"):
        registry.confirm_registration(tx_hash, "22" * 32)


def test_commit_transaction_is_not_a_registration(registry, accounts):
    _, _, commit_tx = commit(registry, accounts[1])
    with pytest.raises(RegistrationError, match="did not register"):
        registry.confirm_registration(commit_tx, DIGEST)


def test_transaction_to_another_address_is_refused(registry, accounts):
    tx_hash = registry.w3.eth.send_transaction({"from": accounts[1], "to": accounts[2], "value": 1}).to_0x_hex()
    with pytest.raises(RegistrationError, match="not sent to"):
        registry.confirm_registration(tx_hash, DIGEST)


def test_unknown_transaction_is_refused(registry, monkeypatch):
    # Don't sit through the full wait for a transaction that will never appear.
    wait = registry.w3.eth.wait_for_transaction_receipt
    monkeypatch.setattr(
        registry.w3.eth, "wait_for_transaction_receipt",
        lambda tx_hash, timeout: wait(tx_hash, timeout=1),
    )
    with pytest.raises((RegistrationError, ChainError)):
        registry.confirm_registration("0x" + "ef" * 32, DIGEST)


def test_missing_deployment_gives_a_clear_error(tmp_path):
    with pytest.raises(ChainError, match="not deployed"):
        Registry(RPC_URL, tmp_path / "none.json").get_record(DIGEST)


def test_old_contract_version_gives_a_clear_error(tmp_path):
    old = tmp_path / "old.json"
    old.write_text('{"address": "0x' + "11" * 20 + '", "abi": [{"name": "register", "type": "function"}]}')
    with pytest.raises(ChainError, match="older version"):
        Registry(RPC_URL, old).get_record(DIGEST)


def test_unreachable_node_gives_a_clear_error(deployment):
    with pytest.raises(ChainError, match="Ganache"):
        Registry("http://127.0.0.1:9", deployment).get_record(DIGEST)


def test_new_wallet_gets_test_eth_once_on_a_local_chain(registry):
    w3 = registry.w3
    fresh = w3.eth.account.create().address
    assert w3.eth.get_balance(fresh) == 0
    assert registry.top_up_if_local(fresh) is True
    assert w3.eth.get_balance(fresh) == Web3.to_wei(10, "ether")
    assert registry.top_up_if_local(fresh) is False  # Already has enough.


def test_registrations_lists_each_digest_once_with_its_current_owner(registry, accounts):
    honest, copier, buyer = accounts[1], accounts[2], accounts[3]
    # The copier's reveal lands first, then the earlier commitment replaces it.
    honest_salt, _, _ = commit(registry, honest)
    copier_salt, _, _ = commit(registry, copier)
    reveal(registry, copier, copier_salt)
    reveal(registry, honest, honest_salt)
    send(registry, honest, registry.transfer_request(DIGEST, buyer))
    register(registry, accounts[4], "22" * 32, "second project")

    rows = registry.registrations()
    assert [row["project_name"] for row in rows] == ["second project", "my project"]
    first = rows[1]
    assert (first["owner"], first["registrant"]) == (buyer, honest)
    assert first["digest"] == DIGEST and first["tx_hash"].startswith("0x")


# --- Public-network deployment ----------------------------------------------------------

def test_deploy_signs_with_a_private_key(tmp_path, deployment):
    """How Sepolia deployment works: no unlocked account, a key read from the environment."""
    w3 = Web3(Web3.HTTPProvider(RPC_URL))
    deployer = w3.eth.account.create()
    w3.eth.send_transaction({"from": w3.eth.accounts[0], "to": deployer.address, "value": Web3.to_wei(1, "ether")})
    path = tmp_path / "sepolia.json"
    address = deploy(RPC_URL, path, private_key=deployer.key.hex())

    info = json.loads(path.read_text())
    assert info["address"] == address and info["startBlock"] > 0
    assert "key" not in path.read_text().lower().replace("abi", "")
    registry = Registry(RPC_URL, path)
    register(registry, w3.eth.accounts[1])
    assert [row["project_name"] for row in registry.registrations()] == ["my project"]


def test_deploy_explains_an_unfunded_wallet(tmp_path, deployment):
    empty = Web3().eth.account.create()
    with pytest.raises(ChainError, match="has no ETH"):
        deploy(RPC_URL, tmp_path / "x.json", private_key=empty.key.hex())


def test_hosted_node_key_never_reaches_messages_or_browsers(deployment, monkeypatch):
    monkeypatch.delenv("CODEPROOF_PUBLIC_RPC_URL", raising=False)
    hosted = Registry("http://127.0.0.2:9/v2/SECRETKEY123", deployment)
    assert hosted.display_url == "http://127.0.0.2" and hosted.public_rpc_url == ""
    with pytest.raises(ChainError) as error:
        hosted.get_record(DIGEST)
    assert "SECRETKEY123" not in str(error.value) and "Ganache" not in str(error.value)


def test_wallet_request_names_the_network(registry, monkeypatch):
    request = registry.commit_request("aa" * 32)
    assert request["chainName"] == "CodeProof local chain" and request["rpcUrl"] == RPC_URL


def test_smart_account_receipt_accepts_contract_log_and_rejects_spoof(monkeypatch):
    """EIP-7702 smart accounts set receipt.to to a delegator while emitting logs from
    our contract; spoofed logs from other contracts must still be rejected."""
    from pathlib import Path

    reg = Registry("http://127.0.0.1:8545", Path("deployments/sepolia.json"))
    info = json.loads(Path("deployments/sepolia.json").read_text(encoding="utf-8"))
    contract_addr = Web3.to_checksum_address(info["address"])
    fake_contract = Web3().eth.contract(address=contract_addr, abi=info["abi"])
    monkeypatch.setattr(Registry, "contract", property(lambda self: fake_contract))

    committed_sig = Web3.keccak(text="Committed(bytes32,address,uint64)")
    commitment = bytes.fromhex("aa" * 32)
    sender = "0x36d6133A032b6849E8dE708190cdD3949386620e"
    from eth_abi import encode as abi_encode
    log_data = abi_encode(["uint64"], [1796830176])
    sender_topic = b"\x00" * 12 + bytes.fromhex(sender[2:])

    def make_receipt(log_addr):
        return {
            "status": 1,
            "to": "0xdb9B1e94B5b69Df7e401DDbedE43491141047dB3",
            "blockNumber": 12303039,
            "logs": [{
                "address": log_addr,
                "topics": [committed_sig, commitment, sender_topic],
                "data": log_data,
                "logIndex": 0,
                "transactionIndex": 0,
                "transactionHash": b"\x01" * 32,
                "blockHash": b"\x02" * 32,
                "blockNumber": 12303039,
            }],
        }

    monkeypatch.setattr(reg.w3.eth, "wait_for_transaction_receipt", lambda _tx, timeout=60: make_receipt(contract_addr))
    assert reg.confirm_commit("0x" + "11" * 32, "aa" * 32)["sender"] == sender

    other_addr = "0x" + "99" * 20
    monkeypatch.setattr(reg.w3.eth, "wait_for_transaction_receipt", lambda _tx, timeout=60: make_receipt(other_addr))
    with pytest.raises(RegistrationError, match="not sent to"):
        reg.confirm_commit("0x" + "11" * 32, "aa" * 32)
