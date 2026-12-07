"""レース管理 API（CRUD + 汎用予測）"""
import os, sys, json, shutil, re, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel
import pandas as pd
import numpy as np
import requests as http_requests

from backend.core.research import (
    load_research, race_content_score, training_score, expert_points, expert_score, review_score, final_probs,
)

router = APIRouter()

RACES_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data", "races")
COMMON_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data", "common")


# ── モデル ──

class RaceCreate(BaseModel):
    id: str
    name: str
    date: str
    venue: str
    distance: int
    surface: str = "芝"
    grade: str = "G1"
    course_type: str = ""
    post_time: str = ""
    trends: dict = {}


class WeightedPredictionRequest(BaseModel):
    weights: dict = {}


# ── ヘルパー ──

def _race_dir(race_id: str) -> str:
    d = os.path.join(RACES_DIR, race_id)
    if not os.path.isdir(d):
        raise HTTPException(404, f"Race not found: {race_id}")
    return d


def _load_config(race_id: str) -> dict:
    path = os.path.join(_race_dir(race_id), "config.json")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return {}


def _load_csv(race_id: str, filename: str) -> pd.DataFrame:
    path = os.path.join(_race_dir(race_id), filename)
    if os.path.exists(path):
        return pd.read_csv(path, encoding="utf-8-sig")
    return pd.DataFrame()


# ── レース一覧 ──

@router.get("/races")
def list_races():
    races = []
    if not os.path.isdir(RACES_DIR):
        return {"races": []}
    for name in sorted(os.listdir(RACES_DIR)):
        config_path = os.path.join(RACES_DIR, name, "config.json")
        if os.path.exists(config_path):
            with open(config_path, encoding="utf-8") as f:
                cfg = json.load(f)
            races.append({
                "id": cfg.get("id", name),
                "name": cfg.get("name", name),
                "date": cfg.get("date", ""),
                "venue": cfg.get("venue", ""),
                "distance": cfg.get("distance", 0),
                "surface": cfg.get("surface", ""),
                "grade": cfg.get("grade", ""),
                "post_time": cfg.get("post_time", ""),
                "course_type": cfg.get("course_type", ""),
            })
    return {"races": races}


# ── レース追加 ──

@router.post("/races")
def create_race(req: RaceCreate):
    race_dir = os.path.join(RACES_DIR, req.id)
    os.makedirs(race_dir, exist_ok=True)

    config = req.dict()
    config_path = os.path.join(race_dir, "config.json")
    with open(config_path, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)

    # 空のエントリーCSV作成
    entries_path = os.path.join(race_dir, "entries.csv")
    if not os.path.exists(entries_path):
        pd.DataFrame(columns=["horse_name", "sex", "age", "weight_carried", "jockey_name", "sire"]).to_csv(
            entries_path, index=False, encoding="utf-8-sig"
        )

    return {"status": "created", "id": req.id}


# ── レース削除 ──

@router.delete("/races/{race_id}")
def delete_race(race_id: str):
    race_dir = os.path.join(RACES_DIR, race_id)
    if os.path.isdir(race_dir):
        shutil.rmtree(race_dir)
    return {"status": "deleted"}


# ── レース設定取得/更新 ──

@router.get("/races/{race_id}/config")
def get_config(race_id: str):
    return _load_config(race_id)


@router.put("/races/{race_id}/config")
def update_config(race_id: str, config: dict):
    path = os.path.join(_race_dir(race_id), "config.json")
    existing = _load_config(race_id)
    existing.update(config)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(existing, f, ensure_ascii=False, indent=2)
    return existing


# ── 特徴量生データ取得（フロントエンドでのリアルタイム再計算用）──

