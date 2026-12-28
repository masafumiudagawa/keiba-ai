"""
汎用データ更新スケジューラ v2

全レースのデータを定期的に更新する。
  - 天気予報: Open-Meteo API（キー不要）
  - オッズ: netkeiba（地方/中央対応）
  - YouTube/ニュース: WebSearch（手動トリガー）

使い方:
  python scheduler_v2.py update          # 全レースのデータを1回更新
  python scheduler_v2.py update-odds     # オッズのみ更新
  python scheduler_v2.py update-weather  # 天気のみ更新
  python scheduler_v2.py loop            # 30分ごとに自動更新（Ctrl+Cで停止）
"""

import os, sys, json, time, logging
from datetime import datetime, timedelta
from datetime import timezone as _tz


def _now_jst():
    """Render(UTC)でも日本時間で記録する"""
    return datetime.now(_tz(timedelta(hours=9))).replace(tzinfo=None)

import requests
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

RACES_DIR = os.path.join(os.path.dirname(__file__), "data", "races")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
log = logging.getLogger(__name__)

# 競馬場の緯度経度
VENUE_COORDS = {
    "阪神": (34.8042, 135.3594),
    "東京": (35.6644, 139.4815),
    "中山": (35.7275, 139.9550),
    "京都": (34.9267, 135.7100),
    "中京": (35.1700, 137.0400),
    "小倉": (33.8800, 130.8400),
    "札幌": (43.0500, 141.4000),
    "函館": (41.8100, 140.7300),
    "新潟": (37.8700, 139.0200),
    "福島": (37.7500, 140.4600),
    "大井": (35.5878, 139.7413),
    "船橋": (35.6950, 139.9830),
    "園田": (34.7570, 135.4250),
    "水沢": (39.0800, 141.1500),
    "佐賀": (33.2574, 130.3032),
    "荒尾": (32.9800, 130.4300),
    "金沢": (36.5600, 136.6300),
    "笠松": (35.3700, 136.7800),
    "名古屋": (35.1700, 137.0400),
    "高知": (33.5600, 133.5500),
    "川崎": (35.5300, 139.7000),
    "浦和": (35.8700, 139.6600),
    "盛岡": (39.7000, 141.1500),
    "門別": (42.4500, 142.0000),
}


def get_all_races() -> list[dict]:
    """全レースのconfigを取得"""
    races = []
    if not os.path.isdir(RACES_DIR):
        return races
    for name in os.listdir(RACES_DIR):
        cfg_path = os.path.join(RACES_DIR, name, "config.json")
        if os.path.exists(cfg_path):
            with open(cfg_path, encoding="utf-8") as f:
                races.append(json.load(f))
    return races


def update_weather(race: dict):
    """天気予報を更新"""
    venue = race.get("venue", "")
    race_date = race.get("date", "")
    race_id = race.get("id", "")
    coords = VENUE_COORDS.get(venue)
    if not coords or not race_date:
        log.warning(f"  天気更新スキップ: {venue} の座標なし")
        return

    try:
        r = requests.get("https://api.open-meteo.com/v1/forecast", params={
            "latitude": coords[0], "longitude": coords[1],
            "daily": "weathercode,temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max,windspeed_10m_max",
            "timezone": "Asia/Tokyo",
            "start_date": race_date, "end_date": race_date,
        }, timeout=15)
        d = r.json().get("daily", {})

        code = d.get("weathercode", [0])[0]
        weather_map = {0: "快晴", 1: "晴れ", 2: "くもり", 3: "曇り", 51: "小雨", 53: "雨", 61: "小雨", 63: "雨", 65: "大雨", 80: "にわか雨", 95: "雷雨"}
        precip = d.get("precipitation_sum", [0])[0] or 0
        prob = d.get("precipitation_probability_max", [0])[0] or 0

        # 馬場予測: 降水量を最優先、確率は補助（降水量0なら確率が高くても良馬場）
        if precip >= 20: condition = "不良"
        elif precip >= 8: condition = "重"
        elif precip >= 3: condition = "稍重"
        elif precip >= 1 and prob >= 60: condition = "稍重"
        else: condition = "良"
        # 予報は当日の雨しか見ない。当日に雨がなければ、数日前の雨の残りまで調べた調査側の見立てを使う
        if precip < 3:
            try:
                with open(os.path.join(RACES_DIR, race_id, "research", "experts.json"), encoding="utf-8") as f:
                    t = (json.load(f).get("weather") or {}).get("track_condition")
                if t in ("良", "稍重", "重", "不良"):
                    condition = t
            except (OSError, ValueError):
                pass
        try:
            with open(os.path.join(RACES_DIR, race_id, "research", "track.json"), encoding="utf-8") as f:
                off = json.load(f)
            if off.get("race_date") == race_date and off.get("track"):
                condition = off["track"]   # 発表馬場を優先
        except (OSError, ValueError):
            pass

        weather = {
            "location": venue, "fetched_at": _now_jst().strftime("%Y-%m-%d %H:%M"),
            "race_date": race_date,
            "forecast": weather_map.get(code, f"code:{code}"),
            "temperature_high": d.get("temperature_2m_max", [None])[0],
            "temperature_low": d.get("temperature_2m_min", [None])[0],
            "precipitation_mm": precip,
            "precipitation_probability": prob,
            "wind_speed": d.get("windspeed_10m_max", [None])[0],
            "predicted_track_condition": condition,
        }
        pd.DataFrame([weather]).to_csv(
            os.path.join(RACES_DIR, race_id, "weather.csv"),
            index=False, encoding="utf-8-sig",
        )
        log.info(f"  天気更新: {venue} → {weather['forecast']} 馬場:{condition}")
    except Exception as e:
        log.error(f"  天気更新エラー: {e}")


