"""Deploys the testbed on an in-process EVM (py-evm via eth-tester) and runs epochs.

Generic over mechanisms: a mechanism runner (sim/mech_*.py) implements
    deploy(tb, **params) -> contract
    run_challenge(tb, chain, epoch, cid) -> record
Validators are eth_account keys (so ECDSA can stand in for a VRF), funded from the tester's
first account and registered with their public-key hash.

Meter records gas per call, outcome per challenge, stake deltas.
"""
from __future__ import annotations
import json, os
from dataclasses import dataclass, field
from eth_account import Account
from eth_tester import EthereumTester, PyEVMBackend
from web3 import Web3, EthereumTesterProvider

from .state import Chain, SortedMerkle
from .strategies import Strategy, HONEST

ART = json.load(open(os.path.join(os.path.dirname(__file__), "..", "build", "artifacts.json")))
ETH = 10**18


def b32(x: int) -> bytes:
    return x.to_bytes(32, "big")


@dataclass
class Meter:
    gas: dict[str, list[int]] = field(default_factory=dict)
    outcomes: list[dict] = field(default_factory=list)

    def rec(self, fn: str, receipt):
        self.gas.setdefault(fn, []).append(receipt["gasUsed"])

    def gas_summary(self):
        return {k: {"n": len(v), "mean": sum(v) // len(v), "min": min(v), "max": max(v)} for k, v in self.gas.items()}


class Testbed:
    OUTCOME = {0: "passed", 1: "timeout", 2: "slashed", 3: "rewarded", 4: "seized", 5: "revoked"}

    def __init__(self, n_validators: int, stake_wei: int, mechanism: str = "rat", mock_random: bool = True,
                 t_resp: int = 600, t_dis: int = 600, stakes: list | None = None, **mech_params):
        self.tester = EthereumTester(PyEVMBackend())
        self.w3 = Web3(EthereumTesterProvider(self.tester))
        self.acc = self.w3.eth.accounts
        self.deployer = self.acc[0]
        self.proposer = self.acc[1]
        self.meter = Meter()
        self.t_resp, self.t_dis = t_resp, t_dis
        self.keys: dict[str, bytes] = {}
        self.validators: list[str] = []
        for i in range(n_validators):
            a = Account.from_key(b32(0xA11CE + 7919 * (i + 1)))
            self.keys[a.address] = a.key
            self.validators.append(a.address)
            self.w3.eth.send_transaction({"from": self.deployer, "to": a.address, "value": (stakes[i] if stakes else stake_wei) + 5 * ETH})
        self.registry = self._deploy("ValidatorRegistry")
        self.verifier = self._deploy("SortedMerkleVerifier")
        self.rnd = self._deploy("MockRandomness" if mock_random else "BlockhashRandomness")
        self.hub = self._deploy("CommitmentHub", 3600)
        for i, v in enumerate(self.validators):
            self._tx(self.registry.functions.register(b32(int(v, 16))), v, value=(stakes[i] if stakes else stake_wei))
        self.strategy: dict[str, Strategy] = {v: HONEST for v in self.validators}
        self.owner_of: dict[str, str] = {v: v for v in self.validators}   # for S6 sybils: identity -> operator

        import importlib
        self.mech_name = mechanism
        self.mech = importlib.import_module(f"sim.mech_{mechanism}")
        self.contract = self.mech.deploy(self, **mech_params)
        self._tx(self.registry.functions.authorize(self.contract.address, True), self.deployer)
        self._tx(self.hub.functions.setHook(self.contract.address), self.deployer)
        self.rat = self.contract  # backward compat for RAT tests

    # ---------- infra ----------
    def _deploy(self, name, *args, value=0):
        a = ART[name]
        c = self.w3.eth.contract(abi=a["abi"], bytecode=a["bin"])
        txh = c.constructor(*args).transact({"from": self.deployer, "value": value})
        r = self.w3.eth.wait_for_transaction_receipt(txh)
        return self.w3.eth.contract(address=r["contractAddress"], abi=a["abi"])

    def _tx(self, fn, frm, value=0, label=None, allow_fail=False):
        if frm in self.keys:
            tx = fn.build_transaction({"from": frm, "value": value, "gas": 3_000_000,
                                       "nonce": self.w3.eth.get_transaction_count(frm), "gasPrice": 10**9})
            signed = Account.sign_transaction(tx, self.keys[frm])
            txh = self.w3.eth.send_raw_transaction(signed.raw_transaction)
        else:
            txh = fn.transact({"from": frm, "value": value, "gas": 3_000_000})
        r = self.w3.eth.wait_for_transaction_receipt(txh)
        if label: self.meter.rec(label, r)
        if not allow_fail: assert r["status"] == 1, f"tx failed: {label}"
        return r

    def try_tx(self, fn, frm, value=0, label=None) -> bool:
        """Send and report success without asserting (for expected reverts)."""
        try:
            fn.call({"from": frm, "value": value})
        except Exception:
            return False
        self._tx(fn, frm, value=value, label=label)
        return True

    def warp(self, seconds: int):
        self.tester.time_travel(self.w3.eth.get_block("latest")["timestamp"] + seconds)
        self.tester.mine_block()

    def now(self): return self.w3.eth.get_block("latest")["timestamp"]
    def stake(self, v): return self.registry.functions.stakeOf(v).call()

    def sign(self, v: str, msg32: bytes) -> bytes:
        """Deterministic ECDSA (RFC6979) over a 32-byte message — testbed stand-in for VRF.Eval."""
        from eth_account._utils.signing import sign_message_hash
        from eth_keys import keys
        _, _, _, sig = sign_message_hash(keys.PrivateKey(self.keys[v]), msg32)
        return bytes(sig)   # r ‖ s ‖ v(27/28)

    # ---------- commitments ----------
    def set_seed_for(self, idx: int, trigger: bool, target_validator_index: int | None = None, M: int = 1):
        n = len(self.validators)
        base = 0x1234_5678 * (idx + 1)
        s = base - (base % (M * n))
        if target_validator_index is not None:
            s += target_validator_index
        if not trigger:
            s += 1 if (s + 1) % M != 0 else 2
        self._tx(self.rnd.functions.set(idx, b32(s % (1 << 256))), self.deployer)
        return s

    def next_index(self) -> int:
        return self.hub.functions.count().call()

    def commit(self, chain: Chain, epoch: int, force_target: int | None = None, trigger: bool = True, M: int = 1,
               extra: bytes | None = None):
        if force_target is not None or not trigger:
            self.set_seed_for(self.next_index(), trigger=trigger, target_validator_index=force_target, M=M)
        root = SortedMerkle(chain.posted_states[epoch]).root
        self._pre = {v: self.stake(v) for v in self.validators}
        pre_hook = getattr(self.mech, "pre_commit", None)
        if pre_hook: pre_hook(self, chain, epoch)
        extra_hook = getattr(self.mech, "commit_extra", None)
        if extra is None and extra_hook: extra = extra_hook(self, chain, epoch)
        r = self._tx(self.hub.functions.commit(root, extra or b"\x00" * 32), self.proposer, label="commit")
        ev = self.hub.events.Committed().process_receipt(r)[0]["args"]
        return ev["idx"], ev["triggered"], ev["challengeId"], root

    def run_challenge(self, chain: Chain, epoch: int, cid: bytes) -> dict:
        rec = self.mech.run_challenge(self, chain, epoch, cid)
        self.meter.outcomes.append(rec)
        return rec
