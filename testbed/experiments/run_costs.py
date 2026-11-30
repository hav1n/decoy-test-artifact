"""Gas measured for the cost table at N = 10, with no assumed constants.

base        : commit on the hub with no hook
untriggered : commit with the hook installed, challenge not triggered (M = 100)
triggered   : commit with a challenge, and every call of the honest path
PoD-like    : claims per epoch counted over 60 honest epochs
Also: gas of the response and dispute paths of RAT and KB-RAT against the size of the state.
Writes results/costs_measured.json
"""
import sys, os, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import warnings; warnings.filterwarnings("ignore")
from sim.harness import Testbed, ETH
from sim.state import Chain
from sim.strategies import S2, HONEST

N = 10
ZERO = "0x" + "00" * 20
out = {}

def mean(tb): return {k: v["mean"] for k, v in tb.meter.gas_summary().items()} | {"_n": {k: v["n"] for k, v in tb.meter.gas_summary().items()}}

# base commit
tb = Testbed(n_validators=N, stake_wei=10 * ETH, mechanism="rat", M=1)
tb._tx(tb.hub.functions.setHook(ZERO), tb.deployer)
chain = Chain(size=400, churn=0.05, seed=7)
for _ in range(12):
    e = chain.advance(); tb.commit(chain, e)
out["base_commit"] = mean(tb)["commit"]
print("base", out["base_commit"], flush=True)

for mech in ("rat", "kbrat", "decoy"):
    tb = Testbed(n_validators=N, stake_wei=10 * ETH, mechanism=mech, M=100)
    chain = Chain(size=400, churn=0.05, seed=7)
    for _ in range(12):
        e = chain.advance(); idx, trig, cid, root = tb.commit(chain, e, trigger=False, M=100); assert not trig
    out[f"{mech}_untriggered_commit"] = mean(tb)["commit"]
    tb = Testbed(n_validators=N, stake_wei=10 * ETH, mechanism=mech, M=1)
    chain = Chain(size=400, churn=0.05, seed=7)
    for t in range(30):
        decoy = (mech == "decoy" and t % 3 == 2)
        e = chain.advance(decoy=decoy)
        idx, trig, cid, root = tb.commit(chain, e, force_target=t % N)
        rec = tb.run_challenge(chain, e, cid)
        assert rec["outcome"] not in ("timeout", "slashed", "seized"), rec
    out[f"{mech}_triggered"] = mean(tb)
    print(mech, out[f"{mech}_untriggered_commit"], out[f"{mech}_triggered"], flush=True)

tb = Testbed(n_validators=N, stake_wei=10 * ETH, mechanism="pod", theta=0.9)
chain = Chain(size=400, churn=0.05, seed=7)
claims = 0; T = 60
for t in range(T):
    e = chain.advance(); idx, trig, cid, root = tb.commit(chain, e)
    rec = tb.run_challenge(chain, e, cid)
    claims += sum(pv["claimed"] for pv in rec["per_validator"].values())
out["pod"] = mean(tb); out["pod_claims_per_epoch"] = claims / T
print("pod", out["pod"], claims / T, flush=True)
json.dump(out, open("results/costs_measured.json", "w"), indent=1)

# gas against state size
scale = {}
for mech in ("rat", "kbrat"):
    for size in (100, 400, 1600, 6400, 25600):
        tb = Testbed(n_validators=5, stake_wei=100 * ETH, mechanism=mech, M=1)
        chain = Chain(size=size, churn=0.05, seed=11)
        for _ in range(10): chain.advance()
        tb.strategy[tb.validators[1]] = S2(10)
        for t in range(16):
            e = chain.advance()
            idx, trig, cid, root = tb.commit(chain, e, force_target=1 if t % 2 else 2)
            if mech == "kbrat":
                tv = tb.contract.functions.get(cid).call()[3]
                tb.strategy = {v: HONEST for v in tb.validators}
                if t % 2: tb.strategy[tv] = S2(10)
            tb.run_challenge(chain, e, cid)
        scale[f"{mech}|{size}"] = mean(tb)
        print(mech, size, scale[f"{mech}|{size}"], flush=True)
        out["scale"] = scale
        json.dump(out, open("results/costs_measured.json", "w"), indent=1)
