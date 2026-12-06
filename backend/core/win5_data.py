"""WIN5 用: 出馬表（5走前まで）から全頭の過去走を取り、データだけで勝率を出す。

使う材料（1頭ごと）
  - 近5走の勝ち馬とのタイム差（秒）。新しい走ほど重く、今回と同じ馬場（芝/ダ）・近い距離ほど重く数える
  - 過去走のクラス（上のクラスで走っていれば加点、未勝利・新馬なら減点）
  - 今回の騎手（リーディング上位は加点）
  - 休み明け（半年以上）、当日の馬体重の大幅増減
データ勝率 = softmax(実力スコア × k)。k はレースごとに、データ勝率の鋭さ（エントロピー）がオッズと同じになるよう決める。最終勝率はオッズ勝率とデータ勝率の幾何平均（オッズ 0.6 : データ 0.4）。
"""
from __future__ import annotations

import math
import re
from datetime import datetime

from backend.core.win5 import _cached, _get

TOP_JOCKEYS = {"ルメール": 0.25, "モレイラ": 0.25, "川田": 0.22, "Ｃ．ルメ": 0.25, "坂井": 0.15, "戸崎圭": 0.15,
               "横山武": 0.15, "松山": 0.12, "岩田望": 0.12, "西村淳": 0.10, "マーカンド": 0.15, "Ｃ．デム": 0.15,
               "武豊": 0.10, "鮫島駿": 0.06, "佐々木": 0.06, "北村友": 0.06, "菅原明": 0.06, "津村": 0.04,
               "三浦": 0.04, "丹内": 0.04, "田辺": 0.06, "横山和": 0.06, "レーン": 0.20, "ムーア": 0.22,
               "団野": 0.06, "田口": 0.04, "原": 0.0}
W_MARKET = 0.6
K_SCORE = 2.5


def _txt(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s.replace("&nbsp;", " "))).strip()


def _class_level(name: str) -> float:
    """過去走のクラス名（netkeiba の「貴船S 3勝」「天皇賞(秋 GI」「川崎記念 JpnI」「丹頂S OP」など）→ 格の数値。
    新馬・未勝利0／1勝1／2勝2／3勝3／OP4／L4.5／G3 5／G2 6／G1 7"""
    n = name or ""
    if "新馬" in n or "未勝利" in n:
        return 0
    if "1勝" in n or "500万" in n:
        return 1
    if "2勝" in n or "1000万" in n:
        return 2
    if "3勝" in n or "1600万" in n:
        return 3
    g = re.search(r"(?:G|Jpn)\s*(III|II|I|[1-3])(?![A-Za-z])", n)
    if g:
        return {"I": 7, "1": 7, "II": 6, "2": 6, "III": 5, "3": 5}[g.group(1)]
    if re.search(r"(?:^|\s)L$|\(L\)|リステッド", n):
        return 4.5
    if re.search(r"OP|オープン", n):
        return 4
    return 1   # 地方の一般戦など


def today_level_from_html(html: str) -> float:
    """今回のレースの格（出馬表のグレードアイコンと「３勝クラス」などの条件から）"""
    head = html[html.find('class="RaceName"'):][:600]
    ic = re.search(r"Icon_GradeType(\d+)", head)
    if ic:
        lv = {"1": 7, "2": 6, "3": 5, "15": 4.5, "16": 3, "17": 2, "18": 1}.get(ic.group(1))
        if lv is not None:
            return lv
    d2 = html[html.find("RaceData02"):][:400]
    for pat, lv in (("新馬", 0), ("未勝利", 0), ("１勝", 1), ("1勝", 1), ("２勝", 2), ("2勝", 2), ("３勝", 3), ("3勝", 3), ("オープン", 4)):
        if pat in d2:
            return lv
    return 1


def fetch_past(rid: str) -> dict:
    """{'cond': {'surface','distance','class'}, 'horses': {馬番: {...past: [...]}}}"""
    def f():
        html = _get(f"https://race.netkeiba.com/race/shutuba_past.html?race_id={rid}").content.decode("utf-8", "replace")
        html = re.sub(r"\s+", " ", html.replace("&nbsp;", " "))
        m = re.search(r"(芝|ダ|障)(\d{4})m", html)
        title = re.search(r'class="RaceName">\s*([^<]+?)\s*<', html)
        cond = {"surface": m.group(1) if m else "", "distance": int(m.group(2)) if m else 0,
                "name": title.group(1) if title else "", "level": today_level_from_html(html)}
        horses = {}
        for r in re.findall(r'<tr class="HorseList.*?</tr>', html):
            um = re.search(r'<td class="Waku"[^>]*>\s*(\d+)', r)
            if not um:
                continue
            nm = re.search(r'class="Horse02">.*?>([^<]+)</a>', r)
            rest = re.search(r"(\d+)ヶ月休養|中(\d+)週|連闘", r)
            past = []
            for c in re.findall(r'<td class="Past[^"]*"[^>]*>(.*?)</td>', r):
                d = re.search(r"<span>(\d{4})\.(\d{2})\.(\d{2}) (\S+?)</span>\s*<span class=\"Num\">\s*([^<]*)</span>", c)
                if not d:
                    continue
                rk = d.group(5).strip()
                cls = re.search(r'<div class="Data02">(.*?)</div>', c)
                cs = re.search(r'<div class="Data05">\s*(芝|ダ|障)(\d{4})', c)
                fld = re.search(r'<div class="Data03">\s*(\d+)頭 (\d+)番 (\d+)人 (\S+)', c)
                d6 = re.search(r'<div class="Data06">(.*?)</div>', c)
                mg = re.search(r'</a>\(([-\d.]+)\)</div>', c)
                f3 = re.search(r"\((\d{2}\.\d)\)", d6.group(1)) if d6 else None
                past.append({
                    "date": f"{d.group(1)}-{d.group(2)}-{d.group(3)}", "venue": d.group(4),
                    "rank": int(rk) if rk.isdigit() else None, "class_name": _txt(cls.group(1)) if cls else "",
                    "surface": cs.group(1) if cs else "", "distance": int(cs.group(2)) if cs else 0,
                    "field": int(fld.group(1)) if fld else None, "pop": int(fld.group(3)) if fld else None,
                    "jockey": fld.group(4) if fld else "",
                    "margin": float(mg.group(1)) if mg else None, "last3f": float(f3.group(1)) if f3 else None,
                    "passing": [int(x) for x in re.findall(r"\d+", (re.match(r"\s*([\d-]+)", _txt(d6.group(1))) or [None, ""])[1])] if d6 else [],
                })
            horses[um.group(1)] = {"name": nm.group(1).strip() if nm else "", "past": past}
        return {"cond": cond, "horses": horses}
    return _cached(f"past:{rid}", 1800, f)


