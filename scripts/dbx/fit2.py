"""2段階モデル（Benter 方式）
1段目: 能力モデル（LightGBM、オッズを使わない）→ 各馬のスコア
2段目: 条件付きロジット p ∝ exp(a·log(市場確率) + b·スコア)
評価は時系列で分ける（学習 → 2段目の調整 → テスト）。テストで
  ・平均対数尤度（市場のみ と 比較）
  ・1番手の的中率
  ・単勝/複勝を「期待値 ≥ しきい値」で買ったときの 的中率・回収率
を出す。
使い方: python fit2.py [train_end] [valid_end]
"""
import json
import sys

import lightgbm as lgb
import numpy as np
import pandas as pd
from scipy.optimize import minimize

df = pd.read_pickle("feats.pkl")
df = df[df.date >= (sys.argv[3] if len(sys.argv) > 3 else "2023-04-01")].copy()
train_end = sys.argv[1] if len(sys.argv) > 1 else "2025-07-01"
valid_end = sys.argv[2] if len(sys.argv) > 2 else "2026-01-01"
DROP = {"rid", "date", "no", "hid", "name", "win", "top3", "rank", "odds", "pop", "mkt", "fuku", "tan"}
FEATS = [c for c in df.columns if c not in DROP]
tr = df[df.date < train_end]
va = df[(df.date >= train_end) & (df.date < valid_end)]
te = df[df.date >= valid_end]
print("races train/valid/test", tr.rid.nunique(), va.rid.nunique(), te.rid.nunique(), flush=True)

params = dict(objective="binary", learning_rate=0.03, num_leaves=31, min_data_in_leaf=100, feature_fraction=0.7,
              bagging_fraction=0.8, bagging_freq=1, lambda_l2=5.0, verbose=-1)
dtr = lgb.Dataset(tr[FEATS], tr.win)
dva = lgb.Dataset(va[FEATS], va.win)
m = lgb.train(params, dtr, 3000, valid_sets=[dva], callbacks=[lgb.early_stopping(100, verbose=False)])
print("trees", m.best_iteration, flush=True)


def score(d):
    p = np.clip(m.predict(d[FEATS], num_iteration=m.best_iteration), 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


for d in (va, te):
    d["s"] = score(d)
    d["lm"] = np.log(d.mkt)


def probs(d, a, b):
    u = a * d.lm.values + b * d.s.values
    u = pd.Series(u, index=d.index)
    e = np.exp(u - u.groupby(d.rid).transform("max"))
    return e / e.groupby(d.rid).transform("sum")


def nll(w, d):
    p = probs(d, w[0], w[1])
    return -np.log(p[d.win == 1] + 1e-12).sum() / d.rid.nunique()


w = minimize(nll, [1.0, 0.1], args=(va,), method="Nelder-Mead").x
print("weights a(market)=%.3f b(model)=%.3f" % (w[0], w[1]), flush=True)
wm = minimize(lambda x: nll([x[0], 0], va), [1.0], method="Nelder-Mead").x


def report(d, name):
    d = d.copy()
    d["p"] = probs(d, w[0], w[1])
    d["pm"] = probs(d, wm[0], 0)
    d["ps"] = probs(d, 0, 1)
    n = d.rid.nunique()
    res = {"name": name, "races": n,
           "ll_market": round(-nll([wm[0], 0], d), 4), "ll_model_only": round(-nll([0, 1], d), 4), "ll_combined": round(-nll(w, d), 4)}
    for c, k in (("pm", "top1_market"), ("ps", "top1_model_only"), ("p", "top1_combined")):
        top = d.loc[d.groupby("rid")[c].idxmax()]
        res[k] = round(top.win.mean() * 100, 1)
    bets = []
    for thr in (1.0, 1.1, 1.2, 1.3, 1.5, 2.0):
        b = d[d.p * d.odds >= thr]
        if len(b):
            bets.append({"thr": thr, "n": len(b), "hit": round(b.win.mean() * 100, 1), "roi": round(b.tan.sum() / (len(b) * 100) * 100, 1)})
    res["win_bets"] = bets
    # 複勝: 3着内確率の近似（勝率の大きさに応じて）は粗いので、勝率上位・オッズ妙味の単純なルールで見る
    top = d.loc[d.groupby("rid")["p"].idxmax()]
    res["fuku_top1_roi"] = round(top.fuku.sum() / (len(top) * 100) * 100, 1)
    res["tan_top1_roi"] = round(top.tan.sum() / (len(top) * 100) * 100, 1)
    topm = d.loc[d.groupby("rid")["pm"].idxmax()]
    res["tan_fav_roi"] = round(topm.tan.sum() / (len(topm) * 100) * 100, 1)
    return res


out = [report(te, "test_all"), report(te[te.grade.isin([1, 2, 3])], "test_graded"), report(va, "valid_all")]
for r in out:
    print(json.dumps(r, ensure_ascii=False), flush=True)
imp = pd.Series(m.feature_importance("gain"), index=FEATS).sort_values(ascending=False)
print("top features:", ", ".join(f"{k}:{v:.0f}" for k, v in imp.head(20).items()))
m.save_model("model_lgb.txt", num_iteration=m.best_iteration)
json.dump({"a": w[0], "b": w[1], "feats": FEATS, "train_end": train_end, "valid_end": valid_end, "report": out}, open("fit2_result.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
