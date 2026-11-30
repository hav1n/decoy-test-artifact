"""PoD-like with the winner rules of the paper: rows under the deployed rule (smallest digest) over five seeds,
sybil runs under both rules (0 = every valid claim paid, 1 = smallest digest). Output in results/seeds_pod/.
Usage: run_pod_final.py <shard> <nshards>"""
import sys, os, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..")); sys.path.insert(0, os.path.dirname(__file__))
import warnings; warnings.filterwarnings("ignore")
from sim.strategies import S0, S1, S2, S3, S4, S7, S9, HONEST, S1_NOTRACE, S8_BETRAYED
from run_pod_and_sybil import pod_row, pod_sybil
SEEDS = [17, 101, 202, 303, 404]
jobs = [("sybil", n, split, seed, rule) for rule in (0, 1) for seed in SEEDS[:3] for n, split in [(1, True), (2, True), (4, True), (2, False), (4, False)]]
jobs += [("row", s, seed) for seed in SEEDS for s in [HONEST, S0, S1, S2(10), S3, S4, S7, S9, S1_NOTRACE, S8_BETRAYED]]
shard, n = int(sys.argv[1]), int(sys.argv[2])
os.makedirs("results/seeds_pod", exist_ok=True)
for k, j in enumerate(jobs):
    if k % n != shard: continue
    name = f"sybil_r{j[4]}_{j[1]}_{'split' if j[2] else 'full'}_{j[3]}" if j[0] == "sybil" else f"row_{j[1].name}_{j[2]}"
    path = f"results/seeds_pod/{name}.json"
    if os.path.exists(path): continue
    if j[0] == "sybil": r = pod_sybil(j[1], j[2], 300, seed=j[3], rule=j[4]); r["rule"] = j[4]
    else: r = pod_row(j[1], 100, seed=j[2])
    r["job"] = name; json.dump(r, open(path, "w")); print(name, r.get("income_per_epoch", r.get("penalized_frac")), flush=True)
