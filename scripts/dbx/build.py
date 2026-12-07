"""全レース結果（r*.jsonl）から、各出走馬の「その時点で分かっていた情報」だけで特徴量を作る。
出力: feats.parquet（1行 = 1頭×1レース）
- スピード指数: 走破タイムを コース・距離の基準タイムと、その日の馬場の速さ（日別補正）で補正
- 上がり・位置取り・着差・クラス・騎手/調教師の直近1年成績・コース適性・間隔・体重 など
"""
import glob
import json
import math
import re
import sys
from collections import defaultdict

import numpy as np
import pandas as pd

files = sys.argv[1:] or sorted(glob.glob("r*.jsonl"))
races = []
seen = set()
for f in files:
    for line in open(f, encoding="utf-8"):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if r["rid"] in seen or r.get("surface") not in ("芝", "ダ") or not r.get("rows"):
            continue
        seen.add(r["rid"])
        rows, nos = [], set()
        for x in r["rows"]:
            if x.get("jid") and x.get("kg") and 45 <= x["kg"] <= 65 and x.get("no") and x["no"] not in nos:
                nos.add(x["no"]); rows.append(x)
        r["rows"] = rows
        if len(rows) >= 5:
            races.append(r)
races.sort(key=lambda r: (r["date"], r["rid"]))
print("races", len(races), races[0]["date"], races[-1]["date"], flush=True)


def level(r):
    g = r.get("grade")
    if g == 1: return 7.0
    if g == 2: return 6.0
    if g == 3: return 5.0
    if g == 15: return 4.5
    t = r.get("d2", "") + " " + r.get("name", "")
    if "新馬" in t or "未勝利" in t: return 0.0
    if "1勝" in t or "500万" in t: return 1.0
    if "2勝" in t or "1000万" in t: return 2.0
    if "3勝" in t or "1600万" in t: return 3.0
    if "オープン" in t or "OP" in t: return 4.0
    return 2.0


TRACK = {"良": 0, "稍": 1, "稍重": 1, "重": 2, "不良": 3, "不": 3}
for r in races:
    r["venue"] = r["rid"][4:6]
    r["level"] = level(r)
    r["trk"] = TRACK.get(r.get("track", ""), 0)
    r["handicap"] = 1 if "ハンデ" in r.get("d2", "") else 0
    r["field"] = sum(1 for x in r["rows"] if x.get("rank"))
    r["age_cls"] = 2 if "２歳" in r.get("d2", "") else (3 if "３歳" in r.get("d2", "") and "以上" not in r.get("d2", "") else 4)

