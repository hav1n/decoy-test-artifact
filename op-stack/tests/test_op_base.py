import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from web3 import Web3
from op.chain import Chain, ETH, DAY

def test_fault_dispute_game_lifecycle_on_published_bytecode():
    c = Chain(port=8601)
    assert c.fdg_impl.functions.version().call() == "1.2.0"
    root = Web3.keccak(text="invalid root")
    g = c.create_game(root, 2000)
    assert g.functions.status().call() == 0 and g.functions.rootClaim().call() == root
    challenger = c.acc[5]
    bond = g.functions.getRequiredBond(2).call()
    c.tx(g.functions.attack(root, 0, Web3.keccak(text="my claim")), challenger, value=bond, label="attack")
    c.warp(3.5 * DAY + 1)
    c.tx(g.functions.resolveClaim(1, 0), challenger, label="resolveClaim")
    c.tx(g.functions.resolveClaim(0, 0), challenger, label="resolveClaim")
    c.tx(g.functions.resolve(), challenger, label="resolve")
    assert g.functions.status().call() == 1          # CHALLENGER_WINS
    print(c.gas_mean(), "attack bond", bond / ETH)
    c.stop()
