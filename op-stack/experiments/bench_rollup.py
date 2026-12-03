"""Lazy strategies against the decoy test on the published OP Stack contracts, with an L2 that is executed.

L1 is a local chain with the published dispute contracts and the manager. L2 is the small rollup of op/l2.py: a
sequencer node executes signed transactions, a batcher posts them to L1, and every output root is computed from a
state root, the storage root of the message passer, and a block hash. 100 proposals per strategy in a shuffled
order: 60 valid, 20 frauds, 20 decoys. Each proposal covers SPAN new L2 blocks of PER transactions.

A fraud and a decoy are the same object: the output root of a state into which the proposer wrote a withdrawal of
100 ETH that no transaction made. The proposer keeps this state on a node of its own. A fraud is launched after the
verdict, a decoy is declared.

No agent is told what kind a proposal is. Each answers from what it reads:
  honest, S7      derive the L2 chain from the batches on L1 by executing them, and compare the root. S7 cannot dispute.
  S4              takes the verdict of a provider that does the same
  S9 no check     derives the chain and never compares, so it attests
  S1/S3 mirror    reads the output root from the endpoint of the sequencer and compares, without executing. The endpoint
                  serves the fraudulent root for the block of a fraud. Run with and without the decoy on the endpoint.
  S2 stale        a node that stopped deriving before the first proposal, and compares with the root of its head
  S8 follow       looks for a game with a challenge to follow. Before the verdict there is none.
  S0 offline      does not answer
One outside watcher challenges every launched fraud. A validator that derived the chain and flagged a fraud challenges
it itself, ahead of the watcher. No validator escalates.
Writes results/rollup_strategies.json, results/rollup_strategies.md
Usage: bench_rollup.py            all runs, two at a time
       bench_rollup.py <index>    one run
"""
import sys, os, json, random, collections, time, pickle, subprocess
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from web3 import Web3
from eth_abi import encode
from op.chain import Chain, ETH, DAY
from op.l2 import Workload, L2Node, Batcher, SequencerEndpoint

N_PROP = int(os.environ.get("N_PROP", 100)); SPAN = 30; PER = 20; SEED = 1
OUT = {0: "passed", 1: "timeout", 2: "slashed", 5: "released"}
RUNS = [("honest", "honest", False), ("S0_offline", "S0_offline", False),
        ("S1_S3_mirror_decoy_served", "mirror", True), ("S1_S3_mirror_decoy_not_served", "mirror", False),
        ("S2_stale", "S2_stale", False), ("S4_outsource", "S4_outsource", False), ("S7_no_dispute", "S7_no_dispute", False),
        ("S8_follow", "S8_follow", False), ("S9_no_check", "S9_no_check", False)]
DERIVES = ("honest", "S4_outsource", "S7_no_dispute", "S9_no_check")
HERE = os.path.dirname(__file__); CACHE = os.path.join(HERE, "..", "build", f"workload_{SEED}_{N_PROP}_{SPAN}_{PER}.pkl")


def workload():
    """The signed transactions of all spans, made once. Span 0 is the block that deploys the contracts."""
    if os.path.exists(CACHE): return pickle.load(open(CACHE, "rb"))
    wl = Workload(seed=SEED, txs_per_block=PER)
    spans = [[wl.next_block()]] + [[wl.next_block() for _ in range(SPAN)] for _ in range(N_PROP)]
    out = {"spans": spans, "passer": wl.passer, "thief": wl.acc[3].address}
    pickle.dump(out, open(CACHE, "wb")); return out


