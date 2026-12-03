"""Lazy strategies against the decoy test (verdict before the game) on the published OP Stack contracts.

Ten registered validators follow the strategy under test whenever they are sampled (q = 1). 100 proposals per
strategy: 60 valid, 20 real frauds, 20 decoys. A valid or fraudulent root is launched after the verdict, a decoy is
declared. One outside watcher challenges every launched fraud. A validator that verified and flagged a fraud
challenges it itself, ahead of the watcher. A validator told that a root it attested was a decoy does not escalate.

No agent is told what kind a proposal is. Each reads the output root of the announced block over the op-node RPC
(optimism_outputAtBlock) from the source that its strategy prescribes, and derives its verdict from it. The nodes are
stand-ins (kit/mock_opnode.py) that serve one hash per block:
  own node             serves the correct root of every block
  sequencer endpoint   serves the correct root, except that it serves the fraudulent root for the block of a fraud
                       (a fraud by the party that runs the sequencer) and, when SERVE_DECOY is set, the decoy root for
                       the block of a decoy while the verdict is open
  stale node           stopped at an earlier block and answers with the root of that block
Strategies:
  honest, S7      read the own node and compare. S7 cannot dispute, and a verdict needs no dispute.
  S4              takes the verdict of a provider that reads its own node and compares
  S1/S3 mirror    reads the sequencer endpoint and compares. Run with and without SERVE_DECOY.
  S2 stale        reads the stale node and compares
  S9 no check     reads the own node and never compares, so it attests
  S8 follow       reads nothing and looks for a game with a challenge to follow. Before the verdict there is none.
  S0 offline      does not answer
Writes results/strategies.json and results/strategies.md
"""
import sys, os, json, random, collections
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from web3 import Web3
from eth_abi import encode
from op.chain import Chain, ETH, DAY
from kit.mock_opnode import Node, root as correct_root
from kit.common import OpNode

N_PROP = 100
MIX = ["honest"] * 3 + ["fraud"] + ["decoy"]
OUT = {0: "passed", 1: "timeout", 2: "slashed", 5: "released"}
# (name, strategy, the sequencer endpoint serves the decoy)
RUNS = [("honest", "honest", False), ("S0_offline", "S0_offline", False),
        ("S1_S3_mirror_decoy_served", "mirror", True), ("S1_S3_mirror_decoy_not_served", "mirror", False),
        ("S2_stale", "S2_stale", False), ("S4_outsource", "S4_outsource", False), ("S7_no_dispute", "S7_no_dispute", False),
        ("S8_follow", "S8_follow", False), ("S9_no_check", "S9_no_check", False)]


def decide(strategy, c, src, root, blk):
    """The verdict of a sampled validator, from what it reads. src holds the clients of the three nodes."""
    differs = lambda node: bytes(node.output_root(blk)) != bytes(root)
    if strategy == "S0_offline": return None
    if strategy in ("honest", "S4_outsource", "S7_no_dispute"): return "flag" if differs(src["own"]) else "attest"
    if strategy == "mirror": return "flag" if differs(src["sequencer"]) else "attest"
    if strategy == "S2_stale": return "flag" if differs(src["stale"]) else "attest"
    if strategy == "S9_no_check": src["own"].output_root(blk); return "attest"
    if strategy == "S8_follow":
        game = c.factory.functions.games(0, root, encode(["uint256"], [blk])).call()[0]
        return "flag" if int(game, 16) and c.game(game).functions.claimDataLen().call() > 1 else "attest"
    raise ValueError(strategy)


def run(name, strategy, serve_decoy, port, seed=1):
    c = Chain(port=port, gas_price=0, q=10000, t_verdict=3600); c.add_validators(10, stake=200 * ETH)
    own, seq, stale = Node(port + 100), Node(port + 200), Node(port + 300, head=1990)
    src = {"own": OpNode(own.url), "sequencer": OpNode(seq.url), "stale": OpNode(stale.url)}
    watcher = c.acc[20]
    wealth = lambda: sum(c.stake(v) + c.bal(v) for v in c.validators)
    by = collections.defaultdict(collections.Counter); pay = collections.defaultdict(float)
    for t in range(N_PROP):
        kind = MIX[t % len(MIX)]; blk = 2000 + t
        root = correct_root(blk)
        if kind == "fraud": root = Web3.keccak(text=f"fraud {t} {seed}"); seq.override[blk] = root     # the sequencer lies everywhere
        if kind == "decoy":
            root = Web3.keccak(text=f"decoy {t} {seed}")
            if serve_decoy: seq.override[blk] = root
        w0 = wealth()
        i, v = c.announce(root, blk)
        act = decide(strategy, c, src, root, blk)
        if act: c.tx(getattr(c.manager.functions, act)(i), v, label=act)
        else: c.warp(3601)
        if kind == "decoy":
            seq.override.pop(blk, None)                                   # the endpoint returns to the correct root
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
    c.stop(); own.stop(); seq.stop(); stale.stop()
    return {"strategy": name, "outcomes": {k: dict(v) for k, v in by.items()}, "payoff_eth": dict(pay), "payoff_eth_total": sum(pay.values())}


if __name__ == "__main__":
    res = []
    for k, (name, s, sd) in enumerate(RUNS):
        r = run(name, s, sd, 8720 + k); res.append(r); print(r, flush=True)
    json.dump(res, open("results/strategies.json", "w"), indent=1)
    with open("results/strategies.md", "w") as f:
        f.write("| strategy | valid (60) | fraud (20) | decoy (20) | payoff (ETH) |\n|---|---|---|---|---|\n")
        for r in res:
            o = r["outcomes"]; f.write(f"| {r['strategy']} | {o['honest']} | {o['fraud']} | {o['decoy']} | {r['payoff_eth_total']:+.3f} |\n")
    print(open("results/strategies.md").read())
