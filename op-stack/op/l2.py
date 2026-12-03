"""A small L2 with real execution, for the evaluation.

An L2 node is an anvil instance that mines a block only when told to, with a given timestamp. Two nodes that apply
the same transactions in the same blocks reach the same state root and the same block hash, so a node can derive the
chain from the batch data alone.

  Workload   signed L2 transactions: transfers of ETH, transfers of a token, and withdrawals through L2MessagePasser
  Batcher    posts the transactions of every L2 block to an inbox address on L1 as call data
  L2Node     .apply(blocks)        executes blocks
             .derive(l1)           reads the batches from L1 and executes them (what a validator that verifies does)
             .output_root(n)       keccak(version, state root, storage root of the message passer, block hash),
                                   which is the output root of the OP Stack
             .forge_withdrawal(w)  writes a withdrawal into the storage of the message passer that no transaction
                                   made. The next block then has a state that no execution of the batch data yields.
"""
import os, subprocess, time, json, atexit, random, urllib.request
import rlp
from web3 import Web3
from eth_abi import encode
from eth_account import Account

ANVIL = os.environ.get("ANVIL", "anvil")
ROOT = os.path.join(os.path.dirname(__file__), "..")
CHAIN_ID = 901
GENESIS_TS = 1_800_000_000
INBOX = Web3.to_checksum_address("0xff00000000000000000000000000000000000901")
MNEMONIC = "test test test test test test test test test test test junk"
Account.enable_unaudited_hdwallet_features()


def own(name):
    a = json.load(open(os.path.join(ROOT, "build", "artifacts.json")))[name]
    return a["abi"], a["bin"]


def keys(n): return [Account.from_mnemonic(MNEMONIC, account_path=f"m/44'/60'/0'/0/{i}") for i in range(n)]


def create_address(sender, nonce): return Web3.to_checksum_address(Web3.keccak(rlp.encode([bytes.fromhex(sender[2:]), nonce]))[12:])


class Workload:
    """Deterministic signed transactions. Block 1 deploys the two contracts and mints tokens."""
    def __init__(self, seed=1, accounts=10, txs_per_block=10):
        self.rng = random.Random(seed); self.acc = keys(accounts); self.nonce = [0] * accounts; self.per = txs_per_block
        self.block = 0; d = self.acc[0].address
        self.passer = create_address(d, 0); self.token = create_address(d, 1)
        self.passer_abi, passer_bin = own("L2MessagePasser"); self.token_abi, token_bin = own("L2Token")
        w3 = Web3(); self._passer = w3.eth.contract(address=self.passer, abi=self.passer_abi); self._token = w3.eth.contract(address=self.token, abi=self.token_abi)
        self._deploy = [("0x" + passer_bin, 400_000), ("0x" + token_bin, 400_000)]
        self.withdrawals = []

    def _sign(self, k, to, value=0, data="0x", gas=120_000):
        tx = {"value": value, "gas": gas, "gasPrice": 0, "nonce": self.nonce[k], "chainId": CHAIN_ID, "data": data}
        if to: tx["to"] = to
        self.nonce[k] += 1
        return bytes(self.acc[k].sign_transaction(tx).raw_transaction)

    def next_block(self):
        self.block += 1; ts = GENESIS_TS + 2 * self.block; raws = []
        if self.block == 1:
            raws = [self._sign(0, None, data=code, gas=gas) for code, gas in self._deploy]
            raws += [self._sign(k, self.token, data=self._token.encode_abi("mint", [10**24])) for k in range(1, len(self.acc))]
            raws.append(self._sign(0, self.token, data=self._token.encode_abi("mint", [10**24])))
            return (self.block, ts, raws)
        for _ in range(self.per):
            k = self.rng.randrange(len(self.acc)); to = self.acc[self.rng.randrange(len(self.acc))].address; x = self.rng.random()
            if x < 0.55: raws.append(self._sign(k, to, value=self.rng.randrange(1, 10**15), gas=21_000))
            elif x < 0.95: raws.append(self._sign(k, self.token, data=self._token.encode_abi("transfer", [to, self.rng.randrange(1, 10**18)])))
            else:
                v = self.rng.randrange(1, 10**15)
                raws.append(self._sign(k, self.passer, value=v, data=self._passer.encode_abi("initiateWithdrawal", [to, 100_000, b""])))
        return (self.block, ts, raws)


def encode_batch(blocks): return rlp.encode([[n, ts, raws] for n, ts, raws in blocks])
def decode_batch(data): return [(int.from_bytes(n, "big"), int.from_bytes(ts, "big"), list(raws)) for n, ts, raws in rlp.decode(data)]


