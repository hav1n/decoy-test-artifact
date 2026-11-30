"""Dispute drill, alone and composed with KB-RAT, over five seeds. One json per job in results/seeds_drill/.
Usage: run_drill.py <shard> <nshards>     |     run_drill.py costs
"""
import sys, os, json, collections
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import warnings; warnings.filterwarnings("ignore")
from sim.harness import Testbed, ETH
from sim.state import Chain
from sim.strategies import S0, S1, S2, S3, S4, S5, S7, S8, HONEST

SEEDS = [17, 101, 202, 303, 404]
TRIALS = int(os.environ.get("TRIALS", 100))
MIX = ["honest", "honest", "fraud", "honest", "decoy"]
PEN = ("timeout", "slashed", "seized")
BASE = [HONEST, S0, S1, S2(10), S3, S4, S7]


def run(mech, strat, trials, seed, betray=True):
    tb = Testbed(n_validators=5, stake_wei=100 * ETH, mechanism=mech, M=1)
    tb.leader = tb.validators[4]; tb.leader_betrays = betray
    chain = Chain(size=400, churn=0.05, seed=seed)
    for _ in range(max(1, strat.lag)): chain.advance()
    if mech == "drill": tb.strategy[tb.validators[1]] = strat
    parts = ("kb", "drill") if mech == "combo" else ("drill",)
    by = {p: collections.defaultdict(collections.Counter) for p in parts}
    games = collections.Counter(); rounds = []
    for t in range(trials):
        kind = MIX[t % len(MIX)]
        e = chain.advance(fraud=(kind == "fraud"), decoy=(kind == "decoy"))
        idx, trig, cid, root = tb.commit(chain, e, force_target=1)
        if mech == "combo": rec = tb.mech.run_challenge(tb, chain, e, cid, strat=strat)
        else: rec = {"drill": tb.run_challenge(chain, e, cid)}
        for p in parts: by[p][kind][rec[p]["outcome"]] += 1
        if rec["drill"].get("game"): games[rec["drill"]["game"]] += 1; rounds.append(rec["drill"]["rounds"])
    d = by["drill"]["decoy"]; nd = sum(d.values())
    f_drill = sum(v for k, v in d.items() if k in PEN) / nd
    f_kb = None
    if mech == "combo":
        tot = collections.Counter()
        for k in by["kb"].values(): tot.update(k)
        f_kb = sum(v for k, v in tot.items() if k in PEN) / trials
    # false positives of the drill part outside decoy epochs
    return {"mechanism": mech, "strategy": strat.name, "trials": trials, "seed": seed, "betray": betray,
            "by": {p: {k: dict(v) for k, v in by[p].items()} for p in parts}, "frac_drill": f_drill, "frac_kb": f_kb,
            "penalized_frac": max(f_drill, f_kb or 0), "games": dict(games), "rounds": rounds, "gas": tb.meter.gas_summary()}


def jobs():
    out = []
    for seed in SEEDS:
        for s in BASE: out.append(("drill", s, seed, True))
        for s in BASE + [S5, S8]: out.append(("combo", s, seed, True))
        out.append(("combo", S4, seed, False))
    return out


def costs():
    """Gas at N = 10 and gas of the game against the length of the trace."""
    out = {}
    for mech in ("drill", "combo"):
        tb = Testbed(n_validators=10, stake_wei=10 * ETH, mechanism=mech, M=100)
        chain = Chain(size=400, churn=0.05, seed=7)
        for _ in range(12):
            e = chain.advance(); idx, trig, cid, root = tb.commit(chain, e, trigger=False, M=100); assert not trig
        out[f"{mech}_untriggered_commit"] = tb.meter.gas_summary()["commit"]["mean"]
        tb = Testbed(n_validators=10, stake_wei=10 * ETH, mechanism=mech, M=1)
        tb.leader = tb.validators[4]; tb.leader_betrays = False
        chain = Chain(size=400, churn=0.05, seed=7)
        for t in range(30):
            e = chain.advance(decoy=(t % 3 == 2))
            idx, trig, cid, root = tb.commit(chain, e, force_target=t % 10)
            rec = tb.mech.run_challenge(tb, chain, e, cid, strat=HONEST) if mech == "combo" else tb.run_challenge(chain, e, cid)
            assert rec["outcome"] == "passed", rec
        out[f"{mech}_triggered"] = {k: v["mean"] for k, v in tb.meter.gas_summary().items()}
        print(mech, out[f"{mech}_untriggered_commit"], out[f"{mech}_triggered"], flush=True)
    scale = {}
    for size in (50, 200, 800, 3200, 12800):
        tb = Testbed(n_validators=5, stake_wei=100 * ETH, mechanism="drill", M=1)
        chain = Chain(size=size, churn=0.05, seed=11); chain.advance()
        rs = []
        for t in range(6):
            e = chain.advance(decoy=True)
            idx, trig, cid, root = tb.commit(chain, e, force_target=1)
            rs.append(tb.run_challenge(chain, e, cid)["rounds"])
        g = {k: v["mean"] for k, v in tb.meter.gas_summary().items()}
        scale[size] = {"rounds": sum(rs) / len(rs), **{k: g[k] for k in ("defend", "bisect", "choose", "one_step", "verdict", "reveal", "precommit", "settle")}}
        scale[size]["game_total"] = g["defend"] + scale[size]["rounds"] * (g["bisect"] + g["choose"]) + g["one_step"]
        print(size, scale[size], flush=True)
    out["scale"] = scale
    json.dump(out, open("results/costs_drill.json", "w"), indent=1)


if __name__ == "__main__":
    if sys.argv[1] == "costs": costs(); sys.exit()
    shard, n = int(sys.argv[1]), int(sys.argv[2])
    os.makedirs("results/seeds_drill", exist_ok=True)
    for k, (mech, s, seed, betray) in enumerate(jobs()):
        if k % n != shard: continue
        name = f"{mech}_{s.name}{'' if betray else '_loyal'}_{seed}"
        path = f"results/seeds_drill/{name}.json"
        if os.path.exists(path): continue
        r = run(mech, s, TRIALS, seed, betray); r["job"] = name
        json.dump(r, open(path, "w"))
        print(name, r["frac_drill"], r["frac_kb"], r["games"], flush=True)
