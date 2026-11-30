"""Gas of every call of the decoy test (verdict before the game) on the published OP Stack contracts.
Writes results/gas.json"""
import sys, os, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from web3 import Web3
from op.chain import Chain, ETH, DAY

root = lambda i: Web3.keccak(text=f"output {i}")
out = {}; HOUR = 3600

# 1. without the test, and through the manager when nobody is sampled
c = Chain(port=8701, q=0, t_verdict=HOUR); c.add_validators(10)
direct = [c.create_game(root(("d", i)), 2000 + i) for i in range(10)]
via = [c.announce(root(("u", i)), 3000 + i, label="propose_not_sampled")[0] for i in range(10)]
c.warp(3.5 * DAY + 1)
for g in direct + via: c.resolve(g)
c.warp(7 * DAY + 1)
for g in direct: c.tx(g.functions.claimCredit(c.proposer), c.proposer, label="claim_root_bond_direct")
for g in via: c.tx(c.manager.functions.collect(g.address), c.proposer, label="collect_root_bond")
out.update(c.gas_mean()); c.stop()

# 2. with sampling
c = Chain(port=8702, q=10000, reward=ETH // 100, t_verdict=HOUR); c.add_validators(10)
c.fund_rewards(10 * ETH)
n = 0
def nxt():
    global n; n += 1; return 5000 + n
hon = []
for i in range(10):                                  # honest proposals: attested, launched, settled
    a, v = c.announce(root(("h", i)), nxt(), label="propose_sampled")
    c.tx(c.manager.functions.attest(a), v, label="attest"); hon.append((a, c.launch(a, label="launch_sampled")))
c.warp(3.5 * DAY + 1)
for a, g in hon: c.resolve(g); c.tx(c.manager.functions.settle(a), c.acc[9], label="settle")
for i in range(5):                                   # decoys that the validator flags
    a, v = c.announce(root(("df", i)), nxt(), label="propose_sampled")
    c.tx(c.manager.functions.flag(a), v, label="flag"); c.declare(a, label="declare_decoy_flagged")
for i in range(5):                                   # decoys that the validator attests and does not escalate
    a, v = c.announce(root(("da", i)), nxt(), label="propose_sampled")
    c.tx(c.manager.functions.attest(a), v, label="attest"); c.declare(a, label="declare_decoy_attested")
    c.warp(DAY + 1); c.tx(c.manager.functions.closeDecoy(a), c.acc[9], label="close_decoy")
for i in range(5):                                   # mislabelled valid roots: the validator escalates and wins
    a, v = c.announce(root(("ml", i)), nxt(), label="propose_sampled")
    c.tx(c.manager.functions.attest(a), v, label="attest"); c.declare(a, label="declare_decoy_attested")
    g = c.escalate(a, v, label="escalate"); c.counter(g, 1, c.acc[21])
    c.warp(3.5 * DAY + 1); c.resolve(g); c.tx(c.manager.functions.settle(a), c.acc[9], label="settle_escalated")
prev, pv = c.announce(root(("b", 0)), nxt(), label="propose_sampled")       # steady state: one call announces and launches the previous
for i in range(1, 11):
    c.tx(c.manager.functions.attest(prev), pv, label="attest")
    prev, pv = c.announce(root(("b", i)), nxt(), launch=[prev], label="propose_sampled_and_launch_previous")
for i in range(5):                                   # proposer that does nothing
    a, v = c.announce(root(("ex", i)), nxt(), label="propose_sampled")
    c.tx(c.manager.functions.attest(a), v, label="attest")
    c.warp(HOUR + DAY + 1); c.tx(c.manager.functions.expire(a), c.acc[9], label="expire")
g = c.create_game(root("x"), 9999)
c.challenge(g, c.acc[22], notify=False)
out.update(c.gas_mean())
out["bond_root_eth"] = c.INIT_BOND / ETH
out["bond_attack_root_eth"] = g.functions.getRequiredBond(2).call() / ETH
c.stop()
json.dump(out, open("results/gas.json", "w"), indent=1)
for k, v in sorted(out.items()): print(f"{k:32s} {v}")
