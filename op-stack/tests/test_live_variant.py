import sys, os, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from web3 import Web3
from op.chain import Chain, ETH, DAY
from op.withdrawal import withdrawal, output_with_withdrawal

PORT = [8510]
def chain(**kw):
    PORT[0] += 1
    c = Chain(port=PORT[0], live=True, **kw); c.add_validators(5); return c

def root(i): return Web3.keccak(text=f"output {i}")
IN_PROGRESS, CHALLENGER_WINS, DEFENDER_WINS = 0, 1, 2


def test_honest_proposal_attested_and_settled_by_the_game():
    c = chain()
    g, v = c.propose(root(1), 2000)
    assert v in c.validators and c.stake(v) == 9 * ETH          # bond locked
    c.attest(g, v)
    c.warp(3.5 * DAY + 1)
    assert c.resolve(g) == DEFENDER_WINS
    c.tx(c.manager.functions.settle(g.address), v, label="settle")
    assert c.stake(v) == 10 * ETH and c.inst(g)['outcome'] == 0
    # the root bond of a proposal that stood is owed to the manager, which created the game, and returns to the proposer
    c.warp(7 * DAY + 1)
    b = c.bal(c.proposer)
    c.tx(c.manager.functions.collect(g.address), c.acc[9], label="collect")
    assert c.bal(c.proposer) - b == c.INIT_BOND
    c.stop()


