"""Fills the mechanism x strategy matrix by measurement for RAT, KB-RAT, PoD-like, Decoy.

For each (mechanism, strategy): one validator runs the strategy and is targeted (individual-sampling
mechanisms) or simply participates (PoD, all-validator) over `trials` epochs mixing honest / fraud /
decoy epochs. Cell = ● if the strategy is penalized (or, for PoD, earns no reward / is slashed) in
>= 90% of the epochs where it mattered, ○ if <= 10%, ◐ otherwise. Also records gas and stake deltas.

Writes results/matrix.json and results/matrix.md.
"""
import sys, os, json, collections
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import warnings; warnings.filterwarnings("ignore")
from sim.harness import Testbed, ETH
from sim.state import Chain
from sim.strategies import S0, S1, S2, S3, S4, S5, S7, S8, HONEST, Strategy

TRIALS = int(os.environ.get("TRIALS", 24))
N = 5
STRATS = [HONEST, S0, S1, S2(10), S3, S4, S5, S7, S8]
MIX = ["honest", "honest", "fraud", "honest", "decoy"]   # epoch kinds cycle (decoy only used by Decoy)


def cell(frac):
    return "●" if frac >= 0.9 else "○" if frac <= 0.1 else "◐"


def run_sampling(mech, strat, trials, seed=17, betray=True):
    tb = Testbed(n_validators=N, stake_wei=100 * ETH, mechanism=mech, M=1)
    if mech == "kbrat":
        tb.leader = tb.validators[4]; tb.leader_betrays = betray
    chain = Chain(size=400, churn=0.05, seed=seed)
    for _ in range(max(1, strat.lag)): chain.advance()
    vidx = 1
    tb.strategy[tb.validators[vidx]] = strat
    outs = collections.Counter(); by_kind = collections.defaultdict(collections.Counter); deltas = []
    for t in range(trials):
        kind = MIX[t % len(MIX)]
        if mech != "decoy" and kind == "decoy": kind = "honest"
        e = chain.advance(fraud=(kind == "fraud"), decoy=(kind == "decoy"))
        idx, trig, cid, root = tb.commit(chain, e, force_target=vidx)
        if mech == "kbrat":   # stake-weighted: retarget if needed by re-forcing until validator 1 chosen
            tv = tb.contract.functions.get(cid).call()[3]
            if tv != tb.validators[vidx]:
                tb.strategy[tv] = strat   # measure the strategy on whoever was selected
        rec = tb.run_challenge(chain, e, cid)
        if mech == "kbrat" and tv != tb.validators[vidx]:
            tb.strategy[tv] = HONEST
        outs[rec["outcome"]] += 1; by_kind[kind][rec["outcome"]] += 1; deltas.append(rec["stake_delta"])
    pen = sum(v for k, v in outs.items() if k in ("timeout", "slashed", "seized"))
    frac = pen / trials
    if mech == "decoy":
        # deterrence is exercised only in decoy epochs: report the conditional catch rate
        d = by_kind.get("decoy", {})
        nd = sum(d.values())
        frac = (sum(v for k, v in d.items() if k in ("timeout", "slashed")) / nd) if nd else frac
    return {"mechanism": mech, "strategy": strat.name, "trials": trials, "outcomes": dict(outs),
            "by_kind": {k: dict(v) for k, v in by_kind.items()}, "penalized_frac": frac, "raw_penalized_frac": pen / trials,
            "mean_stake_delta_eth": sum(deltas) / trials / ETH, "gas": tb.meter.gas_summary(),
            "exposed_frac": sum(1 for r in tb.meter.outcomes if r.get("exposed")) / trials}


def run_pod(strat, trials):
    tb = Testbed(n_validators=N, stake_wei=10 * ETH, mechanism="pod", theta=0.9)
    chain = Chain(size=400, churn=0.05, seed=17)
    for _ in range(max(1, strat.lag)): chain.advance()
    v = tb.validators[1]; tb.strategy[v] = strat
    if strat.name == "S6_sybil":
        tb.strategy[tb.validators[2]] = Strategy("S6_sybil", "local_exec", disputes=False); tb.owner_of[tb.validators[2]] = v
    wins = 0; slashed = 0; rewarded = 0; evaluated = 0; alarms = 0; fraud_wins = 0; fraud_slashed = 0
    for t in range(trials):
        kind = MIX[t % len(MIX)]
        if kind == "decoy": kind = "honest"
        e = chain.advance(fraud=(kind == "fraud"))
        idx, trig, cid, root = tb.commit(chain, e)
        rec = tb.run_challenge(chain, e, cid)
        pv = rec["per_validator"][v]
        evaluated += pv["evaluated"]; wins += pv["won"]
        if rec["winner"] == v:
            if rec["outcome"] == "slashed": slashed += 1
            if rec["outcome"] == "rewarded": rewarded += 1
            if kind == "fraud":
                fraud_wins += 1; fraud_slashed += (rec["outcome"] == "slashed")
    # "penalized" for a reward mechanism: fraction of its wins that were slashed, plus never-evaluating counts as 0 reward
    frac = (slashed / wins) if wins else (1.0 if not evaluated else 0.0)
    return {"mechanism": "pod", "strategy": strat.name, "trials": trials, "evaluated": evaluated, "wins": wins,
            "rewarded": rewarded, "slashed": slashed, "fraud_wins": fraud_wins, "fraud_slashed": fraud_slashed,
            "penalized_frac": frac, "gas": tb.meter.gas_summary()}