def _nk_host(netkeiba_race_id: str) -> str:
    """race_id の5〜6桁目が場コード。01〜10 が中央、それ以外（大井 44 など）は地方のページにある"""
    code = str(netkeiba_race_id)[4:6]
    return "nar.netkeiba.com" if code.isdigit() and int(code) > 10 else "race.netkeiba.com"


def update_track_official(race: dict) -> str | None:
    """当日の発表馬場（出馬表の「馬場:良」など）を取り、weather.csv の predicted_track_condition と
    research/track.json に書く。天気予報からの推定より優先される。"""
    import re
    nk = race.get("netkeiba_race_id", "")
    rid = race.get("id", "")
    if not nk:
        return None
    page = f"https://{_nk_host(nk)}/race/shutuba.html?race_id={nk}"
    html = requests.get(page,
                        headers={"User-Agent": "Mozilla/5.0"}, timeout=20).content.decode("utf-8", "replace")
    d1 = re.search(r'<div class="RaceData01">(.*?)</div>', html, re.S)
    t = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", d1.group(1))) if d1 else ""
    tr = re.search(r"馬場:(\S+)", t)
    wt = re.search(r"天候:(\S+)", t)
    if not tr:
        return None
    rdir = os.path.join(RACES_DIR, rid)
    os.makedirs(os.path.join(rdir, "research"), exist_ok=True)
    rec = {"track": tr.group(1), "weather": wt.group(1) if wt else "", "fetched_at": _now_jst().strftime("%Y-%m-%d %H:%M"),
           "race_date": race.get("date", ""), "source": page}
    with open(os.path.join(rdir, "research", "track.json"), "w", encoding="utf-8") as f:
        json.dump(rec, f, ensure_ascii=False, indent=2)
    wpath = os.path.join(rdir, "weather.csv")
    try:
        df = pd.read_csv(wpath, encoding="utf-8-sig") if os.path.exists(wpath) else pd.DataFrame([{"location": race.get("venue", "")}])
        df.loc[df.index[-1], "predicted_track_condition"] = rec["track"]
        df.loc[df.index[-1], "official_track"] = rec["track"]
        df.loc[df.index[-1], "official_weather"] = rec["weather"]
        df.loc[df.index[-1], "fetched_at"] = rec["fetched_at"]
        df.to_csv(wpath, index=False, encoding="utf-8-sig")
    except Exception as e:
        log.error(f"  馬場書き込みエラー: {e}")
    log.info(f"  発表馬場: {rec['track']} / 天候 {rec['weather']}")
    return rec["track"]