# ── 基準タイム（コース・距離ごと）とクラス補正、日別の馬場補正 ──
key = lambda r: (r["venue"], r["surface"], r["dist"])
grp = defaultdict(list)
for r in races:
    t = sorted(x["time"] for x in r["rows"] if x.get("time") and x.get("rank"))
    if len(t) >= 5:
        r["med"] = t[len(t) // 2]
        r["wtime"] = t[0]
        grp[key(r)].append(r["med"])
par = {k: float(np.median(v)) for k, v in grp.items() if len(v) >= 3}
# クラス補正（基準からの比率の平均を級ごとに）
cls_off = defaultdict(list)
for r in races:
    if "med" in r and key(r) in par:
        cls_off[(r["surface"], r["level"])].append(r["med"] / par[key(r)] - 1)
cls_off = {k: float(np.mean(v)) for k, v in cls_off.items()}
# 日別補正: 同じ日・同じ競馬場・同じ馬場種別のレースの（クラス補正後）ずれの平均
day = defaultdict(list)
for r in races:
    if "med" in r and key(r) in par:
        r["res"] = r["med"] / par[key(r)] - 1 - cls_off.get((r["surface"], r["level"]), 0)
        day[(r["date"], r["venue"], r["surface"])].append(r["res"])
dv = {k: float(np.mean(v)) for k, v in day.items()}
# 上がり3Fの基準
l3 = defaultdict(list)
for r in races:
    v = [x["l3f"] for x in r["rows"] if x.get("l3f") and x.get("rank")]
    if v:
        r["l3med"] = float(np.median(v))

# ── 1頭ずつ時系列で履歴を積み上げ、出走前の情報だけで特徴量を作る ──
H = defaultdict(list)          # 馬 → 過去走
SIRE = {}


from datetime import date as _date
from collections import deque


def dnum(s):
    return _date(int(s[:4]), int(s[5:7]), int(s[8:10])).toordinal()


def days(a, b):
    return dnum(a) - dnum(b)


class Roll:
    """直近 horizon 日の 勝ち・3着内・出走数（日付は増える一方なので左から捨てる）"""
    __slots__ = ("q", "w", "t", "h")

    def __init__(self, h=365):
        self.q, self.w, self.t, self.h = deque(), 0, 0, h

    def add(self, d, win, top3):
        self.q.append((d, win, top3)); self.w += win; self.t += top3

    def get(self, d):
        while self.q and d - self.q[0][0] > self.h:
            _, w, t = self.q.popleft(); self.w -= w; self.t -= t
        return self.w, self.t, len(self.q)


JK = defaultdict(Roll)
TR = defaultdict(Roll)
JKC = defaultdict(lambda: Roll(730))


def rate(roll, date, a=20, prior=0.07, idx=1):
    w, t, n = roll.get(dnum(date))
    return ((w if idx == 1 else t) + a * prior) / (n + a), n


DAYB = defaultdict(list)   # (日付, 競馬場, 芝ダ) → その日の先に終わったレースの3着内馬の (位置, 馬番比)
out = []
for k, r in enumerate(races):
    date = r["date"]
    rows = [x for x in r["rows"] if x.get("odds") and x.get("no")]
    if len(rows) < 5:
        continue
    inv = sum(1 / x["odds"] for x in rows)
    fuku = {sel[0]: p for sel, p in (r.get("pays") or {}).get("複勝", [])}
    tan = {sel[0]: p for sel, p in (r.get("pays") or {}).get("単勝", [])}
    feats = []
    for x in rows:
        h = H[x["hid"]]
        f = {"rid": r["rid"], "date": date, "no": x["no"], "hid": x["hid"], "name": x["name"],
             "win": 1 if x.get("rank") == 1 else 0, "top3": 1 if x.get("rank") and x["rank"] <= 3 else 0,
             "rank": x.get("rank"), "odds": x["odds"], "fuku": fuku.get(x["no"], 0), "tan": tan.get(x["no"], 0), "pop": x.get("pop"), "mkt": (1 / x["odds"]) / inv,
             "venue": int(r["venue"]), "surf": 1 if r["surface"] == "芝" else 0, "dist": r["dist"], "trk": r["trk"],
             "level": r["level"], "grade": r.get("grade") or 0, "handicap": r["handicap"], "field": len(rows), "age_cls": r["age_cls"],
             "waku": x.get("waku"), "no_rel": x["no"] / len(rows), "age": x.get("age"), "sex": {"牡": 0, "牝": 1, "セ": 2}.get(x.get("sex"), 0),
             "kg": x.get("kg"), "bw": x.get("bw"), "bwd": x.get("bwd")}
        f["n_runs"] = len(h)
        db = DAYB[(date, r["venue"], r["surface"])]
        f["day_n"] = len(db)
        f["day_front"] = float(np.mean([a for a, b in db if a is not None])) if any(a is not None for a, b in db) else None
        f["day_inner"] = float(np.mean([b for a, b in db])) if db else None
        if h:
            last = h[-1]
            f["days"] = days(date, last["date"])
            figs = [p["fig"] for p in h if p["fig"] is not None]
            f["fig_last"] = last["fig"]
            f["fig_mean3"] = float(np.mean(figs[-3:])) if figs else None
            f["fig_best5"] = max(figs[-5:]) if figs else None
            f["fig_max"] = max(figs) if figs else None
            ss = [p["fig"] for p in h if p["fig"] is not None and p["surf"] == r["surface"]]
            f["fig_surf_best"] = max(ss[-6:]) if ss else None
            sd = [p["fig"] for p in h if p["fig"] is not None and p["surf"] == r["surface"] and abs(p["dist"] - r["dist"]) <= 200]
            f["fig_dist_best"] = max(sd) if sd else None
            f["n_dist"] = len(sd)
            sv = [p for p in h if p["venue"] == r["venue"] and p["surf"] == r["surface"]]
            f["venue_top3"] = sum(1 for p in sv if p["rank"] and p["rank"] <= 3) / len(sv) if sv else None
            f["tdiff_last"] = last["tdiff"]
            f["tdiff_mean3"] = float(np.nanmean([p["tdiff"] if p["tdiff"] is not None else np.nan for p in h[-3:]]))
            f["rank_last"] = last["rank"]
            f["rankr_mean3"] = float(np.nanmean([p["rank"] / p["field"] if p["rank"] else 1.0 for p in h[-3:]]))
            f["pop_last"] = last["pop"]
            f["lodds_last"] = math.log(last["odds"]) if last["odds"] else None
            f["l3_mean3"] = float(np.nanmean([p["l3rel"] if p["l3rel"] is not None else np.nan for p in h[-3:]]))
            f["l3_best"] = min([p["l3rel"] for p in h[-5:] if p["l3rel"] is not None], default=None)
            f["pos_mean3"] = float(np.nanmean([p["pos"] if p["pos"] is not None else np.nan for p in h[-3:]]))
            f["pos_last"] = last["pos"]
            f["lvl_diff"] = r["level"] - last["level"]
            f["lvl_max_diff"] = r["level"] - max(p["level"] for p in h)
            f["win_lvl"] = max([p["level"] for p in h if p["rank"] == 1], default=-1) - r["level"]
            f["surf_change"] = 1 if last["surf"] != r["surface"] else 0
            f["dist_change"] = r["dist"] - last["dist"]
            f["jk_change"] = 1 if last["jid"] != x.get("jid") else 0
            f["wins"] = sum(1 for p in h if p["rank"] == 1)
            f["top3r"] = sum(1 for p in h if p["rank"] and p["rank"] <= 3) / len(h)
            fp_fast = [p["fig"] for p in h if p["fig"] is not None and p["rpace"] is not None and p["rpace"] < -1.0]
            fp_slow = [p["fig"] for p in h if p["fig"] is not None and p["rpace"] is not None and p["rpace"] > 0.5]
            f["fig_fastpace"] = max(fp_fast[-5:]) if fp_fast else None
            f["fig_slowpace"] = max(fp_slow[-5:]) if fp_slow else None
            f["l3rank_mean3"] = float(np.nanmean([p["l3rank"] if p["l3rank"] is not None else np.nan for p in h[-3:]]))
            f["gain_mean3"] = float(np.nanmean([(p["pos"] - p["pos4"]) if p["pos"] is not None and p["pos4"] is not None else np.nan for p in h[-3:]]))
            f["fig_trend"] = (figs[-1] - float(np.mean(figs[-4:-1]))) if len(figs) >= 4 else None
            f["jk_up"] = None
            f["trk_fig"] = max([p["fig"] for p in h if p["fig"] is not None and p["trk"] >= 2], default=None) if r["trk"] >= 2 else None
        jr, jn = rate(JK[x.get("jid")], date)
        j3, _ = rate(JK[x.get("jid")], date, prior=0.21, idx=3)
        tr_, tn = rate(TR[x.get("tid")], date)
        t3, _ = rate(TR[x.get("tid")], date, prior=0.21, idx=3)
        jc, _ = rate(JKC[(x.get("jid"), r["venue"], r["surface"])], date, a=30)
        if h:
            lj, _ = rate(JK[h[-1]["jid"]], date)
            f["jk_up"] = jr - lj
        f.update({"jk_win": jr, "jk_top3": j3, "jk_n": jn, "tr_win": tr_, "tr_top3": t3, "tr_n": tn, "jk_course": jc})
        feats.append(f)
    # レース内の相対値（同じレースの他馬と比べて）
    df = pd.DataFrame(feats)
    for c in ["fig_fastpace", "fig_slowpace", "l3rank_mean3", "fig_last", "fig_mean3", "fig_best5", "fig_max", "fig_surf_best", "fig_dist_best", "l3_mean3", "pos_mean3", "jk_win", "tr_win", "kg", "tdiff_mean3"]:
        if c in df and df[c].notna().sum() >= 2:
            v = df[c].astype(float)
            df[c + "_z"] = (v - v.mean()) / (v.std() + 1e-6)
            df[c + "_rk"] = v.rank(ascending=(c in ("l3_mean3", "pos_mean3", "tdiff_mean3")), method="average") / len(df)
    if "pos_mean3" in df:
        df["n_front"] = int((df["pos_mean3"] < 0.25).sum())
        if df["day_front"].notna().any():
            df["bias_style"] = (0.5 - df["pos_mean3"]) * (0.5 - df["day_front"])   # 先行馬×前残り の日はプラス
    if df["day_inner"].notna().any():
        df["bias_gate"] = (0.5 - df["no_rel"]) * (0.5 - df["day_inner"])            # 内枠×内有利 の日はプラス
    out.append(df)
    # ── このレースの結果を履歴に積む ──
    fld = max(r["field"], 1)
    for x in r["rows"]:
        if x.get("rank") and x["rank"] <= 3:
            ps = x.get("pass") or []
            DAYB[(date, r["venue"], r["surface"])].append(((ps[0] / fld) if ps else None, x["no"] / fld))
    wt = r.get("wtime")
    laps = r.get("laps") or []
    rpace = (sum(laps[:3]) - sum(laps[-3:])) if len(laps) >= 6 else None   # マイナス = 前半が速い
    l3s = sorted(x["l3f"] for x in r["rows"] if x.get("l3f") and x.get("rank"))
    for x in r["rows"]:
        if not x.get("hid"):
            continue
        fig = None
        if x.get("time") and key(r) in par and x.get("rank"):
            fig = -((x["time"] / par[key(r)] - 1) - dv.get((date, r["venue"], r["surface"]), 0)) * 1000
        ps = x.get("pass") or []
        H[x["hid"]].append({"date": date, "fig": fig, "rank": x.get("rank"), "field": max(r["field"], 1), "venue": r["venue"],
                            "surf": r["surface"], "dist": r["dist"], "level": r["level"], "trk": r["trk"], "pop": x.get("pop"), "odds": x.get("odds"),
                            "tdiff": (x["time"] - wt) if (x.get("time") and wt) else None,
                            "l3rel": (x["l3f"] - r["l3med"]) if (x.get("l3f") and r.get("l3med")) else None,
                            "pos": (ps[0] / max(r["field"], 1)) if ps else None, "pos4": (ps[-1] / max(r["field"], 1)) if ps else None,
                            "jid": x.get("jid"), "rpace": rpace,
                            "l3rank": (l3s.index(x["l3f"]) + 1) / max(len(l3s), 1) if (x.get("l3f") and x["l3f"] in l3s) else None})
        if x.get("rank"):
            win, top3 = int(x["rank"] == 1), int(x["rank"] <= 3)
            dn = dnum(date)
            JK[x.get("jid")].add(dn, win, top3)
            TR[x.get("tid")].add(dn, win, top3)
            JKC[(x.get("jid"), r["venue"], r["surface"])].add(dn, win, top3)
    if k % 2000 == 0:
        print("built", k, date, flush=True)

all_df = pd.concat(out, ignore_index=True)
all_df.to_pickle("feats.pkl")
print("rows", len(all_df), "races", all_df.rid.nunique(), flush=True)
