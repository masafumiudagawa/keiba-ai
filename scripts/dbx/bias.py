"""券種・オッズ帯ごとの回収率（市場の構造的な偏り）。単勝オッズから Harville 式で組合せの確率を出し、
その確率帯の組合せを「全部買った」場合の回収率を、実際の払戻で計算する。"""
import glob, json, itertools, math
from collections import defaultdict
import numpy as np
races = {}
for f in glob.glob("r*.jsonl"):
    for line in open(f, encoding="utf-8"):
        try: r = json.loads(line)
        except ValueError: continue
        if r.get("surface") in ("芝", "ダ"): races[r["rid"]] = r
print("races", len(races))
acc = defaultdict(lambda: [0, 0, 0])   # key → [stake, payout, hits]
def add(k, stake, pay):
    a = acc[k]; a[0] += stake; a[1] += pay; a[2] += 1 if pay else 0
def bucket(p, edges):
    for e in edges:
        if p >= e: return f">={e}"
    return f"<{edges[-1]}"
for r in races.values():
    rows, seen = [], set()
    for x in r["rows"]:
        if x.get("jid") and x.get("odds") and x.get("no") and x["no"] not in seen:
            seen.add(x["no"]); rows.append(x)
    if len(rows) < 5: continue
    pays = {k: {tuple(s): p for s, p in v} for k, v in (r.get("pays") or {}).items()}
    inv = sum(1 / x["odds"] for x in rows)
    p = {x["no"]: (1 / x["odds"]) / inv for x in rows}
    g = "重賞" if r.get("grade") in (1, 2, 3) else "全"
    for x in rows:
        ob = bucket(x["odds"], [100, 50, 20, 10, 5, 3, 2, 1.5, 1.0])
        for gg in {"全", g}:
            add(("単勝", gg, ob), 100, pays.get("単勝", {}).get((x["no"],), 0))
            add(("複勝", gg, ob), 100, pays.get("複勝", {}).get((x["no"],), 0))
    nos = list(p)
    for a, b in itertools.combinations(nos, 2):
        pab = p[a] * p[b] / (1 - p[a]) + p[b] * p[a] / (1 - p[b])
        k = tuple(sorted((a, b)))
        bk = bucket(pab, [0.2, 0.1, 0.05, 0.02, 0.01, 0.005, 0.002, 0])
        # ワイド（両方3着内）の確率
        pw = 0.0
        for c in nos:
            if c in (a, b): continue
            for o in itertools.permutations((a, b, c)):
                pw += p[o[0]] * p[o[1]] / (1 - p[o[0]]) * p[o[2]] / (1 - p[o[0]] - p[o[1]])
        bw = bucket(pw, [0.5, 0.3, 0.2, 0.1, 0.05, 0.02, 0.01, 0])
        for gg in {"全", g}:
            add(("馬連", gg, bk), 100, pays.get("馬連", {}).get(k, 0))
            add(("ワイド", gg, bw), 100, pays.get("ワイド", {}).get(k, 0))
        for o in ((a, b), (b, a)):
            q = p[o[0]] * p[o[1]] / (1 - p[o[0]])
            bu = bucket(q, [0.1, 0.05, 0.02, 0.01, 0.005, 0.002, 0.001, 0])
            for gg in {"全", g}:
                add(("馬単", gg, bu), 100, pays.get("馬単", {}).get(o, 0))
    if len(nos) <= 18:
        for c in itertools.combinations(nos, 3):
            tot = 0.0
            for o in itertools.permutations(c):
                q = p[o[0]] * p[o[1]] / (1 - p[o[0]]) * p[o[2]] / (1 - p[o[0]] - p[o[1]])
                tot += q
                bk3 = bucket(q, [0.05, 0.02, 0.01, 0.005, 0.002, 0.001, 0.0005, 0.0002, 0])
                for gg in {"全", g}:
                    add(("3連単", gg, bk3), 100, pays.get("3連単", {}).get(o, 0))
            bk = bucket(tot, [0.1, 0.05, 0.02, 0.01, 0.005, 0.002, 0.001, 0])
            for gg in {"全", g}:
                add(("3連複", gg, bk), 100, pays.get("3連複", {}).get(tuple(sorted(c)), 0))
out = []
for (t, g, b), (s, pay, h) in sorted(acc.items()):
    out.append({"type": t, "scope": g, "bucket": b, "bets": s // 100, "hits": h, "roi": round(pay / s * 100, 1)})
json.dump(out, open("bias.json", "w", encoding="utf-8"), ensure_ascii=False, indent=0)
for o in out:
    if o["scope"] == "全" or o["type"] in ("単勝", "複勝"):
        print(o["type"], o["scope"], o["bucket"], o["bets"], o["hits"], o["roi"])
