"""オッズ＋データの条件付きロジットを最尤推定し、日付単位の交差検証でオッズのみと比べる"""
import sys, json, math, re
import numpy as np
from scipy.optimize import minimize
sys.path.insert(0, r"C:\Users\wwmudagawa\Documents\馬\keiba_ai")
from backend.core import win5 as w5, win5_data as wd

R = [json.loads(l) for l in open(sys.argv[1], encoding="utf-8")]
R = [r for r in R if r["winner"] in r["odds"] and len(r["odds"]) >= 5]
print("races", len(R))
F = wd.FEATURES
def build(r):
    od = {h: v for h, v in r["odds"].items() if h in r["h"]}
    if r["winner"] not in od: return None
    mp, _ = w5.race_probs(od)
    hs = list(od)
    X = wd.race_features({h: r["h"][h] for h in hs}, r["cond"], r["date"])
    lm = np.log([max(mp[h], 1e-9) for h in hs])
    return lm, np.array([X[h] for h in hs], float), hs.index(r["winner"]), r["date"]
D = [x for x in map(build, R) if x]
print("usable", len(D))

def nll(w, data, lam):
    a, b = w[0], w[1:]
    t = 0.0
    for lm, X, y, _ in data:
        z = a * lm + X @ b
        z -= z.max()
        t -= z[y] - math.log(np.exp(z).sum())
    return t / len(data) + lam * (b @ b)

def fit(data, lam, use_data=True):
    k = len(F) if use_data else 0
    w0 = np.zeros(1 + len(F)); w0[0] = 1.0
    if not use_data:
        res = minimize(lambda a: nll(np.r_[a, np.zeros(len(F))], data, 0), [1.0])
        return np.r_[res.x, np.zeros(len(F))]
    res = minimize(lambda w: nll(w, data, lam), w0, method="L-BFGS-B")
    return res.x

def evaluate(w, data):
    ll = 0; top = 0
    for lm, X, y, _ in data:
        z = w[0] * lm + X @ w[1:]; z -= z.max(); p = np.exp(z) / np.exp(z).sum()
        ll += math.log(max(p[y], 1e-12)); top += int(np.argmax(p) == y)
    return ll / len(data), top / len(data)

dates = sorted(set(d[3] for d in D))
K = 5
folds = [set(dates[i::K]) for i in range(K)]
for lam in [0.0, 0.002, 0.01]:
    agg = {"odds": [0, 0], "model": [0, 0], "raw_odds": [0, 0]}
    n = 0
    for f in folds:
        tr = [d for d in D if d[3] not in f]; te = [d for d in D if d[3] in f]
        wo = fit(tr, 0, False); wm = fit(tr, lam)
        for key, w in (("odds", wo), ("model", wm), ("raw_odds", np.r_[1.0, np.zeros(len(F))])):
            ll, top = evaluate(w, te); agg[key][0] += ll * len(te); agg[key][1] += top * len(te)
        n += len(te)
    print(f"lam={lam}", {k: (round(v[0] / n, 4), round(v[1] / n * 100, 1)) for k, v in agg.items()})
w = fit(D, float(sys.argv[2]) if len(sys.argv) > 2 else 0.002)
print("weights a(odds)=", round(w[0], 3))
for name, b in zip(F, w[1:]): print(f"  {name:12s} {b:+.3f}")
json.dump({"a": float(w[0]), "b": dict(zip(F, map(float, w[1:]))), "n_races": len(D)}, open(sys.argv[3] if len(sys.argv) > 3 else "w5bt/weights.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
