"""Machine check of the statements of the incentive analysis with the SMT solver Z3.
Each statement is proved by showing that its negation has no solution over the reals.
Symbols: d share of decoys among sampled roots, B bond, R reward, cv cost of one check, cf monthly cost of the
capability, n sampled roots per validator and month, x probability of answering "invalid" without a check,
e probability of checking."""
from z3 import Reals, Real, Solver, If, And, Or, Not, Implies, unsat, sat

d, B, R, cv, cf, n, x, e, ds = Reals("d B R cv cf n x e ds")
dom = And(0 < d, d < 1, B > 0, R >= 0, cv >= 0, cf >= 0, n > 0)
mn = lambda a, b: If(a <= b, a, b)
u = lambda x: -(1 - x) * d * B - x * ((1 - d) * B - d * R)          # unchecked answer
ustar = -mn(d * B, (1 - d) * B - d * R)                              # best unchecked answer
L = mn(d * (B + R), (1 - d) * B)                                      # price of skipping a check
check = d * R - cv                                                    # checking one root

def prove(name, claim, *assume):
    s = Solver(); s.set("timeout", 120000)
    s.add(dom, *assume, Not(claim))
    r = s.check()
    print(f"{'proved' if r == unsat else 'NOT PROVED (' + str(r) + ')':12s} {name}")
    if r == sat: print("   counterexample:", s.model())
    return r == unsat

