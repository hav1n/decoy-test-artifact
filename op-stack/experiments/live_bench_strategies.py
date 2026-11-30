"""Lazy strategies against the decoy test on the published OP Stack contracts.

Each of ten registered validators follows the strategy under test whenever it is sampled (q = 1).
One outside watcher stands for the other honest validators: it challenges every invalid proposal,
before or after the sampled validator with equal probability. A validator that wants to say invalid
and finds a counter to the root already posted points to it, because the game accepts a claim once.
S8_follow does not verify: at its deadline it says invalid if the root has a counter and valid otherwise.
S8_follow_alone is the same validator without the watcher, so that nobody challenges a fraud. The proposer counters a challenge
against a valid proposal. Every game is resolved after its clocks and every instance is settled.
100 proposals per strategy: 60 honest, 20 real fraud (no pre-commitment), 20 decoys.
Payoffs are measured at gas price zero, so they contain only bonds, slashes and rewards.
Writes results/live_strategies.json and results/live_strategies.md
"""
import sys, os, json, random, collections
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from web3 import Web3
from op.chain import Chain, ETH, DAY

MIX = ["honest", "honest", "fraud", "honest", "decoy"]
N_PROP = int(os.environ.get("N_PROP", 100))
OUT = {0: "passed", 1: "timeout", 2: "slashed", 5: "void"}

def decide(strategy, kind):
    if strategy == "S0_offline": return None
    if strategy in ("S1_mirror", "S3_root_only", "S9_no_check"): return "attest"
    if strategy == "S2_stale": return "challenge"
    if strategy.startswith("S8_follow"): return "follow"
    # honest, S4 outsource, S5 delegate, S8 collude (provider answers correctly), S7 (the first move needs no proof)
    return "attest" if kind == "honest" else "challenge"

STRATS = ["honest", "S0_offline", "S1_mirror", "S2_stale", "S3_root_only", "S4_outsource", "S7_no_dispute", "S8_follow", "S8_follow_alone", "S9_no_check"]

def say_invalid(c, g, v):
    """Back a verdict of invalid: point to a counter of the root if there is one, otherwise post one."""
    if g.functions.claimDataLen().call() > 1:
        c.tx(c.manager.functions.challenged(g.address, 1), v, label="challenged"); return None
    return c.challenge(g, v)

def run(strategy, port, seed=1, reward=0):
    rng = random.Random(seed)
    c = Chain(live=True, port=port, gas_price=0, q=10000, reward=reward); c.add_validators(10, stake=200 * ETH)
    if reward: c.fund_rewards(50 * ETH)
    watcher = None if strategy.endswith("_alone") else c.acc[20]
    wealth = lambda: sum(c.stake(v) + c.bal(v) for v in c.validators)
    by = collections.defaultdict(collections.Counter); pay = collections.defaultdict(list); gas = collections.defaultdict(list)
    for t in range(N_PROP):
        kind = MIX[t % len(MIX)]
        root = Web3.keccak(text=f"{kind} {t} {seed}")
        w0 = wealth(); g0 = sum(sum(v) for k, v in c.gas.items() if k in ("attest", "attack_root", "challenged", "claim_credit"))
        if kind == "decoy": p, salt = c.precommit(root, 2000 + t)
        g, v = c.propose(root, 2000 + t)
        act = decide(strategy, kind)
        first = rng.random() < 0.5 and act != "follow"            # a follower decides last
        if kind != "honest" and not first and watcher: c.challenge(g, watcher, notify=False)
        ci = None
        if act == "follow": act = "challenge" if g.functions.claimDataLen().call() > 1 else "attest"
        if act == "attest": c.attest(g, v)
        elif act == "challenge": ci = say_invalid(c, g, v)
        if kind != "honest" and first and watcher and g.functions.claimDataLen().call() == 1: c.challenge(g, watcher, notify=False)
        if kind == "honest" and ci is not None: c.counter(g, ci, c.proposer)       # the proposer defends a valid root
        c.warp(6 * 3600 + 1)
        if act is None: c.tx(c.manager.functions.timeout(g.address), c.acc[9], label="timeout")
        if kind == "decoy": c.reveal(p, salt, g)
        c.warp(3.5 * DAY + 1)
        st = c.resolve(g)
        assert st == (2 if kind == "honest" or (kind == "fraud" and not watcher) else 1), (kind, st)
        if not c.inst(g)["settled"]: c.tx(c.manager.functions.settle(g.address), c.acc[9], label="settle")
        c.warp(7 * DAY + 1)
        if g.functions.credit(v).call() > 0: c.tx(g.functions.claimCredit(v), v, label="claim_credit")
        by[kind][OUT[c.inst(g)["outcome"]]] += 1
        pay[kind].append((wealth() - w0) / ETH)
        gas[kind].append(sum(sum(x) for k, x in c.gas.items() if k in ("attest", "attack_root", "challenged", "claim_credit")) - g0)
    c.stop()
    pen = lambda k: sum(1 for x in pay[k] if x < -1e-9) / max(1, len(pay[k]))      # lost stake or a game bond
    return {"strategy": strategy, "by_kind": {k: dict(v) for k, v in by.items()},
            "penalized": {k: pen(k) for k in by}, "payoff_eth_per_proposal": {k: sum(v) / len(v) for k, v in pay.items()},
            "payoff_eth_total": sum(sum(v) for v in pay.values()), "validator_gas_per_proposal": {k: sum(v) / len(v) for k, v in gas.items()}}

if __name__ == "__main__":
    res = []
    for i, s in enumerate(STRATS):
        r = run(s, 8750 + i); res.append(r)
        print(s, r["by_kind"], {k: round(v, 4) for k, v in r["payoff_eth_per_proposal"].items()}, flush=True)
    json.dump(res, open("results/live_strategies.json", "w"), indent=1)
    with open("results/live_strategies.md", "w") as f:
        f.write(f"# Strategies against the decoy test on OP Stack contracts ({N_PROP} proposals each)\n\n")
        f.write("| strategy | honest proposals | real fraud | decoys | payoff per proposal in ETH (honest / fraud / decoy) | total ETH |\n|---|---|---|---|---|---|\n")
        for r in res:
            b = r["by_kind"]; p = r["payoff_eth_per_proposal"]
            f.write(f"| {r['strategy']} | {b.get('honest')} | {b.get('fraud')} | {b.get('decoy')} | {p['honest']:+.4f} / {p['fraud']:+.4f} / {p['decoy']:+.4f} | {r['payoff_eth_total']:+.3f} |\n")
    print(open("results/live_strategies.md").read())
