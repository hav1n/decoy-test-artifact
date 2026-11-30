"""Incentive model of the decoy test on the OP Stack and the calculation of its parameters.

Players. N registered validators, each with a bond B at stake when sampled. A proposer that issues D decoys among
the P proposals of a month. A validator chooses one of three ways to answer:
  verify           runs a node (cost c per month), attests valid proposals, challenges invalid ones
  follow           does not verify; at its deadline it says invalid if the root has a counter, and valid otherwise
  attest blindly   says valid always (S1, S3, S9)

Mechanics, as implemented in DecoyManager and measured in results/gas.json:
  * each proposal samples one validator with probability q; that validator must state a verdict
  * the game accepts a counter claim once, so one party is the first challenger of an invalid proposal; it posts
    the game bond a and wins the root bond b of the game, and for a revealed decoy the prize R of the manager
  * a sampled validator backs a verdict of invalid by pointing to a counter of the root, its own or another's
  * a verdict on the wrong side of the outcome of the game loses B (and a, for a wrong challenge)

All money in USD per month unless stated. Writes results/reward_model.json, results/reward_model.md and
results/fig_reward.png
"""
import json, math, random, os
G = json.load(open(os.path.join(os.path.dirname(__file__), "..", "results", "gas.json")))

ETH_USD, GWEI = 3691.0, 1.855
RHO = ETH_USD * GWEI * 1e-9            # USD per gas
P = 720                                # proposals per month (hourly)
b = G["bond_root_eth"] * ETH_USD       # root bond of the game, won by the first challenger
a = G["bond_attack_root_eth"] * ETH_USD
LOCK_DAYS = 3.5 + 7                    # clock of the game plus the withdrawal delay of DelayedWETH
R_CAP = 0.05                           # yearly cost of capital
KAPPA = a * R_CAP * LOCK_DAYS / 365    # cost of locking the game bond once
T_OPEN = 3.5 / 30                      # months for which the bond of a sampled validator stays locked (clock of the game)

# gas per event
o_u = G["propose_not_sampled"] - G["factory_create"]            # proposer, every proposal
o_s = G["propose_sampled"] - G["factory_create"]                # proposer, sampled proposal
o_c = G["collect_root_bond"] - G["claim_root_bond_direct"]      # proposer, getting the root bond back through the manager
g_att = G["attest"] + G["settle"]                               # sampled validator that says valid
g_point = G["challenged"] + G["settle"]                         # sampled validator that says invalid
g_first = G["attack_root"] + G["claim_credit"]                  # the first challenger: posts the counter, claims its credit
g_dec = G["precommit"] + G["reveal"]                            # proposer, per decoy that somebody challenged
g_dec_self = G["precommit"] + G["reveal_self_challenge"] + G["collect"]   # proposer, per decoy nobody challenged
g_extra_res = G["resolve_claim"]                                # one more claim to resolve in a challenged game


def prize(R):
    """Net gain of the first challenger of a decoy."""
    return b + R - g_first * RHO - KAPPA


def payoffs(N, q, D, B, R, c, h):
    """Expected payoff per month of one validator under each strategy. h is the number of parties that verify,
    counting the validator itself in the row 'verify' and only the others in the remaining rows."""
    s = q / N                                   # probability that a given validator is sampled on a proposal
    verify = -c - s * (P - D) * g_att * RHO + (D / max(h, 1)) * prize(R) - s * D * g_point * RHO
    blind = -s * P * g_att * RHO - s * D * B                       # attests everything
    follow = -s * (P - D) * g_att * RHO - s * D * g_point * RHO if h >= 1 else blind
    silent = -s * P * B                                            # never answers
    hunter = -s * (P - D) * (a + B + g_first * RHO) + s * D * (b + R)   # challenges everything when sampled, upper bound
    return {"verify": verify, "follow": follow, "attest blindly": blind, "silent": silent, "challenge blindly": hunter}


def gain_from_verifying(N, q, D, B, R, c, h):
    """What a validator gains by being the h-th verifier instead of following the other h - 1."""
    return payoffs(N, q, D, B, R, c, h)["verify"] - payoffs(N, q, D, B, R, c, h - 1)["follow"]


def equilibrium_verifiers(N, q, D, B, R, c):
    """Number of validators that verify in a pure equilibrium: the largest h whose h-th verifier does not prefer to
    follow. The gain falls with h, so h verifiers stay and the next validator stays out."""
    h = 0
    for k in range(1, N + 1):
        if gain_from_verifying(N, q, D, B, R, c, k) >= 0: h = k
        else: break
    return h


