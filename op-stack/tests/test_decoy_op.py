import sys, os, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from web3 import Web3
from eth_abi import encode
from op.chain import Chain, ETH, DAY
from op.withdrawal import withdrawal, output_with_withdrawal

PORT = [8610]
HOUR = 3600
def chain(**kw):
    PORT[0] += 1
    kw.setdefault("t_verdict", HOUR)
    c = Chain(port=PORT[0], **kw); c.add_validators(5); return c

def root(i): return Web3.keccak(text=f"output {i}")
CHALLENGER_WINS, DEFENDER_WINS = 1, 2
OPEN, LAUNCHED, DECLARED, ESCALATED, DONE = 1, 2, 3, 4, 5
ZERO = "0x" + "00" * 20
def in_factory(c, r, n): return c.factory.functions.games(0, r, encode(["uint256"], [n])).call()[0] != ZERO


def test_honest_proposal_is_attested_then_launched_and_settled_by_the_game():
    c = chain(gas_price=0)
    b0 = c.bal(c.proposer)
    i, v = c.announce(root(1), 2000)
    assert v in c.validators and c.stake(v) == 9 * ETH                 # bond locked
    assert not in_factory(c, root(1), 2000)                            # no game yet: nothing to follow
    with pytest.raises(Exception): c.launch(i)                         # not before the verdict
    c.tx(c.manager.functions.attest(i), v, label="attest")
    g = c.launch(i)
    assert in_factory(c, root(1), 2000) and g.functions.gameCreator().call() == c.manager.address
    c.warp(3.5 * DAY + 1)
    assert c.resolve(g) == DEFENDER_WINS
    c.tx(c.manager.functions.settle(i), c.acc[9], label="settle")
    assert c.stake(v) == 10 * ETH and c.ann(i)["outcome"] == 0 and c.ann(i)["state"] == DONE
    c.warp(7 * DAY + 1)
    c.tx(c.manager.functions.collect(g.address), c.acc[9], label="collect")
    assert c.bal(c.proposer) == b0                                     # the root bond is back
    c.stop()


