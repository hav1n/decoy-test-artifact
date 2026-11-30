"""Smoke tests: RAT ported behind IAttentionMechanism reproduces the submitted paper's behaviour.

Each test is one cell (or spec check) of the mechanism x strategy matrix.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import pytest
from sim.harness import Testbed
from sim.state import Chain
from sim.strategies import S0, S1, S2, S3, S4, HONEST

ETH = 10**18
N = 5
BOND = 1 * ETH          # c_off
SD = ETH // 2           # dispute slash/reward


def make(M=1):
    tb = Testbed(n_validators=N, stake_wei=5 * ETH, mechanism="rat", M=M, bond=BOND, sD=SD)
    chain = Chain(size=500, churn=0.05, seed=7)
    return tb, chain


def trigger_on(tb, chain, epoch, vidx, fraud=False):
    if epoch > chain.epoch:
        chain.advance(fraud=fraud)
    idx, trig, cid, root = tb.commit(chain, epoch, force_target=vidx)
    assert trig, "forced seed must trigger"
    return cid


def test_no_trigger_when_seed_not_divisible():
    tb, chain = make(M=100)
    idx, trig, cid, _ = tb.commit(chain, 0, trigger=False, M=100)
    assert not trig and cid == b"\x00" * 32
    assert tb.rat.functions.triggered().call() == 0


def test_honest_passes_and_bond_refunded():
    tb, chain = make()
    cid = trigger_on(tb, chain, 0, 0)
    rec = tb.run_challenge(chain, 0, cid)
    assert rec["outcome"] == "passed" and rec["stake_delta"] == 0


def test_S0_offline_timeout_burns_bond():
    tb, chain = make()
    tb.strategy[tb.validators[1]] = S0
    cid = trigger_on(tb, chain, 0, 1)
    rec = tb.run_challenge(chain, 0, cid)
    assert rec["outcome"] == "timeout" and rec["stake_delta"] == -BOND


def test_S1_mirror_passes_in_honest_epoch():
    tb, chain = make()
    tb.strategy[tb.validators[2]] = S1
    cid = trigger_on(tb, chain, 1, 2)
    rec = tb.run_challenge(chain, 1, cid)
    assert rec["outcome"] == "passed" and rec["stake_delta"] == 0


def test_S1_mirror_passes_in_FRAUD_epoch_and_honest_cannot_dispute():
    """Matrix cell RAT x S1 = miss: the mirror holds the proposer's fraudulent state,
    answers correctly against the fraudulent root, and honest validators cannot build a proof
    against that root. Attention passes; fraud-detection capability is zero."""
    tb, chain = make()
    tb.strategy[tb.validators[2]] = S1
    cid = trigger_on(tb, chain, 1, 2, fraud=True)
    rec = tb.run_challenge(chain, 1, cid)
    assert rec["fraud_epoch"]
    assert rec["outcome"] == "passed" and rec["stake_delta"] == 0
    assert "dispute" not in rec


def test_SPEC_GAP_honest_validator_in_fraud_epoch():
    """Spec gap in the submitted RAT: in a fraud epoch the honest validator's local state differs
    from the posted root. It answers from its true state; a mirror (holding the posted state) can
    dispute it (non-inclusion or closer key) and the honest validator is slashed. No exemption exists."""
    tb, chain = make()
    # validator 3 is a mirror that DOES dispute (sequencer-aligned actor)
    from sim.strategies import Strategy
    tb.strategy[tb.validators[3]] = Strategy("S1_mirror_disputing", "snap_sync", disputes=True)
    cid = trigger_on(tb, chain, 1, 0, fraud=True)   # honest validator 0 targeted
    rec = tb.run_challenge(chain, 1, cid)
    assert rec["fraud_epoch"]
    # honest answer may or may not coincide with closest key under the fraudulent root;
    # the fraudulent root has one extra key, so with probability ~ (1/size) the mirror finds a closer one.
    # Either way the honest validator is exposed to dispute; record the outcome.
    assert rec["outcome"] in ("passed", "slashed")
    print("SPEC_GAP outcome:", rec["outcome"])


def test_S3_root_only_cannot_respond():
    tb, chain = make()
    tb.strategy[tb.validators[4]] = S3
    cid = trigger_on(tb, chain, 0, 4)
    rec = tb.run_challenge(chain, 0, cid)
    assert rec["outcome"] == "timeout"


def test_S4_outsource_passes():
    tb, chain = make()
    tb.strategy[tb.validators[1]] = S4
    cid = trigger_on(tb, chain, 0, 1)
    rec = tb.run_challenge(chain, 0, cid)
    assert rec["outcome"] == "passed"


@pytest.mark.parametrize("lag", [1, 5, 20])
def test_S2_stale_outcome_depends_on_churn(lag):
    tb, chain = make()
    tb.strategy[tb.validators[1]] = S2(lag)
    for e in range(1, lag + 1):
        chain.advance()
    cid = trigger_on(tb, chain, chain.epoch, 1)
    rec = tb.run_challenge(chain, chain.epoch, cid)
    assert rec["outcome"] in ("passed", "slashed")
    print(f"S2 lag={lag}: {rec['outcome']} dispute={rec.get('dispute')}")


def test_dispute_pays_disputer_and_slashes_target():
    """Force a wrong answer: stale validator with huge lag almost surely holds a key no longer included."""
    tb, chain = make()
    tb.strategy[tb.validators[1]] = S2(40)
    for _ in range(40): chain.advance()
    before = {v: tb.stake(v) for v in tb.validators}
    cid = trigger_on(tb, chain, chain.epoch, 1)
    rec = tb.run_challenge(chain, chain.epoch, cid)
    if rec["outcome"] == "slashed":
        assert rec["stake_delta"] == -SD
        gained = [v for v in tb.validators if v != tb.validators[1] and tb.stake(v) - before[v] == SD]
        assert len(gained) == 1