def _generate_estimated_odds(race: dict):
    """予想印データ（news/youtube）から予想オッズを推定し、odds.csvに保存。
    JRA正式オッズが取得できるまでのフォールバック。"""
    race_id = race.get("id", "")
    race_dir = os.path.join(RACES_DIR, race_id)

    # 既にodds.csvがあり、推定ではない正式オッズがある場合はスキップ
    odds_path = os.path.join(race_dir, "odds.csv")
    if os.path.exists(odds_path):
        existing = pd.read_csv(odds_path, encoding="utf-8-sig")
        if not existing.empty and "estimated" not in existing.columns:
            return  # 正式オッズがあるのでスキップ

    # news.csv + youtube.csv から支持度スコアを算出
    news_path = os.path.join(race_dir, "news.csv")
    yt_path = os.path.join(race_dir, "youtube.csv")
    entries_path = os.path.join(race_dir, "entries.csv")

    if not os.path.exists(entries_path):
        return

    entries = pd.read_csv(entries_path, encoding="utf-8-sig").dropna(subset=["horse_name"])
    news = pd.read_csv(news_path, encoding="utf-8-sig") if os.path.exists(news_path) else pd.DataFrame()
    yt = pd.read_csv(yt_path, encoding="utf-8-sig") if os.path.exists(yt_path) else pd.DataFrame()

    odds_list = []
    for _, e in entries.iterrows():
        name = str(e.get("horse_name", "")).strip()
        gate = int(e.get("gate_number", 0) or 0)

        # 支持度 = 本命数*5 + 対抗数*3 + 言及率*10
        support = 1.0  # ベース
        if not news.empty and name in news["horse_name"].values:
            nr = news[news["horse_name"] == name].iloc[0]
            support += float(nr.get("honmei_count", 0) or 0) * 5
            support += float(nr.get("taikou_count", 0) or 0) * 3
            support += float(nr.get("mention_rate", 0) or 0) * 10
        if not yt.empty and name in yt["horse_name"].values:
            yr = yt[yt["horse_name"] == name].iloc[0]
            support += float(yr.get("honmei_count", 0) or 0) * 4
            support += float(yr.get("taikou_count", 0) or 0) * 2

        odds_list.append({"gate_number": gate, "horse_name": name, "support": support})

    if not odds_list:
        return

    # 支持度 → 推定オッズに変換（支持度高い = オッズ低い）
    total_support = sum(o["support"] for o in odds_list)
    for o in odds_list:
        prob = o["support"] / total_support
        o["win_odds"] = round(max(0.8 / max(prob, 0.01), 1.1), 1)
        del o["support"]

    # 人気順をオッズ昇順で付与
    odds_list.sort(key=lambda x: x["win_odds"])
    for i, o in enumerate(odds_list):
        o["popularity"] = i + 1
        o["fetched_at"] = _now_jst().strftime("%Y-%m-%d %H:%M")
        o["estimated"] = True  # 推定オッズであることを記録

    df = pd.DataFrame(odds_list)
    df.to_csv(odds_path, index=False, encoding="utf-8-sig")
    log.info(f"  予想オッズ生成: {len(odds_list)}馬（news/youtube印ベース）")


NAR_VENUE_CODE = {"大井": "44", "船橋": "43", "園田": "51", "水沢": "35", "佐賀": "55", "荒尾": "54", "金沢": "32", "笠松": "41", "名古屋": "42", "姫路": "50", "高知": "63", "川崎": "45", "浦和": "46", "盛岡": "27", "水沢": "28", "門別": "22"}
JRA_VENUE_CODE = {
    "札幌": "01", "函館": "02", "福島": "03", "新潟": "04", "東京": "05",
    "中山": "06", "中京": "07", "京都": "08", "阪神": "09", "小倉": "10",
}


def update_odds(race: dict):
    """中央/地方を自動判別してオッズを取得"""
    venue = race.get("venue", "")
    if venue in NAR_VENUE_CODE:
        update_odds_nar(race)
    elif venue in JRA_VENUE_CODE:
        update_odds_jra(race)
    else:
        log.info(f"  オッズ更新スキップ: {venue} は未対応")


