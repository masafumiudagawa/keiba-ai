"""レース結果の払戻を取り、AIの買い目と自分の購入の回収率を計算する。

- 払戻は netkeiba の結果ページ（UTF-8）から取り、research/result.json に保存する
- 保存がなければ取得を試みる（未確定なら None）
"""
from __future__ import annotations

import json
import os
import re
import time

import requests

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"}
TYPES = {"Tansho": "単勝", "Fukusho": "複勝", "Wakuren": "枠連", "Umaren": "馬連", "Wide": "ワイド",
         "Umatan": "馬単", "Fuku3": "3連複", "Tan3": "3連単"}
NSEL = {"単勝": 1, "複勝": 1, "枠連": 2, "馬連": 2, "ワイド": 2, "馬単": 2, "3連複": 3, "3連単": 3}
ORDERED = {"単勝", "複勝", "馬単", "3連単"}
_mem: dict[str, tuple[float, dict | None]] = {}


def _T(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s.replace("&nbsp;", " "))).strip()


def netkeiba_host(rid: str) -> str:
    """race_id の5〜6桁目が場コード。01〜10 が中央、それ以外（大井 44 など）は地方のページにある"""
    code = str(rid)[4:6]
    return "nar.netkeiba.com" if code.isdigit() and int(code) > 10 else "race.netkeiba.com"


def fetch_payouts(rid: str) -> dict | None:
    h = requests.get(f"https://{netkeiba_host(rid)}/race/result.html?race_id={rid}", headers=UA, timeout=20).content.decode("utf-8", "replace")
    h = re.sub(r"\s+", " ", h)
    out = {}
    for cls, name in TYPES.items():
        m = re.search(rf'<tr class="{cls}">(.*?)</tr>', h)
        if not m:
            continue
        row = m.group(1)
        res = re.search(r'<td class="Result">(.*?)</td>', row)
        pay = re.search(r'<td class="Payout">(.*?)</td>', row)
        if not res or not pay:
            continue
        nums = [int(x) for x in re.findall(r"<span>\s*(\d+)\s*</span>", res.group(1))]
        pays = [int(x.replace(",", "")) for x in re.findall(r"([\d,]+)円", pay.group(1))]
        k = NSEL[name]
        combos = [nums[i:i + k] for i in range(0, len(nums), k)]
        out[name] = [{"sel": c, "pay": p} for c, p in zip(combos, pays)]
    if not out.get("単勝"):
        return None
    order = (out.get("3連単") or [{"sel": []}])[0]["sel"]
    win_odds = {}
    for r in re.findall(r'<tr class="[^"]*HorseList[^"]*"[^>]*>(.*?)</tr>', h):
        if "JockeyNameSpan" not in r:
            continue
        no = re.search(r'<td class="Num Txt_C">\s*<div>\s*(\d+)', r)
        od = re.search(r'class="Odds_Ninki">\s*([\d.]+)', r)
        if no and od:
            win_odds.setdefault(no.group(1), float(od.group(1)))
    if not win_odds:   # 地方の結果ページは行の作りが違う
        for r in re.findall(r"<tr ?>(.*?)</tr>", h):
            no = re.search(r'<td class="Num Waku"> <div>\s*(\d+)', r)
            od = re.search(r'<td class="Odds Txt_R"> <span[^>]*>\s*([\d,.]+)', r)
            if no and od:
                win_odds.setdefault(no.group(1), float(od.group(1).replace(",", "")))
    return {"payouts": out, "order": order, "win_odds": win_odds, "fetched_at": time.strftime("%Y-%m-%d %H:%M")}


def load_result(race_dir: str, rid: str | None, fetch: bool = True) -> dict | None:
    p = os.path.join(race_dir, "research", "result.json")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    if not rid or not fetch:
        return None
    hit = _mem.get(rid)
    if hit and time.time() - hit[0] < 600:
        return hit[1]
    try:
        r = fetch_payouts(rid)
    except Exception:
        r = None
    _mem[rid] = (time.time(), r)
    if r:
        try:
            with open(p, "w", encoding="utf-8") as f:
                json.dump(r, f, ensure_ascii=False, indent=1)
        except OSError:
            pass
    return r


def line_payout(line: dict, payouts: dict) -> int:
    """AIの買い目1行（type, sel, amount）の払戻額"""
    t = line.get("type")
    sel = [int(x) for x in line.get("sel", [])]
    amt = int(line.get("amount", 0))
    total = 0
    for row in payouts.get(t, []):
        a, b = row["sel"], sel
        same = a == b if t in ORDERED else sorted(a) == sorted(b)
        if same:
            total += amt // 100 * row["pay"]
    return total


def plan_result(lines: list[dict], payouts: dict) -> dict:
    stake = sum(int(l.get("amount", 0)) for l in lines)
    hits = []
    pay = 0
    for l in lines:
        p = line_payout(l, payouts)
        if p:
            hits.append({"type": l["type"], "sel": l["sel"], "amount": l["amount"], "payout": p})
            pay += p
    return {"stake": stake, "payout": pay, "hits": hits}