def test_decoy_caught_by_a_real_challenge():
    c = chain(reward=ETH // 100, gas_price=0)
    c.fund_rewards(ETH)
    bad = root("decoy")
    p, salt = c.precommit(bad, 2000)
    g, v = c.propose(bad, 2000)
    before = c.bal(v)
    c.challenge(g, v)
    b = c.bal(c.proposer)
    c.reveal(p, salt, g)
    assert c.bal(c.proposer) - b == ETH                                           # the whole deposit returns
    assert c.inst(g)["decoy"] and not c.inst(g)["settled"]
    assert g.functions.claimDataLen().call() == 2                                # the manager did not add a claim
    with pytest.raises(Exception): c.tx(c.manager.functions.claimPrize(p), c.acc[9])       # not before the game is won
    c.warp(3.5 * DAY + 1)
    assert c.resolve(g) == CHALLENGER_WINS
    assert c.anchor() == (c.ANCHOR_ROOT, c.ANCHOR_BLOCK)                         # the decoy did not become the anchor state
    c.tx(c.manager.functions.settle(g.address), c.acc[9], label="settle")
    assert c.inst(g)["outcome"] == 0 and c.stake(v) == 10 * ETH
    assert g.functions.claimData(0).call()[1] == v                               # the game rewards the validator for the root
    c.tx(c.manager.functions.claimPrize(p), c.acc[9], label="claim_prize")
    with pytest.raises(Exception): c.tx(c.manager.functions.claimPrize(p), c.acc[9])       # only once
    c.warp(7 * DAY + 1)
    c.tx(g.functions.claimCredit(v), v, label="claim_credit")
    assert c.bal(v) - before == c.INIT_BOND + ETH // 100                         # root bond of the decoy plus the prize
    c.stop()


def test_decoy_missed_validator_slashed_and_manager_counters_the_decoy():
    c = chain(reward=ETH // 100, gas_price=0)
    c.fund_rewards(ETH)
    bad = root("decoy")
    p, salt = c.precommit(bad, 2000)
    g, v = c.propose(bad, 2000)
    c.attest(g, v)                                   # a mirror says valid
    claim = Web3.keccak(text="output at the midpoint, known to the proposer")
    b = c.bal(c.proposer)
    c.reveal(p, salt, g, claim=claim, label="reveal_self_challenge")
    need = g.functions.getRequiredBond(2).call()
    assert c.bal(c.proposer) - b == ETH - need                                    # deposit back, less the bond of the counter claim
    cd = g.functions.claimData(1).call()
    assert cd[2] == c.manager.address and cd[4] == claim
    c.warp(3.5 * DAY + 1)
    assert c.resolve(g) == CHALLENGER_WINS
    c.tx(c.manager.functions.settle(g.address), c.acc[9], label="settle")
    assert c.inst(g)["outcome"] == 2 and c.stake(v) == 9 * ETH
    pool = c.manager.functions.rewardPool().call()
    c.tx(c.manager.functions.claimPrize(p), c.acc[9])                             # the manager won the root itself: no prize
    assert c.manager.functions.rewardPool().call() == pool
    c.warp(7 * DAY + 1)
    b = c.bal(c.proposer)
    c.tx(c.manager.functions.collect(g.address), c.acc[9], label="collect")
    assert c.bal(c.proposer) - b == c.INIT_BOND + need
    c.stop()


def test_lazy_validator_that_defends_a_revealed_decoy_is_slashed_if_the_challenge_is_played():
    """After the reveal, a validator that attested the decoy counters the claim of the manager to save its bond.
    If the challenging side answers, the game is still won by the challenger. If nobody answers, the validator
    escapes: the penalty needs one party that plays the challenge to the end."""
    for answered in (True, False):
        c = chain()
        bad = root("decoy")
        p, salt = c.precommit(bad, 2000)
        g, v = c.propose(bad, 2000); c.attest(g, v)
        c.reveal(p, salt, g)
        i = c.counter(g, 1, v)                       # the validator defends the decoy
        if answered: c.counter(g, i, c.proposer)     # the challenger of the proposer answers
        c.warp(3.5 * DAY + 1)
        st = c.resolve(g)
        c.tx(c.manager.functions.settle(g.address), c.acc[9])
        if answered:
            assert st == CHALLENGER_WINS and c.inst(g)["outcome"] == 2 and c.stake(v) == 9 * ETH
            assert c.anchor() == (c.ANCHOR_ROOT, c.ANCHOR_BLOCK)
        else:
            assert st == DEFENDER_WINS and c.inst(g)["outcome"] == 0 and c.stake(v) == 10 * ETH
            assert c.portal.functions.disputeGameBlacklist(g.address).call()      # withdrawals stay blocked
            assert c.anchor() == (bad, 2000)                                      # the registry of this release adopts the decoy
        c.stop()


def test_proposer_cannot_slash_a_validator_by_labelling_a_valid_proposal_as_decoy():
    c = chain()
    good = root(1)
    p, salt = c.precommit(good, 2000)
    g, v = c.propose(good, 2000)
    c.attest(g, v)                                   # correct verdict
    c.reveal(p, salt, g)                             # the manager now attacks a valid root
    c.counter(g, 1, c.acc[7])                        # any honest party counters that attack and wins its bond
    c.warp(3.5 * DAY + 1)
    assert c.resolve(g) == DEFENDER_WINS
    c.tx(c.manager.functions.settle(g.address), c.acc[9])
    assert c.inst(g)["outcome"] == 0 and c.stake(v) == 10 * ETH
    c.stop()


def test_verdict_window_must_close_before_a_reveal():
    c = chain()
    bad = root("decoy")
    p, salt = c.precommit(bad, 2000)
    g, v = c.propose(bad, 2000)
    with pytest.raises(Exception): c.reveal(p, salt, g)
    c.warp(6 * 3600 + 1)
    c.reveal(p, salt, g)
    c.warp(3.5 * DAY); c.resolve(g)
    c.tx(c.manager.functions.settle(g.address), c.acc[9])
    assert c.inst(g)["outcome"] == 1 and c.stake(v) == 9 * ETH                  # silent on a decoy
    c.stop()


def test_silent_validator_times_out():
    c = chain()
    g, v = c.propose(root(1), 2000)
    with pytest.raises(Exception): c.tx(c.manager.functions.timeout(g.address), c.acc[9])
    c.warp(6 * 3600 + 1)
    c.tx(c.manager.functions.timeout(g.address), c.acc[9], label="timeout")
    assert c.stake(v) == 9 * ETH and c.inst(g)['outcome'] == 1
    c.stop()


def test_real_fraud_attested_by_a_lazy_validator_is_slashed_after_the_game():
    c = chain()
    g, v = c.propose(root("fraud"), 2000)        # no pre-commitment: a real invalid proposal
    c.attest(g, v)
    other = next(x for x in c.validators if x != v)
    c.challenge(g, other, notify=False)          # an honest validator challenges in the game
    c.warp(3.5 * DAY + 1)
    assert c.resolve(g) == CHALLENGER_WINS
    c.tx(c.manager.functions.settle(g.address), c.acc[9], label="settle")
    assert c.stake(v) == 9 * ETH and c.inst(g)['outcome'] == 2
    c.stop()


def test_false_alarm_loses_the_game_bond_and_the_attention_bond():
    c = chain()
    g, v = c.propose(root(1), 2000)                   # valid proposal
    before = c.bal(v)
    ci = c.challenge(g, v)                            # a stale validator challenges it
    c.counter(g, ci, c.proposer)                      # the proposer counters the challenge
    c.warp(3.5 * DAY + 1)
    assert c.resolve(g) == DEFENDER_WINS
    c.tx(c.manager.functions.settle(g.address), c.acc[9], label="settle")
    assert c.stake(v) == 9 * ETH and c.inst(g)["outcome"] == 2
    c.warp(7 * DAY + 1)
    with pytest.raises(Exception): c.tx(g.functions.claimCredit(v), v)
    assert before - c.bal(v) >= g.functions.getRequiredBond(2).call()
    c.stop()


def test_validator_that_comes_second_points_to_the_claim_of_another_party():
    """The game accepts a given counter claim once. A validator that finds the correct claim already posted cannot
    post it again, so the manager accepts the claim of another party as the backing of a verdict of invalid.
    The same rule lets a validator that did not verify follow a public challenge."""
    c = chain(reward=ETH // 100, gas_price=0)
    c.fund_rewards(ETH)
    bad = root("decoy")
    p, salt = c.precommit(bad, 2000)
    g, v = c.propose(bad, 2000)
    correct = Web3.keccak(text="the one correct counter claim")
    outsider = c.acc[7]
    need = g.functions.getRequiredBond(2).call()
    c.tx(g.functions.attack(bad, 0, correct), outsider, value=need)               # another party is first
    with pytest.raises(Exception): c.tx(g.functions.attack(bad, 0, correct), v, value=need)      # ClaimAlreadyExists
    with pytest.raises(Exception): c.tx(c.manager.functions.challenged(g.address, 0), v)         # the root is not a counter
    b = c.bal(v)
    c.tx(c.manager.functions.challenged(g.address, 1), v, label="challenged")
    c.reveal(p, salt, g)
    c.warp(3.5 * DAY + 1); assert c.resolve(g) == CHALLENGER_WINS
    c.tx(c.manager.functions.settle(g.address), c.acc[9])
    assert c.inst(g)["outcome"] == 0 and c.stake(v) == 10 * ETH
    bo = c.bal(outsider)
    c.tx(c.manager.functions.claimPrize(p), c.acc[9])
    assert c.bal(outsider) - bo == ETH // 100 and c.bal(v) == b                   # the prize goes to the first challenger only
    c.stop()


def test_a_contract_that_poses_as_the_decoy_cannot_be_revealed():
    """A proposer that wants to keep its decoy alive could open the pre-commitment against a contract of its own
    that reports the root of the decoy and the manager as its creator. The lookup in the factory rejects it."""
    from op.chain import own
    c = chain()
    bad = root("decoy")
    p, salt = c.precommit(bad, 2000)
    g, v = c.propose(bad, 2000); c.attest(g, v)
    abi, code = own("FakeGame")
    fake = c.deploy(abi, code, c.manager.address, g.functions.createdAt().call(), bad, 2000, frm=c.proposer)
    with pytest.raises(Exception):
        c.tx(c.manager.functions.reveal(p, salt, fake.address, root("x")), c.proposer)
    assert c.manager.functions.canFinalize(fake.address).call()                   # not a game of the manager
    assert not c.manager.functions.canFinalize(g.address).call()                  # the real decoy is still guarded
    # a game that the proposer created directly in the factory is not accepted either
    g2 = c.create_game(root("other"), 2001)
    with pytest.raises(Exception): c.tx(c.manager.functions.reveal(p, salt, g2.address, root("x")), c.proposer)
    c.reveal(p, salt, g)
    assert not c.manager.functions.canFinalize(g.address).call()                  # a revealed decoy stays refused
    # the posing contract cannot shift funds into the reward pool while the manager collects from it
    c.w3.eth.send_transaction({"from": c.admin, "to": fake.address, "value": ETH})
    with pytest.raises(Exception): c.tx(c.manager.functions.collect(fake.address), c.acc[9])
    assert c.manager.functions.rewardPool().call() == 0 and c.bal(fake.address) == ETH
    c.stop()


def test_sampling_probability_and_separate_reward_pool():
    c = chain(q=2500, reward=ETH // 100, bond=ETH // 100)
    n = sum(1 for i in range(200) if c.propose(root(i), 3000 + i)[1])
    assert 30 <= n <= 72                                                          # 200 draws at 0.25: mean 50, sd 6.1
    c.stop()
    c = chain(q=0)
    assert all(c.propose(root(i), 3000 + i)[1] is None for i in range(20))
    c.stop()
    # a prize is never paid out of a deposit: with an empty pool the first challenger gets nothing from the manager
    c = chain(reward=ETH // 100, gas_price=0)
    bad = root("decoy")
    p, salt = c.precommit(bad, 2000)
    g, v = c.propose(bad, 2000)
    c.challenge(g, v)
    c.reveal(p, salt, g)
    c.warp(3.5 * DAY + 1); c.resolve(g)
    b = c.bal(v)
    c.tx(c.manager.functions.claimPrize(p), c.acc[9])
    assert c.bal(v) == b and c.bal(c.manager.address) == 0
    c.stop()


def revert_name(c, fn, frm):
    """Name of the custom error with which a call reverts."""
    errs = {Web3.keccak(text=f"{e['name']}({','.join(i['type'] for i in e['inputs'])})")[:4].hex().replace('0x', ''): e['name']
            for e in c.portal.abi if e['type'] == 'error'}
    try:
        fn.call({"from": frm}); return None
    except Exception as e:
        data = getattr(e, "data", None) or str(e)
        for sel, name in errs.items():
            if sel in str(data): return name
        return str(e)[:160]

def _prove(c, g, w, orp, proof):
    n = c.factory.functions.gameCount().call()
    gi = next(i for i in range(n) if c.factory.functions.gameAtIndex(i).call()[2] == g.address)
    c.tx(c.portal.functions.proveWithdrawalTransaction(w, gi, orp, proof), c.acc[8], label="prove_withdrawal")


def _decoy_with_withdrawal(c):
    thief = c.acc[8]
    w = withdrawal(0, thief, thief, 100 * ETH)
    bad, orp, proof = output_with_withdrawal(w)
    p, salt = c.precommit(bad, 2000)
    g, v = c.propose(bad, 2000)
    return thief, w, bad, orp, proof, p, salt, g, v

def test_withdrawal_against_a_decoy_that_a_validator_challenged():
    c = chain()
    thief, w, bad, orp, proof, p, salt, g, v = _decoy_with_withdrawal(c)
    c.challenge(g, v)
    c.warp(60)
    _prove(c, g, w, orp, proof)
    c.reveal(p, salt, g)
    c.warp(3.5 * DAY + 1); assert c.resolve(g) == CHALLENGER_WINS
    c.warp(8 * DAY)
    msg = revert_name(c, c.portal.functions.finalizeWithdrawalTransaction(w), thief)
    assert 'blacklisted' in msg or 'has not been validated' in msg
    assert c.anchor() == (c.ANCHOR_ROOT, c.ANCHOR_BLOCK)
    c.stop()


def test_withdrawal_against_a_revealed_decoy_cannot_finalize():
    c = chain()
    thief, w, bad, orp, proof, p, salt, g, v = _decoy_with_withdrawal(c)
    c.attest(g, v)
    c.warp(60)
    _prove(c, g, w, orp, proof)                       # proving is possible while the game is in progress
    c.reveal(p, salt, g)
    assert c.portal.functions.disputeGameBlacklist(g.address).call()            # blacklisted at the reveal
    assert not c.manager.functions.canFinalize(g.address).call()
    c.warp(3.5 * DAY + 1); assert c.resolve(g) == CHALLENGER_WINS
    c.warp(8 * DAY)
    msg = revert_name(c, c.portal.functions.finalizeWithdrawalTransaction(w), thief)
    assert 'blacklisted' in msg or 'has not been validated' in msg
    assert c.anchor() == (c.ANCHOR_ROOT, c.ANCHOR_BLOCK)
    c.stop()


def test_withheld_reveal_negative_control():
    # without the fail-safe an unnoticed, unrevealed decoy finalizes a withdrawal and becomes the anchor state
    c = chain()
    thief, w, bad, orp, proof, p, salt, g, v = _decoy_with_withdrawal(c)
    c.attest(g, v)
    assert not c.manager.functions.canFinalize(g.address).call()
    c.warp(3.5 * DAY + 1); assert c.resolve(g) == DEFENDER_WINS
    assert c.anchor() == (bad, 2000)
    _prove(c, g, w, orp, proof)
    c.warp(7 * DAY + 1)
    b = c.bal(thief)
    c.tx(c.portal.functions.finalizeWithdrawalTransaction(w), thief, label='finalize_withdrawal')
    assert c.bal(thief) - b > 99 * ETH
    c.stop()


def test_withheld_reveal_void_window_in_time():
    """The window is voided after the reveal deadline and before the clock of the decoy ends. The manager blacklists
    the games of the window and counters those that nobody countered, from the forfeited deposit."""
    c = chain(gas_price=0)
    thief, w, bad, orp, proof, p, salt, g, v = _decoy_with_withdrawal(c)
    c.attest(g, v)
    g2, v2 = c.propose(root(2), 2001); c.attest(g2, v2)        # an honest proposal in the same window
    c.warp(60); _prove(c, g, w, orp, proof)
    c.warp(DAY)
    with pytest.raises(Exception): c.tx(c.manager.functions.voidWindow(p), c.acc[9])       # not before the reveal deadline
    assert not c.manager.functions.canFinalize(g2.address).call()
    c.warp(2 * DAY)
    c.tx(c.manager.functions.voidWindow(p), c.acc[9], label="void_window")
    with pytest.raises(Exception): c.reveal(p, salt, g)                                    # a void window cannot be revealed
    c.tx(c.manager.functions.blacklistVoid(p, [g.address, g2.address]), c.acc[9], label="blacklist_void")
    need = g.functions.getRequiredBond(2).call()
    assert c.portal.functions.disputeGameBlacklist(g.address).call() and c.portal.functions.disputeGameBlacklist(g2.address).call()
    assert g.functions.claimData(1).call()[2] == c.manager.address and g2.functions.claimData(1).call()[2] == c.manager.address
    assert c.manager.functions.voidFund().call() == ETH - 2 * need
    assert c.stake(v) == 10 * ETH and c.inst(g)["outcome"] == 5 and not c.manager.functions.canFinalize(g.address).call()
    c.counter(g2, 1, c.acc[7])                                 # an honest party defends the valid proposal of the window
    c.warp(3.5 * DAY + 1)
    assert c.resolve(g) == CHALLENGER_WINS and c.resolve(g2) == DEFENDER_WINS
    assert c.anchor() == (root(2), 2001)                       # the decoy did not become the anchor state
    c.warp(8 * DAY)
    msg = revert_name(c, c.portal.functions.finalizeWithdrawalTransaction(w), thief)
    assert 'blacklisted' in msg or 'has not been validated' in msg
    b = c.bal(c.proposer)
    c.tx(c.manager.functions.collect(g.address), c.acc[9])
    assert c.bal(c.proposer) == b and c.manager.functions.voidFund().call() == ETH - need + c.INIT_BOND      # forfeited
    c.stop()


def test_withheld_reveal_void_window_late():
    """Nobody acts until the game of the decoy has resolved for the defender. Voiding inside the finality delay
    still blocks the withdrawal. On this release the anchor registry has already adopted the decoy."""
    c = chain()
    thief, w, bad, orp, proof, p, salt, g, v = _decoy_with_withdrawal(c)
    c.attest(g, v)
    c.warp(3.5 * DAY + 1); assert c.resolve(g) == DEFENDER_WINS
    _prove(c, g, w, orp, proof)
    c.warp(3 * DAY)                                            # inside the finality delay of 3.5 days
    c.tx(c.manager.functions.voidWindow(p), c.acc[9])
    c.tx(c.manager.functions.blacklistVoid(p, [g.address]), c.acc[9])
    c.warp(7 * DAY + 1)
    assert 'dispute game has been blacklisted' in revert_name(c, c.portal.functions.finalizeWithdrawalTransaction(w), thief)
    assert c.anchor() == (bad, 2000)
    c.stop()


def test_manager_answers_like_the_factory_for_an_unmodified_proposer():
    from eth_abi import encode
    c = chain()
    fac = c.w3.eth.contract(address=c.manager.address, abi=c.factory.abi)       # the factory ABI on the manager address
    assert fac.functions.initBonds(0).call() == c.INIT_BOND
    assert fac.functions.gameCount().call() == 0
    r = c.tx(fac.functions.create(0, root(1), encode(["uint256"], [2000])), c.proposer, value=c.INIT_BOND, label="create_via_manager")
    assert fac.functions.gameCount().call() == 1
    g = c.game(fac.functions.gameAtIndex(0).call()[2])
    assert g.functions.gameCreator().call() == c.manager.address and c.inst(g)["validator"] in c.validators
    with pytest.raises(Exception): c.tx(fac.functions.create(0, root(2), encode(["uint256"], [2001])), c.acc[9], value=c.INIT_BOND)
    with pytest.raises(Exception): c.tx(fac.functions.setInitBond(0, 1), c.owner)       # forwarded as a static call: cannot change state
    c.stop()



def test_revealed_decoy_stays_unusable_even_if_its_proposer_wins_the_game():
    """A proposer reveals and then defends its own decoy against the counter claim of the manager. With no capable
    party on the other side the game resolves for the defender. The blacklist entry made at the reveal still blocks
    the withdrawal. On this release the anchor registry adopts the game."""
    c = chain()
    thief, w, bad, orp, proof, p, salt, g, v = _decoy_with_withdrawal(c)
    c.attest(g, v)
    c.reveal(p, salt, g)
    c.counter(g, 1, c.proposer)                       # the proposer counters the claim of the manager
    c.warp(3.5 * DAY + 1); assert c.resolve(g) == DEFENDER_WINS
    _prove(c, g, w, orp, proof)
    c.warp(8 * DAY)
    assert 'blacklisted' in revert_name(c, c.portal.functions.finalizeWithdrawalTransaction(w), thief)
    assert c.anchor() == (bad, 2000)
    c.stop()
