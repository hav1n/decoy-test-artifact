"""Incentive model of the decoy test (verdict before the game) on the OP Stack, and its parameters.

N validators, P real proposals per month, and D decoys. The draw of a proposal is fixed before the proposer chooses
its root, so a decoy is posted only when a validator is sampled. A share qr of the real proposals is sampled.
A sampled validator answers before any game exists, so it cannot see what others think of the root.
  verify           runs a node (cost c per month), attests valid roots, flags invalid ones
  attest blindly   says valid always (S1, S3, S9, and a follower, which finds nothing to follow)
  flag blindly     says invalid always (S2)
A wrong verdict costs the bond B. Flagging a decoy pays the reward R. All money in USD per month unless stated.
Writes results/reward_model.json, results/reward_model.md and results/fig_reward.png
"""
import json, math, random, os
G = json.load(open(os.path.join(os.path.dirname(__file__), "..", "results", "gas.json")))

ETH_USD, GWEI = 3691.0, 1.855
RHO = ETH_USD * GWEI * 1e-9            # USD per gas
P = 720                                # proposals per month (hourly)
T_OPEN = 3.5 / 30                      # months for which the bond of a sampled validator stays locked (clock of the game)

o_u = G["propose_not_sampled"] - G["factory_create"]                     # proposer, proposal that samples nobody
o_s = G["propose_sampled_and_launch_previous"] - G["factory_create"]     # proposer, sampled proposal, steady state
o_c = G["collect_root_bond"] - G["claim_root_bond_direct"]               # proposer, root bond back through the manager
g_att = G["attest"] + G["settle"]                                        # validator: valid, and the settlement after the game
g_flag = G["flag"]                                                       # validator: invalid on a decoy, settled by the declaration
g_decoy = G["propose_sampled"] + G["declare_decoy_flagged"]              # proposer, per decoy that is flagged
g_decoy_missed = G["propose_sampled"] + G["declare_decoy_attested"] + G["close_decoy"]
g_real = G["factory_create"] + G["claim_root_bond_direct"]               # what a real proposal costs without the test


def payoffs(N, qr, D, B, R, c):
    """Expected payoff per month of one validator. qr is the share of real proposals that sample a validator.
    The draw of a proposal is fixed before the proposer chooses its root, so every one of the D decoys is tested."""
    sr = qr / N
    return {"verify": -c - sr * P * g_att * RHO + (D / N) * (R - g_flag * RHO),
            "attest blindly": -sr * P * g_att * RHO - (D / N) * (B + G["attest"] * RHO),
            "flag blindly": -sr * P * (B + (g_flag + G["settle"]) * RHO) + (D / N) * (R - g_flag * RHO),
            "silent": -(sr * P + D / N) * B}


def bond_min(N, D, R, c, margin=2.0):
    """Smallest bond at which verifying beats attesting blindly when verification costs margin * c."""
    return max(0.0, margin * c * N / D - R)


def poisson_quantile(mean, p=0.99):
    k, acc, term = 0, 0.0, math.exp(-mean)
    while True:
        acc += term
        if acc >= p: return k
        k += 1; term *= mean / k


def stake(N, qr, B):
    n_open = qr / N * P * T_OPEN               # a decoy is settled at once, a real proposal when its game resolves
    return {"open_tests_mean": n_open, "stake_mean": n_open * B, "stake_p99": max(1, poisson_quantile(n_open)) * B}


def monitoring(N, D, lam):
    mu = D / N
    return {"tests_per_validator_month": mu, "mean_delay_months": 1 / mu if mu else float("inf"),
            "unavailable": lam / (lam + mu) if mu else 1.0}


def costs(N, qr, D, R, caught=1.0):
    """Monthly gas beyond what the P real proposals cost without the test, and the transfers.
    A decoy is never a game, so it costs less than half of a proposal."""
    prop_gas = P * ((1 - qr) * o_u + qr * o_s + o_c) + D * (caught * g_decoy + (1 - caught) * g_decoy_missed)
    val_gas = qr * P * g_att + D * (caught * g_flag + (1 - caught) * G["attest"])
    transfers = D * caught * R
    return {"proposer_gas_usd": prop_gas * RHO, "validators_gas_usd": val_gas * RHO, "gas_total_usd": (prop_gas + val_gas) * RHO,
            "transfers_usd": transfers, "proposer_outlay_usd": prop_gas * RHO + transfers}


