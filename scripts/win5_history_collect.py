"""過去の WIN5（日付ごと）を集める。
各回: 対象5レース（発売順）、発売票数、キャリーオーバー、払戻金、的中票数、各レース後の残り票数、
各レースの全馬の確定単勝オッズと勝ち馬。
使い方: python scripts/win5_history_collect.py out.json 2023 2024 2025 2026
"""
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import requests

UA = {"User-Agent": "Mozilla/5.0"}


def get(url):
    for i in range(3):
        try:
            r = requests.get(url, headers=UA, timeout=20)
            if r.status_code == 200:
                return r.content.decode("utf-8", "replace")
        except requests.RequestException:
            pass
        time.sleep(2 + i * 3)
    return ""


def num(s):
    return int(s.replace(",", "")) if s else None


def yen(s):
    """'3億4019万8740円' → int"""
    if not s:
        return None
    m = re.match(r"(?:(\d+)億)?(?:(\d+)万)?(\d*)円", s.replace(",", ""))
    if not m:
        return None
    return int(m.group(1) or 0) * 10**8 + int(m.group(2) or 0) * 10**4 + int(m.group(3) or 0)


def text(h):
    t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", h, flags=re.S)
    t = re.sub(r"<[^>]+>", " ", t)
    return re.sub(r"\s+", " ", t)


def one_day(d):
    h = get(f"https://race.netkeiba.com/top/win5.html?date={d}")
    if not h:
        return None
    ids = []
    for x in re.findall(r"race_id=(\d{12})", h):
        if x not in ids:
            ids.append(x)
    t = text(h)
    m = lambda p: (re.search(p, t) or [None, None])[1]
    rem = re.search(r"残り票数 ([\d,]+)票 ([\d,]+)票 ([\d,]+)票 ([\d,]+)票 ([\d,]+)票", t)
    co = m(r"キャリーオーバー(?:発生)? ?([\d,]+)円")
    return {
        "date": d, "race_ids": ids[:5],
        "votes": num(m(r"発売票数 ([\d,]+)票")),
        "sales": yen(m(r"発売金額 (\S+円)")),
        "payout": yen(m(r"払戻金 (\S+円)")),
        "hit_votes": num(m(r"的中票数 ([\d,]+)票")),
        "carry_text": co,
        "remaining": [num(x) for x in rem.groups()] if rem else None,
        "co_raw": re.findall(r"キャリーオーバー[^。]{0,40}", t)[:3],
    }


def one_race(rid):
    h = re.sub(r"\s+", " ", get(f"https://race.netkeiba.com/race/result.html?race_id={rid}"))
    rows = {}
    winner = None
    for r in re.findall(r'<tr class="[^"]*HorseList.*?</tr>', h):
        um = re.search(r'<td class="Num Txt_C">\s*<div>\s*(\d+)', r)
        rk = re.search(r'<div class="Rank">\s*(\d+)', r)
        # 上位人気だけ <span class="Odds_Ninki">、それ以外は <span > なのでセルで取る
        od = re.search(r'<td class="Odds Txt_R">\s*<span[^>]*>\s*([\d.]+)', r)
        if not um:
            continue
        if od:
            rows[um.group(1)] = float(od.group(1))
        if rk and rk.group(1) == "1" and winner is None:
            winner = um.group(1)
    return rid, {"odds": rows, "winner": winner}


def main():
    out, years = sys.argv[1], sys.argv[2:]
    dates = []
    for y in years:
        h = get(f"https://race.netkeiba.com/top/win5_results.html?year={y}")
        for d in re.findall(r"win5.html\?date=(\d{8})", h):
            if d.startswith(y) and d not in dates:
                dates.append(d)
    print("dates", len(dates), flush=True)
    with ThreadPoolExecutor(4) as ex:
        days = [x for x in ex.map(one_day, dates) if x and len(x["race_ids"]) == 5 and x["remaining"]]
    print("days", len(days), flush=True)
    rids = [r for d in days for r in d["race_ids"]]
    with ThreadPoolExecutor(6) as ex:
        races = dict(ex.map(one_race, rids))
    for d in days:
        d["races"] = [races.get(r) for r in d["race_ids"]]
    json.dump(days, open(out, "w", encoding="utf-8"), ensure_ascii=False)
    print("ok", len(days), flush=True)


if __name__ == "__main__":
    main()


def refetch_races(path):
    """日付データはそのまま、レースのオッズだけ取り直す"""
    days = json.load(open(path, encoding="utf-8"))
    rids = [r for d in days for r in d["race_ids"]]
    with ThreadPoolExecutor(6) as ex:
        races = dict(ex.map(one_race, rids))
    for d in days:
        d["races"] = [races.get(r) for r in d["race_ids"]]
    json.dump(days, open(path, "w", encoding="utf-8"), ensure_ascii=False)