@router.get("/races/{race_id}/features")
def get_features(race_id: str):
    """全馬の特徴量生データを返す。フロントエンドでウェイト乗算→スコア再計算。"""
    config = _load_config(race_id)
    entries = _load_csv(race_id, "entries.csv")
    history = _load_csv(race_id, "horse_history.csv")
    extended = _load_csv(race_id, "extended_data.csv")
    jockey = pd.DataFrame()
    jockey_path = os.path.join(COMMON_DIR, "jockey_stats.csv")
    if os.path.exists(jockey_path):
        jockey = pd.read_csv(jockey_path, encoding="utf-8-sig").fillna(0)
    youtube = _load_csv(race_id, "youtube.csv")
    news = _load_csv(race_id, "news.csv")
    training = _load_csv(race_id, "training.csv")
    odds_df = _load_csv(race_id, "odds.csv")
    weather = _load_csv(race_id, "weather.csv")

    trends = config.get("trends", {})
    age_bias = trends.get("age_bias", {"4": 20, "5": 25, "6": 8})
    style_bias = trends.get("style_bias", {"nige": 8, "senko": 5, "sashi": 2, "oikomi": 0})

    # 馬場状態の取得（天気データから）
    track_condition = "良"  # デフォルト
    if not weather.empty:
        tc = weather.iloc[-1].get("predicted_track_condition", "良")
        if tc and str(tc) != "nan":
            track_condition = str(tc)
    is_heavy = track_condition in ("重", "不良")
    is_yielding = track_condition == "稍重"

    # 枠番バイアス（config.jsonから取得）
    gate_bias = trends.get("gate_bias", {})

    # 定性リサーチ（レース内容・追切・予想家・総合レビュー）
    research = load_research(_race_dir(race_id))
    has_research = bool(research["horses"] or research["experts"] or research["reviews"])
    ex_pts = expert_points(research["experts"])

    horses = []
    if entries.empty:
        return {"features": [], "config": config}

    for _, e in entries.dropna(subset=["horse_name"]).iterrows():
        name = e.get("horse_name", "")
        age = int(e.get("age", 0) or 0)

        # 戦績
        h = history[history["horse_name"] == name] if not history.empty else pd.DataFrame()
        career_runs = len(h)
        fp = pd.to_numeric(h["finish_position"], errors="coerce").dropna() if not h.empty and "finish_position" in h.columns else pd.Series(dtype=float)
        career_wins = int((fp == 1).sum())
        g1h = h[h["grade"] == "G1"] if not h.empty and "grade" in h.columns else pd.DataFrame()
        g1fp = pd.to_numeric(g1h["finish_position"], errors="coerce").dropna() if not g1h.empty else pd.Series(dtype=float)
        g1_wins = int((g1fp == 1).sum())
        g1_place = int((g1fp <= 3).sum())
        last1 = float(fp.iloc[0]) if len(fp) > 0 else 18
        last2 = float(fp.iloc[1]) if len(fp) > 1 else 18

        # 改善1: 前走のグレード補正係数
        grade_mult = {"G1": 1.3, "G2": 1.1, "G3": 1.0, "JpnI": 1.25, "JpnII": 1.05, "JpnIII": 0.95}
        last1_grade = str(h.iloc[0].get("grade", "")) if not h.empty and "grade" in h.columns else ""
        last2_grade = str(h.iloc[1].get("grade", "")) if len(h) > 1 and "grade" in h.columns else ""
        last1_gmult = grade_mult.get(last1_grade, 0.85)
        last2_gmult = grade_mult.get(last2_grade, 0.85)

        # 改善3: 勝率の信頼度（キャリア数で補正）
        career_win_rate = career_wins / max(career_runs, 1)
        career_confidence = min(career_runs / 10, 1.0)

        # 改善2: コース経験（max 7に抑制）
        race_venue = config.get("venue", "")
        venue_exp = 0.0
        if not h.empty and "venue" in h.columns and race_venue:
            venue_runs = h[h["venue"] == race_venue]
            if len(venue_runs) > 0:
                v_fp = pd.to_numeric(venue_runs["finish_position"], errors="coerce").dropna()
                if len(v_fp) > 0:
                    v_wr = float((v_fp <= 3).sum()) / len(v_fp)
                    venue_exp = v_wr * 7 + min(len(v_fp), 4) * 1.0

        # 改善4: 中央/地方の交流戦補正
        is_exchange = config.get("race_type", "") == "exchange"
        # JRA所属馬かどうかの判定（entries.csvにtrainer_nameがあればJRA系と推定）
        is_jra_horse = False
        if is_exchange and not h.empty and "venue" in h.columns:
            jra_venues = {"東京","中山","阪神","京都","中京","小倉","新潟","札幌","函館","福島"}
            horse_venues = set(h["venue"].dropna().unique())
            is_jra_horse = len(horse_venues & jra_venues) > len(horse_venues) * 0.5
        exchange_bonus = 8 if is_exchange and is_jra_horse else 0

        # 拡張データ
        ext = extended[extended["horse_name"] == name].iloc[0].to_dict() if not extended.empty and name in extended["horse_name"].values else {}
        best3f = float(ext.get("best_last3f", 0) or 0)
        speed = float(ext.get("speed_figure", 0) or 0)
        style_code = {"nige": 0, "senko": 1, "sashi": 2, "oikomi": 3}.get(str(ext.get("running_style", "")), 1)
        style_name = str(ext.get("running_style", "senko"))

        # 距離適性: 今回の距離±400m以内の過去走で好走率を計算
        race_dist = config.get("distance", 2000)
        race_surface = config.get("surface", "芝")
        dist_apt = 0.0
        if not h.empty and "distance" in h.columns:
            dist_col = pd.to_numeric(h["distance"], errors="coerce")
            surf_match = h["surface"] == race_surface if "surface" in h.columns else pd.Series(True, index=h.index)
            near = h[(dist_col >= race_dist - 400) & (dist_col <= race_dist + 400) & surf_match]
            if len(near) > 0:
                near_fp = pd.to_numeric(near["finish_position"], errors="coerce").dropna()
                if len(near_fp) > 0:
                    win_rate = float((near_fp <= 3).sum()) / len(near_fp)
                    avg_finish = float(near_fp.mean())
                    # スコア: 好走率(0-1) * 20 + (10 - 平均着順) * 1.5 + 経験値ボーナス
                    dist_apt = win_rate * 20 + max(10 - avg_finish, 0) * 1.5 + min(len(near_fp), 5) * 1.0

        # 騎手
        jname = str(e.get("jockey_name", ""))
        jrow = jockey[jockey["jockey_name"] == jname].iloc[0].to_dict() if not jockey.empty and jname in jockey["jockey_name"].values else {}
        j_g1 = int(jrow.get("g1_wins_career", 0) or 0)
        j_wr = float(jrow.get("win_rate_2026", 0) or 0)

        # YouTube/News
        yt_score = 0
        if not youtube.empty and name in youtube["horse_name"].values:
            yt_score = float(youtube[youtube["horse_name"] == name].iloc[0].get("youtube_score", 0) or 0)
        news_score = 0
        if not news.empty and name in news["horse_name"].values:
            news_score = float(news[news["horse_name"] == name].iloc[0].get("news_score", 0) or 0)

        # 調教
        train_val = 3.0
        if not training.empty and name in training["horse_name"].values:
            train_val = float(training[training["horse_name"] == name].iloc[0].get("training_intensity", 3) or 3)

        # 直近5走の馬柱データ
        import math
        recent_5 = []
        if not h.empty:
            for _, race in h.head(5).iterrows():
                r_date = str(race.get("race_date", ""))
                if "/" in r_date:
                    parts = r_date.split("/")
                    r_date = f"{parts[1]}/{parts[2]}" if len(parts) >= 3 else r_date
                r_finish = race.get("finish_position", "")
                try:
                    r_finish = int(float(r_finish)) if not (isinstance(r_finish, float) and math.isnan(r_finish)) else ""
                except (ValueError, TypeError):
                    r_finish = ""
                recent_5.append({
                    "date": r_date,
                    "venue": str(race.get("venue", "")),
                    "race": str(race.get("race_name", ""))[:6],
                    "dist": int(float(race.get("distance", 0) or 0)),
                    "finish": r_finish,
                    "grade": str(race.get("grade", "")),
                    "time": str(race.get("finish_time", "")),
                    "last3f": str(race.get("last_3f", "")),
                    "passing": str(race.get("passing_pattern", "")),
                })

        # 枠番・馬番
        import math as _math
        def _si(v, d=0):
            if v is None: return d
            try:
                f = float(v)
                return d if _math.isnan(f) else int(f)
            except: return d

        gate_num = _si(e.get("gate_number"))
        post_pos = _si(e.get("post_position"))

        style_labels = {"nige": "逃げ", "senko": "先行", "sashi": "差し", "oikomi": "追込"}

        # 対戦成績の事前計算
        h2h_total = int(ext.get("head2head_total", 0) or 0)
        h2h_wins = int(ext.get("head2head_wins", 0) or 0)
        h2h_wr = h2h_wins / max(h2h_total, 1)

        # 各カテゴリの生スコア（ウェイト1.0x時の値）
        horse = {
            "horse_name": name,
            "jockey": jname,
            "age": age,
            "sex": str(e.get("sex", "")),
            "sire": str(e.get("sire", ext.get("sire", ""))),
            "dam_sire": str(ext.get("dam_sire", "")),
            "trainer": str(ext.get("trainer", "")),
            "gate_number": gate_num,
            "post_position": post_pos,
            "weight": str(ext.get("best_weight", "")),
            "running_style_label": style_labels.get(style_name, ""),
            "career": f"{career_runs}走{career_wins}勝",
            "owner": str(ext.get("owner", "")),
            "coat_color": str(ext.get("coat_color", "")),
            "english_name": str(ext.get("english_name", "")),
            "total_prize": str(ext.get("total_prize", "")),
            "netkeiba_id": str(ext.get("netkeiba_id", "")).replace(".0", "").strip(),
            "recent_5": recent_5,
            "scores": {
                # ── Tier1: 最重要（max 25-32） ──
                # 1. 前走着順: グレード補正あり（G1の7着 > G3の1着）
                "last_finish": (18 - min(max(last1, 1), 18)) * 1.5 * last1_gmult,         # max 33(G1) / 25.5(G3)
                # 2. スピード指数: 能力の絶対値。重馬場ではタイムが出にくいため減衰
                "speed_figure": float((speed - 90) * (0.8 if is_heavy else 1.0 if is_yielding else 1.2)) if speed > 0 else 0,  # max 30(良), 25(稍), 20(重)
                # 3. 上がり3F: 中距離G1で決定的。重馬場ではタイム差が出にくいため減衰
                "last_3f": float((37 - min(max(best3f, 32), 37)) * (3.5 if is_heavy else 4.2 if is_yielding else 5)) if best3f > 0 else 0,  # max 25(良)/21(稍)/17.5(重)
                # 4. G1勝利: 最高峰での実績。対数で差を圧縮
                "g1_wins": min(float(np.log1p(g1_wins) * 15), 25),                        # max 25
                # 5. 距離適性: 距離±400m・同馬場の好走率+平均着順+経験値（G1馬はすでに適性ありなので係数抑制）
                "distance_aptitude": round(dist_apt * 0.7, 1),                            # max 28

                # ── Tier2: 重要（max 12-20） ──
                # 6. 馬齢: config.jsonで設定（レースごとに異なる）
                "age": float(age_bias.get(str(age), 0)),                                  # max 25(config依存)
                # 7. 騎手G1実績: ML分析で常に上位因子
                "jockey_g1": float(np.log1p(j_g1) * 4.5),                                 # max 20
                # 8. G1複勝: 安定感の指標。G1勝利(max25)を超えない設計
                "g1_places": min(float(g1_place * 3), 18),                                 # max 18
                # 9. 通算勝率: キャリア数で信頼度補正（浅いキャリアは割引）
                "career_win_rate": round(career_win_rate * 15 * career_confidence, 1),     # max 15
                # 10. 騎手シーズン勝率: 現在の好調さを反映
                "jockey_win_rate": min(float(j_wr * 50), 15),                              # max 15
                # 11. 調教: 追い切り速い馬は遅い馬の3-10倍の勝率
                "training": (train_val - 3) * 6.5,                                         # max 13
                # 12. 2走前着順: グレード補正あり（前走より減衰）
                "second_last_finish": (18 - min(max(last2, 1), 18)) * 0.7 * last2_gmult,   # max 15.5(G1) / 11.9(G3)

                # ── Tier3: 中程度（max 5-12） ──
                # 13. 対戦成績: 直接対決の相性（サンプル少のため抑制）
                "head_to_head": min(h2h_wr * 12, 12) if h2h_total > 0 else 0,             # max 12
                # 14. 厩舎力: トレーナーは予測に有意（学術研究）
                "trainer_score": float(np.log1p(int(ext.get("trainer_g1_wins", 0) or 0)) * 4.2),  # max 11
                # 15. コース経験: 同競馬場の好走率+出走経験（max 7に抑制）
                "venue_experience": min(round(venue_exp, 1), 7),                           # max 7
                # 16. 脚質: 展開依存。config.jsonで設定
                "running_style": float(style_bias.get(style_name, 0)) * 1.2,               # max 9.6
                # 17. 休養: 近年の休養明け好走率向上を反映
                "rest": float({"good": 9, "ok": 5, "poor": 1}.get(str(ext.get("rest_performance", "")), 5)),  # max 9
                # 18. 血統（距離適性）: 未知の距離適性予測に有用
                "pedigree_distance": min(float(ext.get("sire_turf2200_winrate", 0) or 0) * 25, 8),   # max 8
                # 19. 体重推移: ±2kg安定が最高勝率
                "weight_trend": float({"stable": 7, "increasing": 4, "decreasing": 2}.get(str(ext.get("weight_trend", "")), 4)),  # max 7

                # ── Tier4: 補助（max 5-8） ──
                # 20. ニュース世論: プロ記者の知見。キャップは設けつつ差別化を確保
                "news": min(news_score * 0.6, 12),                                         # max 12
                # 21. YouTube世論: 市場の集合知として参考。ニュースよりやや抑制
                "youtube": min(yt_score * 0.5, 12),                                        # max 12
                # 22. 血統（競馬場適性）: コース特性は父から遺伝
                "pedigree_venue": min(float(ext.get("sire_hanshin_winrate", 0) or 0) * 20, 6),  # max 6
                # 23. 血統（重馬場適性）: 重/不良時に大幅増幅、良馬場時は抑制
                "pedigree_heavy": min(
                    float(ext.get("sire_heavy_winrate", 0) or 0) * (40 if is_heavy else 25 if is_yielding else 10),
                    12 if is_heavy else 8 if is_yielding else 5
                ),  # max 12(重)/8(稍)/5(良)
                # 24. 交流戦JRA補正: 中央馬は地方馬より基礎能力が高い傾向
                "exchange_bonus": float(exchange_bonus),                                    # 交流戦JRA馬:8 / それ以外:0
                # 25. 枠番バイアス: コース・レース特性による枠の有利不利（config.json設定）
                "gate_bias": float(gate_bias.get(str(post_pos), 0)),                       # 宝塚: 3枠+3, 8枠+4, 4枠-4, 6枠-4
            },
            "raw": {
                "g1_wins": g1_wins,
                "g1_place": g1_place,
                "best_last3f": best3f,
                "speed_figure": speed,
                "running_style": style_name,
                "jockey_g1": j_g1,
                "yt_score": yt_score,
                "news_score": news_score,
                "training": train_val,
                "last_1_finish": last1,
                "last_2_finish": last2,
                "win_odds": float(odds_df[odds_df["horse_name"].str.strip() == name.strip()].iloc[0].get("win_odds", 0)) if not odds_df.empty and name.strip() in odds_df["horse_name"].str.strip().values else 0,
                "popularity": int(odds_df[odds_df["horse_name"].str.strip() == name.strip()].iloc[0].get("popularity", 0)) if not odds_df.empty and name.strip() in odds_df["horse_name"].str.strip().values else 0,
            },
        }
        if has_research:
            rh = research["horses"].get(name, {})
            rv = research["reviews"].get(name, {})
            # 26. レース内容: 着順を不利・展開・ペースで補正した近5走評価
            horse["scores"]["race_content"] = race_content_score(rh, config.get("surface", "芝"))
            # 27. 追切評価: 1週前→最終の内容と上積み（A〜D + 上昇/下降）
            horse["scores"]["training_grade"] = training_score(rh)
            # 28. 予想家コンセンサス: 各予想家の印をポイント化
            horse["scores"]["expert_consensus"] = expert_score(name, ex_pts)
            # 29. 総合レビュー評価: 全情報を踏まえた定性評価 S〜D
            horse["scores"]["review_grade"] = review_score(rv)
            horse["raw"]["review_grade"] = rv.get("grade", "")
            horse["raw"]["training_grade"] = (rh.get("training") or {}).get("grade", "")
            horse["raw"]["expert_marks"] = ex_pts.get(name, {}).get("counts", {})
        horses.append(horse)

    # ── フィールド内正規化: 外れ値を抑制 ──
    # 各カテゴリで、1頭だけが突出している場合にスコアを圧縮
    if len(horses) >= 3:
        score_keys = list(horses[0]["scores"].keys())
        for key in score_keys:
            vals = [h["scores"][key] for h in horses]
            mx = max(vals)
            if mx <= 0:
                continue
            # 非ゼロの値の数をカウント
            nonzero = sum(1 for v in vals if v > 0)
            # フィールドの半数以上が0の場合、そのカテゴリの影響を圧縮
            # （例: G1勝利が1頭だけ → 全馬の中でそのカテゴリの差別化力が低い）
            if nonzero <= len(horses) * 0.25:
                # 非常に少数しか値を持たない → 最大値を半分に圧縮
                scale = 0.5
            elif nonzero <= len(horses) * 0.5:
                # 半数以下 → やや圧縮
                scale = 0.75
            else:
                scale = 1.0
            if scale < 1.0:
                for h in horses:
                    h["scores"][key] = round(h["scores"][key] * scale, 1)

    weather_info = weather.iloc[-1].to_dict() if not weather.empty else {}

    # 最終見立て（総合レビュー）を全馬に付与
    fp = final_probs(research.get("conclusion"), [h["horse_name"] for h in horses])
    if fp:
        for h in horses:
            f = fp.get(h["horse_name"], {})
            h["raw"]["final_win_prob"] = f.get("win")
            h["raw"]["final_place_prob"] = f.get("place")
            h["raw"]["final_mark"] = f.get("mark", "")

    def _sanitize(o, in_scores=False):
        """NaN/inf を JSON 化できる値へ（スコアは0、その他は None / 空文字）"""
        if isinstance(o, dict):
            return {k: _sanitize(v, in_scores or k == "scores") for k, v in o.items()}
        if isinstance(o, list):
            return [_sanitize(v, in_scores) for v in o]
        if isinstance(o, (float, np.floating)):
            f = float(o)
            if np.isnan(f) or np.isinf(f):
                return 0.0 if in_scores else None
            return f
        if isinstance(o, np.integer):
            return int(o)
        if isinstance(o, str) and o.strip().lower() in ("nan", "none"):
            return ""
        return o

    return _sanitize({"features": horses, "config": config, "weather": weather_info, "has_final": bool(fp)})


