"""Agents of the devnet kit. Each has a step() that does at most a few transactions and returns what it did,
so that they can run in one loop (run.py) or be driven by a test.

ProposerAgent   proposes the output root of the safe L2 head through the manager (use it instead of op-proposer,
                or point an unmodified op-proposer at the manager and leave this agent off)
DecoyAgent      registers a decoy, proposes a corrupted root, reveals it after the verdict window
ValidatorAgent  answers when sampled, following a strategy: honest, mirror (S1, S3, S9), offline (S0), stale (S2),
                follow (does not verify; shortly before its deadline it says invalid if the root has a counter
                that nobody countered, and valid otherwise)
Keeper          resolves games whose clocks ran out, settles instances, collects credits and pays prizes
"""
import os, json, random, time
from web3 import Web3
from .common import L1, OpNode, ETH

def corrupt(root): return root[:-1] + bytes([root[-1] ^ 0x01])


class Base:
    def __init__(self, l1: L1, node: OpNode, key):
        self.l1, self.node, self.key = l1, node, key
        self.me = l1.addr(key); self.m = l1.manager(); self.log = []
    def say(self, **kw):
        kw["t"] = self.l1.now(); kw["agent"] = type(self).__name__; self.log.append(kw); return kw
    def bond(self): return self.l1.factory().functions.initBonds(self.m.functions.gameType().call()).call()
    def game_of(self, receipt):
        ev = self.m.events.Proposed().process_receipt(receipt, errors=__import__("web3").logs.DISCARD)[0]["args"]
        return ev["game"], ev["validator"]


class ProposerAgent(Base):
    def __init__(self, l1, node, key, interval):
        super().__init__(l1, node, key); self.interval = interval; self.last = 0; self.last_block = 0
    def step(self):
        if self.l1.now() - self.last < self.interval: return None
        n = self.node.safe_block()
        if n <= self.last_block: return None
        r = self.l1.send(self.m.functions.propose(self.node.output_root(n), n), self.key, value=self.bond(), label="propose")
        game, v = self.game_of(r)
        self.last, self.last_block = self.l1.now(), n
        return self.say(did="propose", game=game, l2_block=n, sampled=v)


class DecoyAgent(Base):
    """One decoy at a time. rate is the probability per step of starting one while idle."""
    def __init__(self, l1, node, key, rate, window=600, state_file=None, rng=None):
        super().__init__(l1, node, key); self.rate = rate; self.window = window
        self.rng = rng or random.Random(); self.state_file = state_file
        self.s = json.load(open(state_file)) if state_file and os.path.exists(state_file) else {"phase": "idle"}
    def _save(self):
        if self.state_file: json.dump(self.s, open(self.state_file, "w"))
    def step(self):
        s = self.s
        if s["phase"] == "idle":
            if self.rng.random() >= self.rate: return None
            n = self.node.safe_block(); bad = corrupt(self.node.output_root(n))
            salt = os.urandom(32); now = self.l1.now()
            t_lo = now + 30; reveal_by = t_lo + self.m.functions.maxReveal().call() - 60
            pc = Web3.solidity_keccak(["bytes32", "bytes32", "uint256"], [salt, bad, n])
            r = self.l1.send(self.m.functions.precommit(pc, t_lo, t_lo + self.window, reveal_by), self.key,
                             value=self.m.functions.deposit().call(), label="precommit")
            p = self.m.events.PreCommitted().process_receipt(r, errors=__import__("web3").logs.DISCARD)[0]["args"]["p"]
            self.s = {"phase": "registered", "p": p, "salt": salt.hex(), "root": bad.hex(), "block": n, "t_lo": t_lo, "t_hi": t_lo + self.window, "reveal_by": reveal_by}
            self._save(); return self.say(did="precommit", p=p, l2_block=n)
        if s["phase"] == "registered":
            if self.l1.now() < s["t_lo"]: return None
            if self.l1.now() > s["t_hi"]:
                self.s = {"phase": "missed", "p": s["p"], "reveal_by": s["reveal_by"]}; self._save(); return self.say(did="missed_window", p=s["p"])
            r = self.l1.send(self.m.functions.propose(bytes.fromhex(s["root"]), s["block"]), self.key, value=self.bond(), label="propose_decoy")
            game, v = self.game_of(r)
            s.update(phase="posted", game=game, sampled=v); self._save()
            return self.say(did="decoy_posted", game=game, sampled=v)
        if s["phase"] == "posted":
            v, by, verdict, settled, decoy, outcome = self.m.functions.inst(s["game"]).call()
            if int(v, 16) and verdict == 0 and self.l1.now() <= by: return None       # verdict window still open
            try:
                # the counter claim that the manager posts if nobody countered the root: the correct output root of
                # the proposed block, which is what an honest challenger claims against the root (to be confirmed
                # against op-challenger on the devnet)
                r = self.l1.send(self.m.functions.reveal(s["p"], bytes.fromhex(s["salt"]), s["game"], self.node.output_root(s["block"])),
                                 self.key, label="reveal")
            except RuntimeError as e:
                # happens when nobody challenged the decoy and the clock of its root claim has run out
                if self.l1.now() <= s["reveal_by"]: raise
                self.l1.send(self.m.functions.voidWindow(s["p"]), self.key, label="void_window")
                out = self.say(did="void_after_failed_reveal", game=s["game"], note="the games of this window must be blacklisted")
                self.s = {"phase": "idle"}; self._save(); return out
            self_ch = self.m.events.Revealed().process_receipt(r, errors=__import__("web3").logs.DISCARD)[0]["args"]["selfChallenged"]
            out = self.say(did="reveal", game=s["game"], verdict=verdict, self_challenged=self_ch)
            self.s = {"phase": "idle"}; self._save(); return out
        if s["phase"] == "missed":                      # no decoy was posted in the window: close it after the deadline
            if self.l1.now() <= s["reveal_by"]: return None
            self.l1.send(self.m.functions.voidWindow(s["p"]), self.key, label="void_window")
            self.s = {"phase": "idle"}; self._save(); return self.say(did="void_window", p=s["p"])
        return None