class L2Node:
    def __init__(self, port, passer):
        self.proc = subprocess.Popen([ANVIL, "--port", str(port), "--chain-id", str(CHAIN_ID), "--no-mining", "--gas-price", "0",
                                      "--block-base-fee-per-gas", "0", "--timestamp", str(GENESIS_TS), "--gas-limit", "60000000", "--silent"],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        atexit.register(self.stop)
        self.url = f"http://127.0.0.1:{port}"; self.passer = passer; self.head = 0; self.roots = {}; self.gas = {}; self.cursor = 0
        self.w3 = Web3(Web3.HTTPProvider(self.url, request_kwargs={"timeout": 120}))
        for _ in range(100):
            try:
                if self.w3.is_connected(): break
            except Exception: pass
            time.sleep(0.1)

    def stop(self):
        if self.proc and self.proc.poll() is None: self.proc.terminate()

    def _batch(self, calls):
        body = json.dumps([{"jsonrpc": "2.0", "id": i, "method": m, "params": p} for i, (m, p) in enumerate(calls)]).encode()
        res = json.load(urllib.request.urlopen(urllib.request.Request(self.url, data=body, headers={"Content-Type": "application/json"}), timeout=120))
        for r in res:
            if "error" in r: raise RuntimeError(r["error"])
        return res

    def apply(self, blocks):
        """Execute blocks. Returns the gas that they used."""
        used = 0
        for n, ts, raws in blocks:
            assert n == self.head + 1, (n, self.head)
            self._batch([("eth_sendRawTransaction", ["0x" + r.hex()]) for r in raws] + [("evm_setNextBlockTimestamp", [ts]), ("evm_mine", [])])
            b = self.w3.eth.get_block(n); assert len(b["transactions"]) == len(raws), (n, len(b["transactions"]), len(raws))
            self.head = n; self.gas[n] = b["gasUsed"]; used += b["gasUsed"]
            self.roots[n] = self._root(b)
        return used

    def _root(self, b):
        storage = self.w3.eth.get_proof(self.passer, [], b["number"])["storageHash"]
        return Web3.keccak(encode(["bytes32"] * 4, [b"\x00" * 32, bytes(b["stateRoot"]), bytes(storage), bytes(b["hash"])]))

    def output_root(self, n):
        """The output root of block n. A node that has not reached n answers with the root of its head."""
        return self.roots[min(n, self.head)]

    def derive(self, l1, batcher):
        """Read the batches that the batcher posted to the inbox on L1 since the last call, and execute them."""
        head = l1.eth.block_number; used = 0
        for b in range(self.cursor, head + 1):
            for tx in l1.eth.get_block(b, full_transactions=True)["transactions"]:
                if tx["to"] == INBOX and tx["from"] == batcher: used += self.apply(decode_batch(bytes(tx["input"])))
        self.cursor = head + 1
        return used

    @staticmethod
    def slot(w):
        h = Web3.keccak(encode(["uint256", "address", "address", "uint256", "uint256", "bytes"], list(w)))
        return Web3.keccak(encode(["bytes32", "uint256"], [h, 0]))

    def forge_withdrawal(self, w):
        self.w3.provider.make_request("anvil_setStorageAt", [self.passer, "0x" + self.slot(w).hex().replace("0x", ""), "0x" + "00" * 31 + "01"])

    def withdrawal_proof(self, w, n):
        """What OptimismPortal2.proveWithdrawalTransaction takes: the output root proof and the storage proof."""
        b = self.w3.eth.get_block(n); p = self.w3.eth.get_proof(self.passer, [int.from_bytes(self.slot(w), "big")], n)
        orp = (b"\x00" * 32, bytes(b["stateRoot"]), bytes(p["storageHash"]), bytes(b["hash"]))
        return orp, [bytes(x) for x in p["storageProof"][0]["proof"]]


class Batcher:
    def __init__(self, chain, account): self.c, self.account = chain, account
    def post(self, blocks):
        h = self.c.w3.eth.send_transaction({"from": self.account, "to": INBOX, "data": encode_batch(blocks), "gas": 20_000_000, "gasPrice": self.c.gp})
        r = self.c.w3.eth.wait_for_transaction_receipt(h); assert r["status"] == 1
        return r["gasUsed"]


class SequencerEndpoint:
    """What a mirror reads. It answers from the node of the sequencer, except for the blocks in `override`."""
    def __init__(self, node): self.node = node; self.override = {}
    def output_root(self, n):
        b = self.node.w3.eth.get_block(n)                    # the read goes to the node
        return self.override.get(n) or self.node._root(b)