def skip_price(delta, B, R):
    """What a validator loses in expectation by answering one sampled root without checking it, compared with
    checking it: the best answer without knowledge is "valid" or "invalid", whichever loses less."""
    return min(delta * (B + R), (1 - delta) * B)


def best_delta(B, R):
    """Share of decoys among sampled roots at which skipping a check is most expensive."""
    return B / (2 * B + R)


def design(N, c, lam, target_delay, B_cap, paid, cover=2.0, qr=None):
    """Fewest decoys on a grid of 0.25 such that a silent failure is found within target_delay months on average and
    the bond stays below B_cap. The bond makes keeping the capability better than any answer without it at twice c.
    If `paid`, the reward covers c. Real proposals are sampled `cover` times as often as the largest share of decoys
    would require, unless qr is given."""
    for Di in range(1, 400):
        D = Di / 4
        if D / N < 1 / target_delay - 1e-12: continue
        R = c * N / D if paid else 0.0
        B = bond_min(N, D, R, c)
        if B > B_cap or B <= 0: continue
        q = qr if qr is not None else min(1.0, math.ceil(cover * D * (1 + R / B) / P * 1000) / 1000)
        pf = payoffs(N, q, D, B, R, c)
        assert pf["flag blindly"] < pf["attest blindly"] < pf["verify"] + c
        m = monitoring(N, D, lam); delta = D / (q * P + D)
        return {"qr": q, "draw_rate": (q * P + D) / (P + D), "D": D, "B_usd": B, "B_eth": B / ETH_USD, "R_usd": R, "R_eth": R / ETH_USD,
                "delta": delta, "delta_best": best_delta(B, R), "skip_price_usd": skip_price(delta, B, R),
                "sampled_roots_per_validator": (q * P + D) / N,
                **{kk: v / ETH_USD if kk.startswith("stake") else v for kk, v in stake(N, q, B).items()},
                **costs(N, q, D, R), **m, "all_failed_prob": m["unavailable"] ** N, "payoffs": pf}


def simulate_roots(delta, B, R, cv, roots=400000, seed=3):
    """Monte Carlo of the per-root game: payoff per sampled root of the validator models of the catalogue.
    A model is (probability of checking, probability of answering "invalid" when it did not check)."""
    rng = random.Random(seed)
    models = {"check every root": (1.0, 0.0), "always valid": (0.0, 0.0), "always invalid": (0.0, 1.0),
              "guess at the decoy share": (0.0, delta), "coin flip": (0.0, 0.5),
              "check half, else valid": (0.5, 0.0), "check 90%, else valid": (0.9, 0.0), "check half, else guess": (0.5, delta)}
    out = {}
    for name, (e, x) in models.items():
        tot = 0.0
        for _ in range(roots):
            decoy = rng.random() < delta
            if rng.random() < e: tot += -cv + (R if decoy else 0.0)
            else:
                flag = rng.random() < x
                if flag: tot += R if decoy else -B
                else: tot += -B if decoy else 0.0
        formula = e * (-cv + delta * R) + (1 - e) * (x * (delta * R - (1 - delta) * B) - (1 - x) * delta * B)
        out[name] = {"simulated": tot / roots, "formula": formula}
    return out


def simulate(N, qr, D, B, R, c, months=4000, seed=1):
    rng = random.Random(seed)
    tot = {"verify": 0.0, "attest blindly": 0.0, "flag blindly": 0.0}
    for strat in tot:
        for _ in range(months):
            u = -c if strat == "verify" else 0.0
            nd = int(D) + (rng.random() < D - int(D))
            for i in range(P + nd):
                decoy = i >= P
                if rng.random() >= (1.0 if decoy else qr) / N: continue
                if strat == "verify": u += (R - g_flag * RHO) if decoy else -g_att * RHO
                elif strat == "attest blindly": u -= (B + G["attest"] * RHO) if decoy else g_att * RHO
                else: u += (R - g_flag * RHO) if decoy else -(B + (g_flag + G["settle"]) * RHO)
            tot[strat] += u
    return {k: v / months for k, v in tot.items()}


