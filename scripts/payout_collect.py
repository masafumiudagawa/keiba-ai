"""重賞（G3以上）の払戻を集める。jsonl 追記・再開可"""
import sys, json, time, os
sys.path.insert(0, os.path.dirname(__file__))
from payout_fetch import fetch_payouts
src, out = sys.argv[1:3]
R = {}
for f in src.split(","):
    for l in open(f, encoding="utf-8"):
        r = json.loads(l); R[r["rid"]] = r
done = set()
if os.path.exists(out):
    done = {json.loads(l)["rid"] for l in open(out, encoding="utf-8") if l.strip()}
todo = [rid for rid, r in R.items() if r["cond"]["level"] >= 5 and rid not in done]
print("todo", len(todo), flush=True)
with open(out, "a", encoding="utf-8") as fo:
    for k, rid in enumerate(todo):
        for a in range(3):
            try:
                p = fetch_payouts(rid)
                if not p["payouts"].get("単勝"): raise RuntimeError("no payout")
                fo.write(json.dumps({"rid": rid, **p}, ensure_ascii=False) + "\n"); fo.flush(); break
            except Exception as e:
                print("err", rid, e, flush=True); time.sleep(15 * (a + 1))
        time.sleep(1.5)
print("finished", flush=True)
