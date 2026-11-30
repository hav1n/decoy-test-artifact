import sys, os, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..")); sys.path.insert(0, os.path.dirname(__file__))
import warnings; warnings.filterwarnings("ignore")
from run_pod_and_sybil import sampling_sybil
out = []
for m in ("drill", "combo"):
    r = sampling_sybil(m, 400); out.append(r); print(r, flush=True)
    json.dump(out, open("results/sybil_drill.json", "w"), indent=1)