def bond_alone(N, q, D, c, margin=2.0):
    """Bond at which a validator that is the only one to verify prefers to do so even if it never wins a prize."""
    return margin * c * N / (q * D)


def poisson_quantile(mean, p=0.99):
    k, acc, term = 0, 0.0, math.exp(-mean)
    while True:
        acc += term
        if acc >= p: return k
        k += 1; term *= mean / k


def stake(N, q, B):
    """Bonds that a validator has locked at the same time: every sampled proposal locks B until its game resolves."""
    n_open = q / N * P * T_OPEN
    return {"open_tests_mean": n_open, "stake_mean": n_open * B, "stake_p99": poisson_quantile(n_open) * B}


def monitoring(N, q, D, lam):
    """Decoy tests per validator and month, mean delay until a silent failure is found, and the stationary
    probability that a validator is in the failed state when failures arrive at rate lam per month."""
    mu = q * D / N
    return {"tests_per_validator_month": mu, "mean_delay_months": 1 / mu if mu else float("inf"),
            "unavailable": lam / (lam + mu) if mu else 1.0}


def costs(N, q, D, R, caught=1.0):
    """Monthly gas of the proposer and of all validators, and the transfers from the proposer."""
    prop_gas = P * o_u + (P - D) * o_c + q * P * (o_s - o_u) \
               + D * (caught * (g_dec + (G["claim_prize"] if R > 0 else 0)) + (1 - caught) * g_dec_self)
    val_gas = q * (P - D) * g_att + D * caught * (g_first + q * g_point + g_extra_res)
    transfers = D * caught * (b + R)
    return {"proposer_gas_usd": prop_gas * RHO, "validators_gas_usd": val_gas * RHO, "gas_total_usd": (prop_gas + val_gas) * RHO,
            "transfers_usd": transfers, "proposer_outlay_usd": prop_gas * RHO + transfers}


def design(N, c, lam, target_delay, B_cap, h_target):
    """Cheapest (q, D) on a grid, by the outlay of the proposer, under these constraints: a silent failure is found
    within target_delay months on average; the bond of a lone verifier (without prizes, at twice c) is at most B_cap;
    the prize is large enough for h_target verifiers; challenging blindly does not pay."""
    best = None
    for qi in range(1, 101):
        q = qi / 100
        for Di in range(1, 241):
            D = Di / 4
            if q * D / N < 1 / target_delay - 1e-12: continue
            B = bond_alone(N, q, D, c)
            if B > B_cap: continue
            R = max(0.0, h_target * c / D - prize(0.0))
            if (D / P) * (b + R) >= (1 - D / P) * a: continue           # a party that attacks every root would profit
            k = costs(N, q, D, R)
            if best is None or k["proposer_outlay_usd"] < best[0]:
                m = monitoring(N, q, D, lam)
                best = (k["proposer_outlay_usd"], {"q": q, "D": D, "B_usd": B, "B_eth": B / ETH_USD, "R_usd": R, "R_eth": R / ETH_USD,
                        "verifiers_equilibrium": equilibrium_verifiers(N, q, D, B, R, c),
                        "verifiers_equilibrium_no_bond": equilibrium_verifiers(N, q, D, 0.0, R, c),
                        **{kk: v / ETH_USD if kk.startswith("stake") else v for kk, v in stake(N, q, B).items()},
                        **k, **m, "all_failed_prob": m["unavailable"] ** N})
    return best[1] if best else None


def simulate(N, q, D, B, R, c, h, months=4000, seed=1):
    """Monte Carlo check of `payoffs`: a verifier among h, a follower behind h verifiers, a blind attester."""
    rng = random.Random(seed)
    tot = {"verify": 0.0, "follow": 0.0, "attest blindly": 0.0}
    for strat in tot:
        for _ in range(months):
            u = -c if strat == "verify" else 0.0
            nd = int(D) + (rng.random() < D - int(D))
            for i in range(P):
                decoy = i < nd
                sampled = rng.random() < q / N
                if strat == "verify":
                    if decoy and rng.random() < 1 / h: u += b + R - g_first * RHO - KAPPA      # first among the verifiers
                    if sampled: u -= (g_point if decoy else g_att) * RHO
                elif strat == "follow":
                    if sampled: u -= (g_point if decoy else g_att) * RHO
                else:
                    if sampled: u -= g_att * RHO + (B if decoy else 0)
            tot[strat] += u
    return {k: v / months for k, v in tot.items()}


