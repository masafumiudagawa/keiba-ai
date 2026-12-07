"""資金配分プラン（reviews.json の conclusion.bet_plan）を評価する。

- 的中率: 総合レビューの勝率見立て（conclusion.win_probs）から Harville 式で算出
- 推定オッズ: 単勝オッズ（市場）から Harville 式で各組み合わせの確率を出し、控除率で割り戻す
  実オッズ（odds_combos）が入っていればそちらを優先
- 予算を変えたら各行の金額を比例配分し 100円単位に丸める
- adaptive=True（既定）: 最新オッズと作成時オッズ(ref_odds)の差に応じて行ごとの金額を自動で増減
"""
from itertools import permutations

from backend.core import bet_bias as _bb

PAYOUT_RATE = {"単勝": 0.80, "複勝": 0.80, "馬連": 0.775, "ワイド": 0.775, "馬単": 0.75, "3連複": 0.75, "3連単": 0.725}


def _norm(p: dict) -> dict:
    s = sum(v for v in p.values() if v > 0) or 1.0
    return {k: max(v, 0) / s for k, v in p.items()}


def _p_order(p: dict, order: tuple) -> float:
    """Harville: 指定した順番で上位に来る確率"""
    prob, rest = 1.0, 1.0
    for h in order:
        ph = p.get(h, 0.0)
        if rest <= 1e-9:
            return 0.0
        prob *= ph / rest
        rest -= ph
    return prob


def _top_k_set(p: dict, horses: tuple, k: int) -> float:
    """horses（集合）の全員が k着以内に入る確率（他の馬で枠を埋める組み合わせも全列挙）"""
    names = list(p.keys())
    need = set(horses)
    total = 0.0
    others = [n for n in names if n not in need]
    slots = k - len(need)
    if slots < 0:
        return 0.0
    # k 着までの並びのうち need を全員含むもの
    from itertools import combinations
    for extra in combinations(others, slots):
        for order in permutations(tuple(need) + extra):
            total += _p_order(p, order)
    return total


def hit_prob(p: dict, bet_type: str, sel: list) -> float:
    sel = tuple(sel)
    if bet_type == "単勝":
        return p.get(sel[0], 0.0)
    if bet_type == "複勝":
        return _top_k_set(p, sel, 3)
    if bet_type == "馬連":
        return _p_order(p, sel) + _p_order(p, sel[::-1])
    if bet_type == "馬単":
        return _p_order(p, sel)
    if bet_type == "ワイド":
        return _top_k_set(p, sel, 3)
    if bet_type == "3連複":
        return sum(_p_order(p, o) for o in permutations(sel))
    if bet_type == "3連単":
        return _p_order(p, sel)
    return 0.0


def market_probs(win_odds: dict) -> dict:
    return _norm({k: (1.0 / v if v and v > 0 else 0.0) for k, v in win_odds.items()})


def est_odds(mp: dict, bet_type: str, sel: list) -> float:
    q = hit_prob(mp, bet_type, sel)
    if q <= 0:
        return 0.0
    o = PAYOUT_RATE.get(bet_type, 0.75) / q
    # ワイド・複勝は的中が複数出るぶん実際の配当は低めに出る
    if bet_type in ("ワイド", "複勝"):
        o *= 0.8
    return round(max(o, 1.0), 1)


def _num(v):
    try:
        return float(v) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _combo_key(bet_type: str, sel) -> str:
    s = list(sel)
    if bet_type in ("馬連", "ワイド", "3連複", "複勝"):
        s = sorted(s)
    return f"{bet_type}:{'-'.join(map(str, s))}"


