"""調査ファイル（research/*.json・data/win5/*.json）の文章を、読む人向けに整える。

- 内部用の書き込みを消す: (config gate_bias -1) / netkeiba表記 / (本文未読) / (ラップ詳細は掲載なし) など
- 成績の「4-3-0-3」を「1着4回・2着3回・3着0回・着外3回」に書き換える
- 文中の通過順「2-3-3-3」を「2→3→3→3番手」に書き換える
- 何度実行しても同じ結果になる（書き換え済みの所は触らない）

使い方: python scripts/tidy_research.py <race_id> [<race_id> ...]   または  --win5 2026-12-06
"""
from __future__ import annotations

import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SKIP_KEYS = {"sources", "source", "url", "race_id", "odds_source", "netkeiba_race_id", "id", "passing"}
# 通過順しか入らない欄（4つの数字は必ず通過順）
PASSING_KEYS = {"pace_detail", "content_comment"}

JARGON = [
    (r"\s*[\(（]config[^)）]*[\)）]", ""),
    (r"config\.json\s*の?\s*", ""),
    (r"gate_bias\s*[+-]?\d+", ""),
    (r"netkeiba表記\s*(\d{2}\.\d)-(\d{2}\.\d)", r"前半3F\1-後半3F\2"),
    (r"netkeiba表記\s*", ""),
    (r"[。、]?\s*本文は[^)）。]*?未読", ""),
    (r"[、]?\s*本文未取得", ""),
    (r"[、]?\s*本文は未取得", ""),
    (r"は未取得", "は不明"),
    (r"未取得", "不明"),
    (r"\s*[\(（](本文未読|本文未取得)[\)）]", ""),
    (r"[、。]?\s*(本文未読|本文未取得)", ""),
    (r"\s*[\(（]ラップ(詳細)?は?(掲載なし|非掲載)[\)）]", ""),
    (r"[、。]?\s*ラップ(詳細)?は?(掲載なし|非掲載)", ""),
    (r"[\(（]自前集計[\)）]", "（独自集計）"),
    (r"odds_excluded", "除外馬のオッズ欄"),
    (r"best_match", "標準モデル"),
    (r"netkeiba見出し", "netkeiba"),
    (r"前傾ペース", "前半が速いペース"),
    (r"前傾ラップ", "前半が速いラップ"),
    (r"後傾ペース", "後半が速いペース"),
    (r"後傾ラップ", "後半が速いラップ"),
    (r"ミドルペース", "平均ペース"),
    # WIN5 の馬メモ: 騎手は画面に別に出るので重複を消す・作業メモを消す
    (r"\s*【確定騎手】[^\s（。／]+(（[^）]*）)?", ""),
    (r"[^\s。、]+（登録時）", ""),
    (r"【陣営(\d{1,2}/\d{1,2})?】\s*", "陣営 "),
    (r"[。、]?\s*最終追い切りは(未確認|不明)", ""),
    (r"[。、]?\s*予想オッズ\d+番人気[\d.]+倍", ""),
    (r"時計(の数字)?は?(未確認|不明)", "時計の報道なし"),
    (r"[。、]?\s*競馬ラボの想定出馬表\(\d{1,2}/\d{1,2}時点\)に名前なし（[^）]*）", ""),
    (r"[。、]?\s*陣営談話は(未確認|不明)", ""),
    (r"[（(]本文は接続できず(未確認|不明)[）)]", ""),
    (r"、(未確認|不明)）", "）"),
    (r"。。", "。"),
    (r"([①-⑳])([①-⑳])([①-⑳])?([①-⑳])?", lambda m: "→".join(str(ord(c) - 0x245F) for c in m.groups() if c) + "番手"),
    (r"[（(]netkeiba AI・\d{1,2}/\d{1,2}[）)]", ""),
    (r"\s*／\s*(?=$|／)", ""),
    (r"^\s*／\s*", ""),
    (r"\s*【\d{1,2}/\d{1,2}更新[^】]*】", ""),
    (r"最終追い切りの情報は(不明|未確認)\(netkeiba調教ページは[^)]*\)", "最終追い切りの情報は不明"),
    (r"最終追い切りは(?:不明|未確認)。ウマニティは「([^」]*)」と伝えるが、今回の最終追い切りかどうか確認できないため不採用", r"最終追い切りの時計ははっきりしない（ウマニティは「\1」と伝える）"),
    (r"\s*[（(]下の[^)）]{0,20}(追記|反映)[^)）]*[)）]", ""),
    (r"(?<![\d.])(\d\.\d)差(?!し)", r"\1秒差"),
]

