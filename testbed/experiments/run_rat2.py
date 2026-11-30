"""RAT with the response of the public description (contracts/RAT2.sol): every strategy over five seeds, and gas.
Usage: run_rat2.py <shard> <nshards>   (cells, one json per job in results/seeds_rat2/)
       run_rat2.py costs               (results/costs_rat2.json)
       run_rat2.py aggregate           (results/rat2_row.json, results/rat2_row.md)"""
import sys, os, json, glob, collections
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..")); sys.path.insert(0, os.path.dirname(__file__))
import warnings; warnings.filterwarnings("ignore")
from sim.harness import Testbed, ETH
from sim.state import Chain
from sim.strategies import S0, S1, S2, S3, S4, S7, S9, HONEST
from run_matrix import run_sampling

SEEDS = [17, 101, 202, 303, 404]
STRATS = [HONEST, S0, S1, S2(10), S3, S4, S7, S9]
USD = 3691.0 * 1.855e-9; EP = 720; PI_A = 0.01; N = 10
ZERO = "0x" + "00" * 20


def cells(shard, n):
    os.makedirs("results/seeds_rat2", exist_ok=True)
    jobs = [(s, seed) for seed in SEEDS for s in STRATS]
    for k, (s, seed) in enumerate(jobs):
        if k % n != shard: continue
        path = f"results/seeds_rat2/rat2_{s.name}_{seed}.json"
        if os.path.exists(path): continue
        r = run_sampling("rat2", s, 100, seed=seed); r["seed"] = seed
        json.dump(r, open(path, "w")); print(s.name, seed, r["penalized_frac"], r["by_kind"], flush=True)


def costs():
    mean = lambda tb: {k: v["mean"] for k, v in tb.meter.gas_summary().items()}
    tb = Testbed(n_validators=N, stake_wei=10 * ETH, mechanism="rat2", M=1)
    tb._tx(tb.hub.functions.setHook(ZERO), tb.deployer)
    chain = Chain(size=400, churn=0.05, seed=7)
    for _ in range(12):
        e = chain.advance(); tb.commit(chain, e)
    base = mean(tb)["commit"]
    tb = Testbed(n_validators=N, stake_wei=10 * ETH, mechanism="rat2", M=100)
    chain = Chain(size=400, churn=0.05, seed=7)
    for _ in range(12):
        e = chain.advance(); idx, trig, cid, root = tb.commit(chain, e, trigger=False, M=100); assert not trig
    un = mean(tb)["commit"]
    tb = Testbed(n_validators=N, stake_wei=10 * ETH, mechanism="rat2", M=1)
    chain = Chain(size=400, churn=0.05, seed=7)
    for t in range(30):
        e = chain.advance(); idx, trig, cid, root = tb.commit(chain, e, force_target=t % N)
        rec = tb.run_challenge(chain, e, cid); assert rec["outcome"] == "passed", rec
    t = mean(tb)
    month = EP * (un - base) + PI_A * EP * (t["commit"] - un + t["respond"] + t["settle"])
    out = {"base_commit": base, "untriggered_commit": un, "triggered": t, "hook_untriggered_gas": un - base,
           "gas_per_month": month, "usd_per_month": month * USD}
    json.dump(out, open("results/costs_rat2.json", "w"), indent=1); print(json.dumps(out, indent=1))


def aggregate():
    by = collections.defaultdict(list)
    for p in sorted(glob.glob("results/seeds_rat2/*.json")):
        r = json.load(open(p)); by[r["strategy"]].append(r)
    out = {}; lines = ["| strategy | seeds | mean | min | max | by kind |", "|---|---|---|---|---|---|"]
    for s, rs in by.items():
        fr = [r["penalized_frac"] for r in rs]; bk = collections.defaultdict(collections.Counter)
        for r in rs:
            for k, v in r["by_kind"].items(): bk[k].update(v)
        out[s] = {"n": len(rs), "mean": sum(fr) / len(fr), "min": min(fr), "max": max(fr), "by_kind": {k: dict(v) for k, v in bk.items()}}
        lines.append(f"| {s} | {len(rs)} | {out[s]['mean']:.0%} | {min(fr):.0%} | {max(fr):.0%} | {out[s]['by_kind']} |")
    json.dump(out, open("results/rat2_row.json", "w"), indent=1); open("results/rat2_row.md", "w").write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    if sys.argv[1] == "costs": costs()
    elif sys.argv[1] == "aggregate": aggregate()
    else: cells(int(sys.argv[1]), int(sys.argv[2]))