ok = [
 prove("Prop. unchecked answers: u(x) <= u* for every x in [0,1]", u(x) <= ustar, 0 <= x, x <= 1),
 prove("Prop. unchecked answers: the bound is attained at x = 0 or x = 1", Or(u(0) == ustar, u(1) == ustar)),
 prove("Prop. unchecked answers: silence (-B) is no better than u*", -B <= ustar),
 prove("Thm. one root: checking minus the best unchecked answer equals L - cv", check - ustar == L - cv),
 prove("Thm. one root: if cv <= L, checking beats every unchecked answer", check >= u(x), cv <= L, 0 <= x, x <= 1),
 prove("Thm. one root: if cv > L, some unchecked answer beats checking", Or(u(0) > check, u(1) > check), cv > L),
 prove("Partial effort: if cv <= L, no mix of checking and guessing beats checking every root",
       e * check + (1 - e) * u(x) <= check, cv <= L, 0 <= x, x <= 1, 0 <= e, e <= 1),
 prove("Partial effort: each skipped check costs at least L - cv",
       check - (e * check + (1 - e) * u(x)) >= (1 - e) * (L - cv), 0 <= x, x <= 1, 0 <= e, e <= 1),
 prove("Cor. share of decoys: L(d) <= B(B+R)/(2B+R) for every d", L * (2 * B + R) <= B * (B + R)),
 prove("Cor. share of decoys: the maximum is attained at d* = B/(2B+R)", L * (2 * B + R) == B * (B + R), d * (2 * B + R) == B),
 prove("Cor. share of decoys: below d* the best unchecked answer is 'valid'", u(0) >= u(1), d * (2 * B + R) <= B),
 prove("Cor. share of decoys: above d* the best unchecked answer is 'invalid'", u(1) >= u(0), d * (2 * B + R) >= B),
 prove("Thm. capability: if n L >= cf + n cv, capability with all checks beats every strategy without it",
       n * check - cf >= n * u(x), n * L >= cf + n * cv, 0 <= x, x <= 1),
 prove("Thm. capability: if n L < cf + n cv, some strategy without the capability is better",
       Or(n * u(0) > n * check - cf, n * u(1) > n * check - cf), n * L < cf + n * cv),
 prove("Thm. capability: the condition implies cv <= L", cv <= L, n * L >= cf + n * cv),
 prove("Thm. capability: with partial effort the capability is never better than with all checks",
       n * (e * check + (1 - e) * u(x)) - cf <= n * check - cf, n * L >= cf + n * cv, 0 <= x, x <= 1, 0 <= e, e <= 1),
 prove("Thm. capability: for d <= d*, n L = n d (B + R)", n * L == n * d * (B + R), d * (2 * B + R) <= B),
 prove("Risk: without a reward, cv <= L implies that the mean of every unchecked answer is at most -cv",
       u(x) <= -cv, R == 0, cv <= L, 0 <= x, x <= 1),
]
# ---- decoys that can be told apart in part ----
# An unchecked answer may follow any observation.  p1 and p0 are the probabilities of saying "invalid" on a decoy
# and on a real root.  The advantage of the observation bounds their difference: p1 - p0 <= al.
p1, p0, al = Reals("p1 p0 al")
usig = d * (p1 * R - (1 - p1) * B) - (1 - d) * p0 * B
obs = And(0 <= p1, p1 <= 1, 0 <= p0, p0 <= 1, 0 <= al, al <= 1, p1 - p0 <= al)
ok += [
 prove("Thm. advantage: with p1 = p0 = x the payoff is u(x)", usig == u(x), p1 == x, p0 == x),
 prove("Thm. advantage: checking minus any unchecked answer is at least (1 - al) L - cv", check - usig >= (1 - al) * L - cv, obs),
 prove("Thm. advantage: if cv <= (1 - al) L, checking beats every unchecked answer", check >= usig, obs, cv <= (1 - al) * L),
 prove("Thm. advantage: at d* an observation with advantage al attains the bound",
       check - usig == (1 - al) * L - cv, obs, p1 - p0 == al, d * (2 * B + R) == B),
 prove("Thm. advantage: a signal with miss rate m and false alarm rate f costs m d (B+R) + f (1-d) B per skipped check",
       check - usig == (1 - p1) * d * (B + R) + p0 * (1 - d) * B - cv, obs),
 prove("Thm. advantage: capability, if n (1 - al) L >= cf + n cv then all checks beat every strategy without it",
       n * check - cf >= n * usig, obs, n * (1 - al) * L >= cf + n * cv),
]
# ---- every strategy ----
mx = lambda a, b: If(a >= b, a, b)
ok += [
 prove("Thm. all strategies: with the capability, any effort and any answers earn at most max(honest, n u*)",
       n * (e * check + (1 - e) * u(x)) - cf <= mx(n * check - cf, n * ustar), 0 <= x, x <= 1, 0 <= e, e <= 1),
 prove("Thm. all strategies: without the capability, any answers earn at most n u*", n * u(x) <= n * ustar, 0 <= x, x <= 1),
 prove("Cor. who registers: for d < B/(B+R) every unchecked answer loses money", ustar < 0, d * (B + R) < B),
 prove("Cor. who registers: d <= d* implies d < B/(B+R)", d * (B + R) < B, d * (2 * B + R) <= B),
]
# ---- without the test, and the composed bound ----
P, phi, k, c, bp, V, p, lam, mu, uu, t = Reals("P phi k c bp V p lam mu uu t")
ok += [
 prove("Prop. no test: with no fraud, the capability earns -c < 0", P * phi * bp / k - c < 0, phi == 0, c > 0, k >= 1, P > 0, bp > 0),
 prove("Prop. no test: the capability pays iff phi >= k c / (P bp)", (P * phi * bp / k - c >= 0) == (phi >= k * c / (P * bp)),
       c > 0, k >= 1, P > 0, bp > 0, phi >= 0),
 prove("Fraud pays iff p > Bp / (V + Bp)", (p * V - (1 - p) * bp > 0) == (p > bp / (V + bp)), 0 <= p, p <= 1, V > 0, bp > 0),
 prove("Thm. deterrence: fraud does not pay iff V <= Bp (1 - p) / p", (p * V - (1 - p) * bp <= 0) == (V <= bp * (1 - p) / p),
       0 < p, p <= 1, V > 0, bp > 0),
 prove("Failures: the share of time in the failed state is lam / (lam + mu)", (lam * (1 - uu) == mu * uu) == (uu == lam / (lam + mu)),
       lam > 0, mu > 0),
 prove("Failures: u <= t iff mu >= lam (1 - t) / t", (lam / (lam + mu) <= t) == (mu >= lam * (1 - t) / t), lam > 0, mu > 0, 0 < t, t < 1),
]
# ---- identities and operators (after Anchuri et al., One Node, Two Roles) ----
Gp, Aop, dd, kk = Reals("Gp Aop dd kk")          # monthly rewards D R, operators, cost per identity, identities
one = Gp / Aop - dd                              # an operator with one of Aop identities, before the node cost
two = 2 * (Gp / (Aop + 1) - dd)                  # the same operator with a second identity
ok += [
 prove("Prop. identities: one identity each is stable only if (A - 1) cf <= 2 d", cf * (Aop - 1) <= 2 * dd,
       Gp > 0, Aop >= 2, dd >= 0, cf > 0, one >= cf, two <= one),
 prove("Prop. identities: without a reward, further identities never pay", -kk * dd <= -dd, kk >= 1, dd >= 0),
]
beta, b, rho = Reals("beta b rho")
# A silent validator still gives a verdict. Attesting loses B if the fraud is defeated (rho), flagging if it succeeds.
silent = If(rho <= 1 - rho, rho, 1 - rho) * B
ok.append(prove("Gain from fraud: silence with the better verdict beats disputing iff beta >= b + min(rho, 1 - rho) B",
                (mx(beta - rho * B, beta - (1 - rho) * B) >= b) == (beta >= b + silent), 0 <= rho, rho <= 1, b >= 0))
print(f"\n{sum(ok)} of {len(ok)} statements proved")