REC = re.compile(r"(?<![\d.:→])(\d{1,2})-(\d{1,2})-(\d{1,2})-(\d{1,3})(?![\d.]|回|→)")
# 通過順の目印（数字のすぐ後ろ）
# 通過順の目印（数字のすぐ前）: 「通過 8-8-4-2」「0.5差（13-13-13-13）」「ワンダーディーン(6-6-3-2)」「日本テレビ盃は3-3-3-1」
PASS_BEFORE = re.compile(r"(通過\s*|差\s*[（(]\s*|[ァ-ヴー][（(]\s*|(盃|賞|記念)は\s*)$")
PASS_AFTER = re.compile(r"^\)?\s*(の(逃げ|好位|先行|最後方|後方|位置|番手|追い込み|差し)|から|で(押し切|逃げ|3角|4角|先行|抜け)|番手)")


def _rec_text(a, b, c, d):
    return f"1着{a}回・2着{b}回・3着{c}回・着外{d}回"


def tidy_text(s: str, key: str = "") -> str:
    for p, r in JARGON:
        s = re.sub(p, r, s)

    def rep(m: re.Match) -> str:
        after = s[m.end():m.end() + 8]
        nums = m.groups()
        before = s[max(0, m.start() - 8):m.start()]
        if key in PASSING_KEYS or PASS_AFTER.match(after) or PASS_BEFORE.search(before):
            return "→".join(nums) + ("" if after.startswith(("番手", "の")) else "番手")
        return _rec_text(*nums)

    s = REC.sub(rep, s)
    # 総合レビューの見出し（更新履歴ふう）を内容の見出しにする
    s = re.sub(r"【暫定／[^】]*】", "【実績・近走】", s)
    s = re.sub(r"【\d{1,2}/\d{1,2}追い切り】", "【追い切り】", s)
    s = re.sub(r"【\d{1,2}/\d{1,2}枠順[^】]*】", "【枠順・陣営】", s)
    s = re.sub(r"最終追い切りの報道は\d{1,2}/\d{1,2}時点で未確認。?", "", s)
    s = re.sub(r"【追い切り】\s*(?=【|$)", "", s)
    # 前半3F35.8-後半3F37.5 → 前半600m 35.8秒・後半600m 37.5秒
    s = re.sub(r"前半3F\s*(\d{2}\.\d)\s*[-ー]\s*後半3F\s*(\d{2}\.\d)", r"前半600m \1秒・後半600m \2秒", s)
    s = re.sub(r"番手番手", "番手", s)
    s = re.sub(r"\[\s*(1着[^\]]+)\]", r"（\1）", s)  # [7-1-1-1] → （1着7回…）
    s = re.sub(r"\s{2,}", " ", s).strip()
    s = re.sub(r"\(\s*\)|（\s*）", "", s)
    s = re.sub(r"^[。、\s]+", "", s)
    s = re.sub(r"([（(])[、。]\s*", r"\1", s)
    return s


def walk(o, key=""):
    if isinstance(o, dict):
        return {k: (v if k in SKIP_KEYS else walk(v, k)) for k, v in o.items()}
    if isinstance(o, list):
        out = [walk(v, key) for v in o]
        return [v for v in out if not (isinstance(v, str) and re.fullmatch(r"最終追い切り(の情報)?は(不明|未確認)", v))]
    if isinstance(o, str):
        return tidy_text(o, key)
    return o


def tidy_file(p: str) -> bool:
    with open(p, encoding="utf-8") as f:
        raw = f.read()
    d = json.loads(raw)
    nd = walk(d)
    if nd == d:
        return False
    with open(p, "w", encoding="utf-8") as f:
        json.dump(nd, f, ensure_ascii=False, indent=1)
    return True


def main():
    args = sys.argv[1:]
    files = []
    if args[:1] == ["--win5"]:
        files = [os.path.join(ROOT, "data", "win5", f"{d}.json") for d in args[1:]]
    else:
        for rid in args:
            files += glob.glob(os.path.join(ROOT, "data", "races", rid, "research", "*.json"))
    for p in files:
        if os.path.basename(p) in ("combo_odds.json", "weights.json", "track.json"):
            continue
        print(("整えた " if tidy_file(p) else "変更なし ") + os.path.relpath(p, ROOT))


if __name__ == "__main__":
    main()
