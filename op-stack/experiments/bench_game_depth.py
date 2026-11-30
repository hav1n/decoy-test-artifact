"""Cost of carrying a dispute to the bottom of the published FaultDisputeGame (depth 73, split depth 30).
Two parties alternate attack moves from the root claim to the maximum depth. The last move of a real game
is a `step` with a witness of the MIPS VM, which needs the off-chain fault proof program and is not run here.
Writes results/game_depth.json"""
import sys, os, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from web3 import Web3
from op.chain import Chain, ETH

c = Chain(port=8795)
root = Web3.keccak(text="disputed root")
g = c.create_game(root, 2000)
a, b = c.acc[5], c.acc[6]            # challenger and defender
parent, pos = 0, 1
gas, bonds, by = [], [], {"challenger": 0, "defender": 0}
depth = 0
while True:
    cd = g.functions.claimData(parent).call()
    npos = cd[5] * 2
    d = npos.bit_length() - 1
    if d > 73: break
    bond = g.functions.getRequiredBond(npos).call()
    who = a if d % 2 == 1 else b
    ok = None
    for first in (b"\x01", b"\x00"):
        claim = first + Web3.keccak(text=f"claim {d}")[1:]
        r = c.tx(g.functions.attack(cd[4], parent, claim), who, value=bond, allow_fail=True)
        if r is not None: ok = r; break
    assert ok is not None, d
    gas.append(ok["gasUsed"]); bonds.append(bond / ETH); by["challenger" if who == a else "defender"] += bond / ETH
    parent = g.functions.claimDataLen().call() - 1; depth = d
out = {"depth_reached": depth, "moves": len(gas), "gas_total": sum(gas), "gas_mean": sum(gas) // len(gas), "gas_min": min(gas), "gas_max": max(gas),
       "bond_first_eth": bonds[0], "bond_last_eth": bonds[-1], "bonds_total_eth": sum(bonds), "bonds_by_party_eth": by,
       "bond_by_depth_eth": {str(i + 1): round(x, 6) for i, x in enumerate(bonds) if (i + 1) in (1, 2, 10, 20, 30, 31, 40, 50, 60, 70, 73)}}
c.stop()
json.dump(out, open("results/game_depth.json", "w"), indent=1); print(json.dumps(out, indent=1))
