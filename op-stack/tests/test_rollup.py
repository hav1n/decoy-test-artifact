"""The small L2 of op/l2.py: execution, derivation from L1, and a forged withdrawal with a real storage proof."""
import sys, os, pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from web3 import Web3
from eth_abi import encode
from op.chain import Chain, ETH, DAY
from op.l2 import Workload, L2Node, Batcher

HOUR = 3600
CHALLENGER_WINS = 1
ZERO = "0x" + "00" * 20


@pytest.fixture
def env():
    old = Chain.ANCHOR_BLOCK; Chain.ANCHOR_BLOCK = 0
    c = Chain(port=9701, t_verdict=HOUR); c.add_validators(5)
    wl = Workload(seed=3, txs_per_block=8)
    nodes = [L2Node(9702 + k, wl.passer) for k in range(3)]
    yield c, wl, nodes
    c.stop(); [n.stop() for n in nodes]; Chain.ANCHOR_BLOCK = old


def test_a_node_that_derives_from_l1_reaches_the_roots_of_the_sequencer(env):
    c, wl, (seq, own, _) = env
    batcher = Batcher(c, c.acc[21])
    for _ in range(3):
        span = [wl.next_block() for _ in range(5)]
        seq.apply(span); batcher.post(span)
    assert own.head == 0
    own.derive(c.w3, c.acc[21])
    assert own.head == seq.head == 15 and all(own.roots[n] == seq.roots[n] for n in seq.roots)
    assert seq.w3.eth.contract(address=wl.token, abi=wl.token_abi).functions.balanceOf(wl.acc[1].address).call() > 0


def test_a_forged_withdrawal_gives_a_root_that_execution_does_not_reach_and_that_the_portal_accepts_only_with_a_game(env):
    """The decoy is the output root of a state that holds a withdrawal of 100 ETH which no transaction made. Its
    storage proof is real. Without a game the portal has nothing to prove against. If the validator that attested it
    escalates, the proof is accepted, the game is countered at birth, and the withdrawal is never finalized."""
    c, wl, (seq, own, forge) = env
    batcher = Batcher(c, c.acc[21]); thief = c.acc[8]
    span = [wl.next_block() for _ in range(6)]
    seq.apply(span); batcher.post(span); own.derive(c.w3, c.acc[21])
    w = (0, thief, thief, 100 * ETH, 100_000, b"")
    forge.apply(span[:-1]); forge.forge_withdrawal(w); forge.apply(span[-1:])
    n = span[-1][0]; decoy = forge.roots[n]
    assert own.roots[n] == seq.roots[n] != decoy and own.roots[n - 1] == forge.roots[n - 1]
    orp, proof = forge.withdrawal_proof(w, n)
    assert Web3.keccak(encode(["bytes32"] * 4, list(orp))) == decoy
    i, v = c.announce(decoy, n)
    c.tx(c.manager.functions.attest(i), v)                        # a validator that did not execute
    c.declare(i, claim=seq.roots[n])
    k = c.factory.functions.gameCount().call()
    assert c.factory.functions.games(0, decoy, encode(["uint256"], [n])).call()[0] == ZERO
    with pytest.raises(Exception): c.tx(c.portal.functions.proveWithdrawalTransaction(w, k, orp, proof), thief)
    g = c.escalate(i, v)
    c.warp(60)
    c.tx(c.portal.functions.proveWithdrawalTransaction(w, k, orp, proof), thief)      # the storage proof is valid
    c.warp(3.5 * DAY + 1); assert c.resolve(g) == CHALLENGER_WINS
    c.warp(8 * DAY)
    with pytest.raises(Exception): c.tx(c.portal.functions.finalizeWithdrawalTransaction(w), thief)
    assert c.anchor() == (c.ANCHOR_ROOT, 0)
