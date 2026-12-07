"""結果の出たG1で、見立ての重み w を決め直して data/common/g1_calibration.json に保存する。
使い方: python scripts/calibrate_g1.py"""
import glob
import json
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from backend.core import g1_calib as gc  # noqa: E402
from backend.core import results as rs  # noqa: E402

PRIOR_N = 5          # 既定値に寄せる強さ（G1何レース分の重みで既定値を信じるか）
rows = []
for d in sorted(glob.glob(os.path.join(ROOT, "data", "races", "*"))):
    try:
        cfg = json.load(open(os.path.join(d, "config.json"), encoding="utf-8"))
        rev = json.load(open(os.path.join(d, "research", "reviews.json"), encoding="utf-8"))
    except (OSError, ValueError):
        continue
    wp = (rev.get("conclusion") or {}).get("win_probs")
    res = rs.load_result(d, cfg.get("netkeiba_race_id"), fetch=False)
    if not wp or not res:
        continue
    if not res.get("win_odds"):
        try:
            res = rs.fetch_payouts(cfg["netkeiba_race_id"])
            json.dump(res, open(os.path.join(d, "research", "result.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        except Exception:
            continue
    import csv
    no_by_name = {}
    ep = os.path.join(d, "entries.csv")
    if os.path.exists(ep):
        for r in csv.DictReader(open(ep, encoding="utf-8-sig")):
            try:
                no_by_name[r["horse_name"]] = str(int(float(r["gate_number"])))
            except (KeyError, ValueError):
                pass
    ai = {no_by_name[n]: v for n, v in wp.items() if n in no_by_name}
    win = str(res["order"][0]) if res.get("order") else None
    if not ai or not win or win not in ai:
        continue
    rows.append({"race": os.path.basename(d), "ai": ai, "odds": res["win_odds"], "win": win})

grid = [i / 20 for i in range(21)]
ll = {w: sum(math.log(max(gc.mix(r["ai"], r["odds"], w).get(r["win"], 1e-6), 1e-6)) for r in rows) for w in grid}
best = max(grid, key=lambda w: ll[w]) if rows else gc.DEFAULT_W
n = len(rows)
w = round((n * best + PRIOR_N * gc.DEFAULT_W) / (n + PRIOR_N), 3)
out = {"w_ai": w, "best_w_raw": best, "races": n, "race_ids": [r["race"] for r in rows],
       "loglik_by_w": {str(k): round(v, 3) for k, v in ll.items()},
       "note": f"結果の出たG1 {n}レースで、見立ての重みは {best} が最もよく当たった。レースが少ないうちは既定値 {gc.DEFAULT_W} に寄せて {w} を使う。"}
os.makedirs(os.path.dirname(gc.PATH), exist_ok=True)
json.dump(out, open(gc.PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False))
