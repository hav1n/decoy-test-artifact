"""Gas of every call of the decoy test on the published OP Stack contracts, with ten validators.
Writes results/live_gas.json"""
import sys, os, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from web3 import Web3
from op.chain import Chain, ETH, DAY
from op.withdrawal import withdrawal, output_with_withdrawal

root = lambda i: Web3.keccak(text=f"output {i}")
out = {}

# 1. proposal without the attention layer, and through the manager without sampling. The root bond of a proposal
#    that stood is owed to the creator of the game: the proposer itself, or the manager, which passes it on.
c = Chain(live=True, port=8701, q=0); c.add_validators(10)
direct = [c.create_game(root(("d", i)), 2000 + i) for i in range(10)]
via = [c.propose(root(("u", i)), 3000 + i, label="propose_not_sampled")[0] for i in range(10)]
c.warp(3.5 * DAY + 1)
for g in direct + via: c.resolve(g)
c.warp(7 * DAY + 1)
for g in direct: c.tx(g.functions.claimCredit(c.proposer), c.proposer, label="claim_root_bond_direct")
for g in via: c.tx(c.manager.functions.collect(g.address), c.proposer, label="collect_root_bond")
out.update(c.gas_mean()); c.stop()

c = Chain(live=True, port=8702, q=10000, reward=ETH // 100); c.add_validators(10)
c.fund_rewards(10 * ETH)
n = 0
# honest proposals, attested, resolved, settled
hon = []
for i in range(10):
    g, v = c.propose(root(i), 2000 + n, label="propose_sampled"); n += 1
    c.attest(g, v); hon.append((g, v))
c.warp(3.5 * DAY + 1)
for g, v in hon:
    c.resolve(g); c.tx(c.manager.functions.settle(g.address), v, label="settle")
# decoys caught by a real challenge of the sampled validator
for i in range(5):
    bad = root(("decoy", i))
    p, salt = c.precommit(bad, 2000 + n)
    g, v = c.propose(bad, 2000 + n, label="propose_sampled"); n += 1
    c.challenge(g, v)
    c.reveal(p, salt, g, label="reveal")
    c.warp(3.5 * DAY + 1); c.resolve(g); c.tx(c.manager.functions.settle(g.address), v, label="settle")
    c.tx(c.manager.functions.claimPrize(p), c.acc[9], label="claim_prize")
    c.warp(7 * DAY + 1)
    c.tx(g.functions.claimCredit(v), v, label="claim_credit")
# decoys that another party challenged first: the sampled validator points to that claim
for i in range(5):
    bad = root(("second", i))
    p, salt = c.precommit(bad, 2000 + n)
    g, v = c.propose(bad, 2000 + n, label="propose_sampled"); n += 1
    c.challenge(g, c.acc[21], notify=False)
    c.tx(c.manager.functions.challenged(g.address, 1), v, label="challenged_other")
    c.reveal(p, salt, g, label="reveal")
    c.warp(3.5 * DAY + 1); c.resolve(g); c.tx(c.manager.functions.settle(g.address), v, label="settle")
# decoys missed: the manager counters the root at the reveal
for i in range(5):
    bad = root(("missed", i))
    p, salt = c.precommit(bad, 2000 + n)
    g, v = c.propose(bad, 2000 + n, label="propose_sampled"); n += 1
    c.attest(g, v)
    c.reveal(p, salt, g, label="reveal_self_challenge")
    c.warp(3.5 * DAY + 1); c.resolve(g); c.tx(c.manager.functions.settle(g.address), v, label="settle_slashed")
    c.warp(7 * DAY + 1)
    c.tx(c.manager.functions.collect(g.address), c.acc[9], label="collect")
# silent validators
for i in range(5):
    g, v = c.propose(root(("s", i)), 2000 + n, label="propose_sampled"); n += 1
    c.warp(6 * 3600 + 1); c.tx(c.manager.functions.timeout(g.address), c.acc[9], label="timeout")
# withheld reveal: void a window with 4 proposals
bad = root("withheld")
p, salt = c.precommit(bad, 2000 + n)
gs = []
for i in range(4):
    g, v = c.propose(bad if i == 1 else root(("w", i)), 2000 + n, label="propose_sampled"); n += 1
    c.attest(g, v); gs.append(g.address)
c.warp(3 * DAY + 1)
c.tx(c.manager.functions.voidWindow(p), c.acc[9], label="void_window")
c.tx(c.manager.functions.blacklistVoid(p, gs), c.acc[9], label="blacklist_void_4_games")      # blacklists and counters each game
assert all(c.game(a).functions.claimDataLen().call() == 2 for a in gs)
# withdrawal on the portal, for scale
thief = c.acc[8]; w = withdrawal(0, thief, thief, ETH)
r, orp, proof = output_with_withdrawal(w)
g, v = c.propose(r, 2000 + n, label="propose_sampled"); c.attest(g, v); c.warp(60)
gi = c.factory.functions.gameCount().call() - 1
c.tx(c.portal.functions.proveWithdrawalTransaction(w, gi, orp, proof), thief, label="prove_withdrawal")
out.update(c.gas_mean())
out["bond_root_eth"] = c.INIT_BOND / ETH
out["bond_attack_root_eth"] = g.functions.getRequiredBond(2).call() / ETH
out["bond_counter_eth"] = g.functions.getRequiredBond(4).call() / ETH
c.stop()
json.dump(out, open("results/live_gas.json", "w"), indent=1)
for k, v in out.items(): print(f"{k:28s} {v}")