def evaluate(plan: dict, win_probs_by_no: dict, win_odds_by_no: dict, budget: int | None = None,
             combo_odds: dict | None = None, adaptive: bool = True, exclude: set | None = None, base_probs: dict | None = None,
             min_er: float | None = None) -> dict:
    """plan = {"budget": 100000, "lines": [{"type": "単勝", "sel": [16], "amount": 20000, "note": "..."}]}

    exclude: 買わない券種（例 {"ワイド"}）。外した券種の金額は同じ戦略グループの残りの買い目に振り分ける。"""
    exclude = set(exclude or ())
    all_types = list(dict.fromkeys(l["type"] for l in plan.get("lines", [])))
    src_lines = [l for l in plan.get("lines", []) if l["type"] not in exclude]
    base = sum(l.get("amount", 0) for l in src_lines) or 1
    budget = int(budget or plan.get("budget") or base)
    scale = budget / base
    p = _norm({int(k): float(v) for k, v in win_probs_by_no.items()})
    mp = market_probs({int(k): float(v) for k, v in win_odds_by_no.items() if v})
    combo_odds = combo_odds or {}
    p0 = _norm({int(k): float(v) for k, v in base_probs.items()}) if base_probs else None

    # 1) 各行の最新オッズ・的中率
    rows = []
    for l in src_lines:
        bt, sel = l["type"], [int(x) for x in l["sel"]]
        base_amt = l.get("amount", 0) * scale
        if base_amt <= 0:
            continue
        key = _combo_key(bt, sel)
        real = combo_odds.get(key)
        odds = float(real) if real else (float(win_odds_by_no.get(sel[0], 0)) if bt == "単勝" else est_odds(mp, bt, sel))
        hp = hit_prob(p, bt, sel)
        ref = _num(l.get("ref_odds"))
        if p0:  # パドック評価などで勝率が変わった分だけ金額も増減
            hp0 = hit_prob(p0, bt, sel)
            if hp0 > 0:
                base_amt *= min(max(hp / hp0, 0.4), 2.0)
        rows.append({"l": l, "bt": bt, "sel": sel, "base": base_amt, "odds": odds, "real": bool(real) or bt == "単勝",
                     "hp": hp, "ev": hp * odds, "ref": ref,
                     "evr": _bb.ev_real(bt, hp, hit_prob(mp, bt, sel), float(win_odds_by_no.get(sel[0], 0) or 0) or None) if mp else None})

    # 2) 最新オッズに合わせて配分を自動調整
    #    プラン作成時のオッズ(ref_odds)より配当が上がった行は増額、下がった行は減額。
    #    配当が下がり期待値が大きく割れた行(EV<0.75)は最小限に。戦略グループ(A/B/C)ごとの比率は大きく崩さない。
    # 券種を外したときは、外した金額を同じ戦略グループ(A本線/B保険/C穴)の残りの買い目に回す
    # （グループの役割と比率を保つ。グループごと全部なくなった場合だけ他グループへ）
    if exclude and rows:
        g0 = {}
        for l in plan.get("lines", []):
            g0[l.get("group", "")] = g0.get(l.get("group", ""), 0) + l.get("amount", 0)
        cur = {}
        for r in rows:
            cur[r["l"].get("group", "")] = cur.get(r["l"].get("group", ""), 0) + r["base"]
        g_total = sum(g0[g] for g in cur) or 1
        # 外した金額は残りの買い目に「均等に」上乗せ（金額の小さい3連単・3連複も増えるように）
        n = {}
        for r in rows:
            n[r["l"].get("group", "")] = n.get(r["l"].get("group", ""), 0) + 1
        for r in rows:
            g = r["l"].get("group", "")
            target = budget * g0[g] / g_total
            orig = r["l"].get("amount", 0) / (sum(g0.values()) or 1) * budget
            freed = target - cur[g] / scale * (budget / (sum(g0.values()) or 1)) if scale else 0
            r["base"] = orig + max(freed, 0) / n[g]

    adaptive = adaptive and any(r["ref"] for r in rows)
    if adaptive:
        for r in rows:
            f = 1.0
            if r["ref"] and r["odds"] > 0:
                f = min(max((r["odds"] / r["ref"]) ** 1.5, 0.4), 1.6)
            # 配当が下がって期待値が大きく割れた行は最小限に
            if r["ref"] and r["odds"] < r["ref"] * 0.93 and r["ev"] < 0.75:
                f = min(f, 0.4)
            r["w"] = r["base"] * f
        groups = {}
        for r in rows:
            groups.setdefault(r["l"].get("group", ""), []).append(r)
        gw = {}
        for g, rs in groups.items():
            b = sum(r["base"] for r in rs)
            ratio = sum(r["w"] for r in rs) / b if b else 1.0
            gw[g] = b * min(max(ratio, 0.8), 1.2)  # グループ間の移動は ±20% まで
        gsum = sum(gw.values()) or 1.0
        for g, rs in groups.items():
            target = budget * gw[g] / gsum
            ws = sum(r["w"] for r in rs) or 1.0
            for r in rs:
                r["amt"] = r["w"] / ws * target
    else:
        for r in rows:
            r["amt"] = r["base"]

    # 3) 期待回収の下限（例 1.05 = 105%）を守る
    #    期待回収 = Σ 金額×期待値 は金額について線形。期待値1以上の買い目は最大で元の3倍・予算の20%まで増やし、
    #    期待値1未満の買い目は下限を満たすところまで縮める。それでも足りなければ残りは「買わない」（減額）。
    er_info = None
    if min_er and rows:
        T = sum(r["amt"] for r in rows) or 1.0
        er0 = sum(r["amt"] * r["ev"] for r in rows) / T
        if er0 < min_er:
            good = [r for r in rows if r["ev"] >= 1.0]
            bad = [r for r in rows if r["ev"] < 1.0]
            B = sum(r["amt"] for r in bad)
            Bev = sum(r["amt"] * r["ev"] for r in bad)
            # 期待値1以上の買い目を上限まで増やした場合
            for r in good:
                r["amt"] = min(r["amt"] * 3.0, 0.20 * T)
            G = sum(r["amt"] for r in good)
            Gev = sum(r["amt"] * r["ev"] for r in good)
            den = min_er * B - Bev
            lam = (Gev - min_er * G) / den if den > 0 else 1.0
            lam = min(max(lam, 0.0), 1.0)
            # 予算を超えないよう全体を調整
            tot = G + lam * B
            if tot > T:
                f = T / tot
                for r in good:
                    r["amt"] *= f
                lam *= f
            for r in bad:
                r["amt"] *= lam
        rows = [r for r in rows if r["amt"] >= 50]
        T1 = sum(r["amt"] for r in rows) or 1.0
        er1 = sum(r["amt"] * r["ev"] for r in rows) / T1
        er_info = {"target": min_er, "before": round(er0, 3), "after": round(er1, 3),
                   "adjusted": er0 < min_er, "feasible": er1 >= min_er - 0.005,
                   "stake": int(round(T1 / 100.0)) * 100, "kept": max(int(round((T - T1) / 100.0)) * 100, 0)}
    target_total = er_info["stake"] if er_info and er_info["kept"] > 0 else budget

    lines = []
    for r in rows:
        amount = max(int(round(r["amt"] / 100.0)) * 100, 100)
        base_round = int(round(r["base"] / 100.0)) * 100
        lines.append({
            "type": r["bt"], "sel": r["sel"], "amount": amount, "base_amount": base_round,
            "odds": r["odds"], "odds_is_real": r["real"], "ref_odds": r["ref"],
            "hit_prob": round(r["hp"], 4), "payout": int(amount * r["odds"]), "ev": round(r["ev"], 2),
            "ev_real": round(r["evr"], 2) if r.get("evr") is not None else None,
            "group": r["l"].get("group", ""), "note": r["l"].get("note", ""),
        })

    total = sum(x["amount"] for x in lines)
    # 丸め誤差を最大行で吸収して予算ぴったりに
    if lines and total != target_total:
        pool = [x for x in lines if x["ev"] >= 1.0] or lines  # 端数は期待値1以上の買い目へ
        big = max(pool, key=lambda x: x["amount"])
        big["amount"] += target_total - total
        big["payout"] = int(big["amount"] * big["odds"])
        total = target_total

    # 着順シナリオ別の払戻（上位候補の 1-2-3着 の組み合わせ）
    def payout_for(order):
        got = 0
        for x in lines:
            s, bt = x["sel"], x["type"]
            top2, top3 = set(order[:2]), set(order[:3])
            win = (
                (bt == "単勝" and s[0] == order[0]) or
                (bt == "複勝" and s[0] in top3) or
                (bt == "馬連" and set(s) == top2) or
                (bt == "馬単" and tuple(s) == tuple(order[:2])) or
                (bt == "ワイド" and set(s) <= top3) or
                (bt == "3連複" and set(s) == top3) or
                (bt == "3連単" and tuple(s) == tuple(order[:3]))
            )
            if win:
                got += x["payout"]
        return got

    # 全頭の 1-2-3着 の並びを列挙して、的中確率と期待回収を出す
    scen = []
    for order in permutations(p.keys(), 3):
        pr = _p_order(p, order)
        if pr <= 0:
            continue
        scen.append({"order": list(order), "prob": pr, "return": payout_for(order)})
    hit_p = sum(s["prob"] for s in scen if s["return"] > 0)
    exp_ret = sum(s["prob"] * s["return"] for s in scen)
    scen.sort(key=lambda s: -s["prob"])
    # 主な外れパターン（本命が3着外）の確率
    anchor = max(p, key=lambda h: p[h]) if p else None
    miss_anchor = sum(s["prob"] for s in scen if anchor not in s["order"])

    return {
        "budget": budget, "total": total, "lines": lines, "adaptive": adaptive,
        "er_guard": er_info,
        "all_types": all_types, "excluded": [t for t in all_types if t in exclude],
        "ref_odds_at": plan.get("ref_odds_at"),
        "hit_prob": round(hit_p, 3), "expected_return": int(exp_ret),
        "expected_return_real": int(sum(x["amount"] * (x["ev_real"] if x.get("ev_real") is not None else x["ev"]) for x in lines)),
        "bias_info": _bb.info(),
        "anchor": anchor, "anchor_out_prob": round(miss_anchor, 3),
        "scenarios": [{**s, "prob": round(s["prob"], 4), "profit": s["return"] - total} for s in scen[:12]],
    }