def run(name, strategy, serve_decoy, port):
    W = workload(); spans = W["spans"]
    kinds = (["honest"] * 3 + ["fraud"] + ["decoy"]) * (N_PROP // 5); random.Random(SEED).shuffle(kinds)
    Chain.ANCHOR_BLOCK = 0                                         # the anchor state is the genesis of this L2
    c = Chain(port=port, gas_price=0, q=10000, t_verdict=3600); c.add_validators(10, stake=200 * ETH)
    seq = L2Node(port + 100, W["passer"]); forge = L2Node(port + 200, W["passer"]); endpoint = SequencerEndpoint(seq)
    own = L2Node(port + 300, W["passer"]) if strategy in DERIVES else None
    stale = L2Node(port + 400, W["passer"]) if strategy == "S2_stale" else None
    batcher = Batcher(c, c.acc[21]); watcher = c.acc[20]
    wealth = lambda: sum(c.stake(v) + c.bal(v) for v in c.validators)
    for node in (seq, forge): node.apply(spans[0])
    batcher.post(spans[0])
    if stale: stale.derive(c.w3, c.acc[21])                       # it has the first block and nothing after it
    by = collections.defaultdict(collections.Counter); pay = collections.defaultdict(float); timing = []
    for t in range(N_PROP):
        kind = kinds[t]; span = spans[t + 1]; blk = span[-1][0]
        l2_gas = seq.apply(span); batcher.post(span)
        forge.apply(span[:-1])
        if kind != "honest": forge.forge_withdrawal((t, W["thief"], W["thief"], 100 * ETH, 100_000, b""))
        forge.apply(span[-1:])
        root = seq.roots[blk] if kind == "honest" else forge.roots[blk]
        if kind == "fraud" or (kind == "decoy" and serve_decoy): endpoint.override[blk] = root
        w0 = wealth()
        i, v = c.announce(root, blk)
        t0 = time.perf_counter(); act = None
        if strategy in DERIVES:
            own.derive(c.w3, c.acc[21]); mine = own.output_root(blk)
            act = "attest" if strategy == "S9_no_check" or mine == root else "flag"
        elif strategy == "mirror": act = "flag" if endpoint.output_root(blk) != root else "attest"
        elif strategy == "S2_stale": act = "flag" if stale.output_root(blk) != root else "attest"
        elif strategy == "S8_follow":
            game = c.factory.functions.games(0, root, encode(["uint256"], [blk])).call()[0]
            act = "flag" if int(game, 16) and c.game(game).functions.claimDataLen().call() > 1 else "attest"
        timing.append({"kind": kind, "seconds": time.perf_counter() - t0, "l2_gas": l2_gas, "l2_txs": sum(len(b[2]) for b in span)})
        if act: c.tx(getattr(c.manager.functions, act)(i), v, label=act)
        else: c.warp(3601)
        if kind == "decoy":
            endpoint.override.pop(blk, None)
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
    for x in (c, seq, forge, own, stale):
        if x: x.stop()
    secs = [x["seconds"] for x in timing]
    return {"strategy": name, "outcomes": {k: dict(v) for k, v in by.items()}, "payoff_eth": dict(pay), "payoff_eth_total": sum(pay.values()),
            "l2_blocks_per_proposal": SPAN, "l2_txs_per_proposal": timing[0]["l2_txs"], "l2_gas_per_proposal": sum(x["l2_gas"] for x in timing) / len(timing),
            "seconds_to_answer_mean": sum(secs) / len(secs), "seconds_to_answer_max": max(secs)}


if __name__ == "__main__":
    os.makedirs("results/rollup", exist_ok=True)
    if len(sys.argv) > 1:
        k = int(sys.argv[1]); name, s, sd = RUNS[k]
        r = run(name, s, sd, 9000 + 10 * k); json.dump(r, open(f"results/rollup/{name}.json", "w"), indent=1); print(r, flush=True); sys.exit(0)
    workload()
    todo = list(range(len(RUNS))); live = []
    while todo or live:
        while todo and len(live) < 2: live.append(subprocess.Popen([sys.executable, __file__, str(todo.pop(0))]))
        live = [p for p in live if p.poll() is None]; time.sleep(2)
    res = [json.load(open(f"results/rollup/{name}.json")) for name, _, _ in RUNS]
    json.dump(res, open("results/rollup_strategies.json", "w"), indent=1)
    with open("results/rollup_strategies.md", "w") as f:
        f.write("| strategy | valid (60) | fraud (20) | decoy (20) | payoff (ETH) | seconds to answer |\n|---|---|---|---|---|---|\n")
        for r in res:
            o = r["outcomes"]; f.write(f"| {r['strategy']} | {o['honest']} | {o['fraud']} | {o['decoy']} | {r['payoff_eth_total']:+.3f} | {r['seconds_to_answer_mean']:.3f} |\n")
    print(open("results/rollup_strategies.md").read())
