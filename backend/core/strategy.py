"""レースの「堅さ」判定と、買い方の切り替え（堅め / 標準）・穴の上限。

堅さスコア(0-100)は次の材料から出す:
  - 市場の集中度: 上位5頭の単勝支持率の合計（高いほど力関係がはっきり）
  - 見立てと市場の一致: 見立て上位5頭と人気上位5頭の重なり
  - 上位馬の格: 総合レビュー S/A の頭数
  - 馬場: 良は堅め、重・不良は荒れやすい
  - 条件: G1/G2・中長距離は堅め、ハンデ戦・短距離・多頭数は荒れやすい

買い方:
  solid（堅め）  : 見立てと市場を半々で信頼し、上位3頭を軸にしたフォーメーション
                   （単勝・馬連ボックス・ワイド・3連複・3連単 1-2着上位3頭→3着上位7頭）
  standard（標準）: 総合レビューの資金配分プラン（期待値重視、妙味のある馬も厚め）
  穴の上限       : 戦略C（穴）に回す割合。どちらの買い方でも指定した割合に揃える
"""
from itertools import combinations, permutations

from backend.core.betplan import _norm, _p_order, hit_prob, market_probs

TRACK_POINTS = {"良": 8, "稍重": 0, "稍": 0, "重": -8, "不良": -15, "不": -15}


def solidity(cfg: dict, track: str, model_p: dict, win_odds: dict, review_grades: dict | None = None) -> dict:
    """model_p / win_odds は 馬番 → 値。review_grades は 馬番 → 'S'..'D'"""
    reasons = []
    score = 50.0
    mp = market_probs(win_odds) if win_odds else {}
    if mp:
        top5 = sorted(mp.values(), reverse=True)[:5]
        s5 = sum(top5)
        d = max(min((s5 - 0.60) * 100, 20), -20)
        score += d
        reasons.append((d, f"人気上位5頭の単勝支持率 {s5 * 100:.0f}%" + ("（力関係がはっきり）" if s5 >= 0.65 else "（混戦）" if s5 < 0.55 else "")))
        fav = min(win_odds.values())
        if fav <= 2.0:
            score += 6
            reasons.append((6, f"1番人気が{fav:.1f}倍の抜けた存在"))
    if model_p and mp:
        mt = set(sorted(model_p, key=lambda h: -model_p[h])[:5])
        kt = set(sorted(mp, key=lambda h: -mp[h])[:5])
        ov = len(mt & kt)
        d = (ov - 3) * 5
        score += d
        reasons.append((d, f"見立て上位5頭と人気上位5頭の一致 {ov}/5"))
    if review_grades and model_p:
        top = sorted(model_p, key=lambda h: -model_p[h])[:5]
        n = sum(1 for h in top if str(review_grades.get(h, "")).upper() in ("S", "A"))
        d = (n - 2) * 3
        score += d
        reasons.append((d, f"上位5頭のうち総合評価S/Aが{n}頭"))
    tp = TRACK_POINTS.get(str(track or "").strip()[:2], TRACK_POINTS.get(str(track or "").strip()[:1], 0))
    if track:
        score += tp
        reasons.append((tp, f"馬場: {track}"))
    grade = str(cfg.get("grade", "")).upper()
    if grade in ("G1", "GI", "G2", "GII"):
        score += 5
        reasons.append((5, f"{grade}（能力上位が力を出しやすい）"))
    name = str(cfg.get("name", "")) + str(cfg.get("conditions", ""))
    if "ハンデ" in name or cfg.get("handicap"):
        score -= 10
        reasons.append((-10, "ハンデ戦"))
    dist = int(cfg.get("distance") or 0)
    if dist >= 2000:
        score += 4
        reasons.append((4, f"{dist}mの中長距離（紛れが少ない）"))
    elif 0 < dist <= 1400:
        score -= 4
        reasons.append((-4, f"{dist}mの短距離（紛れやすい）"))
    n = len(win_odds or model_p or {})
    if n:
        d = max(min((14 - n) * 1.0, 6), -6)
        if d:
            score += d
            reasons.append((d, f"{n}頭立て"))
    score = max(0, min(100, round(score)))
    label = "堅い" if score >= 65 else "荒れ気味" if score < 45 else "標準"
    reasons.sort(key=lambda r: -abs(r[0]))
    return {
        "score": score, "label": label,
        "reasons": [{"points": round(p, 1), "text": t} for p, t in reasons if p],
        "recommended_mode": "solid" if score >= 65 else "standard",
        # 穴の上限: 実際の払戻データでは人気薄ほど回収率が低い（3連複の人気薄 約43%）ので小さめに
        "recommended_ana": 0.0 if score >= 65 else 0.10 if score < 45 else 0.05,
    }


def blend(model_p: dict, win_odds: dict, w_market: float) -> dict:
    mp = market_probs(win_odds) if win_odds else {}
    p = _norm(model_p)
    if not mp:
        return p
    return _norm({h: (1 - w_market) * p.get(h, 0) + w_market * mp.get(h, 0) for h in set(p) | set(mp)})


def solid_lines(p: dict, budget: int) -> list[dict]:
    """上位3頭を軸にしたフォーメーション。各ブロック内は的中率に比例して配分"""
    rank = sorted(p, key=lambda h: -p[h])
    t3, t5, t7 = rank[:3], rank[:5], rank[:7]
    blocks = []
    blocks.append((0.25, [("単勝", [rank[0]], "軸（1番手）")]))
    blocks.append((0.25, [("馬連", list(c), "上位3頭ボックス") for c in combinations(t3, 2)]))
    blocks.append((0.10, [("ワイド", [rank[0], h], "軸からの保険") for h in t3[1:]]))
    trio = [list(t3)] + [sorted(list(c) + [x]) for c in combinations(t3, 2) for x in t5[3:]]
    blocks.append((0.15, [("3連複", s, "上位3頭中心") for s in trio]))
    tri = [list(o) + [x] for o in permutations(t3, 2) for x in t7 if x not in o]
    blocks.append((0.25, [("3連単", s, "1・2着は上位3頭") for s in tri]))
    lines = []
    for share, items in blocks:
        hps = [max(hit_prob(p, bt, sel), 1e-6) for bt, sel, _ in items]
        tot = sum(hps)
        for (bt, sel, note), hp in zip(items, hps):
            lines.append({"type": bt, "sel": sel, "amount": budget * share * hp / tot, "group": "A", "note": note})
    return lines


def apply_ana_cap(lines: list[dict], ana_lines: list[dict], cap: float) -> list[dict]:
    """戦略C（穴）の合計を全体の cap に揃える。ana_lines は穴として使う買い目（金額比を保つ）"""
    cap = max(0.0, min(cap, 0.5))
    main = [l for l in lines if l.get("group") != "C"]
    ana = [dict(l, group="C") for l in (ana_lines or [l for l in lines if l.get("group") == "C"])]
    total = sum(l["amount"] for l in lines) or 1.0
    m_sum = sum(l["amount"] for l in main) or 1.0
    a_sum = sum(l["amount"] for l in ana) or 1.0
    out = [dict(l, amount=l["amount"] / m_sum * total * (1 - cap if ana and cap > 0 else 1)) for l in main]
    if ana and cap > 0:
        out += [dict(l, amount=l["amount"] / a_sum * total * cap) for l in ana]
    return [l for l in out if l["amount"] >= 50]
