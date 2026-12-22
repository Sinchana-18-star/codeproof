"""Talks to the CodeProofRegistry contract with Web3.py.

The server never holds a user's key. It builds each transaction's data, the user's
MetaMask signs and sends it, and the server then checks the result on chain.

Deploy with: python -m codeproof.deploy
"""
from __future__ import annotations

import json
import logging
import os
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

import requests
from eth_abi import encode
from web3 import Web3
from web3.exceptions import TimeExhausted, TransactionNotFound, Web3Exception
from web3.logs import DISCARD

log = logging.getLogger(__name__)
SEPOLIA_FALLBACK_RPCS = (
    "https://sepolia.drpc.org",
    "https://1rpc.io/sepolia",
    "https://ethereum-sepolia-rpc.publicnode.com",
)

ROOT = Path(__file__).resolve().parent.parent
CONTRACT_PATH = ROOT / "contracts" / "CodeProofRegistry.sol"
SOLC_VERSION = "0.8.24"
ZERO_ADDRESS = "0x0000000000000000000000000000000000000000"
# A function only the current contract has, to spot a deployment of an older version.
CURRENT_VERSION_MARKER = "reveal"
# Ganache and Hardhat use these chain IDs. Test ETH is only handed out on them.
LOCAL_CHAIN_IDS = {1337, 31337}
TOP_UP_WEI = Web3.to_wei(10, "ether")
LOW_BALANCE_WEI = Web3.to_wei(0.5, "ether")


class ChainError(RuntimeError):
    """The chain can't be used right now. The message is safe to show to the user."""


class RegistrationError(ValueError):
    """A transaction does not prove what it was submitted for."""


@dataclass
class OnChainRecord:
    owner: str
    registrant: str
    timestamp: int
    project_name: str


def rpc_url() -> str:
    return os.environ.get("CODEPROOF_RPC_URL", "http://127.0.0.1:8545")


def deployment_path() -> Path:
    return Path(os.environ.get("CODEPROOF_DEPLOYMENT", ROOT / "instance" / "deployment.json"))


def digest_bytes(digest: str) -> bytes:
    return bytes.fromhex(digest.removeprefix("0x"))


def commitment_for(digest: str, owner: str, salt: bytes) -> str:
    """The same value as the contract's commitmentFor, computed off chain."""
    encoded = encode(
        ["bytes32", "address", "bytes32"],
        [digest_bytes(digest), Web3.to_checksum_address(owner), salt],
    )
    return Web3.keccak(encoded).hex().removeprefix("0x")


def _is_local(url: str) -> bool:
    return urlparse(url).hostname in {"127.0.0.1", "localhost", "::1"}


