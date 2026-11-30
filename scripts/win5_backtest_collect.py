import sys, json, re, math, time
sys.path.insert(0, r"C:\Users\wwmudagawa\Documents\馬\keiba_ai")
from concurrent.futures import ThreadPoolExecutor
from backend.core import win5 as w5, win5_data as wd
import requests
UA={"User-Agent":"Mozilla/5.0"}
days=["20261130","20261129","20261128","20261123","20261122","20261121","20261115","20261114","20261108","20261107"]
ids=[]
for d in days:
    t=requests.get(f"https://race.netkeiba.com/top/race_list_sub.html?kaisai_date={d}",headers=UA,timeout=15).text
    for r in sorted(set(re.findall(r"race_id=(\d{12})",t))):
        ids.append((d,r))
print("races",len(ids),flush=True)
def one(x):
    d,rid=x
    try:
        od=w5.fetch_odds(rid)
        if not od["odds"]: return None
        win=w5.fetch_winner(rid)
        if not win: return None
        pa=wd.fetch_past(rid); sh=w5.fetch_shutuba(rid)
        date=f"{d[:4]}-{d[4:6]}-{d[6:]}"
        leak=any(p["date"]>=date for h in pa["horses"].values() for p in h["past"])
        rows={}
        for h in od["odds"]:
            wt=sh["horses"].get(h,{}).get("weight","")
            m=re.search(r"\(([+-]?\d+)\)",wt)
            r=wd.score_horse(pa["horses"].get(h,{"past":[]}),pa["cond"],sh["horses"].get(h,{}).get("jockey",""),int(m.group(1)) if m else None,date)
            rows[h]={"odds":od["odds"][h],"score":r["score"],"npast":len(pa["horses"].get(h,{}).get("past",[]))}
        return {"rid":rid,"date":date,"winner":win,"cond":pa["cond"],"leak":leak,"h":rows}
    except Exception as e:
        return {"rid":rid,"err":str(e)}
with ThreadPoolExecutor(6) as ex:
    res=list(ex.map(one,ids))
res=[r for r in res if r]
json.dump(res,open(sys.argv[1],"w",encoding="utf-8"),ensure_ascii=False)
print("ok",len(res),sum(1 for r in res if "err" in r),sum(1 for r in res if r.get("leak")))
