"""WIN5（5レースの1着をすべて当てる）の点数配分。

考え方
  - 勝率: 単勝オッズの支持率 (1/オッズ)^BETA を正規化。過去のWIN5対象1,340レース（2023〜2026）で
    較正すると BETA≈1.0（WIN5対象の上級条件では本命-大穴バイアスはほぼ無い）。
    そこに、ユーザーの印（◎×1.5 / ○×1.2 / ×=買わない）を掛ける。
  - WIN5の票の割合: (1/オッズ)^ALPHA を正規化。過去268回の「各レース後の残り票数」から推定すると
    ALPHA≈1.07 で、WIN5 は単勝より本命に票が集まる（=本命が飛ぶと配当が単勝人気から見るより跳ねる）。
  - 推定配当: 100円あたり ≒ (売上×0.7 + キャリーオーバー) ÷ 的中票数（= 売上/100 × 各勝ち馬の票の割合の積）。上限6億円。
  - 点数: 予算 ÷ 100円 以内で、各レースの頭数（上位から k 頭）の組み合わせを全部調べ、
      objective="profit": 「当たって、しかも配当が投資額以上」になる確率が最大（既定）
      objective="hit"   : 的中率が最大
    になる組み合わせを選ぶ。
"""
from __future__ import annotations

import itertools
import math
import re
import time
from datetime import datetime, timedelta, timezone

import numpy as np
import requests

UA = {"User-Agent": "Mozilla/5.0"}
JST = timezone(timedelta(hours=9))
TAKE = 0.70           # WIN5 の払戻率
MAX_PAYOUT = 6e8      # 払戻上限 6億円
DEFAULT_SALES = 5e8   # 売上の想定（平日・1場開催は少なめ）
MARK_MULT = {"A": 1.5, "B": 1.2, "X": 0.0}

BETA = 1.0    # 勝率 ∝ (1/オッズ)^BETA（scripts/win5_history_calib.py で推定）
ALPHA = 1.07  # WIN5の票 ∝ (1/オッズ)^ALPHA（scripts/win5_history_fit.py で推定）
PAYOUT_ADJ = 1.17  # 過去264回で 実際の払戻 / 式の推定 の中央値（的中票は独立仮定より少なめに出る）

# 単勝オッズ帯ごとのおおよその回収率（JRA長期の傾向）。旧モデル。比較用に残す
_R_TABLE = [(1.0, 0.82), (2.0, 0.80), (3.0, 0.79), (5.0, 0.78), (10.0, 0.76),
            (20.0, 0.72), (50.0, 0.64), (100.0, 0.55), (300.0, 0.40)]

_cache: dict[str, tuple[float, object]] = {}


def _cached(key: str, ttl: float, fn):
    now = time.time()
    hit = _cache.get(key)
    if hit and now - hit[0] < ttl:
        return hit[1]
    val = fn()
    _cache[key] = (now, val)
    return val


def now_jst() -> datetime:
    return datetime.now(JST).replace(tzinfo=None)


def _get(url: str, **kw) -> requests.Response:
    return requests.get(url, headers=UA, timeout=15, **kw)


# ---------------------------------------------------------------- 取得
def parse_tabs(html: str) -> list[dict]:
    """WIN5 ページの日付タブ（土日2回ある週もある）→ [{idx, date}]"""
    y = re.search(r"(\d{4})年(\d{1,2})月\d{1,2}日", html)
    year, m0 = (int(y.group(1)), int(y.group(2))) if y else (now_jst().year, now_jst().month)
    out = []
    for idx, mo, d in re.findall(r'win5\.html\?idx=(\d+)"[^>]*>\s*<span>(\d{1,2})月(\d{1,2})日</span>', html):
        yy = year + 1 if int(mo) < m0 and m0 == 12 else year
        out.append({"idx": int(idx), "date": f"{yy}-{int(mo):02d}-{int(d):02d}"})
    return out


def fetch_tabs() -> list[dict]:
    def f():
        return parse_tabs(_get("https://race.netkeiba.com/top/win5.html").content.decode("utf-8", "replace"))
    return _cached("tabs", 300, f)