# ── 出走馬レビュー（定性リサーチ）──

@router.get("/races/{race_id}/research")
def get_research(race_id: str):
    """出走馬ごとのレース内容・追切・予想家の印・総合レビューをまとめて返す。"""
    research = load_research(_race_dir(race_id))
    entries = _load_csv(race_id, "entries.csv")
    experts = research["experts"]
    ex_list = experts.get("experts") or []
    ex_pts = expert_points(experts)

    def _clean(v):
        if isinstance(v, float) and np.isnan(v):
            return None
        if isinstance(v, (np.integer,)):
            return int(v)
        if isinstance(v, (np.floating,)):
            return float(v)
        return v

    horses = []
    names = list(entries["horse_name"].dropna()) if not entries.empty else list(research["horses"].keys())
    for name in names:
        e = entries[entries["horse_name"] == name].iloc[0].to_dict() if not entries.empty else {}
        rh = research["horses"].get(name, {})
        rv = research["reviews"].get(name, {})
        opinions = []
        for ex in ex_list:
            mark = (ex.get("marks") or {}).get(name)
            if mark:
                opinions.append({
                    "name": ex.get("name"), "type": ex.get("type"), "mark": mark,
                    "reason": ex.get("reason") if ex.get("honmei") == name else None,
                    "source": ex.get("source"),
                })
        odds = (experts.get("odds") or {}).get(name, {})
        horses.append({
            "horse_name": name,
            "entry": {k: _clean(v) for k, v in e.items()},
            "profile": rh.get("profile", {}),
            "races": rh.get("races", []),
            "training": rh.get("training", {}),
            "notes": rh.get("notes", []),
            "review": rv,
            "opinions": opinions,
            "expert_points": ex_pts.get(name, {}),
            "odds": odds,
            "scores": {
                "race_content": race_content_score(rh, _load_config(race_id).get("surface", "芝")),
                "training_grade": training_score(rh),
                "expert_consensus": expert_score(name, ex_pts),
                "review_grade": review_score(rv),
            },
        })

    return {
        "config": _load_config(race_id),
        "horses": horses,
        "experts": [{k: v for k, v in ex.items() if k != "marks"} | {"marks": ex.get("marks", {})} for ex in ex_list],
        "odds_fetched_at": experts.get("odds_fetched_at"),
        "weather": experts.get("weather", {}),
        "pace_forecast": experts.get("pace_forecast", {}),
        "trends": experts.get("trends", []),
        "track_bias": experts.get("track_bias"),
        "conclusion": research["conclusion"],
        "weights": research.get("weights") or {},
    }


