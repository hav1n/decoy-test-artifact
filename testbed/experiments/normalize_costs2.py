"""Cost table from results/costs_measured.json (N = 10). No assumed gas constants.
overhead per commitment = commit with hook - commit without hook."""
import json
C = json.load(open("results/costs_measured.json"))
USD = 3691.0 * 1.855e-9; EP = 720; PI_A = 0.01; DECOYS = 10; N = 10
base = C["base_commit"]
def sampling(m, calls):
    t = C[f"{m}_triggered"]; un = C[f"{m}_untriggered_commit"]
    return EP * (un - base) + PI_A * EP * (t["commit"] - un + sum(t[c] for c in calls))
rat = sampling("rat", ["respond", "settle"])
kb = sampling("kbrat", ["commit_answer", "reveal", "settle"])
d = C["decoy_triggered"]; r = C["rat_triggered"]
decoy_extra = DECOYS * (d["precommit"] + d["reveal"] + d["verdict"] + d["settle"] - r["respond"] - r["settle"])
claims = N * (1 - (1 - 0.9) ** (1 / N))
p = C["pod"]
pod = EP * (p["commit"] - base + claims * p["claim"] + p["settle"])
rows = {"RAT": rat * USD, "KB-RAT": kb * USD, "Decoy": (rat + decoy_extra) * USD, "decoy_extra": decoy_extra * USD,
        "decoy_extra_gas_per_decoy": decoy_extra / DECOYS, "PoD-like": pod * USD, "PoD reported": EP * 380_000 * claims * USD,
        "ONTR 10": 0.91 * 720 * N, "ONTR 29": 301_000.0, "hook_untriggered_gas": C["rat_untriggered_commit"] - base,
        "expected_claims": claims, "measured_claims": C["pod_claims_per_epoch"]}
json.dump(rows, open("results/costs2.json", "w"), indent=1)
for k, v in rows.items(): print(f"{k:28s} {v:,.2f}")
