# 自動調査の手順書（クラウドのルーティン用）

このリポジトリは競馬予想アプリ（FastAPI + React、Render に自動デプロイ: https://keiba-ai-0tll.onrender.com）。
master に push すると Render が数分で再デプロイする。ルーティンは毎回この手順書に沿って動く。

## 守ること
- 馬券は買わない。購入・ログイン・決済が必要なページには触れない。
- 予想の数字は「見立て」。分からない値は `null`、推測したときは本文に「推定」と書く。時計・着順・コメントを作らない。
- 記事は要約して日本語で書く。長い引用はしない（1か所15字程度まで）。読んだ URL は `sources` に入れる。
- netkeiba は短時間に大量に取ると 400 を返す。ページ取得は1秒以上空ける。400 が続いたら数分待って再試行し、ダメなら他のサイト（JRA・競馬ラボ・各スポーツ紙）で代替する。
- 日本時間（JST）で判断する。`TZ=Asia/Tokyo date` で今の時刻を確認してから始める。
- 作業の最後に必ず `git add -A && git commit && git push origin master`。変更が無ければコミットしない。コミットメッセージ末尾に `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`。
- push が拒否されたら `git pull --rebase origin master` してから再度 push。

## 0. 準備（毎回）
```bash
python -m pip install -q -r requirements.txt   # pip 単体は別の Python を指すことがある
python scripts/auto_week.py      # 今日〜7日先の JRA G1 を検出して data/races/<id>/ を作成・出馬表更新、WIN5 の雛形を作成
cat automation/this_week.json    # 今週の G1・WIN5 と、調査ファイルが揃っているか
```
`auto_week.py` が終了コード 2 で止まり `fetch_error` が出たら、netkeiba に接続できていない（ネットワーク制限かブロック）。その場合は `this_week.json` をコミットせず、`curl -sI https://race.netkeiba.com/` などで原因を確かめて報告して終了する（通知が使えるなら持ち主に通知）。
`this_week.json` の `g1[].research` が false の項目、`win5[]`（土日2回の週は2件）の `researched_legs` が 5 未満なら、下のフェーズに沿って埋める。
G1 も WIN5 も無い週は、何もせず終了してよい（`automation/this_week.json` の更新だけコミット）。

## フェーズ（ルーティンは毎日動く。プロンプトに書かれたフェーズを、レース日までの日数で判断して実行。祝日の月曜開催などもあるので曜日ではなく日付で考える）

### A. 前日まで（毎日 20:00 JST）。レース日の3日前〜前日にだけ作業し、それ以外の日は終了
G1 ごとに `data/races/<id>/research/` を作る。形式は **`data/races/japan_cup_2026/research/SPEC.md` と同じ**（レース名・コース名だけ読み替える）。お手本は `data/races/japan_cup_2026/research/` の実ファイル。
- **3日前（出馬登録後）**: 出走（登録）馬全頭の `horses_A.json`〜（4〜5頭ずつに分けてよい）。近5走のレース内容（通過順・上がり・ペース・不利・`content_grade`）、プロフィール、そのコースの成績。`config.json` の `trends`（過去10年の 年齢・脚質・枠の傾向。数値の付け方は japan_cup_2026/config.json に合わせる）と `gate_bias_note` も調べて書き換える。
- **2日前**（枠順確定後。G1 は木曜〜金曜に確定）: `auto_week.py` で馬番が入ったことを確認。全頭の `training`（1週前・最終追い切り、評価 A〜D、陣営コメント要約）を追記。
- **前日**: `experts.json`（新聞・予想家・YouTube・AI の印をできるだけ多く。JC では101件。`marks`・`honmei`・`reason`・`source`）、`pace_forecast`、`weather`、`track_bias`（当週の馬場傾向）、`trends`。続けて `reviews.json`（全頭の S〜D 評価・強み・不安・適性・結論と `conclusion`。形式は japan_cup_2026/research/reviews.json）。
- 調査ファイルを書いたら `python scripts/build_race_from_research.py <id>` を実行して CSV を作り直す。
- **WIN5**（対象は2日前〜前日に netkeiba に出る。出ていれば日数に関係なく。土日2回ある週は両方）: `data/win5/<date>.json` の `races[]` を埋める。形式は `data/win5/2026-11-30.json` と同じ（馬ごとに `no`・`name`・`expert`（本紙印など）・`training`（調教短評と評価）・`note`、レースごとに `pace`（逃げ・先行候補と展開予想）・`sources`）。主な出典はデイリー・netkeiba の調教/厩舎コメント・競馬ラボの展開。
  - WIN5 の買い目計算はオッズだけを土台にする（過去の検証で、データ・予想家を混ぜると精度が下がった）。調査メモは画面の参考表示用。

### B. 当日朝（毎日 9:00 JST。その日に G1 か WIN5 が無ければ終了）
- `auto_week.py` を再実行（取消・乗り替わり・発表馬場が `config.json` の `official_track` に入る）。
- G1 / WIN5 の対象レースがその日なら、
  - `experts.json` の `weather` と `track_bias` を当日の情報で更新（前日の同コースの結果から内外・前後の傾向、クッション値・含水率は JRA 発表）。
  - 取消・乗り替わりがあれば `reviews.json` と `conclusion` を見直す。
  - WIN5 の未調査レースがあれば埋める。

### C. 当日直前（毎日 12:15 / 13:15 / 14:15 / 15:15 JST。その日に G1 か WIN5 が無ければ終了）
その時刻から 100 分以内に発走する G1 と WIN5 対象レースについて、
- 馬体重（発走約70分前発表）。G1 はサーバーが `research/weights.json` を自動で取るので、ここでは大幅増減（±10kg 以上）の馬を `reviews.json` の `concerns` に追記し、必要なら `conclusion` を直す。
- パドック・返し馬の評価（netkeiba・競馬ラボ・スポーツ紙の速報、テレビ解説の要約など、取れる範囲で）。G1 は `research/paddock.json`（`{"horses": {"馬名": {"eval": "A〜D", "comment": "...", "source": "..."}}, "fetched_at": "..."}`）、WIN5 は該当馬の `note` に追記。
- 当日の芝・ダートのここまでの決着傾向（逃げ・先行・差し、内外）を `track_bias` に追記。
- 対象レースが無い時刻なら何もせず終了。

## サーバー側で自動で取っているもの（ルーティンでは取らなくてよい）
Render のサーバーが5分ごとに: 単勝・組合せオッズ、当日の馬体重（11時以降）、発表馬場（8時以降、`research/track.json`）、天気予報（30分ごと）。WIN5 画面はオッズ・馬体重・勝ち馬・馬場を表示のたびに netkeiba から取る。
これらは Render の一時ファイルなのでリポジトリには残らない。ルーティンは調査ファイル（research/・data/win5/）とレースの土台をコミットする役目。

## 抜けがあったとき
前の段階のファイルが無いまま次の段階に来たら（例: 前日なのに horses_*.json が無い）、足りない段階から順に全部やる。
一度のセッションで終わらない量なら、重要度順（本命候補・人気上位から）に進めて、途中でもコミットする。
