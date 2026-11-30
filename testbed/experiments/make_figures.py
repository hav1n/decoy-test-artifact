import json, matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
R = json.load(open("results/costs2.json")); R3 = json.load(open("results/costs3.json"))
B, O = "#2a78d6", "#ee6c35"
fig, ax = plt.subplots(figsize=(7.4, 4.6), dpi=150)
lv = {"state\npossession": 0, "state\n(intends trace)": 1, "trace\nknowledge": 2, "detection": 4, "dispute\ncapability": 5}
pts = [("RAT", R["RAT"], 0, B, (-34, -18)), ("KB-RAT", R["KB-RAT"], 0, B, (10, 10)), ("Decoy with RAT", R["Decoy"], 4, B, (12, -4)),
       ("Drill", R3["Drill"], 5, B, (-36, -4)), ("Drill with KB-RAT", R3["Drill+KB-RAT"], 5, B, (12, -4)),
       ("PoD-like", R["PoD-like"], 1, B, (-28, -20)), ("Proof of Diligence", R["PoD reported"], 1, O, (12, -4)),
       ("ONTR, 10 identities", R["ONTR 10"], 2, O, (-52, 10)), ("ONTR, 29 nodes", R["ONTR 29"], 2, O, (-66, 10))]
for name, x, y, c, off in pts:
    ax.scatter([x], [y], s=46, color=c, marker="o" if c == B else "s", zorder=3)
    ax.annotate(name, (x, y), xytext=off, textcoords="offset points", fontsize=9.5, color="#222")
ax.scatter([], [], s=46, color=B, label="measured on the testbed"); ax.scatter([], [], s=46, color=O, marker="s", label="reported in the paper")
ax.set_xscale("log"); ax.set_xlim(20, 2e6); ax.set_ylim(-1, 6.4)
ax.set_yticks(list(lv.values())); ax.set_yticklabels(list(lv.keys()), fontsize=10.5, color="#555")
ax.set_xlabel("cost in USD per month (N = 10, hourly commitments, log scale)", fontsize=10.5)
ax.grid(axis="x", color="#e5e5e5"); ax.set_axisbelow(True)
for s in ("top", "right"): ax.spines[s].set_visible(False)
for s in ("left", "bottom"): ax.spines[s].set_color("#888")
ax.tick_params(colors="#555"); ax.legend(frameon=False, fontsize=9.5, loc="upper right")
fig.tight_layout(); fig.savefig("results/fig4_frontier.png"); fig.savefig("../paper-eurosp/figures/fig4_frontier.png")
