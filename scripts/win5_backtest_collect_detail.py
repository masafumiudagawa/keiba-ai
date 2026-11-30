import sys, json, re
sys.path.insert(0, r"C:\Users\wwmudagawa\Documents\馬\keiba_ai")
from concurrent.futures import ThreadPoolExecutor
from backend.core import win5 as w5, win5_data as wd
old=json.load(open(sys.argv[1],encoding="utf-8"))
def one(r):
    if "h" not in r: return None
    pa=wd.fetch_past(r["rid"]); sh=w5.fetch_shutuba(r["rid"])
    for h,v in r["h"].items():
        v["past"]=pa["horses"].get(h,{}).get("past",[])
        v["jockey"]=sh["horses"].get(h,{}).get("jockey","")
        v["weight"]=sh["horses"].get(h,{}).get("weight","")
    return r
with ThreadPoolExecutor(8) as ex: res=[x for x in ex.map(one,old) if x]
json.dump(res,open(sys.argv[2],"w",encoding="utf-8"),ensure_ascii=False)
print(len(res))