# ── 資金配分プラン（総合レビューの見立てから）──

@router.get("/races/{race_id}/betplan")
def get_betplan(race_id: str, budget: int | None = None, exclude: str = "", paddock: str = "",
                mode: str = "auto", ana: float | None = None, min_er: float = 1.05):
    from backend.core.betplan import evaluate
    research = load_research(_race_dir(race_id))
    concl = research["conclusion"] or {}
    plan = concl.get("bet_plan")
    win_probs = concl.get("win_probs")
    if not plan or not win_probs:
        return {"available": False}

    entries = _load_csv(race_id, "entries.csv")
    no_by_name = {r["horse_name"]: int(r["gate_number"]) for _, r in entries.iterrows()} if not entries.empty else {}
    name_by_no = {v: k for k, v in no_by_name.items()}

    # 単勝オッズ: odds.csv（自動更新）を優先
    odds_df = _load_csv(race_id, "odds.csv")
    win_odds, fetched = {}, None
    if not odds_df.empty:
        for _, r in odds_df.iterrows():
            no = no_by_name.get(str(r["horse_name"]).strip())
            if no and pd.notna(r.get("win_odds")):
                win_odds[no] = float(r["win_odds"])
        fetched = str(odds_df.iloc[0].get("fetched_at", ""))

    probs = {no_by_name.get(k, k): v for k, v in win_probs.items()}
    # パドック評価（画面で入力）: 16:A,8:C → 良く見えた馬は勝率×1.2、悪く見えた馬は×0.8
    PADDOCK_MULT = {"A": 1.2, "C": 0.8}
    pad = {}
    for part in paddock.split(","):
        if ":" in part:
            k, v = part.split(":", 1)
            if k.strip().isdigit() and v.strip().upper() in PADDOCK_MULT:
                pad[int(k)] = v.strip().upper()
    probs0 = dict(probs)
    if pad:
        s0 = sum(probs.values())
        probs = {k: v * PADDOCK_MULT.get(pad.get(k, ""), 1.0) for k, v in probs.items()}
        s1 = sum(probs.values()) or 1
        probs = {k: v * s0 / s1 for k, v in probs.items()}
    # 見立てをオッズ（市場）と混ぜる。重みは結果の出たG1の実績から決める（scripts/calibrate_g1.py）
    from backend.core import g1_calib
    calib = g1_calib.load()
    calib_used = False
    if win_odds and calib.get("w_ai", 1) < 1:
        probs_raw = dict(probs)
        probs = g1_calib.mix(probs, win_odds, calib["w_ai"])
        probs0 = g1_calib.mix(probs0, win_odds, calib["w_ai"])
        calib_used = probs != probs_raw
    combo_odds, combo_fetched = {}, None
    co = os.path.join(_race_dir(race_id), "research", "combo_odds.json")
    if os.path.exists(co):
        with open(co, encoding="utf-8") as f:
            _co = json.load(f)
            combo_odds, combo_fetched = _co.get("odds", {}), _co.get("fetched_at")

    budget = max(1000, min(int(budget or plan.get("budget", 100000)), 10_000_000))
    ex = {t.strip() for t in exclude.split(",") if t.strip()}

    # 堅さ判定 → 買い方（堅め/標準）と穴の上限
    from backend.core.strategy import solidity, blend, solid_lines, apply_ana_cap
    cfg = _load_config(race_id)
    exp = research.get("experts") or {}
    track = (exp.get("weather") or {}).get("track_condition") or ""
    grades = {no_by_name.get(n): (r or {}).get("grade") for n, r in (research.get("reviews") or {}).items() if no_by_name.get(n)}
    sol = solidity(cfg, track, probs, win_odds, grades)
    mode_used = mode if mode in ("solid", "standard") else sol["recommended_mode"]
    ana_cap = float(ana) if ana is not None else sol["recommended_ana"]
    ana_cap = max(0.0, min(ana_cap, 0.5))
    plan_c = [l for l in plan.get("lines", []) if l.get("group") == "C"]
    if mode_used == "solid":
        # 堅いレースは市場の評価も半分信頼する（人気上位が実力どおり来やすい）
        probs_eval = blend(probs, win_odds, 0.5)
        lines = solid_lines(probs_eval, budget)
        lines = apply_ana_cap(lines, plan_c, ana_cap)
        eff = {"budget": budget, "lines": lines}
        groups = {"A": f"堅め：上位3頭（{'・'.join(str(h) for h in sorted(probs_eval, key=lambda h: -probs_eval[h])[:3])}）を軸にしたフォーメーション",
                  "C": plan.get("groups", {}).get("C", "穴：妙味のある人気薄")}
        if ana_cap <= 0:
            groups.pop("C")
        policy = "AIが「堅い」と判断したレース向けの買い方。見立てと人気（市場）を半々で信頼し、上位3頭の馬連ボックス・3連単（1・2着は上位3頭、3着は上位7頭）を中心にする。" if mode == "auto" else "堅めの買い方（上位3頭軸のフォーメーション）。"
        # 的中率・期待回収は他の買い方と同じ物差し（総合レビューの見立て）で出す
        res = evaluate(eff, probs, win_odds, budget, combo_odds, adaptive=False, exclude=ex, base_probs=probs0 if pad else None, min_er=min_er or None)
        probs_out = probs
    else:
        eff = dict(plan, lines=apply_ana_cap([dict(l) for l in plan.get("lines", [])], plan_c, ana_cap)) if ana is not None or mode == "auto" else plan
        groups, policy = plan.get("groups", {}), plan.get("policy", "")
        res = evaluate(eff, probs, win_odds, budget, combo_odds, exclude=ex, base_probs=probs0 if pad else None, min_er=min_er or None)
        probs_out = probs
    res.update({
        "available": True, "names": name_by_no, "odds_fetched_at": fetched,
        "win_probs": {str(k): v for k, v in probs_out.items()},
        "policy": policy, "groups": groups,
        "solidity": sol, "mode": mode_used, "mode_requested": mode, "ana_cap": ana_cap,
        "combo_odds_fetched_at": combo_fetched, "paddock": {str(k): v for k, v in pad.items()},
        "calibration": {"used": calib_used, "w_ai": calib.get("w_ai"), "races": calib.get("races", 0), "note": calib.get("note", "")},
    })
    try:
        mbp = os.path.join(_race_dir(race_id), "research", "my_bets.json")
        if os.path.exists(mbp):
            with open(mbp, encoding="utf-8") as f:
                res["my_bets"] = json.load(f)
    except Exception:
        pass
    return res


