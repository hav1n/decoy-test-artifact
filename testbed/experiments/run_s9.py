"""S9 (executes, never compares) under all six rows, five seeds. Output in results/seeds_s9/."""
import sys, os, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..")); sys.path.insert(0, os.path.dirname(__file__))
import warnings; warnings.filterwarnings("ignore")
from sim.strategies import S9
from run_matrix import run_sampling
from run_pod_and_sybil import pod_row
import run_drill
os.makedirs("results/seeds_s9", exist_ok=True)
for seed in run_drill.SEEDS:
    for mech in ("decoy", "drill", "combo", "rat", "kbrat", "pod"):
        path = f"results/seeds_s9/{mech}_{seed}.json"
        if os.path.exists(path): continue
        if mech in ("rat", "kbrat", "decoy"): r = run_sampling(mech, S9, 100, seed=seed)
        elif mech == "pod": r = pod_row(S9, 100, seed=seed); r["mechanism"] = "pod"
        else: r = run_drill.run(mech, S9, 100, seed)
        json.dump(r, open(path, "w")); print(mech, seed, r["penalized_frac"], flush=True)
