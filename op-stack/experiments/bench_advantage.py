"""The advantage of a validator that does not execute, measured on the contracts and the L2 of op/l2.py.

The advantage alpha of Theorem 3 is the largest difference between the probability of an event given a decoy and
given a real root, over what a validator can see before its verdict without checking. We let the proposer draw a
decoy with probability 1/3 on every sampled draw, over N announcements, and record what is visible before the verdict:
  call      sender, target, value, selector, call data length, events, gas of the announcement
  schedule  the time since the previous announcement, and whether the L2 block is the block of the previous one
            (a decoy for a block is followed by another announcement for the same block)
  endpoint  whether the root that the endpoint of the sequencer serves for the block equals the announced root
For every group of features a rule is learned on the first half of the announcements (say "decoy" for a value that
was seen more often with decoys) and its advantage is measured on the second half.
Two proposers: "independent" draws every decoy independently, as the protocol says. "no_repeat" never posts two decoys
for the same block. The endpoint is run with and without the decoy.
Writes results/advantage.json, results/advantage.md
"""
import sys, os, json, random, math, collections
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from web3 import Web3
from op.chain import Chain, ETH, DAY
from op.l2 import Workload, L2Node, SequencerEndpoint

N = int(os.environ.get("N", 600)); DELTA = 1 / 3; INTERVAL = 3600; T_VERDICT = 600


def collect(policy, serve_decoy, port, seed=5):
    rng = random.Random(seed)
    Chain.ANCHOR_BLOCK = 0
    c = Chain(port=port, gas_price=0, q=10000, t_verdict=T_VERDICT); c.add_validators(10, stake=2000 * ETH)
    wl = Workload(seed=seed, txs_per_block=5)
    seq = L2Node(port + 1, wl.passer); forge = L2Node(port + 2, wl.passer); endpoint = SequencerEndpoint(seq)
    first = [wl.next_block()]; seq.apply(first); forge.apply(first)
    rows = []; pending_block = None; prev_block = None; prev_decoy = False; last = c.now(); k = 0
    while len(rows) < N:
        if pending_block is None:                                 # a new block is due: the proposer waits for its interval
            span = [wl.next_block() for _ in range(2)]; seq.apply(span); forge.apply(span); blk = span[-1][0]
            c.warp(max(1, INTERVAL - (c.now() - last)))
        else:
            blk = pending_block                                   # the block of a decoy is proposed again without delay
        decoy = rng.random() < DELTA and not (policy == "no_repeat" and prev_decoy)
        if decoy:
            # the root of a state with a withdrawal that no transaction made, built on a copy of the head
            sid = forge.w3.provider.make_request("evm_snapshot", [])["result"]
            forge.forge_withdrawal((k, wl.acc[3].address, wl.acc[3].address, 100 * ETH, 100_000, b"")); k += 1
            forge.w3.provider.make_request("evm_mine", []); b = forge.w3.eth.get_block("latest"); root = forge._root(b)
            forge.w3.provider.make_request("evm_revert", [sid])
            if serve_decoy: endpoint.override[blk] = root
        else: root = seq.roots[blk]
        i, v = c.announce(root, blk)
        rc = c.last_receipt; tx = c.w3.eth.get_transaction(rc["transactionHash"]); data = bytes(tx["input"])
        now = c.w3.eth.get_block(rc["blockNumber"])["timestamp"]
        rows.append({"decoy": decoy,
                     "call": (tx["from"], tx["to"], tx["value"], data[:4].hex(), len(data), len(rc["logs"]), rc["gasUsed"] // 2000),
                     "schedule": (min((now - last) // 300, 13), blk == prev_block),
                     "endpoint": endpoint.output_root(blk) == root})
        last = now; prev_block = blk; prev_decoy = decoy
        c.tx(getattr(c.manager.functions, "flag" if decoy else "attest")(i), v)
        if decoy: endpoint.override.pop(blk, None); c.declare(i); pending_block = blk
        else: c.launch(i); pending_block = None
    c.stop(); seq.stop(); forge.stop()
    return rows


def advantage(rows, feature):
    """Learn on the first half, measure on the second. Returns (advantage, standard error)."""
    half = len(rows) // 2; train, test = rows[:half], rows[half:]
    cnt = collections.defaultdict(lambda: [0, 0])
    for r in train: cnt[r[feature]][0 if r["decoy"] else 1] += 1
    nd = sum(r["decoy"] for r in train); nr = len(train) - nd
    says = {x: (a / nd > b / nr) for x, (a, b) in cnt.items()}
    td = [r for r in test if r["decoy"]]; tr = [r for r in test if not r["decoy"]]
    p1 = sum(says.get(r[feature], False) for r in td) / len(td); p0 = sum(says.get(r[feature], False) for r in tr) / len(tr)
    se = math.sqrt(p1 * (1 - p1) / len(td) + p0 * (1 - p0) / len(tr))
    return p1 - p0, se


if __name__ == "__main__":
    out = {"n": N, "delta": DELTA, "runs": {}}
    for k, (policy, serve) in enumerate([("independent", False), ("independent", True), ("no_repeat", False)]):
        rows = collect(policy, serve, 9600 + 10 * k)
        res = {"decoys": sum(r["decoy"] for r in rows)}
        for f in ("call", "schedule", "endpoint"):
            a, se = advantage(rows, f); res[f] = {"advantage": a, "se": se}
        out["runs"][f"{policy}, endpoint {'serves the decoy' if serve else 'serves the correct root'}"] = res
        print(policy, serve, res, flush=True)
    json.dump(out, open("results/advantage.json", "w"), indent=1)
    with open("results/advantage.md", "w") as f:
        f.write(f"{N} announcements per run, decoy with probability 1/3. Advantage of a rule learned on the first half, measured on the second (standard error).\n\n")
        f.write("| proposer and endpoint | decoys | call | schedule | endpoint |\n|---|---|---|---|---|\n")
        for name, r in out["runs"].items():
            f.write(f"| {name} | {r['decoys']} | " + " | ".join(f"{r[x]['advantage']:+.2f} ({r[x]['se']:.2f})" for x in ("call", "schedule", "endpoint")) + " |\n")
    print(open("results/advantage.md").read())