# ── 馬画像 API ──

_photo_cache: dict[str, list[str]] = {}

@router.get("/horses/{netkeiba_id}/photos")
def get_horse_photos(netkeiba_id: str):
    """netkeibaから馬の写真ID一覧を取得（キャッシュ付き）"""
    if not netkeiba_id or not netkeiba_id.isdigit():
        return {"photos": []}

    if netkeiba_id in _photo_cache:
        return {"photos": _photo_cache[netkeiba_id]}

    try:
        time.sleep(0.5)
        resp = http_requests.get(
            f"https://db.netkeiba.com/horse/{netkeiba_id}/",
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=15,
        )
        if resp.status_code != 200:
            return {"photos": []}

        photo_ids = re.findall(
            r'show_photo\.php\?horse_id=' + netkeiba_id + r'&no=(\d+)&tn=yes',
            resp.text,
        )
        # 重複除去して最大8枚
        seen = set()
        unique = []
        for pid in photo_ids:
            if pid not in seen:
                seen.add(pid)
                unique.append(pid)
        unique = unique[:8]

        _photo_cache[netkeiba_id] = unique
        return {"photos": unique}
    except Exception:
        return {"photos": []}


@router.get("/horses/{netkeiba_id}/photo/{photo_id}")
def proxy_horse_photo(netkeiba_id: str, photo_id: str):
    """netkeibaの馬画像をプロキシして返す"""
    if not netkeiba_id.isdigit() or not photo_id.isdigit():
        raise HTTPException(400, "Invalid ID")

    try:
        resp = http_requests.get(
            f"https://db.netkeiba.com/show_photo.php?horse_id={netkeiba_id}&no={photo_id}&tn=no&tmp=no",
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=15,
        )
        if resp.status_code != 200 or not resp.content:
            raise HTTPException(404, "Photo not found")

        return Response(
            content=resp.content,
            media_type=resp.headers.get("Content-Type", "image/jpeg"),
            headers={"Cache-Control": "public, max-age=86400"},
        )
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(502, "Failed to fetch photo")
