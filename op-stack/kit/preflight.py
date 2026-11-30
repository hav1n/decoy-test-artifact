"""Checks that the devnet exposes what the kit needs, before anything is deployed.
Usage: python3 -m kit.preflight config.json"""
import sys
from web3 import Web3
from .common import load_config, L1, OpNode, ETH

def main(path):
    cfg = load_config(path); l1 = L1(cfg); ok = True
    def check(name, fn):
        nonlocal ok
        try: v = fn(); print(f"  ok    {name}: {v}"); return v
        except Exception as e: ok = False; print(f"  FAIL  {name}: {str(e)[:120]}")
    print("L1"); check("chain id", lambda: l1.w3.eth.chain_id)
    f = l1.factory(); gt = cfg["game_type"]
    print("DisputeGameFactory"); check("version", lambda: f.functions.version().call())
    impl = check(f"implementation of game type {gt}", lambda: f.functions.gameImpls(gt).call())
    check("init bond (ETH)", lambda: f.functions.initBonds(gt).call() / ETH)
    check("games so far", lambda: f.functions.gameCount().call())
    if impl and int(impl, 16):
        g = l1.game(impl); print("FaultDisputeGame implementation")
        for name in ("version", "maxGameDepth", "splitDepth", "maxClockDuration", "clockExtension"):
            check(name, lambda n=name: getattr(g.functions, n)().call())
        check("bond of the first attack (ETH)", lambda: g.functions.getRequiredBond(2).call() / ETH)
        clock = check("clock in seconds", lambda: g.functions.maxClockDuration().call())
        p = cfg["params"]
        need = g.functions.getRequiredBond(2).call() / ETH
        if p["attack_fund_eth"] < need: ok = False; print(f"  FAIL  attack_fund_eth ({p['attack_fund_eth']}) must cover the bond of the first attack ({need})")
        n = f.functions.gameCount().call()
        if n:
            last = l1.game(f.functions.gameAtIndex(n - 1).call()[2]); print("Latest game (interface used by DecoyManager)")
            for name in ("status", "rootClaim", "l2BlockNumber", "claimDataLen"):
                check(name, lambda nn=name: (lambda v: v.hex() if isinstance(v, bytes) else v)(getattr(last.functions, nn)().call()))
            check("claimData(0)", lambda: last.functions.claimData(0).call()[2])
        else: print("  note  no game yet: the interface of a live game is checked on the first proposal")
    print("op-node"); node = OpNode(cfg["rollup_rpc"])
    n = check("safe L2 block", node.safe_block)
    if n: check("output root at that block", lambda: node.output_root(n).hex())
    print("Keys")
    for role in ("deployer", "proposer", "keeper"):
        check(f"{role} balance (ETH)", lambda r=role: l1.w3.eth.get_balance(l1.addr(cfg["keys"][r])) / ETH)
    for i, k in enumerate(cfg["keys"]["validators"]): check(f"validator {i} balance (ETH)", lambda kk=k: l1.w3.eth.get_balance(l1.addr(kk)) / ETH)
    print("\nPREFLIGHT", "PASSED" if ok else "FAILED"); return ok

if __name__ == "__main__": sys.exit(0 if main(sys.argv[1]) else 1)
