"""Shared pieces of the devnet kit: config, signing, contract handles, op-node client."""
import json, os, time, urllib.request
from web3 import Web3
from eth_account import Account

HERE = os.path.dirname(__file__)
ETH = 10**18

def abi(name): return json.load(open(os.path.join(HERE, "abi", f"{name}.json")))
OURS = abi("ours")

def load_config(path):
    cfg = json.load(open(path))
    dep = os.path.join(os.path.dirname(os.path.abspath(path)), "deployment.json")
    if os.path.exists(dep): cfg["deployment"] = json.load(open(dep))
    return cfg


class L1:
    """web3 with local signing. Every send waits for the receipt and records the gas."""
    def __init__(self, cfg):
        self.cfg = cfg
        self.w3 = Web3(Web3.HTTPProvider(cfg["l1_rpc"], request_kwargs={"timeout": 60}))
        self.gas_log = []
        self.nonce = {}          # some nodes answer the pending nonce late, so nonces are tracked here

    def addr(self, key): return Account.from_key(key).address

    def send(self, fn, key, value=0, label=""):
        acct = Account.from_key(key)
        n = max(self.nonce.get(acct.address, 0), self.w3.eth.get_transaction_count(acct.address, "pending"))
        tx = {"from": acct.address, "value": value, "nonce": n, "chainId": self.w3.eth.chain_id}
        try:
            tx["gas"] = int(fn.estimate_gas({"from": acct.address, "value": value}) * 1.3) + 20_000
        except Exception as e:
            raise RuntimeError(f"{label or fn.fn_name} would revert: {str(e)[:200]}")
        base = self.w3.eth.get_block("latest").get("baseFeePerGas")
        if base is None: tx["gasPrice"] = self.w3.eth.gas_price
        else: tx["maxFeePerGas"] = base * 2 + 2 * 10**9; tx["maxPriorityFeePerGas"] = 10**9
        signed = acct.sign_transaction(fn.build_transaction(tx))
        h = self.w3.eth.send_raw_transaction(signed.raw_transaction)
        self.nonce[acct.address] = n + 1
        r = self.w3.eth.wait_for_transaction_receipt(h, timeout=180)
        if r["status"] != 1: raise RuntimeError(f"{label or fn.fn_name} failed")
        self.gas_log.append({"label": label or fn.fn_name, "gas": r["gasUsed"], "block": r["blockNumber"]})
        return r

    def deploy(self, name, key, *args, value=0):
        c = self.w3.eth.contract(abi=OURS[name]["abi"], bytecode=OURS[name]["bin"])
        r = self.send(c.constructor(*args), key, value=value, label=f"deploy {name}")
        return self.w3.eth.contract(address=r["contractAddress"], abi=OURS[name]["abi"])

    def manager(self): return self.w3.eth.contract(address=self.cfg["deployment"]["manager"], abi=OURS["DecoyManager"]["abi"])
    def registry(self): return self.w3.eth.contract(address=self.cfg["deployment"]["registry"], abi=OURS["ValidatorRegistry"]["abi"])
    def factory(self): return self.w3.eth.contract(address=Web3.to_checksum_address(self.cfg["factory"]), abi=abi("DisputeGameFactory"))
    def game(self, a): return self.w3.eth.contract(address=a, abi=abi("FaultDisputeGame"))
    def now(self): return self.w3.eth.get_block("latest")["timestamp"]


class OpNode:
    """The two op-node RPC calls the agents need."""
    def __init__(self, url): self.url = url
    def _rpc(self, method, params):
        req = urllib.request.Request(self.url, data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode(),
                                     headers={"Content-Type": "application/json"})
        res = json.load(urllib.request.urlopen(req, timeout=30))
        if "error" in res: raise RuntimeError(f"{method}: {res['error']}")
        return res["result"]
    def output_root(self, block): return bytes.fromhex(self._rpc("optimism_outputAtBlock", [hex(block)])["outputRoot"][2:])
    def safe_block(self):
        s = self._rpc("optimism_syncStatus", [])
        return int(s["safe_l2"]["number"])
