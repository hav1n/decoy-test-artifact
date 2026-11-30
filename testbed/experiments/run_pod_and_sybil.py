"""Strengthened measurements.

(1) PoD-like rows with per-claim accounting: every claim of the measured validator is counted,
    whether or not it was the first; the cell is slashed claims / claims.
(2) Sybil at the operator level for PoD-like: one operator, one execution, n identities.
    (a) fixed stake split across n identities, (b) n identities each with full stake.
    Reported: operator reward per epoch, relative to n = 1.
(3) Sybil for the sampling mechanisms: an operator with two identities that share one state.
    Reported: penalties (expected none) and how often the operator is selected when its stake is split.

Writes results/pod_rows.json, results/sybil.json, results/strengthened.md
"""
import sys, os, json, collections
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import warnings; warnings.filterwarnings("ignore")
from eth_hash.auto import keccak
from sim.harness import Testbed, ETH
from sim.state import Chain
from sim.strategies import S0, S1, S2, S3, S4, S7, HONEST, Strategy

TRIALS = int(os.environ.get("TRIALS", 100))
SYB_T = int(os.environ.get("SYB_T", 300))
MIX = ["honest", "honest", "fraud", "honest", "honest"]


def cell(frac): return "●" if frac >= 0.9 else "○" if frac <= 0.1 else "◐"


def pod_row(strat, trials, pos=3, seed=17):
    tb = Testbed(n_validators=5, stake_wei=10 * ETH, mechanism="pod", theta=0.9)
    chain = Chain(size=400, churn=0.05, seed=seed)
    for _ in range(max(1, strat.lag)): chain.advance()
    v = tb.validators[pos]; tb.strategy[v] = strat
    c = collections.Counter()
    for t in range(trials):
        kind = MIX[t % len(MIX)]
        e = chain.advance(fraud=(kind == "fraud"))
        idx, trig, cid, root = tb.commit(chain, e)
        pv = tb.run_challenge(chain, e, cid)["per_validator"][v]
        c["evaluated"] += pv["evaluated"]; c["claims"] += pv["claimed"]; c["slashed"] += pv["slashed"]; c["rewarded"] += pv["rewarded"]
        c[f"claims_{kind}"] += pv["claimed"]; c[f"slashed_{kind}"] += pv["slashed"]
    frac = (c["slashed"] / c["claims"]) if c["claims"] else (1.0 if not c["evaluated"] else 0.0)
    return {"strategy": strat.name, "trials": trials, **dict(c), "penalized_frac": frac, "cell": cell(frac), "gas": tb.meter.gas_summary()}


