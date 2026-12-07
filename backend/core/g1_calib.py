"""G1 の見立て（総合レビューの勝率）を、過去の実績に合わせてオッズ（市場）と混ぜる。

p ∝ 市場確率^(1-w) × 見立て^w   （w = 見立ての重み）
w は scripts/calibrate_g1.py が、結果の出たG1で「どの w だと勝ち馬の確率が一番高かったか」を計算し、
レース数が少ないうちは既定値 0.2 に寄せて data/common/g1_calibration.json に保存する。
"""
import json
import math
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PATH = os.path.join(ROOT, "data", "common", "g1_calibration.json")
DEFAULT_W = 0.2


def load() -> dict:
    try:
        with open(PATH, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"w_ai": DEFAULT_W, "races": 0, "note": "既定値"}


def mix(ai: dict, win_odds: dict, w: float) -> dict:
    """ai: 馬番→見立ての勝率、win_odds: 馬番→単勝オッズ。オッズがない馬は見立てだけで扱う"""
    odds = {k: float(v) for k, v in win_odds.items() if v and float(v) > 1.0}
    if not odds:
        return dict(ai)
    inv = sum(1 / v for v in odds.values())
    mk = {k: (1 / v) / inv for k, v in odds.items()}
    s = sum(max(float(v), 1e-4) for v in ai.values()) or 1
    a = {k: max(float(v), 1e-4) / s for k, v in ai.items()}
    keys = [k for k in a if k in mk]
    if len(keys) < 2:
        return dict(ai)
    u = {k: math.exp((1 - w) * math.log(mk[k]) + w * math.log(a[k])) for k in keys}
    t = sum(u.values())
    out = {k: u[k] / t for k in keys}
    return out