def update_odds_jra(race: dict):
    """中央競馬のオッズをnetkeiba APIから取得"""
    race_id = race.get("id", "")
    venue = race.get("venue", "")
    netkeiba_race_id = race.get("netkeiba_race_id", "")

    if not netkeiba_race_id:
        # netkeiba_race_idが未設定 → 自動探索
        netkeiba_race_id = _find_jra_race_id(race)
        if not netkeiba_race_id:
            log.info(f"  JRAオッズ: netkeiba_race_idが見つかりません")
            return
        # 見つかったIDをconfigに保存
        _save_netkeiba_race_id(race_id, netkeiba_race_id)

    try:
        from bs4 import BeautifulSoup
        headers = {"User-Agent": "Mozilla/5.0"}

        # 1. 出馬表から馬番→馬名マッピングを取得
        time.sleep(1.0)
        shutuba_url = f"https://race.netkeiba.com/race/shutuba.html?race_id={netkeiba_race_id}"
        resp = requests.get(shutuba_url, headers=headers, timeout=15)
        resp.encoding = resp.apparent_encoding
        soup = BeautifulSoup(resp.text, "html.parser")

        num_to_name = {}
        order_names = []  # 枠順未確定時のフォールバック用
        for row in soup.select("tr.HorseList"):
            tds = row.select("td")
            if len(tds) < 4:
                continue
            umaban = tds[1].get_text(strip=True)
            horse_info = tds[3]
            name_tag = horse_info.select_one("a") or horse_info
            horse_name = name_tag.get_text(strip=True)
            if horse_name:
                order_names.append(horse_name)
                if umaban.isdigit():
                    num_to_name[umaban] = horse_name

        # 枠順未確定の場合、表示順で1-indexed
        if not num_to_name and order_names:
            for i, name in enumerate(order_names, 1):
                num_to_name[str(i)] = name

        if not num_to_name:
            log.warning("  出馬表の解析に失敗")
            return

        # 2. JRAオッズAPIからデータ取得
        time.sleep(1.0)
        odds_url = "https://race.netkeiba.com/api/api_get_jra_odds.html"
        resp = requests.get(odds_url, params={
            "race_id": netkeiba_race_id, "type": "1", "compress": "0", "action": "update",
        }, headers=headers, timeout=15)
        data = resp.json()

        odds_raw = data.get("data")
        if not odds_raw or not isinstance(odds_raw, dict):
            # フォールバック: 予想印データから予想オッズを生成
            _generate_estimated_odds(race)
            return

        odds_data = odds_raw.get("odds", {}).get("1", {})
        if not odds_data:
            log.info("  JRAオッズ: 単勝データなし")
            return

        odds_list = []
        for umaban, values in odds_data.items():
            # values = [オッズ, ?, 人気]
            horse_name = num_to_name.get(umaban.lstrip("0"), "")
            if not horse_name:
                horse_name = num_to_name.get(umaban, f"馬番{umaban}")
            try:
                win_odds = float(values[0])
                popularity = int(values[2])
            except (ValueError, IndexError):
                continue
            odds_list.append({
                "gate_number": int(umaban),
                "horse_name": horse_name,
                "win_odds": win_odds,
                "popularity": popularity,
                "fetched_at": _now_jst().strftime("%Y-%m-%d %H:%M"),
            })

        if odds_list:
            df = pd.DataFrame(odds_list).sort_values("gate_number")
            df.to_csv(os.path.join(RACES_DIR, race_id, "odds.csv"), index=False, encoding="utf-8-sig")
            log.info(f"  JRAオッズ更新: {len(odds_list)}馬")
            # 複勝・馬連・ワイド・3連複・3連単も保存（資金配分プランの実オッズ用）
            if os.path.isdir(os.path.join(RACES_DIR, race_id, "research")):
                _update_combo_odds_jra(race_id, netkeiba_race_id, odds_raw, headers)
        else:
            log.info("  JRAオッズデータなし")

    except Exception as e:
        log.error(f"  JRAオッズ更新エラー: {e}")