def pick_tab(tabs: list[dict], date: str = "") -> int:
    """表示する回: 指定日 → 今日 → これから先で一番近い日 → 最後の回"""
    if not tabs:
        return 0
    if date:
        for t in tabs:
            if t["date"] == date:
                return t["idx"]
    today = now_jst().strftime("%Y-%m-%d")
    for t in sorted(tabs, key=lambda t: t["date"]):
        if t["date"] >= today:
            return t["idx"]
    return tabs[-1]["idx"]


def fetch_card(idx: int = 0) -> dict:
    """WIN5 対象5レース（idx はページの日付タブ。0=その週の最初の回）"""
    def f():
        html = _get(f"https://race.netkeiba.com/top/win5.html?idx={idx}").content.decode("utf-8", "replace")
        tabs = parse_tabs(html)
        ids = []   # ページの並び＝発売順（複数場の日は race_id の並びと一致しない）
        for x in re.findall(r"race_id=(\d{12})", html):
            if x not in ids:
                ids.append(x)
        ids = ids[:5]
        text = re.sub(r"<script.*?</script>", " ", html, flags=re.S)
        text = re.sub(r"<[^>]+>", " ", text)
        text = re.sub(r"\s+", " ", text)
        m = re.search(r"対象レース 1レース 2レース 3レース 4レース 5レース レース (.*?) 勝ち馬", text)
        labels = re.findall(r"(\S+?\d{1,2}R) (\S+)", m.group(1)) if m else []
        co = re.search(r"キャリーオーバー ([\d,]+)円", text)
        date = re.search(r"WIN5対象レース \| (\d{4})年(\d{1,2})月(\d{1,2})日", text)
        rem = re.search(r"残り票数 ((?:[\d,]+票 ?){1,5})", text)
        votes = re.search(r"発売票数 ([\d,]+)票", text)
        pay = re.search(r"払戻金 (?:(\d+)億)?(?:(\d+)万)?(\d*)円", text)
        hv = re.search(r"的中票数 ([\d,]+)票", text)
        return {
            "remaining": [int(x.replace(",", "")) for x in re.findall(r"([\d,]+)票", rem.group(1))] if rem else [],
            "votes": int(votes.group(1).replace(",", "")) if votes else None,
            "payout": (int(pay.group(1) or 0) * 10**8 + int(pay.group(2) or 0) * 10**4 + int(pay.group(3) or 0)) if pay else None,
            "hit_votes": int(hv.group(1).replace(",", "")) if hv else None,
            "race_ids": ids,
            "labels": [f"{a} {b}" for a, b in labels][:5],
            "carryover": int(co.group(1).replace(",", "")) if co else 0,
            "date": next((t["date"] for t in tabs if t["idx"] == idx), None)
                    or (f"{date.group(1)}-{int(date.group(2)):02d}-{int(date.group(3)):02d}" if date else ""),
        }
    return _cached(f"card:{idx}", 300, f)


def fetch_shutuba(rid: str) -> dict:
    def f():
        html = _get(f"https://race.netkeiba.com/race/shutuba.html?race_id={rid}").content.decode("utf-8", "replace")
        post = re.search(r"(\d{1,2}:\d{2})発走", html)
        rows = re.findall(r'<tr class="[^"]*HorseList.*?</tr>', html, re.S)
        horses = {}
        for r in rows:
            um = re.search(r'<td class="Umaban\d*[^"]*"[^>]*>\s*(\d+)', r)
            nm = re.search(r'title="([^"]+)"', r)
            jk = re.search(r'<td class="Jockey">.*?title="([^"]+)"', r, re.S)
            w = re.search(r'<td class="Weight">\s*(\d{3})\s*(?:<small>\(([^)]*)\)</small>)?', r)
            if um:
                horses[um.group(1)] = {
                    "name": nm.group(1) if nm else "", "jockey": jk.group(1) if jk else "",
                    "weight": f"{w.group(1)}({(w.group(2) or '').strip()})" if w else "",
                    "scratched": "Cancel" in r,
                }
        d1 = re.search(r'<div class="RaceData01">(.*?)</div>', html, re.S)
        t = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", d1.group(1))) if d1 else ""
        tr = re.search(r"馬場:(\S+)", t)
        if not tr:   # 発走前は「予報 良」とだけ出る
            tr = re.search(r"(予報\s*\S+)", t)
        wt = re.search(r"天候:(\S+)", t)
        return {"post_time": post.group(1) if post else "", "horses": horses,
                "track": tr.group(1) if tr else "", "weather": wt.group(1) if wt else ""}
    return _cached(f"shutuba:{rid}", 600, f)