if __name__ == "__main__":
    out = {"constants": {"eth_usd": ETH_USD, "gwei": GWEI, "usd_per_gas": RHO, "proposals_per_month": P},
           "gas": {"proposal_not_sampled_added": o_u, "proposal_sampled_added": o_s, "collect_added": o_c, "validator_valid": g_att,
                   "validator_flag": g_flag, "decoy_flagged": g_decoy, "decoy_missed": g_decoy_missed, "real_proposal": g_real}}
    N, c, lam = 10, 500.0, 0.1
    chk = []
    for q, D, B, R in [(1.0, 4.0, ETH_USD, 0.0), (0.02, 4.0, ETH_USD, 0.0), (0.05, 10.0, 0.2 * ETH_USD, 400.0)]:
        f = payoffs(N, q, D, B, R, c); s = simulate(N, q, D, B, R, c)
        chk.append({"q": q, "D": D, "B": B, "R": R, **{f"{k}_formula": f[k] for k in s}, **{f"{k}_sim": v for k, v in s.items()}})
    out["formula_vs_simulation"] = chk
    out["bond_min_examples"] = {f"N={n}, D={D}": bond_min(n, D, 0, c, 1.0) / ETH_USD for n in (5, 10, 30) for D in (2, 5, 10, 20)}
    sc = {}
    for name, kw in {
        "A. failure found within 3 months, validators not paid": dict(N=10, c=c, lam=lam, target_delay=3, B_cap=ETH_USD, paid=False),
        "B. failure found within 1 month, validators not paid": dict(N=10, c=c, lam=lam, target_delay=1, B_cap=ETH_USD, paid=False),
        "C. as A, the reward pays for validation": dict(N=10, c=c, lam=lam, target_delay=3, B_cap=ETH_USD, paid=True),
        "D. as B, every real proposal sampled": dict(N=10, c=c, lam=lam, target_delay=1, B_cap=ETH_USD, paid=False, qr=1.0),
        "E. as A with 30 validators": dict(N=30, c=c, lam=lam, target_delay=3, B_cap=ETH_USD, paid=False),
    }.items():
        sc[name] = design(**kw)
    out["scenarios"] = sc
    out["per_root"] = {"delta=1/3, B=1 ETH, R=0, cv=5": simulate_roots(1 / 3, ETH_USD, 0.0, 5.0),
                       "delta=0.2, B=0.5 ETH, R=0.2 ETH, cv=5": simulate_roots(0.2, 0.5 * ETH_USD, 0.2 * ETH_USD, 5.0)}
    out["skip_price_curve"] = {f"{d:.2f}": skip_price(d, ETH_USD, 0.0) for d in [i / 20 for i in range(1, 20)]}
    out["full_rate"] = {"qr=1, D=10": {**monitoring(N, 10, lam), **costs(N, 1.0, 10, 0), **{k: v / ETH_USD for k, v in stake(N, 1.0, 0.271 * ETH_USD).items() if k.startswith("stake")}}}
    saf = {}
    for Nn in (3, 5, 10, 20, 30):
        for eps in (1e-6, 1e-9):
            u = eps ** (1 / Nn); mu = lam * (1 - u) / u
            saf[f"N={Nn}, eps={eps:g}"] = {"unavailable_max": u, "tests_per_validator_month": mu, "decoys_per_month_at_q1": mu * Nn}
    out["safety"] = saf
    json.dump(out, open("results/reward_model.json", "w"), indent=1)

    with open("results/reward_model.md", "w") as f:
        f.write("# Decoy test, verdict before the game: incentive model and parameters\n\n")
        f.write("## Formula against simulation (USD per month, one validator)\n\n| q | D | B | R | verify f | s | attest blindly f | s | flag blindly f | s |\n|---|---|---|---|---|---|---|---|---|---|\n")
        for r in chk: f.write(f"| {r['q']} | {r['D']} | {r['B']:.0f} | {r['R']:.0f} | {r['verify_formula']:.1f} | {r['verify_sim']:.1f} | {r['attest blindly_formula']:.1f} | {r['attest blindly_sim']:.1f} | {r['flag blindly_formula']:.1f} | {r['flag blindly_sim']:.1f} |\n")
        f.write("\n## Smallest deterring bond at c = 500 without margin (ETH)\n\n" + "".join(f"- {k}: {v:.3f}\n" for k, v in out["bond_min_examples"].items()))
        f.write("\n## Designs\n\n| scenario | share of real proposals sampled | decoys | decoy share of sampled | price of skipping one check USD | bond ETH | reward ETH | stake mean ETH | stake p99 ETH | proposer gas | validators gas | transfers | outlay | delay months |\n|---|---|---|---|---|---|---|---|---|---|---|---|\n")
        for k, d in sc.items():
            f.write(f"| {k} | {d['qr']} | {d['D']} | {d['delta']:.3f} | {d['skip_price_usd']:.0f} | {d['B_eth']:.3f} | {d['R_eth']:.3f} | {d['stake_mean']:.2f} | {d['stake_p99']:.2f} | {d['proposer_gas_usd']:.0f} | {d['validators_gas_usd']:.0f} | {d['transfers_usd']:.0f} | {d['proposer_outlay_usd']:.0f} | {d['mean_delay_months']:.2f} |\n")
        f.write("\n## Per-root game: payoff per sampled root (USD)\n")
        for k, d in out["per_root"].items():
            f.write(f"\n{k}\n\n| model | formula | simulated |\n|---|---|---|\n" + "".join(f"| {m} | {v['formula']:.1f} | {v['simulated']:.1f} |\n" for m, v in d.items()))
        f.write("\n## Safety target\n\n| case | share of time failed | tests per validator and month | decoys per month at q = 1 |\n|---|---|---|---|\n")
        for k, d in saf.items(): f.write(f"| {k} | {d['unavailable_max']:.3f} | {d['tests_per_validator_month']:.2f} | {d['decoys_per_month_at_q1']:.1f} |\n")
        fr = out["full_rate"]["qr=1, D=10"]
        f.write(f"\n## Every real proposal sampled\n\nqr = 1, D = 10: gas {fr['gas_total_usd']:.0f} USD per month, mean locked stake {fr['stake_mean']:.2f} ETH at a bond of 0.271 ETH.\n")
    print(open("results/reward_model.md").read())

    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt, numpy as np
    fig, ax = plt.subplots(1, 2, figsize=(9.6, 3.6), dpi=150)
    ds = np.linspace(0.01, 0.99, 197)
    for R_eth, col in ((0.0, "#2a78d6"), (0.5, "#ee6c35"), (1.0, "#3a9a5c")):
        ax[0].plot(ds, [skip_price(d, 1.0, R_eth) for d in ds], color=col, label=f"R = {R_eth:g} B" if R_eth else "R = 0")
        ax[0].plot([best_delta(1.0, R_eth)], [skip_price(best_delta(1.0, R_eth), 1.0, R_eth)], "o", color=col, ms=4)
    ax[0].set_xlabel("share of decoys among sampled roots"); ax[0].set_ylabel("price of skipping one check (in bonds B)")
    ax[0].legend(frameon=False, fontsize=8); ax[0].set_title("What an unchecked answer costs", fontsize=10)
    Ns = np.arange(3, 41)
    for delay, col in ((1, "#2a78d6"), (3, "#ee6c35")):
        ax[1].plot(Ns, [costs(n, 2 * (n / delay) / P, n / delay, 0)["gas_total_usd"] for n in Ns], color=col, label=f"failure found within {delay} month(s)")
    ax[1].set_xlabel("validators N"); ax[1].set_ylabel("gas, USD per month"); ax[1].legend(frameon=False, fontsize=8)
    ax[1].set_title("Cost against the size of the validator set", fontsize=10)
    for x in ax:
        for sp in ("top", "right"): x.spines[sp].set_visible(False)
        x.grid(color="#eee")
    fig.tight_layout(); fig.savefig("results/fig_reward.png")