def _update_combo_odds_jra(race_id: str, netkeiba_race_id: str, win_data: dict, headers: dict):
    """research/combo_odds.json を最新の組み合わせオッズで更新する"""
    import json
    out = {}
    for k, v in (win_data.get("odds", {}).get("2", {}) or {}).items():
        try:
            out[f"複勝:{int(k)}"] = float(v[0])
        except (ValueError, IndexError):
            pass
    for t, bt, n in [(4, "馬連", 2), (5, "ワイド", 2), (7, "3連複", 3), (8, "3連単", 3)]:
        try:
            time.sleep(1.0)
            r = requests.get("https://race.netkeiba.com/api/api_get_jra_odds.html",
                             params={"race_id": netkeiba_race_id, "type": str(t), "action": "update"},
                             headers=headers, timeout=20)
            d = (r.json().get("data") or {}).get("odds", {}).get(str(t), {})
        except Exception as e:
            log.warning(f"  組み合わせオッズ取得失敗 type={t}: {e}")
            continue
        for k, v in d.items():
            nums = [int(k[i:i + 2]) for i in range(0, 2 * n, 2)]
            if bt != "3連単":
                nums = sorted(nums)
            try:
                out[f"{bt}:{'-'.join(map(str, nums))}"] = float(v[0])
            except (ValueError, IndexError):
                pass
    if out:
        path = os.path.join(RACES_DIR, race_id, "research", "combo_odds.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"fetched_at": win_data.get("official_datetime") or _now_jst().strftime("%Y-%m-%d %H:%M:%S"),
                       "source": "netkeiba api_get_jra_odds", "odds": out}, f, ensure_ascii=False)
        log.info(f"  組み合わせオッズ更新: {len(out)}件")


def _find_jra_race_id(race: dict) -> str:
    """netkeibaからレースIDを自動探索（トップページ + レース一覧の両方を試行）"""
    race_date = race.get("date", "").replace("-", "")
    venue = race.get("venue", "")
    venue_code = JRA_VENUE_CODE.get(venue, "")

    if not race_date or not venue_code:
        return ""

    import re
    headers = {"User-Agent": "Mozilla/5.0"}
    pattern = rf"({race_date[:4]}{venue_code}\d{{6}})"

    try:
        # 1. トップページから探す（未来のレースも含まれる）
        resp = requests.get("https://race.netkeiba.com/top/", headers=headers, timeout=15)
        matches = re.findall(pattern, resp.text)
        if matches:
            candidates = sorted(set(matches))
            return candidates[-1]

        # 2. レース一覧ページから探す
        time.sleep(0.5)
        resp = requests.get(f"https://db.netkeiba.com/race/list/{race_date}/",
                            headers=headers, timeout=15)
        resp.encoding = resp.apparent_encoding
        matches = re.findall(rf"race/{pattern}", resp.text)
        if matches:
            candidates = sorted(set(matches))
            return candidates[-1]

        return ""

    except Exception as e:
        log.error(f"  レースID探索エラー: {e}")
        return ""


def _save_netkeiba_race_id(race_id: str, netkeiba_race_id: str):
    """config.jsonにnetkeiba_race_idを保存"""
    config_path = os.path.join(RACES_DIR, race_id, "config.json")
    if os.path.exists(config_path):
        with open(config_path, encoding="utf-8") as f:
            config = json.load(f)
        config["netkeiba_race_id"] = netkeiba_race_id
        with open(config_path, "w", encoding="utf-8") as f:
            json.dump(config, f, ensure_ascii=False, indent=2)
        log.info(f"  netkeiba_race_id保存: {netkeiba_race_id}")


