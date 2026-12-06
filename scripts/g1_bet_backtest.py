"""過去の重賞で「AI式の資金配分」と「期待値で選ぶ買い方」を回し、回収率を出す。
勝率は 5分割の交差検証で、そのレースを学習に使っていない重みから出す（後出しなし）"""
import sys, json, math, random
import numpy as np
from scipy.optimize import minimize
sys.path.insert(0, r"C:\Users\wwmudagawa\Documents\馬\keiba_ai")
from backend.core import win5 as w5, win5_data as wd, betplan as bp

R = {}
for f in sys.argv[1].split(","):
    for l in open(f, encoding="utf-8"):
        r = json.loads(l); R[r["rid"]] = r
P = {json.loads(l)["rid"]: json.loads(l) for l in open(sys.argv[2], encoding="utf-8")}
F = wd.FEATURES

def build(r):
    od = {h: v for h, v in r["odds"].items() if h in r["h"] and v}
    if r["winner"] not in od or len(od) < 5: return None
    mp, _ = w5.race_probs(od)
    hs = list(od)
    X = wd.race_features({h: r["h"][h] for h in hs}, r["cond"], r["date"])
    return {"r": r, "hs": hs, "od": od, "mp": mp, "lm": np.log([max(mp[h], 1e-9) for h in hs]),
            "X": np.array([X[h] for h in hs], float), "y": hs.index(r["winner"])}
D = [x for x in map(build, R.values()) if x]
def nll(w, data, lam):
    t = 0.0
    for d in data:
        z = w[0] * d["lm"] + d["X"] @ w[1:]; z -= z.max()
        t -= z[d["y"]] - math.log(np.exp(z).sum())
    return t / len(data) + lam * (w[1:] @ w[1:])
def fit(data, lam):
    w0 = np.zeros(1 + len(F)); w0[0] = 1
    return minimize(lambda w: nll(w, data, lam), w0, method="L-BFGS-B").x
def fit_odds(data):
    res = minimize(lambda a: nll(np.r_[a, np.zeros(len(F))], data, 0), [1.0])
    return np.r_[res.x, np.zeros(len(F))]
LAM = float(sys.argv[3]) if len(sys.argv) > 3 else 0.005
dates = sorted({d["r"]["date"] for d in D}); K = 5
for k in range(K):
    te = set(dates[k::K]); tr = [d for d in D if d["r"]["date"] not in te]
    wm, wo = fit(tr, LAM), fit_odds(tr)
    for d in D:
        if d["r"]["date"] in te:
            for key, w in (("pm", wm), ("po", wo)):
                z = w[0] * d["lm"] + d["X"] @ w[1:]; z -= z.max(); e = np.exp(z); e /= e.sum()
                d[key] = {h: float(e[i]) for i, h in enumerate(d["hs"])}
def ll(ds, key):
    return sum(math.log(max(d[key][d["r"]["winner"]], 1e-12)) for d in ds) / len(ds)
def top(ds, key):
    return sum(max(d[key], key=d[key].get) == d["r"]["winner"] for d in ds) / len(ds)
print("全レース", len(D))
for lab, sel in (("全体", lambda d: True), ("重賞G3以上", lambda d: d["r"]["cond"]["level"] >= 5), ("G1", lambda d: d["r"]["cond"]["level"] >= 7)):
    ds = [d for d in D if sel(d)]
    print(f"{lab} {len(ds)}R  対数尤度 オッズ{ll(ds,'po'):.4f} モデル{ll(ds,'pm'):.4f}  1番手的中 オッズ{top(ds,'po')*100:.1f}% モデル{top(ds,'pm')*100:.1f}%")

# ---- 払戻
def paid(d, t, sel):
    pay = P[d["r"]["rid"]]["payouts"].get(t, [])
    key = list(sel) if t in ("馬単", "3連単") else sorted(sel)
    for x in pay:
        xs = x["sel"] if t in ("馬単", "3連単") else sorted(x["sel"])
        if xs == key: return x["pay"]
    return 0
