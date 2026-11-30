"""Cost normalization and cost–assurance frontier.

Inputs: results/matrix.json (gas), bench-ipa/results_ipa.jsonl (prover time), paper-reported
figures for PoD (AFT'24) and ONTR (2026). Outputs results/costs.md + results/frontier.json.

All monthly figures use ONE set of constants (RAT paper: ETH $3,691, 1.855 gwei; 720 commitments/month)
and a second column at ONTR's assumptions where they differ. Everything is labeled measured / reported /
extrapolated.
"""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

ETH_USD = 3691.0
GWEI = 1.855
EPOCHS_PER_MONTH = 720                 # hourly commitments
PI_A = 0.01                            # RAT trigger probability
PI_D = 10 / EPOCHS_PER_MONTH           # decoys per month / epochs
N = 10
NODE_USD_MONTH = 600.0
UNTRIG = 7_500                         # untriggered hook: seed + mod (paper: +2.5% of factory create)


def usd(gas): return gas * GWEI * 1e-9 * ETH_USD


def main():
    M = json.load(open("results/matrix.json"))
    g = {m: M[f"{m}|honest"]["gas"] for m in ("rat", "kbrat", "pod", "decoy")}
    mean = lambda m, k: g[m][k]["mean"] if k in g[m] else 0

    rows = []
    # RAT: every commit pays the hook (untriggered path ~ small); triggered path adds respond+settle
    # measured commit gas is the TRIGGERED path (tests force triggers). Untriggered hook ≈ seed+mod ≈ 30K (paper: +2.5%).
    rat_month = usd(UNTRIG) * EPOCHS_PER_MONTH + PI_A * EPOCHS_PER_MONTH * usd(mean("rat", "commit") - UNTRIG + mean("rat", "respond") + mean("rat", "settle"))
    rows.append(("RAT", "L1 state possession", "none", rat_month, "measured gas, RAT constants", 0))
    kb_month = usd(UNTRIG) * EPOCHS_PER_MONTH + PI_A * EPOCHS_PER_MONTH * usd(mean("kbrat", "commit") - UNTRIG + mean("kbrat", "commit_answer") + mean("kbrat", "reveal") + mean("kbrat", "settle"))
    rows.append(("KB-RAT", "L1 state possession", "economic (bond seizure)", kb_month, "measured gas", 0))
    decoy_month = rat_month + PI_D * EPOCHS_PER_MONTH * usd(mean("decoy", "precommit") + mean("decoy", "reveal") + mean("decoy", "verdict") + mean("decoy", "settle") - mean("rat", "respond") - mean("rat", "settle"))
    rows.append(("Decoy (+RAT sampling)", "L4 detection behaviour", "none (combinable)", decoy_month, "measured gas; π_d=10/month", 0))
    # PoD-like: every commit, every validator evaluates off-chain; on-chain = hook + expected winners × claim + settle
    # expected claims per epoch with θ=0.9, N=10 equal: φ≈0.2 each → 2 claims; paper: bounty tx ≈380K gas
    pod_month = EPOCHS_PER_MONTH * usd(mean("pod", "commit") + 2 * mean("pod", "claim") + mean("pod", "settle"))
    rows.append(("PoD-like (testbed)", "L1 root (claims L3)", "economic (VRF key), collusion analysis", pod_month, "measured gas, θ=0.9, 2 claims/epoch", 0))
    pod_paper = EPOCHS_PER_MONTH * usd(380_000) * 2
    rows.append(("PoD (paper)", "L1 root (claims L3)", "economic", pod_paper, "reported 380K gas/bounty, 2 bounties/epoch, RAT constants", 0))
    # ONTR: reported d_a = $0.91/h per identity at N=2^20 (prover), ×10 identities ×720h; on-chain claims not included
    ontr_month = 0.91 * 24 * 30 * N
    rows.append(("ONTR (paper, prover only)", "L3 trace knowledge", "cryptographic (non-amortizable)", ontr_month, "reported d_a=$0.91/h/identity, N=2^20, 10 identities", 0))
    rows.append(("ONTR (paper, A=29 target)", "L3 trace knowledge", "cryptographic", 301_000.0, "reported, N=2^24, decreasing reward", 0))
    # validator-side cost (same for all: node $600/month) — attention-specific extra:
    ipa = [json.loads(l) for l in open("bench-ipa/results_ipa.jsonl")]
    per_elem = {r["log_n"]: r["t_single_s"] / r["n"] for r in ipa if r["identities"] == 1}
    t20 = per_elem[max(per_elem)] * 2**20
    rows.append(("TRACE/ONTR prover (our bench, extrapolated)", "L3", "cryptographic",
                 t20 / 3600 * 14400 * 0.0 , f"T(N) ≈ {per_elem[max(per_elem)]*1e6:.0f} µs/element on 2 cores → T(2^20) ≈ {t20:.0f} s/proof (reference impl, unoptimized)", 0))

    with open("results/costs.md", "w") as f:
        f.write(f"# Normalized on-chain cost (USD/month), N={N}, hourly commitments, ETH ${ETH_USD:.0f}, {GWEI} gwei\n\n")
        f.write("| mechanism | assures | non-transferability | USD/month | basis |\n|---|---|---|---|---|\n")
        for name, lvl, nt, cost, basis, _ in rows:
            f.write(f"| {name} | {lvl} | {nt} | {(f'{cost:,.0f}' if cost else '—')} | {basis} |\n")
        f.write("\n## IPA prover benchmark (bn254, Bulletproofs-style, 2 cores)\n\n| log N | T single (s) | 8 identities shared (s) | 8 identities key-bound (s) | ratio |\n|---|---|---|---|---|\n")
        for r in ipa:
            if r["identities"] == 8:
                f.write(f"| {r['log_n']} | {r['t_single_s']:.2f} | {r['t_shared_s']:.2f} | {r['t_bound_s']:.2f} | {r['amortization_ratio']:.1f}× |\n")
        f.write("\nKey-bound proving costs ≈ k× for k identities (no shared folding); with a common challenge the folding is shared and k identities cost ≈ 1×. This is the non-amortizability ONTR formalizes, measured.\n")
    frontier = [{"name": r[0], "level": r[1], "usd_month": r[3]} for r in rows if r[3] > 0]
    json.dump(frontier, open("results/frontier.json", "w"), indent=1)
    print(open("results/costs.md").read())


if __name__ == "__main__":
    main()