class Registry:
    def __init__(self, url: str | None = None, deployment: Path | None = None) -> None:
        self.url = url or rpc_url()
        self.w3 = Web3(Web3.HTTPProvider(self.url, request_kwargs={"timeout": 10}))
        self._deployment = deployment or deployment_path()
        self._contract = None
        self._start_block = 0
        self._events_cache: list = []
        self._events_through: int | None = None
        # Hosted node URLs carry an API key, so messages show only the host, and the
        # browser is given a separate public URL for adding the network to MetaMask.
        self.display_url = self.url if _is_local(self.url) else f"{urlparse(self.url).scheme}://{urlparse(self.url).hostname}"
        self.public_rpc_url = os.environ.get("CODEPROOF_PUBLIC_RPC_URL", self.url if _is_local(self.url) else "")
        self.chain_name = os.environ.get("CODEPROOF_CHAIN_NAME", "CodeProof local chain")

    def _unreachable(self) -> ChainError:
        hint = " Is Ganache running?" if _is_local(self.url) else ""
        return ChainError(f"Can't reach the blockchain at {self.display_url}.{hint}")

    @property
    def contract(self):
        if self._contract is not None:
            return self._contract
        try:
            info = json.loads(self._deployment.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise ChainError(
                "The contract is not deployed yet. Run: python -m codeproof.deploy"
            ) from error
        if not any(item.get("name") == CURRENT_VERSION_MARKER for item in info["abi"]):
            raise ChainError(
                "An older version of the contract is deployed. Run: python -m codeproof.deploy"
            )
        try:
            address = Web3.to_checksum_address(info["address"])
            if not self.w3.eth.get_code(address):
                raise ChainError(
                    "The contract isn't on this chain, so the chain was probably reset. "
                    "Run: python -m codeproof.deploy"
                )
        except ChainError:
            raise
        except Exception as error:
            raise self._unreachable() from error
        self._contract = self.w3.eth.contract(address=address, abi=info["abi"])
        # Searching the event log from the deployment block, not block 0, keeps the
        # explorer fast and within hosted nodes' search limits.
        self._start_block = int(info.get("startBlock", 0))
        return self._contract

    def _wallet_request(self, function: str, args: list) -> dict:
        """What the browser needs to ask MetaMask to send a call to the contract."""
        contract = self.contract
        try:
            chain_id = self.w3.eth.chain_id
        except Exception as error:
            raise self._unreachable() from error
        return {
            "to": contract.address,
            "data": contract.encode_abi(function, args=args),
            "chainId": chain_id,
            "rpcUrl": self.public_rpc_url,
            "chainName": self.chain_name,
        }

    def top_up_if_local(self, wallet: str) -> bool:
        """On a local test chain, sends a wallet test ETH from the node's unlocked account,
        so a brand-new MetaMask wallet can pay for gas. Does nothing on any other chain."""
        try:
            if self.w3.eth.chain_id not in LOCAL_CHAIN_IDS or not self.w3.eth.accounts:
                return False
            if self.w3.eth.get_balance(wallet) >= LOW_BALANCE_WEI:
                return False
            tx_hash = self.w3.eth.send_transaction(
                {"from": self.w3.eth.accounts[0], "to": wallet, "value": TOP_UP_WEI}
            )
            self.w3.eth.wait_for_transaction_receipt(tx_hash, timeout=30)
            return True
        except Exception as error:
            raise self._unreachable() from error

    def commit_request(self, commitment: str) -> dict:
        return self._wallet_request("commit", [digest_bytes(commitment)])

    def reveal_request(self, digest: str, salt: bytes, project_name: str) -> dict:
        return self._wallet_request("reveal", [digest_bytes(digest), salt, project_name])

    def transfer_request(self, digest: str, new_owner: str) -> dict:
        return self._wallet_request(
            "transferOwnership", [digest_bytes(digest), Web3.to_checksum_address(new_owner)]
        )

    def get_record(self, digest: str) -> OnChainRecord | None:
        contract = self.contract
        try:
            owner, registrant, timestamp, name = contract.functions.getRecord(digest_bytes(digest)).call()
        except Exception as error:
            print(f"[CodeProof] get_record() failed: {type(error).__name__}: {error}", flush=True)
            raise ChainError(f"Can't read from the blockchain at {self.display_url}.") from error
        if registrant == ZERO_ADDRESS:
            return None
        return OnChainRecord(owner, registrant, timestamp, name)

    def _decode_raw_log(self, event_cls, contract, *, blk: int, topics: list[str], data: str, tx_hex: str, log_index: int):
        raw = {
            "address": Web3.to_checksum_address(contract.address),
            "topics": [bytes.fromhex(t.removeprefix("0x")) for t in topics],
            "data": data or "0x",
            "blockNumber": blk,
            "transactionHash": bytes.fromhex((tx_hex or ("0x" + "00" * 32)).removeprefix("0x")),
            "transactionIndex": 0,
            "blockHash": bytes(32),
            "logIndex": log_index,
            "removed": False,
        }
        return event_cls.process_log(raw)

    def _blockscout_sepolia_logs(self, contract, from_block: int, to_block: int) -> list:
        """Fetches ProjectRegistered logs via Blockscout Sepolia REST APIs (no block-span cap)."""
        topic0 = Web3.keccak(text="ProjectRegistered(bytes32,address,uint64,string)").to_0x_hex().lower()
        event_cls = contract.events.ProjectRegistered()
        headers = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}

        # Try Blockscout v2 first.
        try:
            decoded = []
            base_url = f"https://eth-sepolia.blockscout.com/api/v2/addresses/{contract.address}/logs"
            params: dict | None = None
            for _ in range(10):
                resp = requests.get(base_url, params=params, headers=headers, timeout=15)
                resp.raise_for_status()
                payload = resp.json()
                items = payload.get("items") or []
                reached_older = False
                for item in items:
                    blk = int(item.get("block_number", 0) or 0)
                    if blk < from_block:
                        reached_older = True
                        continue
                    if blk > to_block:
                        continue
                    topics = [t for t in (item.get("topics") or []) if t]
                    if not topics or topics[0].lower() != topic0:
                        continue
                    decoded.append(self._decode_raw_log(
                        event_cls, contract,
                        blk=blk, topics=topics, data=item.get("data") or "0x",
                        tx_hex=item.get("transaction_hash") or "", log_index=int(item.get("index", 0) or 0),
                    ))
                next_params = payload.get("next_page_params")
                if not next_params or reached_older:
                    break
                params = next_params
            return decoded
        except Exception as v2_err:
            print(f"[CodeProof] Blockscout v2 failed: {type(v2_err).__name__}: {v2_err}", flush=True)

        # Fallback: Blockscout v1 Etherscan-compatible logs endpoint.
        resp = requests.get(
            "https://eth-sepolia.blockscout.com/api",
            params={
                "module": "logs", "action": "getLogs",
                "fromBlock": from_block, "toBlock": to_block,
                "address": contract.address, "topic0": topic0,
            },
            headers=headers,
            timeout=15,
        )
        resp.raise_for_status()
        payload = resp.json()
        if payload.get("status") != "1" and payload.get("message") != "No records found":
            raise RuntimeError(payload.get("message", "Blockscout v1 error"))
        decoded = []
        for item in payload.get("result") or []:
            blk_raw = str(item.get("blockNumber", "0"))
            idx_raw = str(item.get("logIndex", "0"))
            decoded.append(self._decode_raw_log(
                event_cls, contract,
                blk=int(blk_raw, 16) if blk_raw.startswith("0x") else int(blk_raw or 0),
                topics=[t for t in (item.get("topics") or []) if t],
                data=item.get("data") or "0x",
                tx_hex=item.get("transactionHash") or "",
                log_index=int(idx_raw, 16) if idx_raw.startswith("0x") else int(idx_raw or 0),
            ))
        return decoded

    def _chunked_rpc_logs(self, contract, start: int, latest_block: int) -> list:
        """Fallback chunked eth_getLogs across public Sepolia RPCs when Blockscout is unavailable."""
        candidates = []
        for candidate in (self.public_rpc_url, *SEPOLIA_FALLBACK_RPCS, self.url):
            if candidate and candidate not in candidates:
                candidates.append(candidate)

        last_err: Exception | None = None
        for rpc in candidates:
            try:
                w3_logs = self.w3 if rpc == self.url else Web3(Web3.HTTPProvider(rpc, request_kwargs={"timeout": 15}))
                log_contract = contract if rpc == self.url else w3_logs.eth.contract(address=contract.address, abi=contract.abi)
                chunk_sizes = (5000, 1000, 200, 10)
                idx = 0
                events: list = []
                to_block = latest_block
                while to_block >= start:
                    chunk = chunk_sizes[idx]
                    from_block = max(start, to_block - chunk + 1)
                    try:
                        batch = log_contract.events.ProjectRegistered().get_logs(
                            from_block=from_block, to_block=to_block
                        )
                        events = list(batch) + events
                        to_block = from_block - 1
                        if to_block >= start:
                            time.sleep(0.05)
                    except Exception as err:
                        if "429" in str(err) or "timeout" in str(err).lower() or idx + 1 >= len(chunk_sizes):
                            raise
                        idx += 1
                return events
            except Exception as err:
                last_err = err
                host = urlparse(rpc).hostname or rpc
                print(f"[CodeProof] Chunked log fetch failed on {host}: {type(err).__name__}: {err}", flush=True)
        if last_err:
            raise last_err
        return []

    def _fetch_registered_events(self, contract) -> list:
        """Reads ProjectRegistered events with incremental caching, Blockscout, and RPC chunking."""
        latest_block = self.w3.eth.block_number
        start = self._start_block if self._events_through is None else self._events_through + 1
        if start > latest_block:
            return self._events_cache

        new_events: list = []
        try:
            new_events = list(
                contract.events.ProjectRegistered().get_logs(from_block=start, to_block=latest_block)
            )
        except Exception as direct_err:
            print(f"[CodeProof] Direct get_logs failed ({start}..{latest_block}): {direct_err}", flush=True)
            fetched = False
            try:
                if self.w3.eth.chain_id == 11155111:
                    new_events = self._blockscout_sepolia_logs(contract, start, latest_block)
                    fetched = True
            except Exception as bs_err:
                print(f"[CodeProof] Blockscout log fetch failed: {type(bs_err).__name__}: {bs_err}", flush=True)

            if not fetched:
                new_events = self._chunked_rpc_logs(contract, start, latest_block)

        self._events_cache.extend(new_events)
        self._events_through = latest_block
        return self._events_cache

    def registrations(self, limit: int = 100) -> list[dict]:
        """Every registered project, newest first, read from the contract's event log.

        A digest can have more than one ProjectRegistered event when an earlier
        commitment replaced a front-runner, so each digest's latest event is used, and
        the current owner comes from the contract, which already reflects transfers.
        """
        contract = self.contract
        try:
            events = self._fetch_registered_events(contract)
            latest: dict[bytes, object] = {}
            for event in events:
                latest[bytes(event["args"]["digest"])] = event
            rows = []
            for digest, event in sorted(
                latest.items(), key=lambda item: item[1]["blockNumber"], reverse=True,
            )[:limit]:
                record = self.get_record(digest.hex())
                if record is None:
                    continue
                rows.append({
                    "digest": digest.hex(),
                    "project_name": record.project_name,
                    "owner": record.owner,
                    "registrant": record.registrant,
                    "timestamp": record.timestamp,
                    "block_number": event["blockNumber"],
                    "tx_hash": event["transactionHash"].to_0x_hex(),
                })
            return rows
        except ChainError:
            raise
        except Exception as error:
            print(f"[CodeProof] registrations() failed: {type(error).__name__}: {error}", flush=True)
            raise ChainError(f"Can't read from the blockchain at {self.display_url}.") from error

    def _events(self, tx_hash: str, event_name: str) -> tuple[dict, list]:
        """The successful receipt of a transaction to our contract, and its events."""
        contract = self.contract
        try:
            receipt = self.w3.eth.wait_for_transaction_receipt(tx_hash, timeout=60)
        except TimeExhausted as error:
            raise ChainError("The transaction hasn't been mined yet. Try again shortly.") from error
        except (TransactionNotFound, ValueError) as error:
            raise RegistrationError("That transaction was not found.") from error
        except Web3Exception as error:
            raise ChainError(f"Can't read from the blockchain at {self.display_url}.") from error
        except OSError as error:
            raise self._unreachable() from error

        if receipt["status"] != 1:
            raise RegistrationError("The transaction failed on chain.")
        target = contract.address.lower()
        from_contract = [
            log for log in receipt.get("logs", [])
            if (log.get("address") or "").lower() == target
        ]
        # Smart accounts (e.g. MetaMask EIP-7702) set tx.to to a delegator/relayer rather
        # than the target contract, so also accept receipts that emit logs from our contract.
        if (receipt.get("to") or "").lower() != target and not from_contract:
            raise RegistrationError("That transaction was not sent to the CodeProof contract.")
        event = getattr(contract.events, event_name)()
        events = [
            item for item in event.process_receipt(receipt, errors=DISCARD)
            if (item.get("address") or "").lower() == target
        ]
        return receipt, events

    def confirm_commit(self, tx_hash: str, commitment: str) -> dict:
        """Checks that a transaction stored this commitment, and who sent it."""
        receipt, events = self._events(tx_hash, "Committed")
        wanted = digest_bytes(commitment)
        for event in events:
            if bytes(event["args"]["commitment"]) == wanted:
                return {"sender": event["args"]["sender"], "block_number": receipt["blockNumber"]}
        raise RegistrationError("That transaction did not make this commitment.")

    def confirm_registration(self, tx_hash: str, digest: str) -> dict:
        """Checks that a transaction really registered this digest."""
        receipt, events = self._events(tx_hash, "ProjectRegistered")
        wanted = digest_bytes(digest)
        for event in events:
            if bytes(event["args"]["digest"]) == wanted:
                return {
                    "owner": event["args"]["owner"],
                    "timestamp": event["args"]["committedAt"],
                    "project_name": event["args"]["projectName"],
                    "tx_hash": receipt["transactionHash"].to_0x_hex(),
                    "block_number": receipt["blockNumber"],
                    "chain_id": self.w3.eth.chain_id,
                }
        raise RegistrationError("That transaction did not register this project.")

    def confirm_transfer(self, tx_hash: str, digest: str) -> dict:
        """Checks that a transaction transferred this digest, and to whom."""
        _, events = self._events(tx_hash, "OwnershipTransferred")
        wanted = digest_bytes(digest)
        for event in events:
            if bytes(event["args"]["digest"]) == wanted:
                return {"from": event["args"]["from"], "to": event["args"]["to"]}
        raise RegistrationError("That transaction did not transfer this project.")


