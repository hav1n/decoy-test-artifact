"""What checking one root costs a validator that executes, and what a mirror spends, on the L2 of op/l2.py.

For proposals that cover 30, 300 and 1800 L2 blocks of 20 transactions (1800 blocks are one hour at two seconds per
block), the sequencer executes the blocks and the batcher posts them to L1. We then time
  check    a validator reads the batches from L1, executes them on its own node, and computes the output root
  mirror   a validator reads the output root from the endpoint of the sequencer
Each size is measured three times on fresh blocks, and the largest twice. Run it alone on the machine.
Writes results/checkcost.json, results/checkcost.md
"""
import sys, os, json, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from op.chain import Chain, ETH
from op.l2 import Workload, L2Node, Batcher, SequencerEndpoint

SIZES = [30, 300, 1800]; REPEAT = 3; PER = 20; CHUNK = 60

if __name__ == "__main__":
    Chain.ANCHOR_BLOCK = 0
    c = Chain(port=9800, gas_price=0); wl = Workload(seed=9, txs_per_block=PER)
    seq = L2Node(9801, wl.passer); own = L2Node(9802, wl.passer); endpoint = SequencerEndpoint(seq); batcher = Batcher(c, c.acc[21])
    first = [wl.next_block()]; seq.apply(first); batcher.post(first); own.derive(c.w3, c.acc[21])
    rows = []
    for size in SIZES:
        for _ in range(REPEAT if size < 1000 else 2):
            span = [wl.next_block() for _ in range(size)]
            gas = seq.apply(span); l1_gas = sum(batcher.post(span[k:k + CHUNK]) for k in range(0, size, CHUNK))
            blk = span[-1][0]
            t = time.perf_counter(); own.derive(c.w3, c.acc[21]); mine = own.output_root(blk); check = time.perf_counter() - t
            t = time.perf_counter(); theirs = endpoint.output_root(blk); mirror = time.perf_counter() - t
            assert mine == theirs == seq.roots[blk]
            rows.append({"l2_blocks": size, "l2_txs": size * PER, "l2_gas": gas, "batch_gas_l1": l1_gas, "check_seconds": check, "mirror_seconds": mirror})
            print(rows[-1], flush=True)
    c.stop(); seq.stop(); own.stop()
    out = []
    for size in SIZES:
        r = [x for x in rows if x["l2_blocks"] == size]; m = lambda k: sum(x[k] for x in r) / len(r)
        out.append({"l2_blocks": size, "l2_txs": size * PER, "l2_gas": m("l2_gas"), "check_seconds": m("check_seconds"), "mirror_seconds": m("mirror_seconds"),
                    "ratio": m("check_seconds") / m("mirror_seconds"), "gas_per_second": m("l2_gas") / m("check_seconds")})
    json.dump({"runs": rows, "mean": out}, open("results/checkcost.json", "w"), indent=1)
    with open("results/checkcost.md", "w") as f:
        f.write("| L2 blocks | transactions | L2 gas | check (s) | mirror (s) | ratio |\n|---|---|---|---|---|---|\n")
        for x in out: f.write(f"| {x['l2_blocks']} | {x['l2_txs']} | {x['l2_gas']:.3g} | {x['check_seconds']:.2f} | {x['mirror_seconds']:.4f} | {x['ratio']:.0f} |\n")
    print(open("results/checkcost.md").read())