def update_horse_weights(race: dict) -> bool:
    """当日の馬体重（発走約70分前に発表）を出馬表から取得し、
    research/weights.json と entries.csv の horse_weight に書き込む。全頭そろったら True。"""
    import re
    race_id = race.get("id", "")
    nk = race.get("netkeiba_race_id", "")
    if not nk:
        return False
    rdir = os.path.join(RACES_DIR, race_id)
    out = os.path.join(rdir, "research", "weights.json")
    try:
        if os.path.exists(out):
            with open(out, encoding="utf-8") as f:
                if json.load(f).get("complete"):
                    return True
        html = requests.get(f"https://{_nk_host(nk)}/race/shutuba.html?race_id={nk}",
                            headers={"User-Agent": "Mozilla/5.0"}, timeout=20).content.decode("utf-8", "replace")
        rows = re.findall(r'<tr class="[^"]*HorseList.*?</tr>', html, re.S)
        res = {}
        for r in rows:
            um = re.search(r'<td class="Umaban\d*[^"]*"[^>]*>\s*(\d+)', r)
            nm = re.search(r'title="([^"]+)"', r)
            w = re.search(r'<td class="Weight">\s*(\d{3})\s*(?:<small>\(([^)]*)\)</small>)?', r)
            if um and w:
                diff_s = (w.group(2) or "").strip()
                try:
                    diff = int(diff_s.replace("+", ""))
                except ValueError:
                    diff = None
                res[um.group(1)] = {"name": nm.group(1) if nm else "", "weight": int(w.group(1)), "diff": diff, "diff_text": diff_s}
        if not res:
            return False
        complete = len(res) >= max(len(rows) - 2, 1)  # 取消があっても全頭扱い
        # 馬番 → 出馬表の馬名（entries.csv の馬名で正規化）
        ent = os.path.join(rdir, "entries.csv")
        by_name = {}
        if os.path.exists(ent):
            import pandas as pd
            df = pd.read_csv(ent, encoding="utf-8-sig")
            for i, row in df.iterrows():
                v = res.get(str(int(row["gate_number"])))
                if v:
                    df.at[i, "horse_weight"] = v["weight"]
                    by_name[str(row["horse_name"])] = v
            df.to_csv(ent, index=False, encoding="utf-8-sig")
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "w", encoding="utf-8") as f:
            json.dump({"fetched_at": _now_jst().strftime("%Y-%m-%d %H:%M"), "complete": complete,
                       "by_number": res, "by_name": by_name}, f, ensure_ascii=False, indent=2)
        log.info(f"  馬体重更新: {len(res)}頭 (complete={complete})")
        return complete
    except Exception as e:
        log.error(f"  馬体重取得エラー: {e}")
        return False


def update_odds_nar(race: dict):
    """地方競馬のオッズをnetkeibaから取得"""
    race_id = race.get("id", "")
    race_date = race.get("date", "").replace("-", "")
    venue_code = NAR_VENUE_CODE.get(race.get("venue", ""), "")
    if not venue_code:
        return

    # config.jsonにnetkeiba_race_idが設定済みならそれを優先（レース番号が11以外の場合に必要）
    netkeiba_race_id = race.get("netkeiba_race_id", "")
    if not netkeiba_race_id:
        netkeiba_race_id = f"{race_date[:4]}{venue_code}{race_date[4:]}11"
    url = f"https://nar.netkeiba.com/odds/index.html?race_id={netkeiba_race_id}&type=b1"

    try:
        from bs4 import BeautifulSoup
        time.sleep(1.5)
        headers = {"User-Agent": "Mozilla/5.0"}
        resp = requests.get(url, headers=headers, timeout=30)
        if resp.status_code != 200:
            log.warning(f"  オッズ取得失敗: HTTP {resp.status_code}")
            return

        soup = BeautifulSoup(resp.text, "html.parser")

        # 単勝テーブルを取得（最初のRaceOdds_HorseList_Table）
        table = soup.select_one("table.RaceOdds_HorseList_Table")
        if not table:
            # フォールバック: 旧セレクタ
            rows = soup.select("tr.OddsTableBody, tr[class*='HorseList']")
        else:
            rows = table.select("tr")[1:]  # ヘッダー行をスキップ

        if not rows:
            log.warning("  オッズテーブルが見つかりません")
            return

        odds_list = []
        for row in rows:
            cols = row.select("td")
            if len(cols) < 6:
                continue
            # 列構成: [枠, 馬番, 印, 選択, 馬名, オッズ]
            umaban = cols[1].get_text(strip=True)
            name_td = cols[4]
            name_link = name_td.select_one("a")
            horse_name = name_link.get_text(strip=True) if name_link else name_td.get_text(strip=True)
            odds_text = cols[5].get_text(strip=True).replace(",", "")
            if not horse_name or not odds_text:
                continue
            try:
                odds_val = float(odds_text)
            except ValueError:
                continue
            odds_list.append({
                "gate_number": int(umaban) if umaban.isdigit() else 0,
                "horse_name": horse_name,
                "win_odds": odds_val,
                "popularity": 0,  # 人気順位は後でソートして付与
                "fetched_at": _now_jst().strftime("%Y-%m-%d %H:%M"),
            })

        # 人気順位をオッズ昇順で付与
        odds_list.sort(key=lambda x: x["win_odds"])
        for i, item in enumerate(odds_list):
            item["popularity"] = i + 1

        if odds_list:
            df = pd.DataFrame(odds_list)
            df.to_csv(os.path.join(RACES_DIR, race_id, "odds.csv"), index=False, encoding="utf-8-sig")
            log.info(f"  オッズ更新: {len(odds_list)}馬")
            # 複勝・馬連・ワイド・3連複・3連単も保存（資金配分プランの実オッズ用）
            if os.path.isdir(os.path.join(RACES_DIR, race_id, "research")):
                _update_combo_odds_nar(race, netkeiba_race_id, resp.text, [o["gate_number"] for o in odds_list[:4]])
        else:
            log.info("  オッズデータなし（発売前？）")

    except Exception as e:
        log.error(f"  オッズ更新エラー: {e}")