def compile_contract() -> dict:
    import solcx

    if SOLC_VERSION not in [str(version) for version in solcx.get_installed_solc_versions()]:
        solcx.install_solc(SOLC_VERSION)
    compiled = solcx.compile_files(
        [str(CONTRACT_PATH)],
        output_values=["abi", "bin"],
        solc_version=SOLC_VERSION,
        optimize=True,
        # Ganache doesn't support the opcodes that newer EVM targets produce.
        evm_version="paris",
    )
    return next(value for key, value in compiled.items() if key.endswith(":CodeProofRegistry"))


def deploy(url: str | None = None, deployment: Path | None = None, private_key: str | None = None) -> str:
    """Deploys the contract and records its address, ABI and block.

    With a private key (CODEPROOF_DEPLOYER_KEY), the transaction is signed locally, which
    is how it works on Sepolia. Without one, the node's first unlocked account is used,
    which only local chains such as Ganache have.
    """
    url = url or rpc_url()
    deployment = deployment or deployment_path()
    private_key = private_key or os.environ.get("CODEPROOF_DEPLOYER_KEY")
    w3 = Web3(Web3.HTTPProvider(url, request_kwargs={"timeout": 30}))
    shown = url if _is_local(url) else f"{urlparse(url).scheme}://{urlparse(url).hostname}"
    if not w3.is_connected():
        raise ChainError(f"Can't reach the blockchain at {shown}.")

    compiled = compile_contract()
    contract = w3.eth.contract(abi=compiled["abi"], bytecode=compiled["bin"])
    if private_key:
        account = w3.eth.account.from_key(private_key)
        if w3.eth.get_balance(account.address) == 0:
            raise ChainError(
                f"The deploying wallet {account.address} has no ETH on this network. "
                "On Sepolia, get free test ETH from a faucet first."
            )
        transaction = contract.constructor().build_transaction({
            "from": account.address,
            "nonce": w3.eth.get_transaction_count(account.address),
        })
        signed = account.sign_transaction(transaction)
        tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
    else:
        if not w3.eth.accounts:
            raise ChainError(
                "This node has no unlocked account. To deploy to a public network, "
                "set CODEPROOF_DEPLOYER_KEY to the deploying wallet's private key."
            )
        tx_hash = contract.constructor().transact({"from": w3.eth.accounts[0]})
    # Public networks take a few blocks; Ganache mines at once.
    receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=300)
    if receipt["status"] != 1:
        raise ChainError("Deploying the contract failed.")

    deployment.parent.mkdir(parents=True, exist_ok=True)
    deployment.write_text(
        json.dumps({
            "address": receipt["contractAddress"],
            "chainId": w3.eth.chain_id,
            "startBlock": receipt["blockNumber"],
            "abi": compiled["abi"],
        }, indent=2),
        encoding="utf-8",
    )
    return receipt["contractAddress"]
