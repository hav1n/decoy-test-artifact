"""Derives the strategies of a lazy validator by enumeration.

A validator is described by five choices. The first three say how it replaces steps (i)-(ii) of the
pipeline (obtain data, execute) and who answers; the last two say whether steps (iii) and (iv) work.

  src   who computed the result it holds      self_now | self_past | proposer | provider | peer | nobody
  hold  how much of the result it holds        full | digest
  key   who holds the keys that answer         own_one | own_many | handed
  check step (iii), compares with the output   yes | no
  pipe  step (iv), can finish a dispute        works | broken

All 144 combinations are generated, then normalised by four rules:
  R1  key = handed: the validator does nothing itself, every other choice is the leader's. One class.
  R2  check = yes needs a current result of its own in full: src in {self_now, provider, peer} and hold = full.
  R3  pipe = works needs check = yes and src = self_now (a dispute needs witness data that only execution gives).
  R4  dominated: (self_now, digest) pays for execution and throws the result away; (self_past, digest) is an
      old root, worse than the current one that the proposer gives for free. Both are dropped.
  src = nobody fixes hold, check and pipe.
Writes results/threat_enum.md and results/threat_enum.json
"""
import itertools, json, collections

SRC = ["self_now", "self_past", "proposer", "provider", "peer", "nobody"]
HOLD = ["full", "digest"]; KEY = ["own_one", "own_many", "handed"]; CHECK = ["yes", "no"]; PIPE = ["works", "broken"]
HONEST = ("self_now", "full", "own_one", "yes", "works")


def normalise(src, hold, key, check, pipe):
    if key == "handed": return ("leader", "-", "handed", "-", "-")                     # R1
    if src == "nobody": return ("nobody", "-", key, "no", "broken")
    if hold == "digest" and src in ("self_now", "self_past"): return None              # R4
    if not (src in ("self_now", "provider", "peer") and hold == "full"): check = "no"   # R2
    if not (check == "yes" and src == "self_now"): pipe = "broken"                      # R3
    return (src, hold, key, check, pipe)


def atoms(c):
    """The single deviations from the honest validator that a class is made of."""
    src, hold, key, check, pipe = c
    if key == "handed": return ["S5"]
    a = []
    if src == "nobody": a.append("S0")
    elif hold == "digest": a.append("S3")
    elif src == "proposer": a.append("S1")
    elif src == "self_past": a.append("S2")
    elif src == "provider": a.append("S4")
    elif src == "peer": a.append("S8")
    if src == "self_now" and check == "no": a.append("S9")
    if src == "self_now" and check == "yes" and pipe == "broken": a.append("S7")
    if key == "own_many": a.append("S6")
    return a


raw = list(itertools.product(SRC, HOLD, KEY, CHECK, PIPE))
dropped = [c for c in raw if normalise(*c) is None]
classes = collections.defaultdict(list)
for c in raw:
    n = normalise(*c)
    if n is not None: classes[n].append(c)
lazy = {k: v for k, v in classes.items() if k != HONEST}
by_atoms = collections.defaultdict(list)
for k in lazy: by_atoms[tuple(atoms(k))].append(k)
single = sorted(a[0] for a in by_atoms if len(a) == 1)
out = {"raw": len(raw), "dropped": len(dropped), "classes": len(classes), "lazy_classes": len(lazy),
       "atomic": single, "composite": sorted("+".join(a) for a in by_atoms if len(a) > 1),
       "table": {"+".join(a): [list(k) for k in ks] for a, ks in sorted(by_atoms.items())}}
json.dump(out, open("results/threat_enum.json", "w"), indent=1)
with open("results/threat_enum.md", "w") as f:
    f.write(f"combinations: {len(raw)}\ndropped as dominated (R4): {len(dropped)}\nclasses after normalisation: {len(classes)} (one is the honest validator)\n")
    f.write(f"lazy classes: {len(lazy)}\nsingle deviations: {len(single)} -> {', '.join(single)}\ncombinations of deviations: {len(by_atoms) - len(single)}\n\n")
    f.write("| deviations | class (src, hold, key, check, pipe) | raw combinations mapped |\n|---|---|---|\n")
    for a, ks in sorted(by_atoms.items(), key=lambda x: (len(x[0]), x[0])):
        for k in ks: f.write(f"| {'+'.join(a)} | {k} | {len(lazy[k])} |\n")
print(open("results/threat_enum.md").read())
