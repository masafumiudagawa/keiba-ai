"""成績 API: G1ごと（とWIN5）の AI の買い目と自分の購入の回収率"""
import glob
import json
import os
from datetime import date

from fastapi import APIRouter

from backend.core import results as rs

router = APIRouter()
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _j(p):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _roi(stake, payout):
    return round(payout / stake * 100, 1) if stake else None


@router.get("/records")
def get_records():
    today = date.today().isoformat()
    rows = []
    for d in sorted(glob.glob(os.path.join(ROOT, "data", "races", "*"))):
        cfg = _j(os.path.join(d, "config.json")) or {}
        rid_dir = os.path.basename(d)
        rev = _j(os.path.join(d, "research", "reviews.json")) or {}
        bp = ((rev.get("conclusion") or {}).get("bet_plan") or {})
        lines = bp.get("lines") or []
        mine = _j(os.path.join(d, "research", "my_bets.json"))
        if not lines and not mine:
            continue
        day = cfg.get("date", "")
        done = bool(day) and day <= today
        res = rs.load_result(d, cfg.get("netkeiba_race_id"), fetch=done) if done else None
        ai = None
        if lines:
            ai = {"stake": sum(int(l.get("amount", 0)) for l in lines), "payout": None, "hits": []}
            if res:
                ai = rs.plan_result(lines, res["payouts"])
            ai["roi"] = _roi(ai["stake"], ai["payout"]) if ai["payout"] is not None else None
            ai["budget"] = bp.get("budget")
        me = None
        if mine:
            me = {"stake": mine.get("stake", 0), "payout": mine.get("payout"),
                  "note": mine.get("note", ""), "bought_at": mine.get("bought_at", ""),
                  "hits": [l.get("hit") for l in mine.get("lines", []) if l.get("hit")]}
            me["roi"] = _roi(me["stake"], me["payout"]) if me["payout"] is not None else None
        rows.append({"id": rid_dir, "kind": "G1", "name": cfg.get("name", rid_dir), "grade": cfg.get("grade", ""),
                     "date": day, "status": "確定" if res else ("未確定" if done else "発走前"),
                     "order": (res or {}).get("order", []), "ai": ai, "me": me})
    for p in sorted(glob.glob(os.path.join(ROOT, "data", "win5", "tickets", "*.json"))):
        t = _j(p) or {}
        day = os.path.basename(p)[:-5]
        r = t.get("result") or {}
        pay = r.get("payout")
        me = {"stake": t.get("stake", 0), "payout": pay, "note": t.get("note", ""), "bought_at": t.get("bought_at", ""),
              "hits": [r["text"]] if r.get("text") else []}
        me["roi"] = _roi(me["stake"], pay) if pay is not None else None
        rows.append({"id": f"win5_{day}", "kind": "WIN5", "name": "WIN5", "grade": "", "date": day,
                     "status": "確定" if pay is not None else "未確定", "order": [], "ai": None, "me": me})
    rows.sort(key=lambda r: r["date"], reverse=True)

    def tot(who, kind=None):
        s = p = n = 0
        for r in rows:
            x = r.get(who)
            if kind and r["kind"] != kind:
                continue
            if x and x.get("payout") is not None:
                s += x["stake"]; p += x["payout"]; n += 1
        return {"races": n, "stake": s, "payout": p, "roi": _roi(s, p)}

    return {"rows": rows, "totals": {"ai_g1": tot("ai", "G1"), "me_g1": tot("me", "G1"), "me_win5": tot("me", "WIN5"), "me_all": tot("me")},
            "note": "AIの成績は、各G1の調査結果（結論）の資金配分を前日版のまま買ったと仮定して、実際の払戻で計算しています。発走前にオッズで組み直した配分とは違うことがあります。"}
