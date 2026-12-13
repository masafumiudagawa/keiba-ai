"""WIN5 の点数配分 API"""
import glob
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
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



def _norm_name(n: str) -> str:
    return re.sub(r"\s", "", n or "")


RACES_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data", "races")


def _g1_overlay(rid: str) -> dict:
    """WIN5 の対象が G1 調査済みのレースなら、最新の結論（最終印・見立て勝率・評価）と
    集めた予想家の本命数を馬名ごとに返す。調査ファイルを毎回読むので、更新がすぐ反映される"""
    for cfgp in glob.glob(os.path.join(RACES_DIR, "*", "config.json")):
        try:
            with open(cfgp, encoding="utf-8") as f:
                if str(json.load(f).get("netkeiba_race_id")) != rid:
                    continue
            rd = os.path.join(os.path.dirname(cfgp), "research")
            with open(os.path.join(rd, "reviews.json"), encoding="utf-8") as f:
                rv = json.load(f)
            ex = []
            if os.path.exists(os.path.join(rd, "experts.json")):
                with open(os.path.join(rd, "experts.json"), encoding="utf-8") as f:
                    ex = json.load(f).get("experts", [])
        except Exception:
            return {}
        con = rv.get("conclusion") or {}
        marks, wp = con.get("marks") or {}, con.get("win_probs") or {}
        n_ex = sum(1 for e in ex if e.get("marks"))
        cnt = {}
        for e in ex:
            if e.get("honmei"):
                cnt[e["honmei"]] = cnt.get(e["honmei"], 0) + 1
        out = {}
        for name, h in (rv.get("horses") or {}).items():
            parts = []
            if marks.get(name):
                parts.append(f"G1調査の最終印{marks[name]}")
            if n_ex:
                parts.append(f"予想{n_ex}件中 本命{cnt.get(name, 0)}件")
            note = f"G1調査の評価{h.get('grade', '')}"
            if name in wp:
                note += f"（勝率の見立て{round(wp[name] * 100)}%）"
            if h.get("verdict") or h.get("headline"):
                note += "：" + (h.get("verdict") or h.get("headline"))
            out[_norm_name(name)] = {"expert": "・".join(parts), "note": note}
        if con.get("scenario"):
            out["_pace"] = "G1調査の展開予想（最新）：" + con["scenario"]
        return out
    return {}


def _saved_ticket(date: str):
    """購入済みとして記録した買い目（data/win5/tickets/<日付>.json）。どの端末で開いても表示する"""
    p = os.path.join(os.path.dirname(__file__), "..", "..", "data", "win5", "tickets", f"{date}.json")
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def _merge_g1(row, g1):
    """調査メモに G1 調査の最新の印・本命数・評価を重ねる（本紙印などはそのまま残す）"""
    if not g1:
        return row
    row = dict(row or {})
    row["expert"] = "・".join(x for x in (g1["expert"], row.get("expert", "")) if x)
    row["note"] = g1["note"]
    return row


def _find_expert(rows: list, no: str, name: str):
    """調査メモは馬番が未確定（null）のこともあるので、馬番 → 馬名の順で探す"""
    for x in rows:
        if x.get("no") is not None and str(x.get("no")) == no:
            return x
    nn = _norm_name(name)
    return next((x for x in rows if nn and _norm_name(x.get("name", "")) == nn), None)

@router.get("/win5")
def get_win5(budget: int = 30000, marks: str = "", objective: str = "profit", min_er: float = 1.0, basis: str = "market", hedge: int = 0, date: str = ""):
    # 同じ条件の計算結果は2分使い回す（Render は計算が遅く、切り替えのたびに十数秒かかるため）
    key = f"win5res|{budget}|{marks}|{objective}|{min_er}|{basis}|{hedge}|{date}"
    return w5._cached(key, 120, lambda: _compute(budget, marks, objective, min_er, basis, hedge, date))


