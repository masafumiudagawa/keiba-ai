# 2026 Japan Cup research spec

Race: 第46回ジャパンカップ (G1), 2026-11-29 (Sun) 15:40, 東京 芝2400m 左 Cコース, 18頭.

## Per-horse file format (`horses_<group>.json`)

A JSON object keyed by horse name (katakana, exactly as in the field list):

```json
{
  "ダノンデサイル": {
    "profile": {
      "sire": "エピファネイア", "dam_sire": "...", "trainer": "...", "owner": "...",
      "career": "通算 x戦y勝 (主な勝ち鞍: ...)",
      "running_style": "逃げ|先行|差し|追込",
      "tokyo2400_record": "東京芝2400m 成績 e.g. 1-0-0-1 (ダービー1着...)"
    },
    "races": [
      {
        "date": "2026/11/01", "race_name": "天皇賞・秋", "grade": "G1",
        "venue": "東京", "distance": 2000, "surface": "芝", "track": "良",
        "field_size": 18, "finish": 1, "popularity": 3, "jockey": "戸崎圭太",
        "time": "1:57.x", "margin": "0.1",
        "passing": "8-8-7", "last3f": 33.0, "last3f_rank": 1,
        "pace": "S|M|H",
        "pace_detail": "前半1000m 59.8 etc. if known",
        "trouble": "出遅れ / 前が壁 / 外を回された / なし  (具体的に)",
        "content_grade": 1,
        "content_comment": "Two or three Japanese sentences on what actually happened in the race and how strong the run was, beyond the finishing position.",
        "jockey_comment": "short paraphrase of post-race jockey/trainer comment if available",
        "sources": ["https://..."]
      }
    ],
    "training": {
      "week_before": {"date": "2026/11/19", "course": "栗東CW", "time": "6F 81.0", "last1f": 11.4,
                       "style": "強め/馬なり/一杯", "partner": "併せ馬の内容 (先着/併入/遅れ)", "eval": "short evaluation"},
      "final":       {"date": "2026/11/25", "course": "...", "time": "...", "last1f": 11.7,
                       "style": "...", "partner": "...", "eval": "..."},
      "trend": "上昇|平行|下降",
      "grade": "A|B|C|D",
      "trainer_comment": "陣営コメントの要約 (paraphrase, no long quotes)",
      "body_weight_note": "馬体重・状態についての情報 if any",
      "sources": ["https://..."]
    },
    "notes": ["Anything else relevant: 乗り替わり, 輸送, 気配, 海外遠征の状態, 適性面の論点"]
  }
}
```

### Rules
- Cover the **last 5 races** (fewer if the horse has fewer). For foreign horses use the last 5 races abroad (race names in Japanese katakana or English are fine).
- `content_grade`: integer -2..+2. **+2** = the run was far stronger than the finishing position suggests (e.g. major trouble, against a strong bias, a horse that would have been closer). **0** = the position fairly reflects ability. **-2** = flattered by the result (slow pace and an easy lead, a bias in its favour, a weak field).
- `pace`: S = slow, M = middle, H = high, relative to the race standard.
- When a value is unknown, use `null`. Never invent times, positions, or comments. If you infer something, say so in the comment ("推定").
- Paraphrase in Japanese. Do not copy long passages from articles; at most a short phrase.
- Put the URLs you actually read in `sources`.
- Good sources: netkeiba (race results / 調教 / コメント pages), JRA, 日刊スポーツ, スポニチ, サンスポ, 競馬ラボ, umanity, keibalab, the Racing Post / Timeform / France Galop for foreign races.

## Experts file format (`experts.json`)

```json
{
  "experts": [
    {"name": "予想家・媒体名", "type": "新聞|予想家|YouTube|AI/データ", "published": "2026/11/28",
     "marks": {"ダノンデサイル": "◎", "カランダガン": "○", "...": "▲|△|☆|注"},
     "honmei": "◎の馬名", "reason": "◎の根拠の要約 (2-3文)", "bets": "推奨買い目 if stated",
     "source": "https://..."}
  ],
  "odds": {"馬名": {"win": 3.5, "popularity": 1}},
  "odds_fetched_at": "2026-11-28 xx:xx",
  "weather": {"forecast": "...", "track_condition": "良|稍重|重|不良", "note": "...", "source": "..."},
  "pace_forecast": {"leaders": ["逃げ候補"], "expected_pace": "S|M|H", "comment": "展開予想の要約", "sources": []},
  "trends": ["過去10年データ傾向を箇条書き (枠, 年齢, 前走, 人気, 外国馬など)"],
  "track_bias": "当週/前週の東京芝の馬場傾向 (内外・前後) and source"
}
```