def test_decoy_that_the_validator_flags_never_becomes_a_game():
    c = chain(reward=ETH // 100, gas_price=0)
    c.fund_rewards(ETH)
    bad = root("decoy")
    n0 = c.factory.functions.gameCount().call(); b0 = c.bal(c.proposer)
    i, v = c.announce(bad, 2000)
    bv = c.bal(v)
    c.tx(c.manager.functions.flag(i), v, label="flag")
    c.declare(i)
    assert c.ann(i)["outcome"] == 0 and c.stake(v) == 10 * ETH and c.bal(v) - bv == ETH // 100      # passed, with the reward
    assert c.bal(c.proposer) == b0                                     # the announcement bond returned at once
    assert c.factory.functions.gameCount().call() == n0 and not in_factory(c, bad, 2000)
    with pytest.raises(Exception): c.launch(i)                         # a declared decoy cannot be launched
    c.stop()


def test_decoy_that_the_validator_attests_costs_its_bond():
    c = chain(gas_price=0)
    bad = root("decoy"); b0 = c.bal(c.proposer)
    i, v = c.announce(bad, 2000)
    c.tx(c.manager.functions.attest(i), v)
    c.declare(i)
    assert c.ann(i)["state"] == DECLARED and c.stake(v) == 9 * ETH
    with pytest.raises(Exception): c.tx(c.manager.functions.closeDecoy(i), c.acc[9])     # the validator may still escalate
    c.warp(DAY + 1)
    c.tx(c.manager.functions.closeDecoy(i), c.acc[9], label="close_decoy")
    assert c.ann(i)["outcome"] == 2 and c.stake(v) == 9 * ETH
    assert c.bal(c.proposer) == b0 and not in_factory(c, bad, 2000)    # bond and attack fund returned, no game
    with pytest.raises(Exception): c.escalate(i, v)
    c.stop()


def test_silent_validator_loses_its_bond_on_a_proposal_and_on_a_decoy():
    c = chain()
    i, v = c.announce(root(1), 2000)
    j, w = c.announce(root("decoy"), 2001)
    with pytest.raises(Exception): c.declare(j)                        # not before the verdict or the deadline
    c.warp(HOUR + 1)
    with pytest.raises(Exception): c.tx(c.manager.functions.attest(i), v)                # late
    c.launch(i); c.declare(j)
    assert c.ann(i)["outcome"] == 1 and c.ann(j)["outcome"] == 1
    assert not in_factory(c, root("decoy"), 2001)
    c.stop()


def test_proposer_that_labels_a_valid_root_a_decoy_loses_to_an_escalation():
    c = chain(gas_price=0)
    good = root(1)
    i, v = c.announce(good, 2000)
    c.tx(c.manager.functions.attest(i), v)
    bv = c.bal(v); bp = c.bal(c.proposer)
    c.declare(i)
    g = c.escalate(i, v)
    assert c.ann(i)["state"] == ESCALATED and g.functions.claimData(1).call()[2] == c.manager.address    # countered at birth
    c.counter(g, 1, c.acc[7])                        # any honest party answers the counter claim against a valid root
    c.warp(3.5 * DAY + 1)
    assert c.resolve(g) == DEFENDER_WINS
    c.tx(c.manager.functions.settle(i), c.acc[9], label="settle")
    assert c.ann(i)["outcome"] == 0 and c.stake(v) == 10 * ETH
    c.warp(7 * DAY + 1)
    c.tx(c.manager.functions.collect(g.address), c.acc[9])
    assert c.bal(v) - bv == c.INIT_BOND               # its own root bond back, plus the announcement bond of the proposer
    need = g.functions.getRequiredBond(2).call()
    assert bp - c.bal(c.proposer) == need             # the proposer lost the counter claim; its announcement bond went to the validator
    c.stop()


def test_validator_that_escalates_a_real_decoy_is_slashed_if_the_challenge_is_played():
    for answered in (None, True, False):
        c = chain(gas_price=0)
        bad = root("decoy"); bp = c.bal(c.proposer)
        i, v = c.announce(bad, 2000)
        c.tx(c.manager.functions.attest(i), v); bv = c.bal(v)
        c.declare(i)
        g = c.escalate(i, v)
        if answered is not None:
            k = c.counter(g, 1, v)                   # the validator defends the decoy against the counter claim
            if answered: c.counter(g, k, c.proposer)
        c.warp(3.5 * DAY + 1)
        st = c.resolve(g)
        c.tx(c.manager.functions.settle(i), c.acc[9])
        c.warp(7 * DAY + 1)
        c.tx(c.manager.functions.collect(g.address), c.acc[9])
        if answered: c.tx(g.functions.claimCredit(c.proposer), c.proposer)     # its own move and the bond that it countered
        if answered is False:
            # nobody plays the challenging side: the same failure as for any invalid proposal that nobody disputes
            assert st == DEFENDER_WINS and c.ann(i)["outcome"] == 0
        else:
            assert st == CHALLENGER_WINS and c.ann(i)["outcome"] == 2 and c.stake(v) == 9 * ETH
            assert bv - c.bal(v) >= c.INIT_BOND      # the root bond that it posted is gone
            assert c.bal(c.proposer) >= bp + c.INIT_BOND - 1           # the proposer won it
            assert c.anchor() == (c.ANCHOR_ROOT, c.ANCHOR_BLOCK)
        c.stop()


def test_real_fraud_is_settled_by_its_game():
    c = chain()
    i, v = c.announce(root("fraud a"), 2000); c.tx(c.manager.functions.attest(i), v)
    j, w = c.announce(root("fraud b"), 2001); c.tx(c.manager.functions.flag(j), w)
    ga, gb = c.launch(i), c.launch(j)                # a malicious proposer launches both
    c.challenge(ga, c.acc[7], notify=False); c.challenge(gb, c.acc[7], notify=False)
    c.warp(3.5 * DAY + 1)
    assert c.resolve(ga) == CHALLENGER_WINS and c.resolve(gb) == CHALLENGER_WINS
    c.tx(c.manager.functions.settle(i), c.acc[9]); c.tx(c.manager.functions.settle(j), c.acc[9])
    assert c.ann(i)["outcome"] == 2 and c.ann(j)["outcome"] == 0
    c.stop()


def test_false_alarm_loses_the_bond():
    c = chain()
    i, v = c.announce(root(1), 2000)
    c.tx(c.manager.functions.flag(i), v)
    g = c.launch(i)
    c.warp(3.5 * DAY + 1)
    assert c.resolve(g) == DEFENDER_WINS
    c.tx(c.manager.functions.settle(i), c.acc[9])
    assert c.ann(i)["outcome"] == 2 and c.stake(v) == 9 * ETH
    c.stop()


def test_game_that_another_party_created_first_is_adopted():
    c = chain(gas_price=0)
    b0 = c.bal(c.proposer)
    i, v = c.announce(root(1), 2000)
    g0 = c.create_game(root(1), 2000, frm=c.acc[7])  # somebody sees the announcement and creates the game itself
    c.tx(c.manager.functions.attest(i), v)
    g = c.launch(i)
    assert g.address == g0.address and c.bal(c.proposer) == b0         # same game, bond refunded
    c.warp(3.5 * DAY + 1); c.resolve(g)
    c.tx(c.manager.functions.settle(i), c.acc[9])
    assert c.ann(i)["outcome"] == 0
    c.stop()


def test_proposer_that_does_nothing_after_a_verdict_releases_the_validator_and_forfeits_the_root_bond():
    c = chain(gas_price=0)
    b0 = c.bal(c.proposer)
    i, v = c.announce(root(1), 2000)
    v0 = c.bal(v)
    c.tx(c.manager.functions.attest(i), v)
    with pytest.raises(Exception): c.tx(c.manager.functions.expire(i), c.acc[9])
    c.warp(HOUR + DAY + 1)
    c.tx(c.manager.functions.expire(i), c.acc[9], label="expire")
    assert c.ann(i)["outcome"] == 5 and c.stake(v) == 10 * ETH
    assert c.bal(c.proposer) == b0 - c.INIT_BOND and c.bal(v) == v0 + c.INIT_BOND
    c.stop()


def test_expiry_without_a_verdict_fails_the_validator_and_returns_the_root_bond():
    c = chain(gas_price=0)
    b0 = c.bal(c.proposer)
    i, v = c.announce(root(1), 2000)
    v0 = c.bal(v)
    c.warp(HOUR + DAY + 1)
    c.tx(c.manager.functions.expire(i), c.acc[9], label="expire")
    assert c.ann(i)["outcome"] == 1 and c.stake(v) == 9 * ETH
    assert c.bal(c.proposer) == b0 and c.bal(v) == v0
    c.stop()


def test_unsampled_proposal_creates_its_game_at_once_and_the_draw_is_known_before():
    c = chain(q=0, gas_price=0)
    assert c.next() is None
    g, v = c.announce(root(1), 2000)
    assert v is None and in_factory(c, root(1), 2000) and c.manager.functions.count().call() == 0
    c.warp(3.5 * DAY + 1); c.resolve(g); c.warp(7 * DAY + 1)
    b = c.bal(c.proposer)
    c.tx(c.manager.functions.collect(g.address), c.acc[9]); assert c.bal(c.proposer) - b == c.INIT_BOND
    c.stop()
    c = chain(q=5000)
    # the proposer reads the draw first; a call that expects another draw is refused, which keeps a decoy that
    # was meant for a sampled validator from becoming a game
    for k in range(12):
        nxt = c.next()
        wrong = c.validators[0] if nxt is None else "0x" + "00" * 20
        with pytest.raises(Exception):
            c.tx(c.manager.functions.propose(root(("w", k)), 2100 + k, wrong, []), c.proposer, value=c.INIT_BOND)
        r, v = c.announce(root(("r", k)), 2100 + k)
        assert v == nxt and in_factory(c, root(("r", k)), 2100 + k) == (nxt is None)
    c.stop()


def test_roles_and_batched_launch():
    c = chain(gas_price=0)
    i, v = c.announce(root(1), 2000)
    other = next(x for x in c.validators if x != v)
    with pytest.raises(Exception): c.tx(c.manager.functions.attest(i), other)            # only the sampled validator
    with pytest.raises(Exception): c.tx(c.manager.functions.declareDecoy(i, root("x")), c.acc[7])
    with pytest.raises(Exception): c.tx(c.manager.functions.launch(i, root(1), 2000), c.acc[7])       # only the proposer
    c.tx(c.manager.functions.flag(i), v)
    with pytest.raises(Exception): c.tx(c.manager.functions.attest(i), v)                # one verdict
    with pytest.raises(Exception): c.tx(c.manager.functions.launch(i, root(2), 2000), c.proposer)     # the announced root only
    j, w = c.announce(root(2), 2001, launch=[i])     # launches the earlier announcement in the same call
    assert in_factory(c, root(1), 2000) and c.ann(i)["state"] == LAUNCHED and not in_factory(c, root(2), 2001)
    with pytest.raises(Exception): c.launch(i)
    c.stop()


def test_sampling_probability():
    c = chain(q=2500, bond=ETH // 100)
    n = sum(1 for i in range(200) if c.announce(root(i), 3000 + i)[1])
    assert c.manager.functions.count().call() == n
    assert 30 <= n <= 72                                               # 200 draws at 0.25: mean 50, sd 6.1
    c.stop()


def test_withdrawal_cannot_be_proven_against_a_decoy():
    """A decoy carries a withdrawal of 100 ETH that never happened. It is never a game, so the portal has nothing
    to prove against. If the validator escalates, the game is countered at birth and the withdrawal is rejected."""
    c = chain()
    thief = c.acc[8]
    w = withdrawal(0, thief, thief, 100 * ETH)
    bad, orp, proof = output_with_withdrawal(w)
    i, v = c.announce(bad, 2000)
    c.tx(c.manager.functions.attest(i), v)
    c.declare(i)
    n = c.factory.functions.gameCount().call()
    assert not in_factory(c, bad, 2000)
    with pytest.raises(Exception): c.tx(c.portal.functions.proveWithdrawalTransaction(w, n, orp, proof), thief)
    g = c.escalate(i, v)
    c.warp(60)
    c.tx(c.portal.functions.proveWithdrawalTransaction(w, n, orp, proof), thief)
    c.warp(3.5 * DAY + 1); assert c.resolve(g) == CHALLENGER_WINS
    c.warp(8 * DAY)
    with pytest.raises(Exception): c.tx(c.portal.functions.finalizeWithdrawalTransaction(w), thief)
    assert c.anchor() == (c.ANCHOR_ROOT, c.ANCHOR_BLOCK)
    c.stop()


def test_escalation_works_when_the_attack_fund_is_too_small():
    """A deployment whose attack fund does not cover the bond of a counter claim must not block the validator."""
    c = chain(attack_fund=ETH // 100, gas_price=0)
    i, v = c.announce(root(1), 2000)
    c.tx(c.manager.functions.attest(i), v)
    bp = c.bal(c.proposer)
    c.declare(i)
    g = c.escalate(i, v)
    assert g.functions.claimDataLen().call() == 1 and c.bal(c.proposer) == bp       # no counter claim, fund returned
    c.warp(3.5 * DAY + 1); assert c.resolve(g) == DEFENDER_WINS
    c.tx(c.manager.functions.settle(i), c.acc[9])
    assert c.ann(i)["outcome"] == 0
    c.stop()


def test_escalation_that_the_factory_refuses_releases_the_validator():
    """The factory creates no game for a block at or below the anchor state. A proposer
    could announce a valid root for an old block, wait until the anchor state passed it, call the root a decoy, and
    the validator that attested it could not escalate."""
    c = chain(gas_price=0, t_verdict=6 * HOUR)
    later = c.create_game(root("later"), 6000, frm=c.proposer)        # a root for a later block, straight to the factory
    c.warp(3 * DAY)
    i, v = c.announce(root("older and valid"), 5500)
    c.tx(c.manager.functions.attest(i), v)
    c.warp(0.5 * DAY + 3 * HOUR + 60)
    assert c.resolve(later) == DEFENDER_WINS and c.anchor()[1] == 6000
    bv = c.bal(v); bp = c.bal(c.proposer)
    c.declare(i)
    with pytest.raises(Exception): c.create_game(root("older and valid"), 5500, frm=c.acc[7])       # the factory refuses
    r = c.tx(c.manager.functions.escalate(i, *c.roots[i]), v, value=c.INIT_BOND, label="escalate_refused")
    assert c.ann(i)["state"] == DONE and c.ann(i)["outcome"] == 5 and c.stake(v) == 10 * ETH       # released
    assert c.bal(v) == bv and c.bal(c.proposer) == bp + c.INIT_BOND    # every fund returned, with the announcement bond
    assert c.bal(c.manager.address) == 0
    c.stop()


def test_validator_cannot_force_a_refusal_by_sending_little_gas():
    c = chain(gas_price=0)
    i, v = c.announce(root("decoy"), 2000)
    c.tx(c.manager.functions.attest(i), v)
    c.declare(i)
    fn = c.manager.functions.escalate(i, *c.roots[i])
    released = 0
    for gas in range(60_000, 760_000, 10_000):
        try:
            h = fn.transact({"from": v, "value": c.INIT_BOND, "gas": gas, "gasPrice": 0})
            ok = c.w3.eth.wait_for_transaction_receipt(h)["status"] == 1
        except Exception: ok = False
        if ok:
            released += c.ann(i)["outcome"] == 5
            break
    assert ok and released == 0 and c.ann(i)["state"] == ESCALATED    # the first call that succeeds creates the game
    assert in_factory(c, root("decoy"), 2000)
    c.stop()
