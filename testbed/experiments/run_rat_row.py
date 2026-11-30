"""Fills the RAT row of the mechanism x strategy matrix by measurement.

For each strategy: assign it to one validator, force that validator to be targeted on
`trials` epochs (mix of honest and fraud epochs), record outcome distribution, stake
delta, and gas. Also sweeps S2 staleness to produce the cache-survival curve.

Output: results/rat_row.json + results/rat_row.md
"""
import sys, os, json, collections
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import warnings; warnings.filterwarnings("ignore")
from sim.harness import Testbed
from sim.state import Chain
from sim.strategies import S0, S1, S2, S3, S4, HONEST, Strategy

ETH = 10**18
N, BOND, SD = 5, ETH, ETH // 2
TRIALS = int(os.environ.get("TRIALS", 30))
FRAUD_EVERY = 3


def run_strategy(strat: Strategy, trials: int, churn=0.05, size=500, seed=11):
    tb = Testbed(n_validators=N, stake_wei=100 * ETH, mechanism="rat", M=1, bond=BOND, sD=SD)
    chain = Chain(size=size, churn=churn, seed=seed)
    tb.strategy[tb.validators[1]] = strat
    # warm-up so that cached strategies have something to be stale against
    for _ in range(max(1, strat.lag)):
        chain.advance()
    outs = collections.Counter(); outs_fraud = collections.Counter(); outs_honest = collections.Counter()
    deltas = []
    for t in range(trials):
        fraud = (t % FRAUD_EVERY == FRAUD_EVERY - 1)
        e = chain.advance(fraud=fraud)
        idx, trig, cid, root = tb.commit(chain, e, force_target=1)
        assert trig
        rec = tb.run_challenge(chain, e, cid)
        outs[rec["outcome"]] += 1
        (outs_fraud if fraud else outs_honest)[rec["outcome"]] += 1
        deltas.append(rec["stake_delta"])
    return {
        "strategy": strat.name, "trials": trials,
        "outcomes": dict(outs), "honest_epochs": dict(outs_honest), "fraud_epochs": dict(outs_fraud),
        "mean_stake_delta_eth": sum(deltas) / len(deltas) / ETH,
        "gas": tb.meter.gas_summary(),
    }


def classify(r):
    """Matrix cell from measured outcomes: caught (●) if penalized in >=90% of trials,
    miss (○) if penalized in <=10%, partial (◐) otherwise."""
    pen = sum(v for k, v in r["outcomes"].items() if k in ("timeout", "slashed"))
    frac = pen / r["trials"]
    return ("●" if frac >= 0.9 else "○" if frac <= 0.1 else "◐"), frac


def main():
    os.makedirs("results", exist_ok=True)
    strategies = [HONEST, S0, S1, S2(5), S2(20), S3, S4]
    rows = []
    for s in strategies:
        print(f"running {s.name} ...", flush=True)
        r = run_strategy(s, TRIALS)
        cell, frac = classify(r)
        r["cell"], r["penalized_frac"] = cell, frac
        rows.append(r)
        print(f"  {s.name}: {r['outcomes']}  -> {cell} ({frac:.0%} penalized)")

    # staleness sweep for the cache-survival curve
    sweep = []
    for lag in (1, 2, 5, 10, 20, 40):
        r = run_strategy(S2(lag), max(10, TRIALS // 2))
        pen = sum(v for k, v in r["outcomes"].items() if k == "slashed") / r["trials"]
        sweep.append({"lag": lag, "slashed_frac": pen, "outcomes": r["outcomes"]})
        print(f"  S2 lag={lag}: slashed {pen:.0%}")

    gas = rows[0]["gas"]
    json.dump({"rows": rows, "stale_sweep": sweep, "params": {"N": N, "bond_eth": 1, "sD_eth": 0.5, "trials": TRIALS,
               "fraud_every": FRAUD_EVERY, "state_size": 500, "churn": 0.05}}, open("results/rat_row.json", "w"), indent=1)

    with open("results/rat_row.md", "w") as f:
        f.write("# RAT row — measured (in-process EVM, SortedMerkle state model)\n\n")
        f.write(f"N={N}, bond=1 ETH, s_D=0.5 ETH, trials={TRIALS}/strategy, fraud every {FRAUD_EVERY}rd epoch, state 500 keys, churn 5%/epoch\n\n")
        f.write("| strategy | cell | penalized | outcomes (all) | honest epochs | fraud epochs | mean Δstake (ETH) |\n|---|---|---|---|---|---|---|\n")
        for r in rows:
            f.write(f"| {r['strategy']} | {r['cell']} | {r['penalized_frac']:.0%} | {r['outcomes']} | {r['honest_epochs']} | {r['fraud_epochs']} | {r['mean_stake_delta_eth']:+.2f} |\n")
        f.write("\n## S2 staleness sweep (slashed fraction vs lag)\n\n| lag (epochs) | slashed |\n|---|---|\n")
        for s in sweep: f.write(f"| {s['lag']} | {s['slashed_frac']:.0%} |\n")
        f.write("\n## Gas (honest run)\n\n| call | n | mean | min | max |\n|---|---|---|---|---|\n")
        for k, v in gas.items(): f.write(f"| {k} | {v['n']} | {v['mean']:,} | {v['min']:,} | {v['max']:,} |\n")
        # dispute gas appears in the stale runs
        dg = {}
        for r in rows:
            for k, v in r["gas"].items():
                if k.startswith("dispute"): dg[k] = v
        if dg:
            f.write("\n## Gas (dispute paths)\n\n| call | n | mean | min | max |\n|---|---|---|---|---|\n")
            for k, v in dg.items(): f.write(f"| {k} | {v['n']} | {v['mean']:,} | {v['min']:,} | {v['max']:,} |\n")
    print("wrote results/rat_row.{json,md}")


if __name__ == "__main__":
    main()