def _compute(budget, marks, objective, min_er, basis, hedge, date):
    try:
        tabs = w5.fetch_tabs()
        card = w5.fetch_card(w5.pick_tab(tabs, date))
    except Exception as e:
        raise HTTPException(502, f"WIN5の対象レースを取得できませんでした: {e}")
    tab_dates = [t["date"] for t in tabs]
    ids = card.get("race_ids") or []
    if len(ids) < 5:
        return {"available": False, "reason": "今週のWIN5対象レースがまだ出ていません", "card": card, "tabs": tab_dates}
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
    def load_leg(rid):
        """1レース分を netkeiba から取る（5レースを並行で取って待ち時間を短くする）"""
        lab = (card.get("labels") or [""] * 5)[ids.index(rid)] if rid in ids else ""
        venue = re.match(r"\D+", lab).group(0) if re.match(r"\D+", lab) else ""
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
        info, prof = {}, {}
        try:
            pa = wd.fetch_past(rid)
            for h in odds:
                wt = sh["horses"].get(h, {}).get("weight", "")
                m = re.search(r"\(([+-]?\d+)\)", wt)
                info[h] = wd.score_horse(pa["horses"].get(h, {"past": []}), pa["cond"],
                                         sh["horses"].get(h, {}).get("jockey", ""), int(m.group(1)) if m else None,
                                         card.get("date") or now.strftime("%Y-%m-%d"))
                try:
                    prof[h] = wd.horse_profile(pa["horses"].get(h, {"past": []}), pa["cond"], venue,
                                               card.get("date") or now.strftime("%Y-%m-%d"))
                except Exception:
                    prof[h] = {}
            dday = card.get("date") or now.strftime("%Y-%m-%d")
            hs_ = {h: {**pa["horses"].get(h, {"past": []}), "jockey": sh["horses"].get(h, {}).get("jockey", "")} for h in odds}
            fp, dp = wd.model_probs(mp0, hs_, pa["cond"], dday)       # 学習済みモデル（オッズ＋データ）
            if not fp:                                                  # モデルが無いときは旧方式
                dp = wd.data_probs({h: info[h]["score"] for h in odds}, mp0)
                fp = wd.blend(mp0, dp)
            cond = pa["cond"]
        except Exception:
            dp, fp, cond = {}, {}, {}
        return sh, od, odds, winner, mp0, v, info, dp, fp, cond, prof

    with ThreadPoolExecutor(max_workers=5) as ex:
        loaded = list(ex.map(load_leg, ids))
    g1s = [_g1_overlay(rid) for rid in ids]
    for i, rid in enumerate(ids):
        sh, od, odds, winner, mp0, v, info, dp, fp, cond, prof = loaded[i]
        base = fp if (basis == "blend" and fp) else mp0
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
            "post_time": sh.get("post_time", ""), "cond": cond, "track": sh.get("track", ""), "weather": sh.get("weather", ""),
            "pace": g1s[i].get("_pace") or research.get(rid, {}).get("pace", ""), "sources": research.get(rid, {}).get("sources", []), "odds_at": od.get("at", ""), "winner": winner,
            "fav_odds": min(odds.values()) if odds else None,
            "horses": [{
                "no": int(h), "name": sh["horses"].get(h, {}).get("name", ""),
                "jockey": sh["horses"].get(h, {}).get("jockey", ""),
                "weight": sh["horses"].get(h, {}).get("weight", ""),
                "odds": odds[h], "pop": pop[h], "prob": p[h], "share": v[h], "value": p[h] / max(v[h], 1e-9),
                "market_prob": mp0[h], "data_prob": (fp or dp).get(h), "recent": info.get(h, {}).get("recent", ""),
                "notes": info.get(h, {}).get("notes", []), "profile": prof.get(h, {}),
                "expert": _merge_g1(_find_expert(research.get(rid, {}).get("horses", []), h, sh["horses"].get(h, {}).get("name", "")),
                                    g1s[i].get(_norm_name(sh["horses"].get(h, {}).get("name", "")))), "past": info.get(h, {}).get("past", []), "mark": mk[i].get(h, ""),
            } for h in sorted(odds, key=lambda h: -p[h])],
        })
    carry = float(card.get("carryover") or 0)
    # hedge=1: 2倍未満の本命がいる未確定レースは最低2頭（本命＋もう1頭の保険）
    heavy0 = [i for i, l in enumerate(legs) if not fixed[i] and l["fav_odds"] and l["fav_odds"] < 2.0]
    mink = [2 if (hedge and i in heavy0) else 0 for i in range(len(legs))]
    plan = w5.optimize(probs, shares, mk, budget, objective, carry=carry, fixed=fixed, min_er=min_er, min_k=mink)
    if plan.get("available"):
        for leg, s in zip(legs, plan["sets"]):
            leg["picked"] = [int(h) for h in s]
            leg["picked_prob"] = sum(probs[leg["leg"] - 1][h] for h in s)
    # 本命が飛ぶパターン: 2倍未満の本命がいる未確定レースごとに、今の買い目を「本命が勝つ / 飛ぶ」に分ける
    fade = []
    heavy = [i for i, l in enumerate(legs) if not fixed[i] and l["fav_odds"] and l["fav_odds"] < 2.0]
    if plan.get("available") and heavy:
        st = plan["stake"]
        for i in heavy:
            fv = str(min(legs[i]["horses"], key=lambda x: x["odds"])["no"])
            s = plan["sets"]
            win_s = [x if j != i else [fv] for j, x in enumerate(s)]
            lose_s = [x if j != i else [h for h in x if h != fv] for j, x in enumerate(s)]
            a = w5._evaluate(win_s, probs, shares, st, w5.DEFAULT_SALES, carry) if fv in s[i] else None
            b = w5._evaluate(lose_s, probs, shares, st, w5.DEFAULT_SALES, carry) if lose_s[i] else None
            fade.append({"leg": i + 1, "fav": int(fv), "fav_odds": legs[i]["fav_odds"], "fav_prob": probs[i][fv],
                         "covered": fv in s[i], "others": len(lose_s[i]),
                         "if_win": {"hit_prob": a["hit_prob"], "payout_median": a["payout_median"]} if a else None,
                         "if_lose": {"hit_prob": b["hit_prob"], "payout_median": b["payout_median"]} if b else None})
        # 比較案: 2倍未満の本命を全部消した買い方（同じ予算・同じ目的）
        mk2 = [dict(m) for m in mk]
        for i in heavy:
            fv = str(fade[heavy.index(i)]["fav"])
            if mk2[i].get(fv) != "A":
                mk2[i][fv] = "X"
        alt = w5.optimize(probs, shares, mk2, budget, objective, carry=carry, fixed=fixed, min_er=min_er)
        h2 = w5.optimize(probs, shares, mk, budget, objective, carry=carry, fixed=fixed, min_er=min_er,
                         min_k=[2 if i in heavy else 0 for i in range(len(legs))])
        fade_hedge = {k: h2[k] for k in ("counts", "tickets", "stake", "hit_prob", "expected_return", "payout_median")} if h2.get("available") else None
        if alt.get("available"):
            fade_alt = {k: alt[k] for k in ("counts", "tickets", "stake", "hit_prob", "profit_prob", "expected_return", "payout_median", "payout_min")}
            fade_alt["sets"] = [[int(h) for h in s] for s in alt["sets"]]
        else:
            fade_alt = None
    else:
        fade_alt = fade_hedge = None
    # 予算ごとの比較（同じ印・同じ目的で）
    curve = []
    for b in PRESETS:
        r = plan if (b == budget and plan.get("available")) else w5.optimize(probs, shares, mk, b, objective, carry=carry, fixed=fixed, min_er=min_er, min_k=mink)
        if r.get("available"):
            curve.append({k: r[k] for k in ("budget", "stake", "tickets", "counts", "hit_prob", "profit_prob",
                                             "expected_return", "payout_median", "er_target")})
    return {
        "available": bool(plan.get("available")), "date": card.get("date"), "tabs": tab_dates, "carryover": carry,
        "objective": objective, "plan": plan, "legs": legs, "curve": curve,
        "fade": fade, "fade_alt": fade_alt, "fade_hedge": fade_hedge, "hedge": bool(hedge),
        "result": {"remaining": card.get("remaining") or [], "votes": card.get("votes"),
                   "payout": card.get("payout"), "hit_votes": card.get("hit_votes"),
                   "decided": sum(1 for x in fixed if x)},
        "payout_model": {"sales": w5.DEFAULT_SALES, "take": w5.TAKE, "adj": w5.PAYOUT_ADJ, "max": w5.MAX_PAYOUT, "carry": carry},
        "saved_ticket": _saved_ticket(card.get("date", "")),
        "assumed_sales": w5.DEFAULT_SALES, "basis": basis, "w_market": wd.W_MARKET, "fetched_at": now.strftime("%Y-%m-%d %H:%M"),
    }
