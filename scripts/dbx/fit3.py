"""オッズの「ずれ」だけを学習する（市場確率を出発点 init_score にして、木はその補正だけを学ぶ）"""
import json, sys
import lightgbm as lgb, numpy as np, pandas as pd
df = pd.read_pickle("feats.pkl")
start = sys.argv[3] if len(sys.argv) > 3 else "2023-04-01"
df = df[df.date >= start].copy()
train_end, valid_end = sys.argv[1], sys.argv[2]
df["lm"] = np.log(df.mkt)
df["logit_m"] = np.log(df.mkt / (1 - df.mkt))
df["lodds"] = np.log(df.odds)
DROP = {"rid","date","no","hid","name","win","top3","rank","odds","pop","mkt","fuku","tan","lm","logit_m"}
FEATS = [c for c in df.columns if c not in DROP] + ["pop"]
tr = df[df.date < train_end]; va = df[(df.date >= train_end) & (df.date < valid_end)]; te = df[df.date >= valid_end]
print("races", tr.rid.nunique(), va.rid.nunique(), te.rid.nunique())
P = dict(objective="binary", learning_rate=0.01, num_leaves=15, min_data_in_leaf=400, feature_fraction=0.6,
         bagging_fraction=0.8, bagging_freq=1, lambda_l2=20.0, verbose=-1)
m = lgb.train(P, lgb.Dataset(tr[FEATS], tr.win, init_score=tr.logit_m), 3000,
              valid_sets=[lgb.Dataset(va[FEATS], va.win, init_score=va.logit_m)], callbacks=[lgb.early_stopping(200, verbose=False)])
print("trees", m.best_iteration)
def probs(d):
    u = d.logit_m + m.predict(d[FEATS], num_iteration=m.best_iteration, raw_score=True)
    e = np.exp(u - u.groupby(d.rid).transform("max")); return e / e.groupby(d.rid).transform("sum")
def ll(d, c): return float(np.log(d.loc[d.win == 1, c] + 1e-12).sum() / d.rid.nunique())
def rep(d, name):
    d = d.copy(); d["p"] = probs(d)
    r = {"name": name, "races": d.rid.nunique(), "ll_market": round(ll(d, "mkt"), 4), "ll_model": round(ll(d, "p"), 4)}
    b = []
    for thr in (1.0, 1.05, 1.1, 1.2, 1.3, 1.5):
        x = d[d.p * d.odds >= thr]
        if len(x): b.append({"thr": thr, "n": len(x), "hit": round(x.win.mean()*100, 1), "roi": round(x.tan.sum()/len(x), 1)})
    r["win_bets"] = b
    # 比率（モデル/市場）の上位で買う
    d["ratio"] = d.p / d.mkt
    for q in (1.1, 1.2, 1.3):
        x = d[d.ratio >= q]
        if len(x): r[f"ratio>={q}"] = {"n": len(x), "hit": round(x.win.mean()*100,1), "roi_tan": round(x.tan.sum()/len(x),1), "roi_fuku": round(x.fuku.sum()/len(x),1)}
    r["all_roi_tan"] = round(d.tan.sum()/len(d), 1)
    return r
for r in (rep(te, "test"), rep(te[te.grade.isin([1,2,3])], "test_graded"), rep(va, "valid")):
    print(json.dumps(r, ensure_ascii=False))
imp = pd.Series(m.feature_importance("gain"), index=FEATS).sort_values(ascending=False)
print(", ".join(f"{k}:{v:.0f}" for k, v in imp.head(15).items()))
m.save_model("model_resid.txt", num_iteration=m.best_iteration)