def _update_combo_odds_nar(race: dict, netkeiba_race_id: str, b1_html: str, axes: list[int]):
    """地方の組み合わせオッズを research/combo_odds.json に書く。
    地方は API がなく、3連系は軸1頭ごとに1ページなので、人気上位4頭を含む組み合わせだけ取る。
    ページ数を抑えるため、前日までは30分、当日は15分空ける。取れなかった券種は前回の値を残す。"""
    import re
    path = os.path.join(RACES_DIR, race.get("id", ""), "research", "combo_odds.json")
    now = _now_jst()
    out = {}
    try:
        with open(path, encoding="utf-8") as f:
            old = json.load(f)
        out = old.get("odds", {})
        wait = 15 if race.get("date") == now.strftime("%Y-%m-%d") else 30
        age = (now.replace(tzinfo=None) - datetime.strptime(old["fetched_at"][:16], "%Y-%m-%d %H:%M")).total_seconds() / 60
        if 0 <= age < wait - 1:
            return
    except (OSError, ValueError, KeyError):
        pass

    new = {}
    # 複勝: 単勝と同じページの2つ目の表（1.1 - 1.3 の低い方を使う。中央と同じ扱い）
    tables = re.findall(r'<table[^>]*RaceOdds_HorseList_Table.*?</table>', b1_html, re.S)
    if len(tables) > 1:
        for tr in re.findall(r"<tr.*?</tr>", tables[1], re.S):
            td = [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", x)).strip() for x in re.findall(r"<td.*?</td>", tr, re.S)]
            m = re.match(r"([\d,.]+) ?-", td[5]) if len(td) > 5 else None
            if m and td[1].isdigit():
                new[f"複勝:{int(td[1])}"] = float(m.group(1).replace(",", ""))
    pages = [("b4", "馬連", ""), ("b5", "ワイド", "")]
    pages += [("b7", "3連複", f"&jiku={a}") for a in axes] + [("b8", "3連単", f"&jiku={a}") for a in axes]
    for t, bt, extra in pages:
        try:
            time.sleep(1.2)
            r = requests.get(f"https://nar.netkeiba.com/odds/index.html?race_id={netkeiba_race_id}&type={t}{extra}",
                             headers={"User-Agent": "Mozilla/5.0"}, timeout=20)
            if r.status_code != 200:
                log.warning(f"  組み合わせオッズ取得失敗 {bt}: HTTP {r.status_code}")
                break
            h = r.content.decode("utf-8", "replace")
        except requests.RequestException as e:
            log.warning(f"  組み合わせオッズ取得失敗 {bt}: {e}")
            break
        for nums, od in re.findall(rf'<td[^>]*id="chk_[^"]*?_{t}_c\d+_([\d_]+)"[^>]*>\s*([\d,.]+)', h):
            v = float(od.replace(",", ""))
            if v > 0:   # 0.0 は票が入っていない組み合わせ
                ns = [int(x) for x in nums.split("_")]
                new[f"{bt}:{'-'.join(map(str, ns if bt == '3連単' else sorted(ns)))}"] = v
    if new:
        out.update(new)
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"fetched_at": now.strftime("%Y-%m-%d %H:%M:%S"), "source": "nar.netkeiba.com odds", "odds": out},
                      f, ensure_ascii=False)
        log.info(f"  組み合わせオッズ更新（地方）: {len(new)}件")


