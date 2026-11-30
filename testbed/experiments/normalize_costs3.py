"""Costs of the dispute drill and of its composition with KB-RAT, the break-even table and the ZK comparison.
Reads results/costs_measured.json, costs_drill.json, costs2.json. Writes results/costs3.json"""
import json
C = json.load(open("results/costs_measured.json")); D = json.load(open("results/costs_drill.json")); R = json.load(open("results/costs2.json"))
USD = 3691.0 * 1.855e-9; EP = 720; PI = 0.01; DEC = 10; N = 10
base = C["base_commit"]; d = D["drill_triggered"]; k = C["kbrat_triggered"]
rounds = 9
game = d["defend"] + rounds * (d["bisect"] + d["choose"]) + d["one_step"]
per_decoy = d["precommit"] + d["reveal"] + d["verdict"] + d["settle"] + game
drill = EP * (D["drill_untriggered_commit"] - base) + PI * EP * (d["commit"] - D["drill_untriggered_commit"] + d["verdict"] + d["settle"]) + DEC * per_decoy
kb_path = k["commit_answer"] + k["reveal"] + k["settle"]
combo = (EP * (D["combo_untriggered_commit"] - base)
         + PI * EP * (D["combo_triggered"]["commit"] - D["combo_untriggered_commit"] + kb_path + d["verdict"] + d["settle"]) + DEC * per_decoy)
# game against the depth of the trace: linear fit per level from the scale runs
S = D["scale"]; ks = sorted(S, key=int); lo, hi = S[ks[0]], S[ks[-1]]
lv = hi["rounds"] - lo["rounds"]
slope = {c: (hi[c] - lo[c]) / lv for c in ("defend", "bisect", "one_step")}
def game_at(depth):
    x = depth - rounds
    return d["defend"] + slope["defend"] * x + depth * (d["bisect"] + slope["bisect"] * x + d["choose"]) + d["one_step"] + slope["one_step"] * x
out = {"game_gas_d9": game, "per_decoy_gas": per_decoy, "Drill": drill * USD, "Drill+KB-RAT": combo * USD,
       "hook_drill": D["drill_untriggered_commit"] - base, "hook_combo": D["combo_untriggered_commit"] - base,
       "game_gas_d42": game_at(42), "game_usd_d42": game_at(42) * USD, "game_usd_d9": game * USD, "slope_per_level": slope,
       "Drill+KB-RAT_d42": (combo + DEC * (game_at(42) - game)) * USD, "Drill_d42": (drill + DEC * (game_at(42) - game)) * USD}
# ZK proving, reported: USD per L2 block of 5M gas, one block per 2 s
blocks = 30 * 24 * 3600 / 2
zk = {"low (0.01 per block)": 0.01 * blocks, "mid (0.21 per block)": 0.21 * blocks, "high (0.33 per block)": 0.33 * blocks}
verify = EP * 500_000 * USD
out["zk_month"] = {k_: v + verify for k_, v in zk.items()}; out["zk_verify_month"] = verify
costs = {"RAT": R["RAT"], "Decoy": R["Decoy"], "Drill+KB-RAT": out["Drill+KB-RAT"], "PoD-like": R["PoD-like"], "ONTR 29": R["ONTR 29"],
         "ZK low": out["zk_month"]["low (0.01 per block)"], "ZK high": out["zk_month"]["high (0.33 per block)"]}
out["breakeven"] = {m: {f"{V:.0e}": 12 * c / V for V in (1e7, 1e8, 1e9, 1e10)} for m, c in costs.items()}
json.dump(out, open("results/costs3.json", "w"), indent=1)
for k_, v in out.items(): print(k_, v)
