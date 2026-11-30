"""過去WIN5の残り票数から「WIN5の票の入り方」を推定する。
各レースで勝ち馬に残った票の割合 r = 残り票数_i / 残り票数_{i-1} を、
単勝の支持率 v（=1/オッズの正規化）から share = v^a / Σv^a（＋1倍台の本命の上乗せ b）で説明する。"""
import json, math, sys
import numpy as np
from scipy.optimize import minimize
sys.path.insert(0, ".")
from backend.core.win5 import _ret_rate
d = json.load(open(sys.argv[1], encoding="utf-8"))
rows = []
for x in d:
    prev = x["votes"]
    for i, r in enumerate(x["races"]):
        rem = x["remaining"][i]
        if not r["odds"] or r["winner"] not in r["odds"] or not prev or not rem:
            prev = rem; continue
        o = r["odds"]; fav = min(o, key=o.get)
        rows.append({"o": o, "w": r["winner"], "ratio": rem / prev, "fav": fav, "leg": i, "date": x["date"]})
        prev = rem
print("legs", len(rows))
def share(o, a, b, c):
    hs = list(o); lv = np.array([-math.log(o[h]) for h in hs])
    fav = min(o, key=o.get)
    z = a * lv + np.array([b if (h == fav and o[h] < 2.0) else (c if h == fav else 0.0) for h in hs])
    z = np.exp(z - z.max()); z /= z.sum()
    return dict(zip(hs, z))
def loss(t):
    a, b, c = t
    return sum((math.log(share(r["o"], a, b, c)[r["w"]]) - math.log(r["ratio"])) ** 2 for r in rows)
base = loss((1, 0, 0))
f1 = minimize(lambda t: loss((t[0], 0, 0)), [1.0], method="Nelder-Mead")
f3 = minimize(loss, [1.0, 0, 0], method="Nelder-Mead")
print("SSE a=1:", round(base, 1), " fit a:", f1.x.round(3), round(f1.fun, 1), " fit a,b(1倍台本命),c(2倍以上の本命):", f3.x.round(3), round(f3.fun, 1))
# バケツ別：勝ち馬の WIN5 割合 / 単勝の支持率
def v_of(o, h):
    q = {k: 1 / x for k, x in o.items()}; return q[h] / sum(q.values())
import collections
B = collections.defaultdict(list)
for r in rows:
    o = r["o"]; w = r["w"]; ow = o[w]; fo = o[r["fav"]]
    key = ("本命1倍台" if fo < 2 else "本命2倍台" if fo < 3 else "本命3倍以上") + "|" + ("本命が勝ち" if w == r["fav"] else "本命以外が勝ち")
    B[key].append(math.log(r["ratio"] / v_of(o, w)))
for k in sorted(B):
    v = np.array(B[k]); print(f"{k:24s} n={len(v):4d}  WIN5票/単勝支持 = {math.exp(v.mean()):.2f}倍 (中央 {math.exp(np.median(v)):.2f})")
# 勝ち馬のオッズ帯別
C = collections.defaultdict(list)
for r in rows:
    ow = r["o"][r["w"]]
    k = "~2" if ow < 2 else "2-4" if ow < 4 else "4-8" if ow < 8 else "8-16" if ow < 16 else "16-40" if ow < 40 else "40+"
    C[k].append(math.log(r["ratio"] / v_of(r["o"], r["w"])))
for k in ["~2", "2-4", "4-8", "8-16", "16-40", "40+"]:
    v = np.array(C[k]); print(f"勝ち馬 {k:6s}倍 n={len(v):4d}  WIN5票/単勝支持 = {math.exp(v.mean()):.2f}倍")
json.dump({"a": f3.x[0], "b": f3.x[1], "c": f3.x[2], "a_only": f1.x[0]}, open("data/win5_history/fit.json", "w"))