def fetch_odds(rid: str) -> dict:
    def f():
        d = _get("https://race.netkeiba.com/api/api_get_jra_odds.html",
                 params={"race_id": rid, "type": "1", "compress": "0", "action": "update"}).json()
        data = d.get("data") or {}
        o = (data.get("odds") or {}).get("1") or {}
        out = {}
        for k, v in o.items():
            try:
                x = float(v[0])
            except (TypeError, ValueError, IndexError):
                continue
            if x > 0:
                out[str(int(k))] = x
        return {"odds": out, "at": data.get("official_datetime", "")}
    return _cached(f"odds:{rid}", 120, f)


def fetch_winner(rid: str) -> str | None:
    """確定していれば1着の馬番"""
    def f():
        html = _get(f"https://race.netkeiba.com/race/result.html?race_id={rid}").content.decode("utf-8", "replace")
        html = re.sub(r"\s+", " ", html)
        for r in re.findall(r'<tr class="[^"]*HorseList.*?</tr>', html):
            rank = re.search(r'<div class="Rank">\s*(\d+)', r)
            um = re.search(r'<td class="Num Txt_C">\s*<div>\s*(\d+)', r)
            if rank and rank.group(1) == "1" and um:
                return um.group(1)
        return None
    return _cached(f"winner:{rid}", 120, f)


# ---------------------------------------------------------------- 確率
def _ret_rate(o: float) -> float:
    if o <= _R_TABLE[0][0]:
        return _R_TABLE[0][1]
    for (x0, y0), (x1, y1) in zip(_R_TABLE, _R_TABLE[1:]):
        if o <= x1:
            t = (math.log(o) - math.log(x0)) / (math.log(x1) - math.log(x0))
            return y0 + (y1 - y0) * t
    return _R_TABLE[-1][1]


def race_probs(odds: dict, marks: dict | None = None) -> tuple[dict, dict]:
    """(勝率, WIN5の票の割合)。どちらも馬番 → 値"""
    q = {h: o ** -ALPHA for h, o in odds.items()}
    qs = sum(q.values()) or 1.0
    share = {h: v / qs for h, v in q.items()}
    p = {h: o ** -BETA for h, o in odds.items()}
    for h, m in (marks or {}).items():
        if h in p and m in MARK_MULT and m != "X":
            p[h] *= MARK_MULT[m]
    ps = sum(p.values()) or 1.0
    return {h: v / ps for h, v in p.items()}, share


# ---------------------------------------------------------------- 最適化
def _candidates(p: dict, marks: dict, key=None) -> tuple[list[str], int]:
    """選ぶ順（◎は必ず先頭、×は除外）と、最低頭数（◎の数）。key 省略時は勝率順"""
    key = key or (lambda h: -p[h])
    forced = sorted([h for h in p if marks.get(h) == "A"], key=key)
    rest = sorted([h for h in p if h not in forced and marks.get(h) != "X"], key=key)
    return forced + rest, max(len(forced), 1)


