"""Summarises run_log.jsonl and gas_log.json. Usage: python3 -m kit.report config.json"""
import sys, json, os, collections
from .common import load_config

OUT = {0: "passed", 1: "timeout", 2: "slashed", 5: "released"}

def main(path):
    d = os.path.dirname(os.path.abspath(path)); cfg = load_config(path)
    rows = [json.loads(l) for l in open(os.path.join(d, "run_log.jsonl"))]
    strat = dict(zip(cfg["deployment"]["validators"], cfg.get("strategies", [])))
    tab = collections.defaultdict(collections.Counter)
    for r in rows:
        if r.get("did") == "settled":
            tab[(strat.get(r["validator"], "?"), "decoy" if r["decoy"] else "not a decoy")][OUT.get(r["outcome"], r["outcome"])] += 1
    print("| strategy | proposal | outcomes |\n|---|---|---|")
    for (s, kind), c in sorted(tab.items()): print(f"| {s} | {kind} | {dict(c)} |")
    did = collections.Counter(r.get("did", "error") for r in rows)
    print("\nevents:", dict(did)); errs = [r for r in rows if "error" in r]
    if errs: print("errors:", len(errs), "first:", errs[0])
    gp = os.path.join(d, "gas_log.json")
    if os.path.exists(gp):
        g = collections.defaultdict(list)
        for x in json.load(open(gp)): g[x["label"]].append(x["gas"])
        print("\n| call | n | mean gas |\n|---|---|---|")
        for k, v in sorted(g.items()): print(f"| {k} | {len(v)} | {sum(v) // len(v)} |")

if __name__ == "__main__": main(sys.argv[1])
