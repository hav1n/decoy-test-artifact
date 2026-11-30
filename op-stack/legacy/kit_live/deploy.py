"""Deploys ValidatorRegistry and DecoyManager next to an existing DisputeGameFactory and registers the validators.
Writes deployment.json beside the config. Usage: python3 -m kit.deploy config.json"""
import sys, json, os
from web3 import Web3
from .common import load_config, L1, ETH

def main(path):
    cfg = load_config(path); l1 = L1(cfg); k = cfg["keys"]; p = cfg["params"]
    reg = l1.deploy("ValidatorRegistry", k["deployer"])
    mgr = l1.deploy("DecoyManager", k["deployer"], reg.address, Web3.to_checksum_address(cfg["factory"]), cfg["game_type"], l1.addr(k["proposer"]),
                    int(p["sample_bps"]), int(p["bond_eth"] * ETH), int(p["reward_eth"] * ETH), int(p["deposit_eth"] * ETH),
                    p["verdict_seconds"], p["max_window_seconds"], p["max_reveal_seconds"], l1.addr(k["issuer"]))
    l1.send(reg.functions.authorize(mgr.address, True), k["deployer"], label="authorize")
    for key in k["validators"]:
        l1.send(reg.functions.register(b"\x00" * 32), key, value=int(p["stake_eth"] * ETH), label="register")
    if p["reward_eth"] > 0:
        l1.send(mgr.functions.fundRewards(), k["deployer"], value=int(p["reward_eth"] * ETH * 100), label="fund_rewards")
    dep = {"registry": reg.address, "manager": mgr.address, "block": l1.w3.eth.block_number,
           "validators": [l1.addr(x) for x in k["validators"]]}
    out = os.path.join(os.path.dirname(os.path.abspath(path)), "deployment.json")
    json.dump(dep, open(out, "w"), indent=1); print(json.dumps(dep, indent=1)); print("written", out)
    print(f"\nTo use an unmodified op-proposer: --game-factory-address={mgr.address} with the key of {l1.addr(k['proposer'])}")
    return dep

if __name__ == "__main__": main(sys.argv[1])
