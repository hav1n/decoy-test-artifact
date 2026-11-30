"""L2 state model for the testbed.

The state at epoch i is a sorted set of 256-bit keys (stand-in for the account trie).
A SortedMerkle tree commits to it; inclusion / non-inclusion proofs match StateProof.sol.
Epoch-to-epoch churn (add/remove fraction) is a parameter so that the Stale strategy's
survival probability can be measured as a function of staleness.
"""
from __future__ import annotations
import random
from dataclasses import dataclass, field
from eth_hash.auto import keccak

MASK = (1 << 256) - 1


def h_leaf(key: int) -> bytes:
    return keccak(key.to_bytes(32, "big"))


def h_node(l: bytes, r: bytes) -> bytes:
    return keccak(l + r)


class SortedMerkle:
    """Binary Merkle tree over sorted keys; odd levels duplicate the last node (matches contract)."""

    def __init__(self, keys: list[int]):
        self.keys = sorted(set(keys))
        self.n = len(self.keys)
        self.levels: list[list[bytes]] = []
        lvl = [h_leaf(k) for k in self.keys] or [b"\x00" * 32]
        self.levels.append(lvl)
        while len(lvl) > 1:
            if len(lvl) % 2 == 1:
                lvl = lvl + [lvl[-1]]
                self.levels[-1] = lvl
            nxt = [h_node(lvl[i], lvl[i + 1]) for i in range(0, len(lvl), 2)]
            self.levels.append(nxt)
            lvl = nxt
        self.root = lvl[0]

    def index_of(self, key: int) -> int:
        import bisect
        i = bisect.bisect_left(self.keys, key)
        return i if i < self.n and self.keys[i] == key else -1

    def siblings(self, idx: int) -> list[bytes]:
        sib = []
        for lvl in self.levels[:-1]:
            s = idx ^ 1
            sib.append(lvl[s] if s < len(lvl) else lvl[idx])
            idx >>= 1
        return sib

    def closest(self, target: int) -> int:
        """Closest key by |key - target|; ties -> smaller key (as in RAT spec)."""
        import bisect
        i = bisect.bisect_left(self.keys, target)
        cands = []
        if i < self.n: cands.append(self.keys[i])
        if i > 0: cands.append(self.keys[i - 1])
        return min(cands, key=lambda k: (abs(k - target), k))

    # ---- proofs encoded for the contract (abi-encoded by caller) ----
    def inclusion(self, key: int):
        idx = self.index_of(key)
        assert idx >= 0, "key not in tree"
        return idx, self.siblings(idx)

    def non_inclusion(self, key: int):
        """Returns (lKey,lIdx,lSib,rKey,rIdx,rSib,n,mode)."""
        import bisect
        assert self.index_of(key) < 0, "key is in tree"
        i = bisect.bisect_left(self.keys, key)
        if i == 0:
            return (self.keys[0], 0, self.siblings(0), 0, 0, [], self.n, 1)
        if i == self.n:
            r = self.n - 1
            return (0, 0, [], self.keys[r], r, self.siblings(r), self.n, 2)
        l, r = i - 1, i
        return (self.keys[l], l, self.siblings(l), self.keys[r], r, self.siblings(r), self.n, 0)


@dataclass
class Chain:
    """Produces per-epoch true states (honest execution) and the proposer's posted states."""
    size: int = 2000
    churn: float = 0.02          # fraction of keys replaced per epoch
    seed: int = 1
    rng: random.Random = field(init=False)
    true_states: list[list[int]] = field(default_factory=list)
    posted_states: list[list[int]] = field(default_factory=list)   # what the proposer commits (may be fraud)
    fraud_epochs: set[int] = field(default_factory=set)
    decoy_epochs: set[int] = field(default_factory=set)
    fork_points: dict = field(default_factory=dict)     # epoch -> index of first divergence in posted state

    def __post_init__(self):
        self.rng = random.Random(self.seed)
        self.true_states.append(sorted(self.rng.getrandbits(256) for _ in range(self.size)))
        self.posted_states.append(list(self.true_states[0]))

    def advance(self, fraud: bool = False, decoy: bool = False) -> int:
        prev = self.true_states[-1]
        k = int(self.size * self.churn)
        keep = set(prev)
        for key in self.rng.sample(prev, k): keep.discard(key)
        for _ in range(k): keep.add(self.rng.getrandbits(256))
        new = sorted(keep)
        self.true_states.append(new)
        if fraud or decoy:
            # proposer posts a state with a spurious key inserted (invalid transition)
            spurious = self.rng.getrandbits(256)
            bad = sorted(set(new) | {spurious})
            self.posted_states.append(bad)
            e = len(self.true_states) - 1
            (self.decoy_epochs if decoy else self.fraud_epochs).add(e)
            self.fork_points[e] = bad.index(spurious)
        else:
            self.posted_states.append(list(new))
        return len(self.true_states) - 1

    @property
    def epoch(self) -> int:
        return len(self.true_states) - 1