class ValidatorAgent(Base):
    STRATEGIES = ("honest", "mirror", "offline", "stale", "follow")
    FOLLOW_MARGIN = 60          # seconds before the deadline at which a follower decides
    def __init__(self, l1, node, key, strategy="honest", challenge_all=False, from_block=0):
        super().__init__(l1, node, key); assert strategy in self.STRATEGIES
        self.strategy, self.challenge_all, self.cursor, self.done = strategy, challenge_all, from_block, set()
        self.waiting = {}       # follow: game -> deadline
    def _root_counters(self, g):
        """(index, claimant, claim, countered) of every claim that counters the root."""
        out = []
        for i in range(1, g.functions.claimDataLen().call()):
            cd = g.functions.claimData(i).call()
            if cd[0] == 0: out.append((i, cd[2], bytes(cd[4]), int(cd[1], 16) != 0))
        return out
    def _attack(self, g, claim):
        root = g.functions.rootClaim().call()
        self.l1.send(g.functions.attack(root, 0, claim), self.key, value=g.functions.getRequiredBond(2).call(), label="attack_root")
        return next(i for i, who, cl, _ in self._root_counters(g) if who == self.me and cl == claim)
    def _counter_index(self, g):
        """Index of the claim that backs a verdict of invalid. An honest validator claims the correct output root of
        the proposed block. The game accepts a claim once, so if that claim is already there, whoever posted it
        (another validator, or op-challenger with any key), it is used and no second claim is posted."""
        cs = self._root_counters(g)
        if self.strategy == "stale":            # does not know the correct root: reuses its own claim or posts one
            mine = [i for i, who, _, _ in cs if who == self.me]
            return mine[0] if mine else self._attack(g, Web3.keccak(g.functions.rootClaim().call() + bytes.fromhex(self.me[2:])))
        correct = bytes(self.node.output_root(g.functions.l2BlockNumber().call()))
        there = [i for i, _, cl, _ in cs if cl == correct]
        return there[0] if there else self._attack(g, correct)
    def _valid(self, g):
        if self.strategy == "mirror": return True
        if self.strategy == "stale": return False
        return self.node.output_root(g.functions.l2BlockNumber().call()) == g.functions.rootClaim().call()
    def _follow(self, game):
        g = self.l1.game(game)
        open_counters = [i for i, _, _, countered in self._root_counters(g) if not countered]
        if open_counters:
            self.l1.send(self.m.functions.challenged(game, open_counters[0]), self.key, label="challenged")
            return self.say(did="follow_challenge", game=game)
        self.l1.send(self.m.functions.attest(game), self.key, label="attest")
        return self.say(did="follow_attest", game=game)
    def step(self):
        out = []
        for game, by in list(self.waiting.items()):
            if self.l1.now() >= by - self.FOLLOW_MARGIN:
                del self.waiting[game]
                if self.l1.now() <= by: out.append(self._follow(game))
        head = self.l1.w3.eth.block_number
        if head < self.cursor: return out or None
        logs = self.m.events.Proposed().get_logs(from_block=self.cursor, to_block=head)
        self.cursor = head + 1
        for ev in logs:
            game, v = ev["args"]["game"], ev["args"]["validator"]
            if game in self.done: continue
            self.done.add(game)
            g = self.l1.game(game); mine = (v == self.me)
            if self.strategy == "offline": continue
            if self.strategy == "follow":
                if mine: self.waiting[game] = ev["args"]["respondBy"]
                continue
            if mine:
                if self._valid(g):
                    self.l1.send(self.m.functions.attest(game), self.key, label="attest"); out.append(self.say(did="attest", game=game))
                else:
                    ci = self._counter_index(g)
                    self.l1.send(self.m.functions.challenged(game, ci), self.key, label="challenged"); out.append(self.say(did="challenge", game=game))
            elif self.challenge_all and self.strategy == "honest" and not self._valid(g) and g.functions.claimDataLen().call() == 1:
                self._counter_index(g); out.append(self.say(did="challenge_unsampled", game=game))
        return out or None