if __name__ == "__main__":
    out = {"constants": {"eth_usd": ETH_USD, "gwei": GWEI, "usd_per_gas": RHO, "proposals_per_month": P, "root_bond_usd": b,
                         "attack_bond_usd": a, "lock_days": LOCK_DAYS, "kappa_usd": KAPPA, "prize_net_usd_R0": prize(0.0)},
           "gas": {"proposer_per_proposal": o_u, "proposer_per_sampled_proposal": o_s, "proposer_collect_root_bond": o_c,
                   "validator_attest": g_att, "validator_point": g_point, "first_challenger": g_first,
                   "proposer_per_decoy": g_dec, "proposer_per_unnoticed_decoy": g_dec_self}}
    N, c, lam = 10, 500.0, 0.1
    # 1. formula against simulation
    chk = []
    for q, D, B, R, h in [(1.0, 4.0, ETH_USD, 0.0, 10), (0.2, 20.0, ETH_USD, 0.0, 10), (1.0, 10.0, 0.5 * ETH_USD, 300.0, 5)]:
        f = payoffs(N, q, D, B, R, c, h); s = simulate(N, q, D, B, R, c, h)
        chk.append({"q": q, "D": D, "B": B, "R": R, "h": h, **{f"{k}_formula": f[k] for k in s}, **{f"{k}_sim": v for k, v in s.items()}})
    out["formula_vs_simulation"] = chk
    # 2. number of verifiers in equilibrium for a range of prizes
    eq = {}
    for D in (1, 2, 3.5, 5, 10, 17, 20):
        for R_eth in (0.0, 0.1, 0.3):
            eq[f"D={D}, R={R_eth}"] = {"with_bond_1eth": equilibrium_verifiers(N, 1.0, D, ETH_USD, R_eth * ETH_USD, c),
                                       "without_bond": equilibrium_verifiers(N, 1.0, D, 0.0, R_eth * ETH_USD, c)}
    out["equilibrium_verifiers"] = eq
    # 3. scenarios
    sc = {}
    for name, kw in {
        "A. failure found within 3 months, no prize beyond the root bond": dict(N=10, c=c, lam=lam, target_delay=3, B_cap=ETH_USD, h_target=0),
        "B. failure found within 1 month, no prize beyond the root bond": dict(N=10, c=c, lam=lam, target_delay=1, B_cap=ETH_USD, h_target=0),
        "C. as A, with a prize at which all ten verify": dict(N=10, c=c, lam=lam, target_delay=3, B_cap=ETH_USD, h_target=10),
        "D. as A with 30 validators": dict(N=30, c=c, lam=lam, target_delay=3, B_cap=ETH_USD, h_target=0),
        "E. as C with 30 validators": dict(N=30, c=c, lam=lam, target_delay=3, B_cap=ETH_USD, h_target=30),
    }.items():
        sc[name] = design(**kw)
    out["scenarios"] = sc
    # 4. a low sampling rate for comparison with RAT
    out["low_rate"] = {"q=0.01, D=10": {**monitoring(N, 0.01, 10, lam), **costs(N, 0.01, 10, 0)}}
    # 5. safety: decoys needed so that all N validators are failed at once with probability below eps
    saf = {}
    for Nn in (3, 5, 10, 20, 30):
        for eps in (1e-6, 1e-9):
            u = eps ** (1 / Nn); mu = lam * (1 - u) / u
            saf[f"N={Nn}, eps={eps:g}"] = {"unavailable_max": u, "tests_per_validator_month": mu, "decoys_per_month_at_q1": mu * Nn}
    out["safety"] = saf
    json.dump(out, open("results/reward_model.json", "w"), indent=1)

    with open("results/reward_model.md", "w") as f:
        f.write("# Decoy on OP Stack: incentive model and parameters\n\n")
        f.write(f"Constants: ETH {ETH_USD:.0f} USD, {GWEI} gwei, {P} proposals per month, root bond {b:.0f} USD, attack bond {a:.0f} USD, "
                f"net prize of a first challenger without R {prize(0):.1f} USD.\n\n")
        f.write("## Formula against simulation (USD per month, one validator)\n\n| q | D | B | R | h | verify, formula | simulated | follow, formula | simulated | attest blindly, formula | simulated |\n|---|---|---|---|---|---|---|---|---|---|---|\n")
        for r in chk: f.write(f"| {r['q']} | {r['D']} | {r['B']:.0f} | {r['R']:.0f} | {r['h']} | {r['verify_formula']:.1f} | {r['verify_sim']:.1f} | {r['follow_formula']:.1f} | {r['follow_sim']:.1f} | {r['attest blindly_formula']:.1f} | {r['attest blindly_sim']:.1f} |\n")
        f.write("\n## Verifiers in equilibrium (N = 10, c = 500, q = 1)\n\n| decoys and prize R in ETH | with a bond of 1 ETH | without a bond |\n|---|---|---|\n")
        for k, d in eq.items(): f.write(f"| {k} | {d['with_bond_1eth']} | {d['without_bond']} |\n")
        f.write("\n## Designs\n\n| scenario | q | decoys per month | bond (ETH) | prize R (ETH) | verifiers in equilibrium | stake locked, mean (ETH) | stake locked, 99th percentile (ETH) | proposer gas | validators gas | transfers | proposer outlay | delay to find a failure (months) |\n|---|---|---|---|---|---|---|---|---|---|---|---|---|\n")
        for k, d in sc.items():
            f.write(f"| {k} | {d['q']} | {d['D']} | {d['B_eth']:.3f} | {d['R_eth']:.3f} | {d['verifiers_equilibrium']} | {d['stake_mean']:.2f} | {d['stake_p99']:.2f} | {d['proposer_gas_usd']:.0f} | {d['validators_gas_usd']:.0f} | {d['transfers_usd']:.0f} | {d['proposer_outlay_usd']:.0f} | {d['mean_delay_months']:.2f} |\n")
        f.write("\n## Safety target\n\n| case | largest tolerable share of time a validator is failed | decoy tests per validator and month | decoys per month at q = 1 |\n|---|---|---|---|\n")
        for k, d in saf.items(): f.write(f"| {k} | {d['unavailable_max']:.3f} | {d['tests_per_validator_month']:.2f} | {d['decoys_per_month_at_q1']:.1f} |\n")
        lr = out["low_rate"]["q=0.01, D=10"]
        f.write(f"\n## Low sampling rate\n\nq = 0.01, D = 10: gas {lr['gas_total_usd']:.0f} USD per month, {lr['tests_per_validator_month']:.3f} decoy tests per validator and month.\n")
    print(open("results/reward_model.md").read())

    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt, numpy as np
    fig, ax = plt.subplots(1, 2, figsize=(9.6, 3.6), dpi=150)
    Ds = np.linspace(0.25, 30, 240)
    for R_eth, col in ((0.0, "#2a78d6"), (0.1, "#ee6c35"), (0.3, "#3a9a5c")):
        ax[0].step(Ds, [equilibrium_verifiers(10, 1.0, D, ETH_USD, R_eth * ETH_USD, 500) for D in Ds], where="post", color=col,
                   label=f"prize R = {R_eth} ETH" if R_eth else "root bond only (R = 0)")
    ax[0].set_ylim(0, 10.6); ax[0].set_yticks(range(0, 11, 2))
    ax[0].set_xlabel("decoys per month"); ax[0].set_ylabel("validators that verify"); ax[0].legend(frameon=False, fontsize=8, loc="lower right")
    ax[0].set_title("Verifiers in equilibrium (N = 10, c = $500)", fontsize=10)
    Ns = np.arange(3, 41)
    for delay, col in ((1, "#2a78d6"), (3, "#ee6c35")):
        ax[1].plot(Ns, [costs(n, 1.0, n / delay, 0)["proposer_outlay_usd"] for n in Ns], color=col, label=f"failure found within {delay} month(s), outlay")
        ax[1].plot(Ns, [costs(n, 1.0, n / delay, 0)["gas_total_usd"] for n in Ns], color=col, ls="--", label="gas only")
    ax[1].set_xlabel("validators N"); ax[1].set_ylabel("USD per month (q = 1)"); ax[1].legend(frameon=False, fontsize=7.5)
    ax[1].set_title("Cost against the size of the validator set", fontsize=10)
    for x in ax:
        for sp in ("top", "right"): x.spines[sp].set_visible(False)
        x.grid(color="#eee")
    fig.tight_layout(); fig.savefig("results/fig_reward.png")
