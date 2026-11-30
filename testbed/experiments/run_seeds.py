"""Repeats every cell of the matrix over several chain seeds, plus the sensitivity cells and the
PoD-like sybil runs. Resumable: one json per job in results/seeds/. Usage: run_seeds.py <shard> <nshards>
"""
import sys, os, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import warnings; warnings.filterwarnings("ignore")
from sim.strategies import S0, S1, S2, S3, S4, S5, S7, S8, HONEST, S1_NOTRACE, S8_BETRAYED
from run_matrix import run_sampling
from run_pod_and_sybil import pod_row, pod_sybil

SEEDS = [17, 101, 202, 303, 404]
TRIALS = int(os.environ.get("TRIALS", 100))
SYB_T = int(os.environ.get("SYB_T", 300))
BASE = [HONEST, S0, S1, S2(10), S3, S4, S7]


def jobs():
    def cells(seeds):
        out = []
        for seed in seeds:
            for mech in ("rat", "kbrat", "decoy"):
                for s in BASE: out.append(("samp", mech, s, seed, True))
            for s in (S5, S8): out.append(("samp", "kbrat", s, seed, True))
            out.append(("samp", "kbrat", S4, seed, False))            # loyal leader
            for s in BASE + [S1_NOTRACE, S8_BETRAYED]: out.append(("pod", "pod", s, seed, True))
        return out
    syb = [("sybil", n, split, seed, True) for seed in SEEDS[:3]
           for n, split in [(1, True), (2, True), (4, True), (2, False), (4, False)]]
    return cells(SEEDS[:3]) + syb + cells(SEEDS[3:])


def main():
    shard, n = int(sys.argv[1]), int(sys.argv[2])
    os.makedirs("results/seeds", exist_ok=True)
    for k, j in enumerate(jobs()):
        if k % n != shard: continue
        if j[0] == "sybil":
            name = f"sybil_{j[1]}_{'split' if j[2] else 'full'}_{j[3]}"
        else:
            name = f"{j[1]}_{j[2].name}{'' if j[4] else '_loyal'}_{j[3]}"
        path = f"results/seeds/{name}.json"
        if os.path.exists(path): continue
        if j[0] == "samp": r = run_sampling(j[1], j[2], TRIALS, seed=j[3], betray=j[4])
        elif j[0] == "pod": r = pod_row(j[2], TRIALS, seed=j[3]); r["mechanism"] = "pod"
        else: r = pod_sybil(j[1], j[2], SYB_T, seed=j[3])
        r["seed"] = j[3]; r["job"] = name
        json.dump(r, open(path, "w"))
        print(name, r.get("penalized_frac", r.get("income_per_epoch")), flush=True)


if __name__ == "__main__":
    main()