def update_horse_ids(race: dict):
    """netkeiba_idが未設定の馬のIDをnetkeibaから取得してextended_data.csvを更新"""
    race_id = race.get("id", "")
    venue = race.get("venue", "")
    ext_path = os.path.join(RACES_DIR, race_id, "extended_data.csv")

    if not os.path.exists(ext_path):
        return

    ext = pd.read_csv(ext_path, encoding="utf-8-sig")
    if "netkeiba_id" not in ext.columns:
        ext["netkeiba_id"] = ""

    ext["netkeiba_id"] = ext["netkeiba_id"].astype(str)
    # 未設定の馬があるか確認
    missing = ext["netkeiba_id"].isin(["", "nan", "None", "nan"])
    if not missing.any():
        return

    try:
        import re
        from bs4 import BeautifulSoup
        headers = {"User-Agent": "Mozilla/5.0"}

        # NARの場合: 出馬表から取得
        if venue in NAR_VENUE_CODE:
            race_date = race.get("date", "").replace("-", "")
            nar_code = NAR_VENUE_CODE[venue]
            nar_race_id = f"{race_date[:4]}{nar_code}{race_date[4:]}11"
            url = f"https://nar.netkeiba.com/race/shutuba.html?race_id={nar_race_id}"
        elif venue in JRA_VENUE_CODE:
            nk_race_id = race.get("netkeiba_race_id", "")
            if not nk_race_id:
                return
            url = f"https://race.netkeiba.com/race/shutuba.html?race_id={nk_race_id}"
        else:
            return

        time.sleep(1.0)
        resp = requests.get(url, headers=headers, timeout=15)
        resp.encoding = resp.apparent_encoding
        soup = BeautifulSoup(resp.text, "html.parser")

        name_to_id = {}
        for row in soup.select("tr.HorseList"):
            for a in row.select("a"):
                href = a.get("href", "")
                m = re.search(r"/horse/(\d+)", href)
                if m:
                    name = a.get_text(strip=True)
                    if name:
                        name_to_id[name] = m.group(1)

        if not name_to_id:
            return

        updated = 0
        for idx, row in ext.iterrows():
            hname = row["horse_name"]
            if missing.iloc[idx] and hname in name_to_id:
                ext.at[idx, "netkeiba_id"] = name_to_id[hname]
                updated += 1

        if updated > 0:
            ext.to_csv(ext_path, index=False, encoding="utf-8-sig")
            log.info(f"  netkeiba_id更新: {updated}馬")

    except Exception as e:
        log.error(f"  netkeiba_id取得エラー: {e}")


def update_all():
    """全レースのデータを更新"""
    races = get_all_races()
    log.info(f"=== データ更新開始: {len(races)}レース ===")

    for race in races:
        race_date_str = race.get("date", "")
        if race_date_str:
            try:
                race_date = datetime.strptime(race_date_str, "%Y-%m-%d")
                if race_date.date() < _now_jst().date():
                    log.info(f"[{race['name']}] 過去のレースのためスキップ")
                    continue
            except ValueError:
                pass

        log.info(f"\n[{race.get('name', '')}] ({race.get('venue', '')} {race.get('date', '')})")
        update_horse_ids(race)
        update_weather(race)
        update_odds(race)

    # Renderのスリープ防止（無料プランは15分放置でスリープ）
    try:
        r = requests.get("https://keiba-ai-0tll.onrender.com/api/health", timeout=15)
        log.info(f"  Render keep-alive: {r.status_code}")
    except Exception:
        pass

    log.info("\n=== データ更新完了 ===")


def loop(interval_min: int = 30):
    """定期実行ループ"""
    log.info(f"定期更新ループ開始（{interval_min}分間隔）")
    while True:
        update_all()
        log.info(f"次回更新: {interval_min}分後")
        time.sleep(interval_min * 60)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "update"
    if cmd == "update":
        update_all()
    elif cmd == "update-weather":
        for r in get_all_races():
            update_weather(r)
    elif cmd == "update-odds":
        for r in get_all_races():
            update_odds(r)
    elif cmd == "loop":
        interval = int(sys.argv[2]) if len(sys.argv) > 2 else 30
        loop(interval)
    else:
        print(__doc__)
