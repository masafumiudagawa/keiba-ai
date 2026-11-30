"""WIN5 の点数配分 API"""
import json
import os
import re
from datetime import datetime

from fastapi import APIRouter, HTTPException

from backend.core import win5 as w5
from backend.core import win5_data as wd

router = APIRouter()

PRESETS = [10000, 30000, 50000, 100000, 200000]


def _parse_marks(s: str) -> list[dict]:
    """'1-3:A,1-5:X,4-2:B' → レース番号(1-5)ごとの {馬番: 印}"""
    out = [dict() for _ in range(5)]
    for tok in (s or "").split(","):
        try:
            leg, rest = tok.split("-", 1)
            no, m = rest.split(":", 1)
            i = int(leg) - 1
            if 0 <= i < 5 and m in ("A", "B", "X"):
                out[i][str(int(no))] = m
        except ValueError:
            continue
    return out


@router.get("/win5")
def get_win5(budget: int = 30000, marks: str = "", objective: str = "profit", min_er: float = 1.0, basis: str = "market"):
    try:
        card = w5.fetch_card()
    except Exception as e:
        raise HTTPException(502, f"WIN5の対象レースを取得できませんでした: {e}")
    ids = card.get("race_ids") or []
    if len(ids) < 5:
        return {"available": False, "reason": "今週のWIN5対象レースがまだ出ていません", "card": card}
    mk = _parse_marks(marks)
    # 予想家・調教・展開などの収集メモ（data/win5/{日付}.json、参考表示のみ）
    research = {}
    rp = os.path.join(os.path.dirname(__file__), "..", "..", "data", "win5", f"{card.get('date', '')}.json")
    if os.path.exists(rp):
        try:
            with open(rp, encoding="utf-8") as f:
                research = {r["race_id"]: r for r in json.load(f).get("races", [])}
        except Exception:
            research = {}
    now = w5.now_jst()
    legs, probs, shares, fixed = [], [], [], []
    for i, rid in enumerate(ids):
        sh = w5.fetch_shutuba(rid)
        od = w5.fetch_odds(rid)
        odds = {h: o for h, o in od["odds"].items() if not sh["horses"].get(h, {}).get("scratched")}
        winner = None
        try:
            if sh.get("post_time"):
                hh, mm = map(int, sh["post_time"].split(":"))
                if now >= now.replace(hour=hh, minute=mm) and card.get("date") == now.strftime("%Y-%m-%d"):
                    winner = w5.fetch_winner(rid)
        except Exception:
            winner = None
        mp0, v = w5.race_probs(odds)                     # オッズだけの勝率（印なし）
        info = {}
        try:
            pa = wd.fetch_past(rid)
            for h in odds:
                wt = sh["horses"].get(h, {}).get("weight", "")
                m = re.search(r"\(([+-]?\d+)\)", wt)
                info[h] = wd.score_horse(pa["horses"].get(h, {"past": []}), pa["cond"],
                                         sh["horses"].get(h, {}).get("jockey", ""), int(m.group(1)) if m else None,
                                         card.get("date") or now.strftime("%Y-%m-%d"))
            dp = wd.data_probs({h: info[h]["score"] for h in odds}, mp0)
            cond = pa["cond"]
        except Exception:
            dp, cond = {}, {}
        base = wd.blend(mp0, dp) if (basis == "blend" and dp) else mp0
        p = dict(base)
        for h, m_ in mk[i].items():
            if h in p and m_ in ("A", "B"):
                p[h] *= w5.MARK_MULT[m_]
        tot = sum(p.values()) or 1.0
        p = {h: x / tot for h, x in p.items()}
        if winner and winner in odds:   # 確定したレースは勝ち馬だけ（以降は「残りの的中率」）
            p = {h: (1.0 if h == winner else 0.0) for h in p}
        else:
            winner = None
        probs.append(p)
        shares.append(v)
        fixed.append(winner)
        pop = {h: r + 1 for r, h in enumerate(sorted(odds, key=lambda h: odds[h]))}
        legs.append({
            "leg": i + 1, "race_id": rid, "label": (card.get("labels") or [""] * 5)[i],
            "post_time": sh.get("post_time", ""), "cond": cond,
            "pace": research.get(rid, {}).get("pace", ""), "sources": research.get(rid, {}).get("sources", []), "odds_at": od.get("at", ""), "winner": winner,
            "fav_odds": min(odds.values()) if odds else None,
            "horses": [{
                "no": int(h), "name": sh["horses"].get(h, {}).get("name", ""),
                "jockey": sh["horses"].get(h, {}).get("jockey", ""),
                "weight": sh["horses"].get(h, {}).get("weight", ""),
                "odds": odds[h], "pop": pop[h], "prob": p[h], "share": v[h], "value": p[h] / max(v[h], 1e-9),
                "market_prob": mp0[h], "data_prob": dp.get(h), "recent": info.get(h, {}).get("recent", ""),
                "notes": info.get(h, {}).get("notes", []),
                "expert": next((x for x in research.get(rid, {}).get("horses", []) if str(x.get("no")) == h), None), "past": info.get(h, {}).get("past", []), "mark": mk[i].get(h, ""),
            } for h in sorted(odds, key=lambda h: -p[h])],
        })
    carry = float(card.get("carryover") or 0)
    plan = w5.optimize(probs, shares, mk, budget, objective, carry=carry, fixed=fixed, min_er=min_er)
    if plan.get("available"):
        for leg, s in zip(legs, plan["sets"]):
            leg["picked"] = [int(h) for h in s]
            leg["picked_prob"] = sum(probs[leg["leg"] - 1][h] for h in s)
    # 予算ごとの比較（同じ印・同じ目的で）
    curve = []
    for b in PRESETS:
        r = w5.optimize(probs, shares, mk, b, objective, carry=carry, fixed=fixed, min_er=min_er)
        if r.get("available"):
            curve.append({k: r[k] for k in ("budget", "stake", "tickets", "counts", "hit_prob", "profit_prob",
                                             "expected_return", "payout_median", "er_target")})
    return {
        "available": bool(plan.get("available")), "date": card.get("date"), "carryover": carry,
        "objective": objective, "plan": plan, "legs": legs, "curve": curve,
        "assumed_sales": w5.DEFAULT_SALES, "basis": basis, "w_market": wd.W_MARKET, "fetched_at": now.strftime("%Y-%m-%d %H:%M"),
    }
