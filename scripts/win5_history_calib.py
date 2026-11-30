"""過去WIN5対象レースの勝率較正: p ∝ (1/o)^β の β と、オッズ帯別の 実際の勝率/単勝支持率"""
import json, math, sys, collections
import numpy as np
from scipy.optimize import minimize_scalar
sys.path.insert(0, ".")
from backend.core.win5 import race_probs
d = json.load(open(sys.argv[1], encoding="utf-8"))
R = [r for x in d for r in x["races"] if r and r["odds"] and r["winner"] in r["odds"]]
def nll(b):
    s = 0
    for r in R:
        lv = {h: -b * math.log(o) for h, o in r["odds"].items()}
        m = max(lv.values()); z = sum(math.exp(v - m) for v in lv.values())
        s -= lv[r["winner"]] - m - math.log(z)
    return s
f = minimize_scalar(nll, bounds=(0.5, 2), method="bounded")
cur = 0
for r in R:
    p, _ = race_probs(r["odds"]); cur -= math.log(p[r["winner"]])
print("races", len(R), " beta", round(f.x, 3), " NLL beta:", round(f.fun, 1), " NLL β=1:", round(nll(1), 1), " NLL 現行(回収率表):", round(cur, 1))
B = collections.defaultdict(lambda: [0, 0.0, 0.0])
for r in R:
    q = {h: 1 / o for h, o in r["odds"].items()}; t = sum(q.values())
    p, _ = race_probs(r["odds"])
    for h, o in r["odds"].items():
        k = "1.0-1.9" if o < 2 else "2-3.9" if o < 4 else "4-7.9" if o < 8 else "8-15.9" if o < 16 else "16-39" if o < 40 else "40-99" if o < 100 else "100+"
        B[k][0] += (h == r["winner"]); B[k][1] += q[h] / t; B[k][2] += p[h]
for k in ["1.0-1.9", "2-3.9", "4-7.9", "8-15.9", "16-39", "40-99", "100+"]:
    w, v, p = B[k]; print(f"{k:8s} 勝ち {w:4d}  単勝支持での予想 {v:7.1f} → 実/予 {w / v:.2f}   現行モデル予想 {p:7.1f} → 実/予 {w / p:.2f}")
