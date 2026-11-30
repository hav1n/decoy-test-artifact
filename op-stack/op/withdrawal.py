"""Builds an output root that contains one withdrawal, with the proof that OptimismPortal2 checks.

The storage of the L2ToL1MessagePasser is modelled as a trie with a single slot. A proposer that wants to
steal funds posts such a root for a withdrawal that never happened on L2, which is what a decoy imitates.
"""
from web3 import Web3
from eth_abi import encode
from trie import HexaryTrie
import rlp

def withdrawal(nonce, sender, target, value, gas_limit=100_000, data=b""):
    return (nonce, sender, target, value, gas_limit, data)

def withdrawal_hash(w):
    return Web3.keccak(encode(["uint256", "address", "address", "uint256", "uint256", "bytes"], list(w)))

def output_with_withdrawal(w, salt=b"x"):
    key = Web3.keccak(encode(["bytes32", "uint256"], [withdrawal_hash(w), 0]))
    t = HexaryTrie(db={})
    t.set(Web3.keccak(key), rlp.encode(b"\x01"))
    storage_root = t.root_hash
    proof = [rlp.encode(n) for n in t.get_proof(Web3.keccak(key))]
    state_root = Web3.keccak(b"state" + salt); block_hash = Web3.keccak(b"block" + salt)
    orp = (b"\x00" * 32, state_root, storage_root, block_hash)
    root = Web3.keccak(encode(["bytes32", "bytes32", "bytes32", "bytes32"], list(orp)))
    return root, orp, proof
