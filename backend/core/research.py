"""定性リサーチデータ（レース内容・追切・予想家・総合レビュー）の読み込みとスコア化

data/races/<race_id>/research/
  horses_*.json   馬ごとのレース内容 / 追切 / メモ（SPEC.md 参照）
  experts.json    予想家の印・オッズ・天気・展開・傾向
  reviews.json    馬ごとの総合レビュー（評価 S〜D・強み・不安・結論）
"""
import glob
import json
import os

MARK_POINTS = {"◎": 5.0, "○": 3.0, "〇": 3.0, "▲": 2.0, "☆": 1.5, "△": 1.0, "注": 1.0, "×": 0.5}
GRADE_MULT = {"G1": 1.3, "GI": 1.3, "G2": 1.1, "GII": 1.1, "G3": 1.0, "GIII": 1.0, "L": 0.9, "OP": 0.85}
TRAINING_POINTS = {"A": 12.0, "B": 7.0, "C": 3.0, "D": 0.0}
TREND_POINTS = {"上昇": 3.0, "平行": 0.0, "下降": -3.0}
REVIEW_POINTS = {"S": 22.0, "A": 16.0, "B": 10.0, "C": 5.0, "D": 1.0}
RECENCY = [1.0, 0.8, 0.6, 0.45, 0.35]


def _read_json(path: str):
    try:
        with open(path, encoding="utf-8-sig") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _date_key(d) -> str:
    """'2026/11/01', '2026-11-1', '2026.11.01' などを 'YYYYMMDD' に正規化"""
    import re
    nums = re.findall(r"\d+", str(d or ""))
    if len(nums) >= 3 and len(nums[0]) == 4:
        return f"{nums[0]}{int(nums[1]):02d}{int(nums[2]):02d}"
    return "0"


def load_research(race_dir: str) -> dict:
    rdir = os.path.join(race_dir, "research")
    horses: dict = {}
    for path in sorted(glob.glob(os.path.join(rdir, "horses_*.json"))):
        data = _read_json(path)
        if isinstance(data, dict):
            horses.update(data)
    # 近走は新しい順に揃える（調査ファイルによって古い順のことがある）
    for h in horses.values():
        if isinstance(h, dict) and isinstance(h.get("races"), list):
            h["races"].sort(key=lambda r: _date_key(r.get("date")), reverse=True)
    experts = _read_json(os.path.join(rdir, "experts.json")) or {}
    reviews = _read_json(os.path.join(rdir, "reviews.json")) or {}
    weights = _read_json(os.path.join(rdir, "weights.json")) or {}
    conclusion = apply_weight_adjust(reviews.get("conclusion"), weights)
    return {
        "horses": horses,
        "experts": experts,
        "reviews": reviews.get("horses", {}),
        "conclusion": conclusion,
        "weights": weights,
    }


# 当日の馬体重による自動補正（PCが止まっていてもサーバー側で反映される）
#   増減 ±10kg以上 → 勝率 ×0.92 / ±14kg以上 → ×0.85
WEIGHT_RULES = [(14, 0.85, "大幅な増減"), (10, 0.92, "大きめの増減")]


def apply_weight_adjust(conclusion: dict | None, weights: dict) -> dict | None:
    if not conclusion or not conclusion.get("win_probs") or not (weights or {}).get("by_name"):
        return conclusion
    c = dict(conclusion)
    wp = dict(c["win_probs"])
    notes = []
    for name, w in weights["by_name"].items():
        d = w.get("diff")
        if d is None or name not in wp:
            continue
        for th, mult, label in WEIGHT_RULES:
            if abs(d) >= th:
                wp[name] = wp[name] * mult
                notes.append({"name": name, "weight": w.get("weight"), "diff": d, "mult": mult, "label": label})
                break
    if notes:
        s0 = sum(c["win_probs"].values()) or 1.0
        s1 = sum(wp.values()) or 1.0
        c["win_probs"] = {k: v * s0 / s1 for k, v in wp.items()}
    c["weight_adjust"] = {"fetched_at": weights.get("fetched_at"), "complete": weights.get("complete"), "adjusted": notes}
    return c