def pod_sybil(n_ids, split, T, seed=23, rule=1):
    """Operator X holds n_ids identities; four other honest operators hold 10 ETH each."""
    unit = 10 * ETH
    x_stakes = [unit // n_ids] * n_ids if split else [unit] * n_ids
    stakes = x_stakes + [unit] * 4
    tb = Testbed(n_validators=len(stakes), stake_wei=unit, mechanism="pod", theta=0.9, stakes=stakes, rule=rule)
    chain = Chain(size=200, churn=0.05, seed=seed)
    xs = tb.validators[:n_ids]
    start = sum(tb.stake(v) for v in xs)
    claims = 0
    for t in range(T):
        e = chain.advance()
        idx, trig, cid, root = tb.commit(chain, e)
        rec = tb.run_challenge(chain, e, cid)
        claims += sum(rec["per_validator"][v]["claimed"] for v in xs)
    income = (sum(tb.stake(v) for v in xs) - start) / ETH
    return {"identities": n_ids, "split": split, "operator_stake_eth": sum(x_stakes) / ETH, "epochs": T, "executions": T,
            "claims": claims, "income_eth": income, "income_per_epoch": income / T}


def sampling_sybil(mech, T):
    """Operator X = validators[0], validators[1] with 5 ETH each (one state, one execution); three others with 10 ETH."""
    stakes = [5 * ETH, 5 * ETH, 10 * ETH, 10 * ETH, 10 * ETH]
    tb = Testbed(n_validators=5, stake_wei=10 * ETH, mechanism=mech, M=1, bond=ETH, stakes=stakes)
    chain = Chain(size=200, churn=0.05, seed=29)
    xs = set(tb.validators[:2])
    sel = 0; pen = 0
    for t in range(T):
        e = chain.advance()
        tb._tx(tb.rnd.functions.set(tb.next_index(), keccak(t.to_bytes(32, "big"))), tb.deployer)
        idx, trig, cid, root = tb.commit(chain, e)
        rec = tb.run_challenge(chain, e, cid)
        if rec["validator"] in xs:
            sel += 1; pen += rec["outcome"] in ("timeout", "slashed", "seized")
    return {"mechanism": mech, "epochs": T, "operator_selected": sel, "share": sel / T, "penalized": pen,
            "stake_share": 0.25, "identity_share": 0.4}


def main():  # single-seed run
    pass

def _main_single():
    os.makedirs("results", exist_ok=True)
    rows = []
    for s in [HONEST, S0, S1, S2(10), S3, S4, S7]:
        r = pod_row(s, TRIALS); rows.append(r)
        print(f"pod {s.name:18s} {r['cell']} claims={r.get('claims',0)} slashed={r.get('slashed',0)} rewarded={r.get('rewarded',0)} "
              f"honest {r.get('slashed_honest',0)}/{r.get('claims_honest',0)} fraud {r.get('slashed_fraud',0)}/{r.get('claims_fraud',0)}", flush=True)
    json.dump(rows, open("results/pod_rows.json", "w"), indent=1)

    syb = []
    for n, split in [(1, True), (2, True), (4, True), (2, False), (4, False)]:
        r = pod_sybil(n, split, SYB_T); syb.append(r)
        print(f"pod sybil n={n} split={split} stake={r['operator_stake_eth']} income/epoch={r['income_per_epoch']:.4f} claims={r['claims']}", flush=True)
    samp = []
    for m in ("rat", "kbrat", "decoy"):
        r = sampling_sybil(m, SYB_T); samp.append(r)
        print(f"{m} sybil selected {r['operator_selected']}/{r['epochs']} = {r['share']:.2f}, penalized {r['penalized']}", flush=True)
    json.dump({"pod": syb, "sampling": samp}, open("results/sybil.json", "w"), indent=1)

    base = syb[0]["income_per_epoch"]
    with open("results/strengthened.md", "w") as f:
        f.write(f"# Strengthened measurements\n\n## PoD-like rows, per-claim accounting ({TRIALS} epochs, 20% fraud)\n\n")
        f.write("| strategy | cell | claims | slashed | rewarded | honest epochs slashed/claims | fraud epochs slashed/claims |\n|---|---|---|---|---|---|---|\n")
        for r in rows:
            f.write(f"| {r['strategy']} | {r['cell']} {r['penalized_frac']:.0%} | {r.get('claims',0)} | {r.get('slashed',0)} | {r.get('rewarded',0)} | "
                    f"{r.get('slashed_honest',0)}/{r.get('claims_honest',0)} | {r.get('slashed_fraud',0)}/{r.get('claims_fraud',0)} |\n")
        f.write(f"\n## Sybil, operator level, PoD-like ({SYB_T} honest epochs, one execution per epoch)\n\n")
        f.write("| identities | stake of operator (ETH) | claims | income per epoch (ETH) | relative to one identity |\n|---|---|---|---|---|\n")
        for r in syb:
            f.write(f"| {r['identities']} ({'split' if r['split'] else 'full stake each'}) | {r['operator_stake_eth']:.0f} | {r['claims']} | {r['income_per_epoch']:.4f} | {r['income_per_epoch']/base:.2f} |\n")
        f.write(f"\n## Sybil, sampling mechanisms ({SYB_T} epochs; operator splits 10 ETH into two identities; stake share 25%, identity share 40%)\n\n")
        f.write("| mechanism | times operator selected | share | penalized |\n|---|---|---|---|\n")
        for r in samp:
            f.write(f"| {r['mechanism']} | {r['operator_selected']} | {r['share']:.0%} | {r['penalized']} |\n")
    print(open("results/strengthened.md").read())


if __name__ == "__main__":
    _main_single()
