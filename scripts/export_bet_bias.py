"""検証フォルダの bias.json（券種・確率帯ごとの実際の回収率）を、アプリ用の data/common/bet_bias.json に書き出す。
使い方: python scripts/export_bet_bias.py <bias.json> <レース数>"""
import json, os, sys
from collections import defaultdict
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
src, n_races = sys.argv[1], int(sys.argv[2])
rows = json.load(open(src, encoding="utf-8"))
out = defaultdict(list)
for r in rows:
    if r["scope"] != "全":
        continue
    b = r["bucket"]
    edge = float(b[2:]) if b.startswith(">=") else 0.0
    out[r["type"]].append([edge, r["roi"], r["bets"]])
for t in out:
    out[t].sort(key=lambda x: -x[0])
doc = {"races": n_races, "by": {"単勝": "単勝オッズ", "複勝": "単勝オッズ", "その他": "単勝オッズから出した組合せの確率（Harville式）"},
       "table": out, "note": f"JRA {n_races}レースの実際の払戻で、確率帯ごとに『全部買った場合の回収率』を出したもの。人気薄ほど回収率が低い。"}
p = os.path.join(ROOT, "data", "common", "bet_bias.json")
json.dump(doc, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(p, {t: len(v) for t, v in out.items()})
