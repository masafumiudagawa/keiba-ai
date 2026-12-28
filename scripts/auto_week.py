"""今週の JRA G1 と WIN5 を netkeiba から見つけて、レースの土台を作る（決まった処理だけ。調査はクラウドの Claude が行う）。

usage:
  python scripts/auto_week.py            # 今日から7日先までを調べて、未登録の G1 を作成・出馬表を更新
  python scripts/auto_week.py --days 3

作るもの（G1 ごと: data/races/<id>/）
  config.json        レース名・日付・場・距離・発走・netkeiba_race_id・auto=true
  entries.csv        出馬表（枠順確定前は登録馬、確定後は馬番つき）
  horse_history.csv  近5走（research/horses_*.json が無い間の仮データ。出馬表の過去走から）
  extended_data.csv  上がり・脚質（同上）
WIN5: data/win5/<date>.json が無ければ race_ids と空の races を書く（調査メモは後から Claude が埋める）
最後に automation/this_week.json に今週の状況（何が揃っていて何が足りないか）を書く。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone

import pandas as pd
import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
RACES = os.path.join(ROOT, "data", "races")
JST = timezone(timedelta(hours=9))
UA = {"User-Agent": "Mozilla/5.0"}
VENUES = {"01": "札幌", "02": "函館", "03": "福島", "04": "新潟", "05": "東京", "06": "中山", "07": "中京", "08": "京都", "09": "阪神", "10": "小倉"}


def now_jst() -> datetime:
    return datetime.now(JST).replace(tzinfo=None)


FAILS: list[str] = []
OK = [0]


def get(url: str, **kw) -> str:
    """netkeiba は短時間に大量に取ると 400 を返すので、間隔を空けて取り、断られたら待って取り直す"""
    if FAILS and not OK[0]:   # 最初のページから全く取れないならネットワーク自体が使えない。待たずに諦める
        FAILS.append(url)
        return ""
    for i in range(4):
        try:
            r = requests.get(url, headers=UA, timeout=20, **kw)
            if r.status_code == 200 and r.content:
                time.sleep(1.0)
                OK[0] += 1
                return r.content.decode("utf-8", "replace")
        except requests.RequestException:
            pass
        time.sleep(3 * (i + 1))
    FAILS.append(url)
    return ""


def clean(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s.replace("&nbsp;", " "))).strip()


# ---------------------------------------------------------------- 発見
def find_g1(date: str) -> list[dict]:
    """date=YYYYMMDD の JRA 重賞のうち G1 のレース"""
    h = re.sub(r"\s+", " ", get(f"https://race.netkeiba.com/top/race_list_sub.html?kaisai_date={date}"))
    out = []
    for li in re.findall(r'<li class="RaceList_DataItem.*?</li>', h):
        m = re.search(r"race_id=(\d{12})", li)
        if not m or not re.search(r"Icon_GradeType1\b(?!\d)", li):
            continue
        name = re.search(r'<span class="ItemTitle">([^<]+)</span>', li)
        out.append({"race_id": m.group(1), "name": clean(name.group(1)) if name else "", "date": date})
    if not out and "Icon_GradeType1" in h:   # 一覧の作りが変わっていた場合の予備: G1 アイコンの直前の race_id
        for m in re.finditer(r"Icon_GradeType1\b(?!\d)", h):
            ids = re.findall(r"race_id=(\d{12})", h[max(0, m.start() - 3000):m.start()])
            if ids and ids[-1] not in [o["race_id"] for o in out]:
                out.append({"race_id": ids[-1], "name": "", "date": date})
    return out


def parse_shutuba(rid: str) -> dict:
    h = re.sub(r"\s+", " ", get(f"https://race.netkeiba.com/race/shutuba.html?race_id={rid}"))
    d1 = re.search(r'<div class="RaceData01">(.*?)</div>', h)
    d1t = clean(d1.group(1)) if d1 else ""
    name = re.search(r'<h1 class="RaceName">\s*([^<]+?)\s*<', h)
    cd = re.search(r"(芝|ダ|障)(\d{3,4})m\s*\(([^)]*)\)", d1t)
    post = re.search(r"(\d{1,2}:\d{2})発走", d1t)
    weather = re.search(r"天候:(\S+)", d1t)
    track = re.search(r"馬場:(\S+)", d1t)
    rows = []
    for r in re.findall(r'<tr class="[^"]*HorseList.*?</tr>', h):
        um = re.search(r'<td class="Umaban\d*[^"]*"[^>]*>\s*(\d*)', r)
        wk = re.search(r'<td class="Waku\d*[^"]*"[^>]*>\s*(?:<span>)?\s*(\d*)', r)
        nm = re.search(r'<span class="HorseName">.*?title="([^"]+)"', r) or re.search(r'title="([^"]+)"', r)
        sa = re.search(r'<td class="Barei[^"]*">\s*([牡牝セ騸])(\d+)', r)
        kg = re.search(r'<td class="Barei[^"]*">.*?</td>\s*<td[^>]*>\s*([\d.]+)', r)
        jk = re.search(r'<td class="Jockey">.*?title="([^"]+)"', r)
        tr = re.search(r'<td class="Trainer">.*?title="([^"]+)"', r)
        wt = re.search(r'<td class="Weight">\s*(\d{3})', r)
        if not nm:
            continue
        rows.append({
            "gate_number": int(um.group(1)) if um and um.group(1) else None,
            "post_position": int(wk.group(1)) if wk and wk.group(1) else None,
            "horse_name": nm.group(1), "sex": sa.group(1) if sa else "", "age": int(sa.group(2)) if sa else None,
            "weight_carried": float(kg.group(1)) if kg else None,
            "jockey_name": jk.group(1) if jk else "", "trainer_name": tr.group(1) if tr else "",
            "horse_weight": int(wt.group(1)) if wt else None,
            "scratched": "Cancel" in r,
        })
    return {"name": clean(name.group(1)) if name else "", "surface": cd.group(1) if cd else "",
            "distance": int(cd.group(2)) if cd else 0, "course": cd.group(3) if cd else "",
            "post_time": post.group(1) if post else "", "weather": weather.group(1) if weather else "",
            "track": track.group(1) if track else "", "horses": rows}


def find_win5() -> list[dict]:
    """今週の WIN5（土日2回の週もある。ページの日付タブを全部見る）"""
    from backend.core.win5 import parse_tabs
    base = get("https://race.netkeiba.com/top/win5.html")
    tabs = parse_tabs(base) or [{"idx": 0, "date": ""}]
    out = []
    for t in tabs:
        h = base if t["idx"] == 0 else get(f"https://race.netkeiba.com/top/win5.html?idx={t['idx']}")
        ids = []
        for x in re.findall(r"race_id=(\d{12})", h):
            if x not in ids:
                ids.append(x)
        date = t["date"]
        if not date:
            d = re.search(r"(\d{4})年(\d{1,2})月(\d{1,2})日", clean(re.sub(r"<script.*?</script>", " ", h, flags=re.S)))
            date = f"{d.group(1)}-{int(d.group(2)):02d}-{int(d.group(3)):02d}" if d else ""
        if len(ids) >= 5 and date:
            out.append({"date": date, "race_ids": ids[:5]})
    return out


# ---------------------------------------------------------------- 作成
def race_dir_for(rid: str) -> str | None:
    """既に登録済みなら、その id（netkeiba_race_id で照合）"""
    for name in os.listdir(RACES):
        p = os.path.join(RACES, name, "config.json")
        if os.path.exists(p):
            try:
                if json.load(open(p, encoding="utf-8")).get("netkeiba_race_id") == rid:
                    return name
            except ValueError:
                pass
    return None


def write_entries(rdir: str, sh: dict):
    rows = [r for r in sh["horses"] if not r["scratched"]]
    if not rows:
        return 0
    df = pd.DataFrame(rows)
    old = os.path.join(rdir, "entries.csv")
    keep = {}
    if os.path.exists(old):   # 調査で補った血統・前走は残す
        o = pd.read_csv(old, encoding="utf-8-sig")
        for c in ("sire", "dam_sire", "prev_race", "prev_finish", "prev_distance", "days_since_last"):
            if c in o.columns:
                keep[c] = dict(zip(o["horse_name"], o[c]))
    for c in ("sire", "dam_sire", "prev_race", "prev_finish", "prev_distance", "days_since_last"):
        df[c] = df["horse_name"].map(keep.get(c, {}))
    df["field_size"] = len(df)
    if df["gate_number"].isna().all():   # 枠順確定前は登録順の仮番号
        df["gate_number"] = range(1, len(df) + 1)
    df = df.drop(columns=["scratched"])
    cols = ["gate_number", "post_position", "horse_name", "sex", "age", "weight_carried", "jockey_name", "trainer_name",
            "horse_weight", "sire", "dam_sire", "prev_race", "prev_finish", "prev_distance", "days_since_last", "field_size"]
    df[cols].to_csv(old, index=False, encoding="utf-8-sig")
    return len(df)


def write_baseline_history(rdir: str, rid: str, date: str):
    """調査ファイルが無い間だけ、出馬表の過去5走から horse_history.csv / extended_data.csv を作る"""
    if any(f.startswith("horses_") for f in os.listdir(os.path.join(rdir, "research"))):
        return
    from backend.core.win5_data import fetch_past
    pa = fetch_past(rid)
    hist, ext = [], []
    for h in pa["horses"].values():
        runs = h["past"]
        for r in runs:
            hist.append({"horse_name": h["name"], "race_date": r["date"].replace("-", "/"), "venue": r["venue"],
                         "race_name": r["class_name"], "grade": "", "distance": r["distance"], "surface": r["surface"],
                         "track_condition": "", "field_size": r["field"], "finish_position": r["rank"], "finish_time": "",
                         "last_3f": r["last3f"], "jockey_name": r["jockey"], "horse_weight": "", "popularity": r["pop"],
                         "sire": "", "passing_pattern": "-".join(map(str, r["passing"])), "content_grade": 0})
        l3 = [r["last3f"] for r in runs if r["last3f"]]
        first = [r["passing"][0] / max(r["field"] or 18, 1) for r in runs if r["passing"]]
        avgp = sum(first) / len(first) if first else 0.5
        style = "nige" if avgp < 0.12 else "senko" if avgp < 0.35 else "sashi" if avgp < 0.7 else "oikomi"
        ext.append({"horse_name": h["name"], "best_last3f": min(l3) if l3 else None,
                    "avg_last3f": round(sum(l3) / len(l3), 1) if l3 else None, "running_style": style,
                    "passing_pattern": "-".join(map(str, runs[0]["passing"])) if runs and runs[0]["passing"] else "",
                    "sire": "", "dam_sire": "", "trainer": "", "owner": ""})
    if hist:
        pd.DataFrame(hist).to_csv(os.path.join(rdir, "horse_history.csv"), index=False, encoding="utf-8-sig")
    if ext:
        pd.DataFrame(ext).to_csv(os.path.join(rdir, "extended_data.csv"), index=False, encoding="utf-8-sig")


NEUTRAL_TRENDS = {
    "age_bias": {"3": 10, "4": 12, "5": 10, "6": 5, "7": 2, "8": 0},
    "style_bias": {"nige": 5, "senko": 6, "sashi": 6, "oikomi": 3},
    "gate_bias": {str(i): 0 for i in range(1, 9)},
    "gate_bias_note": "未調査（自動作成の初期値）。クラウドの調査で過去10年の傾向に置き換える",
    "pace_tendency": "balanced",
}


def ensure_g1(g: dict) -> dict:
    rid = g["race_id"]
    sh = parse_shutuba(rid)
    date = f"{g['date'][:4]}-{g['date'][4:6]}-{g['date'][6:]}"
    rid_dir = race_dir_for(rid) or f"g1_{g['date']}_{rid[-4:]}"
    rdir = os.path.join(RACES, rid_dir)
    os.makedirs(os.path.join(rdir, "research"), exist_ok=True)
    cp = os.path.join(rdir, "config.json")
    cfg = json.load(open(cp, encoding="utf-8")) if os.path.exists(cp) else {
        "id": rid_dir, "auto": True, "grade": "G1", "trends": NEUTRAL_TRENDS, "race_type": "jra"}
    cfg.update({k: v for k, v in {
        "name": sh["name"] or g["name"], "date": date, "venue": VENUES.get(rid[4:6], ""),
        "distance": sh["distance"] or cfg.get("distance"), "surface": sh["surface"] or cfg.get("surface"),
        "course_type": sh["course"] or cfg.get("course_type"), "post_time": sh["post_time"] or cfg.get("post_time"),
        "netkeiba_race_id": rid}.items() if v})
    if sh["track"]:
        cfg["official_track"] = {"track": sh["track"], "weather": sh["weather"], "at": now_jst().strftime("%Y-%m-%d %H:%M")}
    n = write_entries(rdir, sh)
    if n:
        cfg["field_size"] = n
    json.dump(cfg, open(cp, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    try:
        write_baseline_history(rdir, rid, date)
    except Exception as e:  # noqa: BLE001
        print("  baseline history error", e)
    rs = os.listdir(os.path.join(rdir, "research"))
    return {"id": rid_dir, "name": cfg["name"], "date": date, "post_time": cfg.get("post_time"), "netkeiba_race_id": rid,
            "entries": n, "draw_fixed": bool(sh["horses"]) and all(r["gate_number"] for r in sh["horses"]),
            "research": {k: any(f.startswith(k) for f in rs) for k in ("horses_", "experts", "reviews", "weights")}}


def regional_g1(today, days: int, seen: set) -> list[dict]:
    """中央の一覧に出ない地方の G1（東京大賞典など）。手で作った data/races/g1_*/ のうち今日〜days 日先のものを足す"""
    out = []
    for name in sorted(os.listdir(RACES)):
        cp = os.path.join(RACES, name, "config.json")
        if name in seen or not name.startswith("g1_") or not os.path.exists(cp):
            continue
        cfg = json.load(open(cp, encoding="utf-8"))
        rid = str(cfg.get("netkeiba_race_id") or "")
        if not (rid[4:6].isdigit() and int(rid[4:6]) > 10):
            continue
        if not today.isoformat() <= cfg.get("date", "") <= (today + timedelta(days=days)).isoformat():
            continue
        rs = os.listdir(os.path.join(RACES, name, "research"))
        out.append({"id": name, "name": cfg["name"], "date": cfg["date"], "post_time": cfg.get("post_time"),
                    "netkeiba_race_id": rid, "regional": True, "entries": cfg.get("field_size"), "draw_fixed": True,
                    "research": {k: any(f.startswith(k) for f in rs) for k in ("horses_", "experts", "reviews", "weights")}})
    return out


def ensure_win5() -> list[dict]:
    out = []
    for c in find_win5():
        p = os.path.join(ROOT, "data", "win5", f"{c['date']}.json")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        if not os.path.exists(p):
            json.dump({"date": c["date"], "note": "自動作成。調査メモはクラウドの Claude が追記する",
                       "races": [{"race_id": r, "horses": [], "pace": "", "sources": []} for r in c["race_ids"]]},
                      open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        d = json.load(open(p, encoding="utf-8"))
        c["researched_legs"] = sum(1 for r in d.get("races", []) if r.get("horses"))
        out.append(c)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=7)
    a = ap.parse_args()
    today = now_jst().date()
    g1s = []
    for i in range(a.days + 1):
        d = (today + timedelta(days=i)).strftime("%Y%m%d")
        for g in find_g1(d):
            try:
                g1s.append(ensure_g1(g))
            except Exception as e:  # noqa: BLE001
                g1s.append({"race_id": g["race_id"], "error": str(e)})
    g1s += regional_g1(today, a.days, {g.get("id") for g in g1s})
    w5 = ensure_win5()
    st = {"checked_at": now_jst().strftime("%Y-%m-%d %H:%M"), "g1": g1s, "win5": w5,
          "fetched_ok": OK[0], "fetch_failed": len(FAILS)}
    if FAILS and not OK[0]:
        st["fetch_error"] = ("netkeiba に1ページも接続できなかった（ネットワーク制限かブロック）。"
                             "g1/win5 が空なのは取得失敗のためで、『G1 なし』を意味しない")
    os.makedirs(os.path.join(ROOT, "automation"), exist_ok=True)
    json.dump(st, open(os.path.join(ROOT, "automation", "this_week.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(json.dumps(st, ensure_ascii=False, indent=2))
    if st.get("fetch_error"):
        sys.exit(2)


if __name__ == "__main__":
    main()
