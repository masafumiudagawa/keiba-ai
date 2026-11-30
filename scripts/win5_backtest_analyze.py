import sys, json, math
sys.path.insert(0, r"C:\Users\wwmudagawa\Documents\馬\keiba_ai")
from backend.core import win5 as w5, win5_data as wd
R=[r for r in json.load(open(sys.argv[1],encoding="utf-8")) if "h" in r and r["winner"] in r["h"]]
print("races",len(R))
def probs(r):
    od={h:v["odds"] for h,v in r["h"].items()}
    mp,_=w5.race_probs(od)
    dp=wd.data_probs({h:v["score"] for h,v in r["h"].items()},mp)
    return od,mp,dp
def subset(name,f):
    S=[r for r in R if f(r)]
    print(f"\n== {name}: {len(S)} races")
    for w in (1.0,0.8,0.6,0.4,0.2,0.0):
        ll=0;top=0
        for r in S:
            od,mp,dp=probs(r)
            p=wd.blend(mp,dp,w) if w<1 else mp
            ll+=-math.log(max(p[r["winner"]],1e-9))
            top+= max(p,key=p.get)==r["winner"]
        print(f" w_market={w:.1f}  logloss={ll/len(S):.4f}  top1={top/len(S)*100:.1f}%")
    # 単勝: データ/オッズ比が高い馬だけ買ったときの実回収率（確定オッズ）
    for th in (1.2,1.5,2.0):
        bet=ret=0
        for r in S:
            od,mp,dp=probs(r)
            for h in od:
                if dp[h]>mp[h]*th and od[h]<=30:
                    bet+=100; ret+= od[h]*100 if h==r["winner"] else 0
        print(f" 単勝 data/market>{th} (30倍以下): {bet//100}点 回収率 {ret/bet*100 if bet else 0:.0f}%")
    bet=ret=0
    for r in S:
        od,mp,dp=probs(r)
        for h in od:
            if dp[h]<mp[h]*0.6 and od[h]<=10:
                bet+=100; ret+= od[h]*100 if h==r["winner"] else 0
    print(f" 単勝 data/market<0.6 (10倍以下=過剰人気判定): {bet//100}点 回収率 {ret/bet*100 if bet else 0:.0f}%")
subset("全レース",lambda r:True)
subset("2歳戦以外・障害以外",lambda r:r["cond"].get("surface")!="障" and "2歳" not in r["cond"].get("name",""))
subset("1勝クラス以上",lambda r:any(k in r["cond"].get("name","") for k in ("1勝","2勝","3勝","特別","S","賞")) and "2歳" not in r["cond"].get("name",""))
print()
for lo,hi in ((1,10),(1,30)):
    bet=ret=0
    for r in R:
        for h,v in r["h"].items():
            if lo<=v["odds"]<=hi: bet+=100; ret+=v["odds"]*100 if h==r["winner"] else 0
    print(f"基準: {lo}-{hi}倍を全部買う {bet//100}点 回収率 {ret/bet*100:.0f}%")
wins=0;n=0
for r in R:
    od,mp,dp=probs(r)
    for h in od:
        if dp[h]>mp[h]*2 and od[h]<=30: n+=1; wins+= h==r["winner"]
print("data/market>2 の勝ち数",wins,"/",n)