class Keeper(Base):
    """Resolves and settles. Any funded key works."""
    def __init__(self, l1, node, key, from_block=0, claim_for=()):
        super().__init__(l1, node, key); self.cursor = from_block; self.open = {}; self.claim_for = list(claim_for)
        self.prizes = {}        # pre-commitment id -> game of a revealed decoy whose prize is not paid yet
    def step(self):
        head = self.l1.w3.eth.block_number
        if head >= self.cursor:
            for ev in self.m.events.Proposed().get_logs(from_block=self.cursor, to_block=head): self.open[ev["args"]["game"]] = "in_progress"
            for ev in self.m.events.Revealed().get_logs(from_block=self.cursor, to_block=head): self.prizes[ev["args"]["p"]] = ev["args"]["game"]
            self.cursor = head + 1
        out = []
        for p, game in list(self.prizes.items()):
            st = self.l1.game(game).functions.status().call()
            if st == 1: self.l1.send(self.m.functions.claimPrize(p), self.key, label="claim_prize"); out.append(self.say(did="prize", p=p, game=game))
            if st != 0: del self.prizes[p]
        for game, st in list(self.open.items()):
            g = self.l1.game(game)
            if st == "in_progress":
                if g.functions.status().call() == 0:
                    try:
                        n = g.functions.claimDataLen().call()
                        for i in reversed(range(n)):
                            if not g.functions.resolvedSubgames(i).call(): self.l1.send(g.functions.resolveClaim(i, 0), self.key, label="resolve_claim")
                        self.l1.send(g.functions.resolve(), self.key, label="resolve")
                    except RuntimeError:
                        continue                              # clocks still running
                self.open[game] = "resolved"; out.append(self.say(did="resolved", game=game, status=g.functions.status().call()))
            if self.open[game] == "resolved":
                v, by, verdict, settled, decoy, outcome = self.m.functions.inst(game).call()
                if int(v, 16) and not settled:
                    self.l1.send(self.m.functions.settle(game), self.key, label="settle")
                    outcome = self.m.functions.inst(game).call()[5]
                    out.append(self.say(did="settled", game=game, validator=v, decoy=decoy, verdict=verdict, outcome=outcome))
                self.open[game] = "settled"
            if self.open[game] == "settled":
                left = False
                if g.functions.credit(self.m.address).call() > 0:      # root bonds and what the manager won: back to the proposer
                    try: self.l1.send(self.m.functions.collect(game), self.key, label="collect")
                    except RuntimeError: left = True
                for who in self.claim_for:
                    if g.functions.credit(who).call() > 0:
                        try: self.l1.send(g.functions.claimCredit(who), self.key, label="claim_credit")
                        except RuntimeError: left = True      # withdrawal delay of DelayedWETH not over
                if not left: del self.open[game]
        return out or None
