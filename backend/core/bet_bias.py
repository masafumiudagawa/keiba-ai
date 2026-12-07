"""券種・確率帯ごとの「実際の回収率」（data/common/bet_bias.json）で、買い目の期待回収を現実に合わせる。

実績の期待回収 = その確率帯の実際の回収率 × (自分の的中率 ÷ 市場の的中率)
- 市場と同じ見方なら、その帯の実際の回収率そのもの（人気薄の組合せほど低い）
- 自分の見立てが市場より高い分だけ上乗せ
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_doc = None


def _load():
    global _doc
    if _doc is None:
        try:
            with open(os.path.join(ROOT, "data", "common", "bet_bias.json"), encoding="utf-8") as f:
                _doc = json.load(f)
        except (OSError, ValueError):
            _doc = {}
    return _doc


def bucket_roi(bet_type: str, x: float) -> float | None:
    """x: 単勝・複勝は単勝オッズ、他は市場の的中確率。戻り値は回収率（1.0 = 100%）"""
    tab = (_load().get("table") or {}).get(bet_type)
    if not tab or x is None:
        return None
    for edge, roi, _n in tab:
        if x >= edge:
            return roi / 100
    return tab[-1][1] / 100


def ev_real(bet_type: str, hp: float, mq: float, win_odds: float | None = None) -> float | None:
    """hp: 自分の的中率、mq: 市場（単勝オッズ）から出した的中率"""
    if not mq or mq <= 0:
        return None
    r = bucket_roi(bet_type, win_odds if bet_type in ("単勝", "複勝") else mq)
    if r is None:
        return None
    return r * hp / mq


def info() -> dict:
    d = _load()
    return {"races": d.get("races", 0), "note": d.get("note", "")}
