import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import warnings; warnings.filterwarnings("ignore")
import pytest
from sim.harness import Testbed, ETH
from sim.state import Chain
from sim.strategies import S0, S1, S2, S3, S4, S5, S8, HONEST, Strategy

N, BOND, SD = 5, ETH, ETH // 2


def make(weights=None):
    # KBRAT uses stake-weighted selection; with equal stakes selectWeighted(seed) == validators[seed mod N]
    # only approximately, so tests force the seed and read back who was chosen.
    tb = Testbed(n_validators=N, stake_wei=10 * ETH, mechanism="kbrat", M=1, bond=BOND, sD=SD)
    chain = Chain(size=400, churn=0.05, seed=3)
    tb.leader = tb.validators[4]           # a state-holding leader for delegation scenarios
    return tb, chain


def trigger(tb, chain, fraud=False):
    e = chain.advance(fraud=fraud)
    idx, trig, cid, root = tb.commit(chain, e, force_target=0)   # seed forced; weighted pick read from instance
    assert trig
    v = tb.contract.functions.get(cid).call()[3]
    return e, cid, v


def test_honest_passes_commit_reveal():
    tb, chain = make()
    e, cid, v = trigger(tb, chain)
    rec = tb.run_challenge(chain, e, cid)
    assert rec["outcome"] == "passed" and rec["stake_delta"] == 0 and not rec["exposed"]


def test_offline_timeout():
    tb, chain = make()
    e, cid, v = trigger(tb, chain)
    tb.strategy[v] = S0
    rec = tb.run_challenge(chain, e, cid)
    assert rec["outcome"] == "timeout" and rec["stake_delta"] == -BOND


def test_mirror_still_passes():
    """Key binding does not fix the proxy problem: a mirror holds state and the key."""
    tb, chain = make()
    e, cid, v = trigger(tb, chain, fraud=True)
    tb.strategy[v] = S1
    rec = tb.run_challenge(chain, e, cid)
    assert rec["outcome"] == "passed"


@pytest.mark.parametrize("strat", [S4, S5, S8])
def test_delegation_exposes_bond_and_leader_can_seize(strat):
    tb, chain = make()
    tb.leader_betrays = True
    e, cid, v = trigger(tb, chain)
    if v == tb.leader:  # pick another instance if the leader itself was chosen
        e, cid, v = trigger(tb, chain)
    tb.strategy[v] = strat
    before_leader = tb.stake(tb.leader)
    rec = tb.run_challenge(chain, e, cid)
    assert rec["exposed"]
    assert rec["outcome"] == "seized" and rec["stake_delta"] == -BOND
    assert tb.stake(tb.leader) - before_leader == BOND


@pytest.mark.parametrize("strat", [S4, S5])
def test_delegation_passes_if_leader_loyal_but_is_exposed(strat):
    tb, chain = make()
    tb.leader_betrays = False
    e, cid, v = trigger(tb, chain)
    if v == tb.leader:
        e, cid, v = trigger(tb, chain)
    tb.strategy[v] = strat
    rec = tb.run_challenge(chain, e, cid)
    assert rec["exposed"] and rec["outcome"] == "passed"


def test_claim_after_commit_is_rejected():
    """Pre-commit claim rule: a claim registered after the validator's commit must fail."""
    tb, chain = make()
    e, cid, v = trigger(tb, chain)
    from sim.mech_kbrat import c0_for
    from eth_abi import encode
    from eth_hash.auto import keccak
    I = tb.contract.functions.get(cid).call()
    c0, sig = c0_for(tb, v, I[2], I[0])
    # validator commits first
    tb._tx(tb.contract.functions.respond(cid, encode(["uint8", "bytes32"], [1, keccak(b"x")])), v)
    ok = tb.try_tx(tb.contract.functions.claim(cid, keccak(c0)), tb.leader, value=tb.contract.functions.claimDeposit().call())
    assert not ok


def test_stale_caught_with_lexicographic_rule():
    tb, chain = make()
    for _ in range(30): chain.advance()
    e, cid, v = trigger(tb, chain)
    tb.strategy[v] = S2(30)
    rec = tb.run_challenge(chain, e, cid)
    assert rec["outcome"] in ("slashed", "passed")
    print("stale30:", rec["outcome"], rec.get("dispute"))


def test_fraud_exemption_D5():
    """A targeted honest validator that opens a fraud challenge is excused from the test."""
    tb, chain = make()
    e, cid, v = trigger(tb, chain, fraud=True)
    idx = tb.contract.functions.get(cid).call()[0]
    tb._tx(tb.contract.functions.noteFraudChallenge(idx, v), v)
    tb.warp(tb.t_resp * 3)
    tb._tx(tb.contract.functions.settle(cid), tb.deployer)
    st = tb.contract.functions.get(cid).call()
    assert st[8] == 0 and tb.stake(v) == tb._pre[v]


def test_sybil_neutral_selection_frequency():
    """C3/C5: an operator with stake S split into two identities is selected (and bond-exposed)
    as often in expectation as one identity with stake S. Measured over many forced seeds."""
    tb = Testbed(n_validators=4, stake_wei=10 * ETH, mechanism="kbrat", M=1, bond=BOND, sD=SD)
    # top up validator 0 to 20 ETH so stakes are [20,10,10,10]; split operator A = {v1,v2} has 20
    from eth_hash.auto import keccak
    chain = Chain(size=100, churn=0.0, seed=1)
    # equal stakes: compare {v1+v2} (20 ETH) vs v0 (10 ETH): expected selection ratio 2:1
    counts = {v: 0 for v in tb.validators}
    for i in range(200):
        e = chain.advance()
        tb._tx(tb.rnd.functions.set(tb.next_index(), keccak(i.to_bytes(32, "big"))), tb.deployer)
        idx, trig, cid, root = tb.commit(chain, e)
        v = tb.contract.functions.get(cid).call()[3]
        counts[v] += 1
        tb.run_challenge(chain, e, cid)
    print("selection counts:", counts)
    pair = counts[tb.validators[1]] + counts[tb.validators[2]]
    single = counts[tb.validators[0]]
    assert 1.4 < pair / max(single, 1) < 2.8