def _evaluate(sets: list[list[str]], probs: list[dict], shares: list[dict], stake: float,
              sales: float, carry: float) -> dict:
    # 組み合わせごとの 確率 と 推定配当（対数で積み上げ）
    lp = np.zeros(1)
    ls = np.zeros(1)
    for s, p, v in zip(sets, probs, shares):
        lp = np.add.outer(lp, np.log([max(p[h], 1e-12) for h in s])).ravel()
        ls = np.add.outer(ls, np.log([max(v.get(h, 1e-6), 1e-6) for h in s])).ravel()
    prob = np.exp(lp)
    votes = sales / 100.0 * np.exp(ls)                    # 的中票数
    payout = np.minimum(PAYOUT_ADJ * (sales * TAKE + carry) / np.maximum(votes, 1e-9), MAX_PAYOUT)
    hit = float(prob.sum())
    profit = float(prob[payout >= stake].sum())
    er = float((prob * payout).sum() / stake) if stake else 0.0
    if hit > 0:
        order = np.argsort(payout)
        cum = np.cumsum(prob[order]) / hit
        med = float(payout[order][min(np.searchsorted(cum, 0.5), len(order) - 1)])
    else:
        med = 0.0
    return {"hit_prob": hit, "profit_prob": profit, "expected_return": er,
            "payout_min": float(payout.min()), "payout_median": med, "payout_max": float(payout.max())}


def optimize(probs: list[dict], shares: list[dict], marks: list[dict], budget: int,
             objective: str = "profit", sales: float = DEFAULT_SALES, carry: float = 0.0,
             fixed: list[str | None] | None = None, min_er: float = 1.0,
             min_k: list[int] | None = None) -> dict:
    """objective: profit / hit / er（期待回収 min_er 以上の中で的中率最大）"""
    n_max = max(int(budget // 100), 1)
    orders, mins = [], []
    for i, (p, mk) in enumerate(zip(probs, marks)):
        if fixed and fixed[i]:
            orders.append([fixed[i]])
            mins.append(1)
            continue
        v = shares[i]
        o, m = _candidates(p, mk)
        orders.append(o)
        mins.append(min(max(m, (min_k or [0] * 5)[i]), len(o)) if o else 1)
    cum = [np.cumsum([p[h] for h in o]) for o, p in zip(orders, probs)]
    # 期待回収 = (払戻率 + キャリー/売上) × Π（各レースで選んだ馬の 勝率/票の割合 の平均）
    rat = [np.cumsum([p[h] / max(v.get(h, 1e-6), 1e-6) for h in o]) for o, p, v in zip(orders, probs, shares)]
    base_er = PAYOUT_ADJ * (TAKE + carry / sales)
    ranges = [range(mn, min(len(o), 18) + 1) for o, mn in zip(orders, mins)]

    # まず的中率（積）だけで候補を絞る: 点数が予算の 1/4〜1 に収まる組み合わせ
    cands = []
    rest_min = [math.prod(r.start for r in ranges[i:]) for i in range(len(ranges))] + [1]

    def dfs(i: int, t: int, h: float, e: float, ks: tuple):
        if i == len(ranges):
            cands.append((h, t, ks, e))
            return
        for k in ranges[i]:
            if t * k * rest_min[i + 1] > n_max:
                break
            dfs(i + 1, t * k, h * float(cum[i][k - 1]), e * float(rat[i][k - 1]) / k, ks + (k,))
    dfs(0, 1, 1.0, base_er, ())
    if not cands:
        return {"available": False}
    cands.sort(key=lambda x: (-x[0], x[1]))
    er_info = None
    if objective == "er":
        ok = [c for c in cands if c[3] >= min_er]
        if ok:
            best = ok[0][2]
            er_info = {"target": min_er, "feasible": True}
        else:
            top = max(cands, key=lambda c: (c[3], c[0]))
            best = top[2]
            er_info = {"target": min_er, "feasible": False, "max_er": top[3]}
    elif objective == "hit":
        best = cands[0][2]
    else:
        pool = [c for c in cands if c[1] * 4 >= n_max][:400] or cands[:400]
        bestv, best = -1.0, pool[0][2]
        for h, t, ks, _e in pool:
            sets = [o[:k] for o, k in zip(orders, ks)]
            ev = _evaluate(sets, probs, shares, t * 100, sales, carry)
            if ev["profit_prob"] > bestv + 1e-12:
                bestv, best = ev["profit_prob"], ks
    sets = [o[:k] for o, k in zip(orders, best)]
    tickets = math.prod(best)
    res = _evaluate(sets, probs, shares, tickets * 100, sales, carry)
    res.update({"available": True, "counts": list(best), "sets": sets, "tickets": tickets,
                "stake": tickets * 100, "budget": budget, "er_target": er_info})
    return res
