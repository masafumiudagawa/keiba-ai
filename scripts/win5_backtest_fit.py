import sys, json, math
import numpy as np
from scipy.optimize import minimize
sys.path.insert(0, r"C:\Users\wwmudagawa\Documents\馬\keiba_ai")
from backend.core import win5 as w5, win5_data as wd
R=[r for r in json.load(open(sys.argv[1],encoding="utf-8")) if r["winner"] in r["h"]]
NAMES=["margin_score","past_pop","last3f","front","front_x_pace","jockey","layoff","exp"]
def feats(r):
    od={h:v["odds"] for h,v in r["h"].items()}
    mp,_=w5.race_probs(od)
    hs=list(od); cond=r["cond"]; D=cond.get("distance",0); S=cond.get("surface","")
    X=[]
    for h in hs:
        v=r["h"][h]; P=v["past"]
        pp=[x["pop"]/x["field"] for x in P[:3] if x.get("pop") and x.get("field")]
        f3=[x["last3f"] for x in P[:5] if x.get("last3f") and x["surface"]==S and abs(x["distance"]-D)<=300]
        fr=[x["passing"][0]/x["field"] for x in P[:3] if x.get("passing") and x.get("field")]
        jb=next((b for k,b in wd.TOP_JOCKEYS.items() if v["jockey"] and v["jockey"].startswith(k)),0.0)
        lay=0
        if P:
            from datetime import datetime
            try: lay= (datetime.strptime(r["date"],"%Y-%m-%d")-datetime.strptime(P[0]["date"],"%Y-%m-%d")).days>=150
            except: pass
        X.append([v["score"], -np.mean(pp) if pp else np.nan, np.mean(f3) if f3 else np.nan, np.mean(fr) if fr else np.nan, 0, jb, float(lay), min(len(P),5)])
    X=np.array(X,dtype=float)
    # 3Fは馬場/距離でズレるのでレース内で相対化。欠損はレース内平均
    for j in range(X.shape[1]):
        col=X[:,j]; m=np.nanmean(col) if np.any(~np.isnan(col)) else 0
        col[np.isnan(col)]=m; sd=col.std() or 1; X[:,j]=(col-col.mean())/sd if j not in (5,6) else col
    X[:,2]*=-1  # 速い上がりほど＋
    nfront=(X[:,3]< -0.8).sum()
    X[:,4]= -X[:,3]*(nfront-2)   # 先行馬が多いほど先行は不利 → 符号は学習
    X[:,3]*=-1  # 前に行くほど＋
    lm=np.log(np.array([mp[h] for h in hs]))
    y=hs.index(r["winner"])
    return lm,X,y
F=[feats(r) for r in R]
def nll(w,idx,use):
    a=w[0]; b=np.zeros(len(NAMES)); b[use]=w[1:]
    t=0
    for i in idx:
        lm,X,y=F[i]; z=a*lm+X@b; z-=z.max(); t-= z[y]-math.log(np.exp(z).sum())
    return t
dates=sorted(set(r["date"] for r in R))
folds=[[i for i,r in enumerate(R) if r["date"]==d] for d in dates]
def cv(use):
    tot=0; n=0; top=0; coefs=[]
    for k in range(len(folds)):
        tr=[i for j,f in enumerate(folds) if j!=k for i in f]; te=folds[k]
        w0=np.zeros(1+len(use)); w0[0]=1
        res=minimize(nll,w0,args=(tr,use),method="L-BFGS-B")
        coefs.append(res.x); tot+=nll(res.x,te,use); n+=len(te)
        a=res.x[0]; b=np.zeros(len(NAMES)); b[use]=res.x[1:]
        for i in te:
            lm,X,y=F[i]; top+= int(np.argmax(a*lm+X@b)==y)
    return tot/n, top/n, np.mean(coefs,axis=0)
base=sum(nll(np.array([1.0]),[i],[] ) for i in range(len(R)))/len(R)
print("オッズのみ(補正なし係数1)", round(base,4))
print("オッズ(係数学習)", [round(x,4) if not isinstance(x,np.ndarray) else np.round(x,3) for x in cv([])])
for j in range(len(NAMES)):
    l,t,c=cv([j]); print(f"+{NAMES[j]:14s} cv={l:.4f} top1={t*100:.1f}% coef={np.round(c,3)}")
l,t,c=cv(list(range(len(NAMES)))); print(f"全部入り cv={l:.4f} top1={t*100:.1f}% coef={np.round(c,3)}")
