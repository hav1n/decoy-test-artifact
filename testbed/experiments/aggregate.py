"""Aggregates results/seeds/*.json into results/matrix_seeds.md and results/matrix_seeds.json."""
import json, glob, collections, os
J = [json.load(open(p)) for p in sorted(glob.glob("results/seeds/*.json"))]
cells = collections.defaultdict(list)
for r in J:
    if r["job"].startswith("sybil"): continue
    key = r["job"].rsplit("_", 1)[0]
    cells[key].append(r)
sym = lambda f: "●" if f >= 0.9 else "○" if f <= 0.1 else "◐"
out = {}; lines = ["| cell | seeds | mean | min | max | symbol (per seed) | detail |", "|---|---|---|---|---|---|---|"]
for key, rs in sorted(cells.items()):
    fr = [r["penalized_frac"] for r in rs]
    d = {"n": len(rs), "mean": sum(fr) / len(fr), "min": min(fr), "max": max(fr), "symbols": "".join(sym(f) for f in fr)}
    if rs[0]["mechanism"] == "pod":
        tot = collections.Counter()
        for r in rs:
            for k in ("claims", "slashed", "rewarded", "claims_honest", "slashed_honest", "claims_fraud", "slashed_fraud"): tot[k] += r.get(k, 0)
        d["pooled"] = dict(tot)
        d["pooled_frac"] = tot["slashed"] / tot["claims"] if tot["claims"] else None
        det = f"claims {tot['claims']}, slashed {tot['slashed']}, rewarded {tot['rewarded']}, H {tot['slashed_honest']}/{tot['claims_honest']}, F {tot['slashed_fraud']}/{tot['claims_fraud']}"
    else:
        bk = collections.defaultdict(collections.Counter)
        for r in rs:
            for k, v in r["by_kind"].items(): bk[k].update(v)
        d["by_kind"] = {k: dict(v) for k, v in bk.items()}
        det = "; ".join(f"{k}: {dict(v)}" for k, v in bk.items())
    out[key] = d
    lines.append(f"| {key} | {d['n']} | {d['mean']:.0%} | {d['min']:.0%} | {d['max']:.0%} | {d['symbols']} | {det} |")
syb = collections.defaultdict(list)
for r in J:
    if r["job"].startswith("sybil"): syb[(r["identities"], r["split"])].append(r)
if syb:
    lines += ["", "| identities | split | seeds | wins | income/epoch | ratio |", "|---|---|---|---|---|---|"]
    b = None
    for k in [(1, True), (2, True), (4, True), (2, False), (4, False)]:
        if k not in syb: continue
        inc = sum(r["income_eth"] for r in syb[k]) / sum(r["epochs"] for r in syb[k])
        if b is None: b = inc
        out[f"sybil_{k[0]}_{'split' if k[1] else 'full'}"] = {"income": inc, "ratio": inc / b, "n": len(syb[k]), "per_seed": [r["income_per_epoch"] for r in syb[k]]}
        lines.append(f"| {k[0]} | {k[1]} | {len(syb[k])} | {round(inc*sum(r['epochs'] for r in syb[k])/0.1)} | {inc:.4f} | {inc/b:.2f} |")
open("results/matrix_seeds.md", "w").write("\n".join(lines) + "\n"); json.dump(out, open("results/matrix_seeds.json", "w"), indent=1)
print("\n".join(lines))
