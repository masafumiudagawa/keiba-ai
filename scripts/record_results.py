"""終わったG1の払戻を netkeiba から取り、research/result.json に保存する（成績画面の元データ）。

使い方: python scripts/record_results.py
"""
import glob
import json
import os
import sys
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from backend.core import results as rs  # noqa: E402

today = date.today().isoformat()
for d in sorted(glob.glob(os.path.join(ROOT, "data", "races", "*"))):
    cfg_p = os.path.join(d, "config.json")
    if not os.path.exists(cfg_p):
        continue
    cfg = json.load(open(cfg_p, encoding="utf-8"))
    if not cfg.get("netkeiba_race_id") or not cfg.get("date") or cfg["date"] > today:
        continue
    if os.path.exists(os.path.join(d, "research", "result.json")):
        continue
    r = rs.load_result(d, cfg["netkeiba_race_id"])
    print(os.path.basename(d), "保存" if r else "未確定")
