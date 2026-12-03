"""What a sampled validator can read on chain before its verdict, for a decoy and for a real root.

400 announcements on the published OP Stack contracts, each a decoy with probability 1/2. A decoy for a block is
followed by the real root for the same block, as in the protocol. For every announcement we record what is public
before the verdict: sender, target, value, selector, length and zero bytes of the call data, gas used, events, the
stored announcement. The time of an announcement is the choice of the proposer and is not measured here. A decoy is then declared and a real root launched.
We compare the two kinds field by field, and for the numeric fields with a two-sample Kolmogorov-Smirnov test.
The KS statistic is the advantage of the best threshold rule on that field in this sample.
Writes results/observables.json and results/observables.md
"""
import sys, os, json, random, math
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from web3 import Web3
from op.chain import Chain, ETH, DAY

N = int(os.environ.get("N", 400))


def ks(a, b):
    a, b = sorted(a), sorted(b); i = j = 0; d = 0.0
    xs = sorted(set(a + b))
    for x in xs:
        while i < len(a) and a[i] <= x: i += 1
        while j < len(b) and b[j] <= x: j += 1
        d = max(d, abs(i / len(a) - j / len(b)))
    n = len(a) * len(b) / (len(a) + len(b)); lam = (math.sqrt(n) + 0.12 + 0.11 / math.sqrt(n)) * d
    p = 2 * sum((-1) ** (k - 1) * math.exp(-2 * k * k * lam * lam) for k in range(1, 101))
    return d, max(0.0, min(1.0, p))


def main():
    rng = random.Random(7)
    c = Chain(port=8760, gas_price=0, q=10000, t_verdict=3600); c.add_validators(10, stake=1000 * ETH)
    rows = []; blk = 5000
    for t in range(N):
        decoy = rng.random() < 0.5
        root = Web3.keccak(text=f"root {t} {rng.random()}")
        c.warp(3600)                                           # the proposer keeps its hourly rhythm for both kinds
        i, v = c.announce(root, blk)
        rc = c.last_receipt; tx = c.w3.eth.get_transaction(rc["transactionHash"])
        data = bytes(tx["input"]); a = c.ann(i); now = c.w3.eth.get_block(rc["blockNumber"])["timestamp"]
        rows.append(dict(decoy=decoy, sender=tx["from"], target=tx["to"], value=tx["value"], selector=data[:4].hex(),
                         calldata_len=len(data), calldata_zero_bytes=data.count(0), gas_used=rc["gasUsed"],
                         n_logs=len(rc["logs"]), topics="|".join(l["topics"][0].hex() for l in rc["logs"]),
                         log_data_len=sum(len(bytes(l["data"])) for l in rc["logs"]),
                         state=a["state"], window=a["respondBy"] - now, l2_block=blk))
        c.tx(getattr(c.manager.functions, "flag" if decoy else "attest")(i), v)
        if decoy:
            c.declare(i)                                       # the real root for this block follows
        else:
            g = c.launch(i); blk += 1
    c.stop()
    D = [r for r in rows if r["decoy"]]; R = [r for r in rows if not r["decoy"]]
    out = {"n": N, "decoys": len(D), "real": len(R), "categorical": {}, "numeric": {}}
    for f in ("sender", "target", "value", "selector", "calldata_len", "n_logs", "topics", "log_data_len", "state", "window"):
        sd, sr = sorted({str(r[f]) for r in D}), sorted({str(r[f]) for r in R})
        out["categorical"][f] = {"decoy_values": len(sd), "real_values": len(sr), "same": sd == sr}
    for f in ("gas_used", "calldata_zero_bytes"):
        d, p = ks([r[f] for r in D], [r[f] for r in R])
        out["numeric"][f] = {"mean_decoy": sum(r[f] for r in D) / len(D), "mean_real": sum(r[f] for r in R) / len(R),
                             "min": min(r[f] for r in rows), "max": max(r[f] for r in rows), "ks": d, "p": p}
    # gas given the previous kind: the call after a decoy repeats a block number
    prev_d = [rows[k]["gas_used"] for k in range(1, N) if rows[k - 1]["decoy"]]; prev_r = [rows[k]["gas_used"] for k in range(1, N) if not rows[k - 1]["decoy"]]
    d, p = ks(prev_d, prev_r); out["numeric"]["gas_used_by_previous_kind"] = {"mean_after_decoy": sum(prev_d) / len(prev_d), "mean_after_real": sum(prev_r) / len(prev_r), "ks": d, "p": p}
    json.dump(out, open("results/observables.json", "w"), indent=1)
    with open("results/observables.md", "w") as f:
        f.write(f"{N} announcements, {len(D)} decoys, {len(R)} real roots\n\n| field | same for both kinds |\n|---|---|\n")
        for k, v in out["categorical"].items(): f.write(f"| {k} | {v['same']} ({v['decoy_values']} value(s)) |\n")
        f.write("\n| field | mean, decoy | mean, real | KS | p |\n|---|---|---|---|---|\n")
        for k in ("gas_used", "calldata_zero_bytes"):
            v = out["numeric"][k]; f.write(f"| {k} | {v['mean_decoy']:.1f} | {v['mean_real']:.1f} | {v['ks']:.3f} | {v['p']:.2f} |\n")
        v = out["numeric"]["gas_used_by_previous_kind"]
        f.write(f"| gas_used, split by the kind of the previous announcement | {v['mean_after_decoy']:.1f} | {v['mean_after_real']:.1f} | {v['ks']:.3f} | {v['p']:.2f} |\n")
    print(open("results/observables.md").read())


if __name__ == "__main__":
    main()