def ai_style(p, mp):
    """AI の結論の資金配分（チャンピオンズC・JC）と同じ形: 軸=勝率1位"""
    o = sorted(p, key=p.get, reverse=True)
    a, b, c = o[0], o[1], o[2]
    val = max(o[3:10], key=lambda h: p[h] / max(mp[h], 1e-9))
    L = [("単勝", [a], 18)]
    L += [("馬連", [a, h], x) for h, x in zip(o[1:6], (8, 4, 3, 2.5, 2))]
    L += [("ワイド", [a, h], x) for h, x in zip(o[1:4], (8, 4, 3))]
    L += [("3連複", [a, b, c], 4), ("3連複", [a, b, o[3]], 4), ("3連複", [a, b, o[4]], 2), ("3連複", [a, c, o[3]], 1.5), ("3連複", [a, b, val], 1.5), ("3連複", [a, c, val], 1.5)]
    L += [("ワイド", [b, c], 4), ("ワイド", [b, o[3]], 3), ("馬連", [b, c], 2)]
    L += [("単勝", [val], 3.5), ("複勝", [val], 4), ("ワイド", [a, val], 3), ("単勝", [o[3]], 1.5), ("ワイド", [b, val], 1.5)]
    seen, out = set(), []
    for t, s, x in L:
        k = (t, tuple(s) if t in ("馬単", "3連単") else tuple(sorted(s)))
        if k in seen or len(set(s)) != len(s): continue
        seen.add(k); out.append((t, s, x))
    return out
def ev_style(p, mp, thr):
    """期待値（モデルの的中率×オッズから推定した払戻）が thr 以上の買い目だけ、期待値に比例して買う"""
    o = sorted(p, key=p.get, reverse=True)[:6]
    cands = [("単勝", [h]) for h in p] + [("馬連", [a, b]) for i, a in enumerate(o) for b in o[i+1:]] + \
            [("ワイド", [a, b]) for i, a in enumerate(o) for b in o[i+1:]] + \
            [("3連複", [a, b, c]) for i, a in enumerate(o) for j, b in enumerate(o[i+1:], i+1) for c in o[j+1:]]
    out = []
    for t, s in cands:
        hp = bp.hit_prob(p, t, s); eo = bp.est_odds(mp, t, s)
        ev = hp * eo
        if ev >= thr and hp >= 0.01: out.append((t, s, ev * hp))
    return out
def run(ds, key, strat, thr=1.2):
    stake = ret = 0; per = []
    for d in ds:
        p = {int(h): v for h, v in d[key].items()}; mp = {int(h): v for h, v in d["mp"].items()}
        lines = ai_style(p, mp) if strat == "ai" else ev_style(p, mp, thr)
        if not lines: continue
        tot = sum(x for _, _, x in lines)
        s = r = 0
        for t, sel, x in lines:
            amt = 100000 * x / tot; s += amt
            r += amt / 100 * paid(d, t, sel)
        stake += s; ret += r; per.append((s, r))
    if not per: return None
    random.seed(0); bs = []
    for _ in range(2000):
        smp = [random.choice(per) for _ in per]; bs.append(sum(b for _, b in smp) / sum(a for a, _ in smp))
    bs.sort()
    return len(per), ret / stake, bs[50], bs[1950]
for lab, lv in (("重賞G3以上", 5), ("G1", 7)):
    ds = [d for d in D if d["r"]["cond"]["level"] >= lv and d["r"]["rid"] in P]
    print(f"\n== {lab}（払戻あり {len(ds)}R、1レース10万円）")
    for key, kl in (("po", "オッズのみの勝率"), ("pm", "オッズ＋データのモデル")):
        for strat, sl in (("ai", "AI式の配分"), ("ev", "期待値1.2以上だけ買う")):
            res = run(ds, key, strat)
            if res: print(f"  {kl} × {sl}: {res[0]}R 回収率 {res[1]*100:.0f}%（95%の範囲 {res[2]*100:.0f}〜{res[3]*100:.0f}%）")
            else: print(f"  {kl} × {sl}: 該当なし")