def _num(v, default=None):
    try:
        if v is None or v == "":
            return default
        return float(v)
    except (TypeError, ValueError):
        return default


SOUTH_AMERICA = ("(智)", "(秘)", "(亜)", "(伯)", "(宇)", "チリ", "ペルー", "アルゼンチン", "ブラジル", "ラテンアメリカ")


def race_content_score(horse: dict, surface: str = "芝") -> float:
    """近5走を『着順をレース内容で補正した値』で評価する。

    content_grade (+2..-2) 1段階 = 1.5着ぶん補正。G1は1.3倍。新しい走ほど重い。
    """
    races = (horse or {}).get("races") or []
    total, wsum = 0.0, 0.0
    for i, r in enumerate(races[:5]):
        finish = _num(r.get("finish"))
        if finish is None:
            continue
        cg = _num(r.get("content_grade"), 0.0)
        adj = max(finish - cg * 1.5, 1.0)
        field = _num(r.get("field_size"), 14.0) or 14.0
        # 頭数が少ないレースの好走は少し割り引く
        field_mult = 0.85 + 0.15 * min(field / 14.0, 1.0)
        mult = GRADE_MULT.get(str(r.get("grade", "")).upper(), 0.85)
        # 開催国のレベル補正: 南米G1は日欧G3相当として扱う
        venue = str(r.get("venue", "")) + str(r.get("race_name", ""))
        if any(k in venue for k in SOUTH_AMERICA):
            mult = min(mult, GRADE_MULT["G3"]) * 0.85
        # 今回が芝ならダート戦の好走は割り引く（逆も同様）
        if surface and r.get("surface") and r.get("surface") != surface:
            mult *= 0.8
        perf = max(10.0 - adj, 0.0) * mult * field_mult
        w = RECENCY[i]
        total += perf * w
        wsum += w
    if wsum == 0:
        return 0.0
    return round(total / wsum * 2.0, 1)  # max ≈ 23


def training_score(horse: dict) -> float:
    t = (horse or {}).get("training") or {}
    grade = str(t.get("grade") or "").strip().upper()
    if grade not in TRAINING_POINTS:
        return 5.0  # 情報なしは中立
    return TRAINING_POINTS[grade] + TREND_POINTS.get(str(t.get("trend") or ""), 0.0)


def expert_points(experts: dict) -> dict:
    """馬名 → {points, counts{mark:n}, n_experts}"""
    lst = (experts or {}).get("experts") or []
    out: dict = {}
    for ex in lst:
        for name, mark in (ex.get("marks") or {}).items():
            m = str(mark).strip()
            d = out.setdefault(name, {"points": 0.0, "counts": {}})
            d["points"] += MARK_POINTS.get(m, 0.0)
            d["counts"][m] = d["counts"].get(m, 0) + 1
    for d in out.values():
        d["n_experts"] = len(lst)
    return out


def expert_score(name: str, pts: dict) -> float:
    d = pts.get(name)
    if not d or not d.get("n_experts"):
        return 0.0
    avg = d["points"] / d["n_experts"]  # 全員◎なら5
    return round(min(avg * 3.0, 15.0), 1)


def review_score(review: dict) -> float:
    grade = str((review or {}).get("grade") or "").strip().upper()
    return REVIEW_POINTS.get(grade, 0.0)


# ── 最終見立て（全機能で共通に使う勝率） ──

def final_probs(conclusion: dict | None, names: list[str]) -> dict | None:
    """総合レビューの勝率見立てを、出走馬名 → {win, place, mark} に正規化して返す。

    予測一覧・シミュレーション・買い目最適化・資金配分プランはすべてこの値を基準にする。
    見立てがないレースでは None（各機能はデータモデルの値を使う）。
    """
    wp = (conclusion or {}).get("win_probs")
    if not wp:
        return None
    from backend.core.betplan import _top_k_set
    raw = {n: max(float(wp.get(n, 0.0)), 0.001) for n in names}
    s = sum(raw.values()) or 1.0
    p = {n: v / s for n, v in raw.items()}
    marks = (conclusion or {}).get("marks") or {}
    return {n: {"win": round(p[n], 4), "place": round(_top_k_set(p, (n,), 3), 4), "mark": marks.get(n, "")} for n in names}
