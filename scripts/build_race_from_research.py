"""research/*.json から既存スコアリング用の CSV を生成する。

usage: python scripts/build_race_from_research.py japan_cup_2026

生成するファイル（既存があれば上書き）:
  horse_history.csv   近5走（レース内容付き）
  extended_data.csv   血統・脚質・上がり等
  odds.csv            experts.json の odds
  weather.csv         experts.json の weather
  entries.csv         sire / dam_sire / 前走 を補完（行・枠順はそのまま）
"""
import json
import os
import sys
from datetime import datetime

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from backend.core.research import load_research  # noqa: E402

STYLE = {"逃げ": "nige", "先行": "senko", "差し": "sashi", "追込": "oikomi", "追い込み": "oikomi"}


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def main(race_id: str):
    race_dir = os.path.join(ROOT, "data", "races", race_id)
    res = load_research(race_dir)
    horses, experts = res["horses"], res["experts"]
    entries = pd.read_csv(os.path.join(race_dir, "entries.csv"), encoding="utf-8-sig")
    for col in ("sire", "dam_sire", "prev_race"):  # 空列は float で読まれるので文字列を入れられるようにする
        if col in entries.columns:
            entries[col] = entries[col].astype(object)

    hist_rows, ext_rows = [], []
    for name in entries["horse_name"]:
        h = horses.get(name, {})
        prof = h.get("profile", {}) or {}
        races = h.get("races", []) or []
        for r in races[:5]:
            hist_rows.append({
                "horse_name": name,
                "race_date": r.get("date"),
                "venue": r.get("venue"),
                "race_name": r.get("race_name"),
                "grade": r.get("grade"),
                "distance": r.get("distance"),
                "surface": r.get("surface"),
                "track_condition": r.get("track"),
                "field_size": r.get("field_size"),
                "finish_position": r.get("finish"),
                "finish_time": r.get("time"),
                "last_3f": r.get("last3f"),
                "jockey_name": r.get("jockey"),
                "horse_weight": None,
                "popularity": r.get("popularity"),
                "sire": prof.get("sire"),
                "passing_pattern": r.get("passing"),
                "content_grade": r.get("content_grade"),
            })
        l3 = [x for x in (_f(r.get("last3f")) for r in races[:5]) if x]
        ext_rows.append({
            "horse_name": name,
            "best_last3f": min(l3) if l3 else None,
            "avg_last3f": round(sum(l3) / len(l3), 1) if l3 else None,
            "running_style": STYLE.get(str(prof.get("running_style", "")), "senko"),
            "passing_pattern": races[0].get("passing") if races else None,
            "sire": prof.get("sire"),
            "dam_sire": prof.get("dam_sire"),
            "trainer": prof.get("trainer"),
            "owner": prof.get("owner"),
        })
        if prof.get("sire"):
            entries.loc[entries["horse_name"] == name, "sire"] = prof.get("sire")
        if prof.get("dam_sire"):
            entries.loc[entries["horse_name"] == name, "dam_sire"] = prof.get("dam_sire")
        if races:
            entries.loc[entries["horse_name"] == name, "prev_race"] = races[0].get("race_name")
            entries.loc[entries["horse_name"] == name, "prev_finish"] = races[0].get("finish")
            entries.loc[entries["horse_name"] == name, "prev_distance"] = races[0].get("distance")

    pd.DataFrame(hist_rows).to_csv(os.path.join(race_dir, "horse_history.csv"), index=False, encoding="utf-8-sig")
    pd.DataFrame(ext_rows).to_csv(os.path.join(race_dir, "extended_data.csv"), index=False, encoding="utf-8-sig")
    entries.to_csv(os.path.join(race_dir, "entries.csv"), index=False, encoding="utf-8-sig")

    odds = experts.get("odds") or {}
    if odds:
        gate = dict(zip(entries["horse_name"], entries["gate_number"]))
        fetched = experts.get("odds_fetched_at") or datetime.now().strftime("%Y-%m-%d %H:%M")
        rows = [{"gate_number": gate.get(n), "horse_name": n, "win_odds": o.get("win"),
                 "popularity": o.get("popularity"), "fetched_at": fetched} for n, o in odds.items()]
        pd.DataFrame(rows).sort_values("gate_number").to_csv(
            os.path.join(race_dir, "odds.csv"), index=False, encoding="utf-8-sig")

    w = experts.get("weather") or {}
    if w:
        with open(os.path.join(race_dir, "config.json"), encoding="utf-8") as f:
            venue = json.load(f).get("venue", "")
        pd.DataFrame([{
            "location": venue, "fetched_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "race_date": "", "forecast": w.get("forecast"),
            "predicted_track_condition": w.get("track_condition") or "良",
        }]).to_csv(os.path.join(race_dir, "weather.csv"), index=False, encoding="utf-8-sig")

    print(f"{race_id}: {len(hist_rows)} history rows, {len(ext_rows)} horses, odds={len(odds)}, weather={'yes' if w else 'no'}")
    missing = [n for n in entries["horse_name"] if n not in horses]
    if missing:
        print("research missing for:", ", ".join(missing))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "japan_cup_2026")