def main():
    os.makedirs("results", exist_ok=True)
    results = {}
    for mech in ("rat", "kbrat", "decoy"):
        for s in STRATS:
            if mech != "kbrat" and s.name in ("S5_delegate", "S8_collude"):
                # RAT/Decoy have no key binding: delegation == outsourcing (same answer), mark as S4
                r = dict(run_sampling(mech, S4, TRIALS)); r["strategy"] = s.name; r["note"] = "no key binding: identical to S4"
            else:
                r = run_sampling(mech, s, TRIALS)
            r["cell"] = cell(r["penalized_frac"])
            results[(mech, s.name)] = r
            print(f"{mech:6s} {s.name:18s} {r['cell']} {r['penalized_frac']:.0%} {r['outcomes']}", flush=True)
    for s in [HONEST, S0, S1, S2(10), S3, S4, Strategy("S6_sybil", "local_exec", disputes=False), S7]:
        r = run_pod(s, TRIALS)
        r["cell"] = cell(r["penalized_frac"])
        results[("pod", s.name)] = r
        print(f"pod    {s.name:18s} {r['cell']} eval={r['evaluated']} wins={r['wins']} rewarded={r['rewarded']} slashed={r['slashed']} (fraud wins {r['fraud_wins']}, slashed {r['fraud_slashed']})", flush=True)

    json.dump({"|".join(k): v for k, v in results.items()}, open("results/matrix.json", "w"), indent=1)
    mechs = ["rat", "kbrat", "pod", "decoy"]
    names = {"rat": "RAT", "kbrat": "KB-RAT", "pod": "PoD-like", "decoy": "Decoy"}
    cols = [s.name for s in STRATS] + ["S6_sybil"]
    with open("results/matrix.md", "w") as f:
        f.write(f"# Mechanism × strategy matrix — measured (trials={TRIALS}, N={N})\n\n")
        f.write("● caught (≥90% penalized) · ◐ partial · ○ missed (≤10%) · — not run\n\n")
        f.write("RAT/KB-RAT: fraction of targeted epochs penalized. Decoy: fraction of DECOY epochs penalized "
                "(per-epoch deterrence = that × π_d). PoD-like: fraction of lottery wins slashed (0 evaluations = ●).\n\n")
        f.write("| | " + " | ".join(c.replace("_", " ") for c in cols) + " |\n|---|" + "---|" * len(cols) + "\n")
        for m in mechs:
            row = []
            for c in cols:
                r = results.get((m, c))
                row.append(f"{r['cell']} {r['penalized_frac']:.0%}" if r else "—")
            f.write(f"| **{names[m]}** | " + " | ".join(row) + " |\n")
        f.write("\n## Notes per cell\n\n")
        for (m, c), r in results.items():
            extra = ""
            if "by_kind" in r: extra = f" by epoch kind: {r['by_kind']}"
            if m == "pod": extra = f" evaluated={r['evaluated']} wins={r['wins']} rewarded={r['rewarded']} slashed={r['slashed']} fraud-epoch wins={r['fraud_wins']} of which slashed={r['fraud_slashed']}"
            if r.get("exposed_frac"): extra += f" exposed={r['exposed_frac']:.0%}"
            if r.get("note"): extra += f" ({r['note']})"
            f.write(f"- {names[m]} × {c}: {r['cell']}{extra}\n")
        f.write("\n## Gas by mechanism (honest run, mean)\n\n| mechanism | call | mean gas |\n|---|---|---|\n")
        for m in mechs:
            r = results[(m, "honest")]
            for k, v in r["gas"].items(): f.write(f"| {names[m]} | {k} | {v['mean']:,} |\n")
    print("wrote results/matrix.{json,md}")


if __name__ == "__main__":
    main()
