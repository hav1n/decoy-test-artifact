"""Lazy strategies against the decoy test (verdict before the game) on the published OP Stack contracts.

Ten registered validators follow the strategy under test whenever they are sampled (q = 1). 100 proposals per
strategy: 60 valid, 20 real frauds, 20 decoys. A valid or fraudulent root is launched after the verdict, a decoy is
declared. One outside watcher challenges every launched fraud. A validator that verified and flagged a fraud
challenges it itself, ahead of the watcher. A validator told that a root it attested was a decoy does not escalate.
S8_follow does not verify: it looks for a game or a challenge to follow when it must answer. There is none before
the verdict, so it attests.
Writes results/strategies.json and results/strategies.md
"""
import sys, os, json, random, collections
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from web3 import Web3
from eth_abi import encode
from op.chain import Chain, ETH, DAY

N_PROP = 100
MIX = ["honest"] * 3 + ["fraud"] + ["decoy"]
OUT = {0: "passed", 1: "timeout", 2: "slashed", 5: "released"}
STRATS = ["honest", "S0_offline", "S1_mirror", "S2_stale", "S3_root_only", "S4_outsource", "S7_no_dispute", "S8_follow", "S9_no_check"]

def decide(strategy, kind, c, root, blk):
    if strategy == "S0_offline": return None
    if strategy in ("S1_mirror", "S3_root_only", "S9_no_check"): return "attest"
    if strategy == "S2_stale": return "flag"
    if strategy == "S8_follow":
        game = c.factory.functions.games(0, root, encode(["uint256"], [blk])).call()[0]
        return "flag" if int(game, 16) and c.game(game).functions.claimDataLen().call() > 1 else "attest"
    return "attest" if kind == "honest" else "flag"      # honest, S4 (the provider verifies), S7 (a verdict needs no dispute)

def run(strategy, port, seed=1):
    rng = random.Random(seed)
    c = Chain(port=port, gas_price=0, q=10000, t_verdict=3600); c.add_validators(10, stake=200 * ETH)
    watcher = c.acc[20]
    wealth = lambda: sum(c.stake(v) + c.bal(v) for v in c.validators)
    by = collections.defaultdict(collections.Counter); pay = collections.defaultdict(float); followed = 0
    for t in range(N_PROP):
        kind = MIX[t % len(MIX)]
        root = Web3.keccak(text=f"{kind} {t} {seed}"); blk = 2000 + t
        w0 = wealth()
        i, v = c.announce(root, blk)
        act = decide(strategy, kind, c, root, blk)
        if act: c.tx(getattr(c.manager.functions, act)(i), v, label=act)
        else: c.warp(3601)
        if kind == "decoy":
            c.declare(i)
            if c.ann(i)["state"] == 3: c.warp(DAY + 1); c.tx(c.manager.functions.closeDecoy(i), c.acc[9])
        else:
            g = c.launch(i)
            if kind == "fraud":
                first = v if act == "flag" and strategy in ("honest", "S4_outsource") else watcher
                c.challenge(g, first, notify=False)
            c.warp(3.5 * DAY + 1)
            st = c.resolve(g); assert st == (2 if kind == "honest" else 1)
            if c.ann(i)["state"] == 2: c.tx(c.manager.functions.settle(i), c.acc[9], label="settle")
            c.warp(7 * DAY + 1)
            try: c.tx(g.functions.claimCredit(v), v)
            except Exception: pass
        by[kind][OUT[c.ann(i)["outcome"]]] += 1
        pay[kind] += (wealth() - w0) / ETH
    c.stop()
    return {"strategy": strategy, "outcomes": {k: dict(v) for k, v in by.items()}, "payoff_eth": dict(pay), "payoff_eth_total": sum(pay.values())}

if __name__ == "__main__":
    res = []
    for k, s in enumerate(STRATS):
        r = run(s, 8720 + k); res.append(r); print(r, flush=True)
    json.dump(res, open("results/strategies.json", "w"), indent=1)
    with open("results/strategies.md", "w") as f:
        f.write("| strategy | valid (60) | fraud (20) | decoy (20) | payoff (ETH) |\n|---|---|---|---|---|\n")
        for r in res:
            o = r["outcomes"]; f.write(f"| {r['strategy']} | {o['honest']} | {o['fraud']} | {o['decoy']} | {r['payoff_eth_total']:+.3f} |\n")
    print(open("results/strategies.md").read())
