import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import warnings; warnings.filterwarnings("ignore")
import pytest
from eth_hash.auto import keccak
from sim.harness import Testbed, ETH
from sim.state import Chain, SortedMerkle
from sim.strategies import S0, S1, S2, S3, S7, HONEST
from sim import mech_decoy

N, BOND = 5, ETH


def make():
    tb = Testbed(n_validators=N, stake_wei=10 * ETH, mechanism="decoy", M=1, bond=BOND)
    chain = Chain(size=300, churn=0.05, seed=9)
    return tb, chain


def trigger(tb, chain, vidx, kind="honest"):
    e = chain.advance(fraud=(kind == "fraud"), decoy=(kind == "decoy"))
    idx, trig, cid, root = tb.commit(chain, e, force_target=vidx)
    assert trig
    return e, cid, idx


def test_honest_catches_decoy_and_is_refunded():
    tb, chain = make()
    e, cid, idx = trigger(tb, chain, 0, "decoy")
    rec = tb.run_challenge(chain, e, cid)
    assert rec["verdict_invalid"] and rec["fork_point"] == chain.fork_points[e]
    assert rec["outcome"] == "passed" and rec["stake_delta"] == 0
    assert rec["revoked"]                       # decoy output revoked after reveal


def test_mirror_misses_decoy_and_loses_bond():
    """The reason decoys exist: a sequencer mirror follows the invalid root and says 'valid'."""
    tb, chain = make()
    tb.strategy[tb.validators[1]] = S1
    e, cid, idx = trigger(tb, chain, 1, "decoy")
    rec = tb.run_challenge(chain, e, cid)
    assert rec["verdict_invalid"] is False
    assert rec["outcome"] == "slashed" and rec["stake_delta"] == -BOND
    assert rec.get("dispute") == "decoy_missed"


def test_root_only_misses_decoy():
    tb, chain = make()
    tb.strategy[tb.validators[2]] = S3
    e, cid, idx = trigger(tb, chain, 2, "decoy")
    rec = tb.run_challenge(chain, e, cid)
    assert rec["outcome"] == "slashed"


def test_S7_misconfigured_passes_decoy_but_cannot_dispute_fraud():
    """Matrix cell decoy x S7 = miss: execution is fine so the verdict is right; the broken
    fraud-proof pipeline is only exercised at the dispute stage, which no attention test reaches."""
    tb, chain = make()
    tb.strategy[tb.validators[3]] = S7
    e, cid, idx = trigger(tb, chain, 3, "decoy")
    rec = tb.run_challenge(chain, e, cid)
    assert rec["outcome"] == "passed"
    assert rec["would_dispute_fraud"] is False


def test_honest_epoch_optimistic_pass():
    tb, chain = make()
    e, cid, idx = trigger(tb, chain, 0, "honest")
    rec = tb.run_challenge(chain, e, cid)
    assert rec["verdict_invalid"] is False and rec["outcome"] == "passed"


def test_false_alarm_on_valid_output_is_slashed():
    """A stale validator reports 'invalid' on a valid output: treated as a lost fraud challenge."""
    tb, chain = make()
    for _ in range(10): chain.advance()
    tb.strategy[tb.validators[1]] = S2(10)
    e, cid, idx = trigger(tb, chain, 1, "honest")
    rec = tb.run_challenge(chain, e, cid)
    assert rec["verdict_invalid"] and rec["outcome"] == "slashed" and rec.get("dispute") == "false_alarm"


def test_real_fraud_epoch_alarm_without_decoy_penalty():
    """Q2: an invalid output with NO pre-commit is ordinary fraud. The honest validator's 'invalid'
    verdict stands (alarm), nobody can reveal it as a decoy, and no decoy penalty applies."""
    tb, chain = make()
    e, cid, idx = trigger(tb, chain, 0, "fraud")
    rec = tb.run_challenge(chain, e, cid)
    assert rec["alarm"] and rec["outcome"] == "passed"
    assert not tb.hub.functions.outputs(idx).call()[3]      # not revoked via decoy path
    # proposer cannot retroactively claim it was a decoy: no matching pre-commit exists
    ok = tb.try_tx(tb.contract.functions.revealDecoy(0, keccak(b"x"), keccak(b"y"), idx, 0), tb.proposer)
    assert not ok


def test_Q1_finality_invariant_unrevealed_window_blocks_finalize_and_void_revokes():
    """Q1: if the proposer never reveals, every output in the window is non-finalizable and gets
    revoked when the pre-commit is voided; the proposer bond is burned."""
    tb, chain = make()
    e, cid, idx = trigger(tb, chain, 0, "decoy")
    # post two more honest outputs inside the window [idx, idx+K-1]
    for _ in range(mech_decoy.K_WINDOW - 1):
        e2 = chain.advance()
        tb.commit(chain, e2, trigger=False, M=1000)
    # proposer withholds the reveal; run the verdict but skip reveal
    rec = mech_decoy.run_challenge(tb, chain, e, cid, reveal=False)
    escrow_before = tb.contract.functions.proposerEscrow().call()
    # finality blocked for every index in the window even after the hub's dispute window
    tb.warp(4000)
    for i in range(idx, idx + mech_decoy.K_WINDOW):
        assert not tb.contract.functions.canFinalize(i).call()
        assert not tb.try_tx(tb.hub.functions.finalize(i), tb.deployer)
    # after revealBy passes, anyone voids: whole window revoked, bond burned
    tb.warp(tb.t_resp * 4)
    tb._tx(tb.contract.functions.voidPrecommit(0), tb.validators[1])
    for i in range(idx, idx + mech_decoy.K_WINDOW):
        assert tb.hub.functions.outputs(i).call()[3]        # revoked
    assert tb.contract.functions.proposerEscrow().call() == escrow_before - 5 * ETH


def test_Q1_revealed_decoy_frees_neighbours():
    """After a proper reveal, the other outputs in the window can finalize; the decoy cannot."""
    tb, chain = make()
    e, cid, idx = trigger(tb, chain, 0, "decoy")
    for _ in range(mech_decoy.K_WINDOW - 1):
        e2 = chain.advance(); tb.commit(chain, e2, trigger=False, M=1000)
    tb.run_challenge(chain, e, cid)   # includes reveal
    tb.warp(4000)
    assert not tb.try_tx(tb.hub.functions.finalize(idx), tb.deployer)        # revoked decoy
    for i in range(idx + 1, idx + mech_decoy.K_WINDOW):
        assert tb.contract.functions.canFinalize(i).call()
        assert tb.try_tx(tb.hub.functions.finalize(i), tb.deployer)


def test_offline_timeout():
    tb, chain = make()
    tb.strategy[tb.validators[4]] = S0
    e, cid, idx = trigger(tb, chain, 4, "decoy")
    rec = tb.run_challenge(chain, e, cid)
    assert rec["outcome"] == "timeout" and rec["stake_delta"] == -BOND
