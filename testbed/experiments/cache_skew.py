"""Survival of a stale RAT answer under three models of how the key set changes.
uniform  : c*size keys removed uniformly, c*size fresh keys added (the model of the testbed)
hot set  : removals only from a hot subset (10% of keys), fresh keys join the hot subset
growth   : no removals, c*size fresh keys added per epoch
A cached answer survives if the closest key in the old state is still the closest in the new one.
Writes results/cache_skew.json
"""
import random, bisect, json

def closest(keys, t):
    i = bisect.bisect_left(keys, t); c = []
    if i < len(keys): c.append(keys[i])
    if i > 0: c.append(keys[i - 1])
    return min(c, key=lambda k: (abs(k - t), k))

def states(model, size, churn, epochs, rng):
    keys = set(rng.getrandbits(64) for _ in range(size)); hot = set(rng.sample(sorted(keys), size // 10))
    out = [sorted(keys)]; k = int(size * churn)
    for _ in range(epochs):
        if model == "uniform":
            for x in rng.sample(sorted(keys), k): keys.discard(x)
        elif model == "hot":
            for x in rng.sample(sorted(hot), min(k, len(hot))): keys.discard(x); hot.discard(x)
        for _ in range(k):
            x = rng.getrandbits(64); keys.add(x); hot.add(x)
        out.append(sorted(keys))
    return out

res = {}
AGES = [1, 5, 10, 20, 40, 60]
for model in ("uniform", "hot", "growth"):
    for churn in (0.01, 0.05):
        rng = random.Random(5); surv = {a: 0 for a in AGES}; n = 0
        for rep in range(20):
            st = states(model, 2000, churn, 60, rng)
            for _ in range(200):
                t = rng.getrandbits(64); n += 1
                now = closest(st[-1], t)
                for a in AGES: surv[a] += closest(st[-1 - a], t) == now
        res[f"{model}|{churn}"] = {a: surv[a] / n for a in AGES}
        print(model, churn, {a: round(v, 2) for a, v in res[f"{model}|{churn}"].items()}, flush=True)
json.dump(res, open("results/cache_skew.json", "w"), indent=1)