def _run_perf(run: dict, cond: dict, today_level: int) -> tuple[float, float] | None:
    """(タイム差ベースの成績, 重み)。成績は「勝ち馬との差（秒）」をマイナスにした値＋クラス補正"""
    if run["rank"] is None:
        return (-2.5, 0.4)  # 中止・除外など
    mg = run["margin"]
    if mg is None:
        return None
    m = -abs(mg) if run["rank"] == 1 else abs(mg)
    perf = -max(min(m, 3.0), -1.0)
    lv = _class_level(run["class_name"])
    perf += 0.35 * (lv - today_level)
    w = 1.0
    if cond.get("surface") and run["surface"] and run["surface"] != cond["surface"]:
        w *= 0.35
    if cond.get("distance") and run["distance"]:
        w *= math.exp(-abs(run["distance"] - cond["distance"]) / 500)
    return perf, w


def score_horse(h: dict, cond: dict, jockey: str, weight_diff: int | None, today: str) -> dict:
    today_level = cond.get("level", 1)
    num, den = -1.2 * 0.6, 0.6     # 事前分布（平均よりやや下）に少し寄せる
    rec = [1.0, 0.8, 0.65, 0.5, 0.4]
    notes = []
    for i, run in enumerate(h.get("past", [])[:5]):
        r = _run_perf(run, cond, today_level)
        if not r:
            continue
        perf, w = r
        w *= rec[i]
        num += perf * w
        den += w
    s = num / den
    jb = next((v for k, v in TOP_JOCKEYS.items() if jockey and jockey.startswith(k)), 0.0)
    s += jb
    if jb >= 0.12:
        notes.append("リーディング上位の騎手")
    past = h.get("past", [])
    if past:
        try:
            gap = (datetime.strptime(today, "%Y-%m-%d") - datetime.strptime(past[0]["date"], "%Y-%m-%d")).days
        except ValueError:
            gap = 0
        if gap >= 180:
            s -= 0.25
            notes.append(f"{gap // 30}か月ぶり")
    else:
        notes.append("初出走")
    if weight_diff is not None and abs(weight_diff) >= 10:
        s -= 0.15 if abs(weight_diff) < 14 else 0.3
        notes.append(f"馬体重{weight_diff:+d}kg")
    same = [r for r in past if r["surface"] == cond.get("surface") and r["rank"]]
    best = min((r["rank"] for r in same), default=None)
    if best == 1:
        notes.append(f"{ {'ダ': 'ダート', '芝': '芝'}.get(cond.get('surface'), cond.get('surface'))}で勝ったことあり")
    recent = " ".join(
        (f"{r['rank']}着" if r['rank'] else "中止・除外") + (f"({r['margin']:.1f}秒差)" if r["margin"] is not None and r["rank"] != 1 else "")
        for r in past[:3])
    return {"score": s, "notes": notes, "recent": recent,
            "past": [{k: r[k] for k in ("date", "venue", "rank", "class_name", "surface", "distance", "pop", "margin", "last3f")} for r in past[:5]]}


def _soft(scores: dict, k: float) -> dict:
    mx = max(scores.values())
    e = {h: math.exp(k * (s - mx)) for h, s in scores.items()}
    t = sum(e.values()) or 1.0
    return {h: v / t for h, v in e.items()}


def _entropy(p: dict) -> float:
    return -sum(x * math.log(x) for x in p.values() if x > 0)


def data_probs(scores: dict, market_p: dict | None = None) -> dict:
    """スコアの並びはデータ、確信度（勝率の鋭さ）はオッズと同じエントロピーに揃える。
    粗いモデルは確率がなだらかになりやすく、そのままだと人気薄を過大評価してしまうため"""
    if not scores:
        return {}
    if not market_p:
        return _soft(scores, K_SCORE)
    target = _entropy(market_p)
    lo, hi = 0.1, 40.0
    for _ in range(40):
        mid = (lo + hi) / 2
        if _entropy(_soft(scores, mid)) > target:
            lo = mid
        else:
            hi = mid
    return _soft(scores, (lo + hi) / 2)


def blend(market_p: dict, data_p: dict, w_market: float = W_MARKET) -> dict:
    g = {h: math.exp(w_market * math.log(max(market_p[h], 1e-9)) + (1 - w_market) * math.log(max(data_p.get(h, 1e-9), 1e-9)))
         for h in market_p}
    t = sum(g.values()) or 1.0
    return {h: v / t for h, v in g.items()}
