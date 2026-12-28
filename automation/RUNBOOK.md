# 自動調査の手順書（クラウドのルーティン用）

このリポジトリは競馬予想アプリ（FastAPI + React、Render に自動デプロイ: https://keiba-ai-0tll.onrender.com）。
master に push すると Render が数分で再デプロイする。ルーティンは毎回この手順書に沿って動く。

## 守ること
- 馬券は買わない。購入・ログイン・決済が必要なページには触れない。
- 予想の数字は「見立て」。分からない値は `null`、推測したときは本文に「推定」と書く。時計・着順・コメントを作らない。
- 記事は要約して日本語で書く。長い引用はしない（1か所15字程度まで）。読んだ URL は `sources` に入れる。
- **netkeiba への取得は1回の実行で合計100ページまで**。記事番号や race_id を連番で総当たりしない（12/2 に約350ページを連番で取りに行き、クラウドからの接続が 403 で止められた）。記事は WebSearch で探して、必要なページだけ開く。
- netkeiba は短時間に大量に取ると 400 を返す。ページ取得は1秒以上空ける。400 が続いたら数分待って再試行し、ダメなら他のサイト（JRA・競馬ラボ・各スポーツ紙）で代替する。
- 日本時間（JST）で判断する。`TZ=Asia/Tokyo date` で今の時刻を確認してから始める。
- 作業の最後に必ず `git add -A && git commit && git push origin master`。変更が無ければコミットしない。コミットメッセージ末尾に `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`。
- push が拒否されたら `git pull --rebase origin master` してから再度 push。

## 文章の書き方（画面にそのまま出る）
- 読むのは競馬ファン。内部の名前（`config`・`gate_bias`・`best_match`・ファイル名・記事番号など）や「本文未読」「netkeiba表記」のような作業メモは書かない。
- 成績は「4-3-0-3」ではなく「1着4回・2着3回・3着0回・着外3回」、通過順は「3→3→3→1番手」、着差は「0.6秒差」、ペースは「前半600m 35.8秒・後半600m 37.5秒」「前半が速いペース」のように書く。
- 情報が増えたら、古い文の後ろに「【12/3追記】」と継ぎ足さず、**その時点の最新の内容で文章ごと書き直す**。「現時点（枠順は未確定）」「12/2時点で未確認」のような古くなった前置きは残さない。総合レビューの `summary` を分けるときの見出しは【実績・近走】【追い切り】【枠順・陣営】に限る。
- 天気（`weather`）・展開（`pace_forecast`）・馬場傾向（`track_bias`）も、実行のたびに最新の予報・枠順で書き直す。
- WIN5 の `pace` は「コース・クラス・頭数 → 逃げ・先行候補 → ペースの見立て → 差し馬・過去の傾向」の順に、最新の情報で1段落に書き直す（「【馬番確定前の見立て】…【12/3夜更新】…」と継ぎ足さない）。馬の `training` は分からなければ空のままにし「未確認」と書かない。騎手は画面に別に出るので `note` に書かない。出走しない馬・想定から外れた馬のメモは書かない。
- 書いたら commit の前に `python scripts/tidy_research.py <race_id>`（WIN5 は `python scripts/tidy_research.py --win5 <date>`）を実行し、残った書き方を機械的に整える。そのあと `build_race_from_research.py`。

## 0. 準備（毎回）
```bash
python -m pip install -q -r requirements.txt   # pip 単体は別の Python を指すことがある
python scripts/auto_week.py      # 今日〜7日先の JRA G1 を検出して data/races/<id>/ を作成・出馬表更新、WIN5 の雛形を作成
cat automation/this_week.json    # 今週の G1・WIN5 と、調査ファイルが揃っているか
```
`auto_week.py` が終了コード 2 で止まり `fetch_error` が出たら、netkeiba に接続できていない（ブロックかネットワーク制限）。そのときは `this_week.json` だけはコミットせず元に戻し、**調査は止めずに続ける**。対象は既にある `data/races/g1_*/config.json`（日付が今日〜7日先）と `data/win5/<date>.json` から判断し、情報は JRA・スポーツ紙（サンスポ・日刊・スポニチ・デイリー）・WebSearch で集める。最後の報告に「netkeiba 不通」と書く。

`this_week.json` の `g1[].research` が false の項目、`win5[]`（土日2回の週は2件）の `researched_legs` が 5 未満なら、下のフェーズに沿って埋める。
**地方の G1（東京大賞典など）**: `this_week.json` の `g1[]` に `"regional": true` で出る。JRA の G1 と同じフェーズ（前日夜・当日朝・当日直前・レース後の記録）で更新する。違う点は次のとおり。
- 出馬表・発表馬場・馬体重・払戻のページは `https://nar.netkeiba.com/race/shutuba.html?race_id=<id>`（結果は `result.html`）。`auto_week.py` は出馬表を更新しないので、取消・乗り替わりはこのページで確かめ、`entries.csv` と `reviews.json` を手で直す。
- 含水率・クッション値の発表は無い。その日の同じ競馬場の前のレース結果から、時計・脚質・内外の傾向を `track_bias` に書く。
- 新しい地方の G1 は自動では見つからない。`data/races/g1_20261229_2909/` を手本にフォルダを作る。

G1 も WIN5 も無い週は、何もせず終了してよい（`automation/this_week.json` の更新だけコミット）。

## フェーズ（ルーティンは毎日動く。プロンプトに書かれたフェーズを、レース日までの日数で判断して実行。祝日の月曜開催などもあるので曜日ではなく日付で考える）

### A. 前日まで（毎日 20:00 JST。G1 / WIN5 が7日以内にある間は毎日。**その時点で公開されている情報は待たずに全部入れる**）
日数で区切って待たない。毎回「今出ている情報で、まだ入っていないもの・古くなったもの」を全部埋める。G1 ごとに `data/races/<id>/research/` を作る。形式は **`data/races/japan_cup_2026/research/SPEC.md` と同じ**（レース名・コース名だけ読み替える）。お手本は `data/races/japan_cup_2026/research/` の実ファイル（JC と同じ深さ・同じ量を目標にする）。
- **出馬登録が出たら（日曜夜〜）すぐ**: 登録馬全頭の `horses_A.json`〜（4〜5頭ずつ）。近5走のレース内容（通過順・上がり・ペース・不利・`content_grade`）、プロフィール、そのコース・距離・馬場の成績、血統の適性。`config.json` の `trends`（過去10年の 年齢・脚質・枠・前走ローテ・人気の傾向。数値の付け方は japan_cup_2026/config.json に合わせる）と `gate_bias_note`。続けて**暫定の `reviews.json`**（全頭の S〜D 評価・強み・不安・適性・結論。「枠順・追い切り前の暫定」と書く）と、出ている範囲の `experts.json`（週初めの有力馬診断・データ記事・想定オッズ・陣営の談話など。印が無ければ `marks` は空で `reason` に要点）を作る。
- **1週前追い切り（水曜〜木曜朝に記事が出る）**: 全頭の `training` に1週前の時計・評価・陣営コメントを追記。
- **最終追い切り（水曜〜木曜）・枠順（木曜）**: 全頭の `training` に最終追い切り（評価 A〜D、コメント要約）。`auto_week.py` で馬番が入ったら枠の有利不利を `reviews.json` に反映。
- **前日（金〜土）**: `experts.json` を新聞・予想家・YouTube・AI の印でできるだけ多く（JC では101件。`marks`・`honmei`・`reason`・`source`）。`pace_forecast`、`weather`、`track_bias`（当週の馬場傾向）。`reviews.json` を最終版にして `conclusion` を書く。
- **枠順が出たら暫定の `conclusion`**（`marks`・`summary`・`scenario`・`win_probs`・`bet_plan`。形式は japan_cup_2026/research/reviews.json の conclusion。summary の頭に【暫定】と書く）を作り、前日・当日に印・馬場・馬体重で更新する。
- 前回の実行で入れた内容は消さずに、新しい情報で更新・追記する（`updated_at` を付ける）。
- 調査ファイルを書いたら `python scripts/build_race_from_research.py <id>` を実行して CSV を作り直す。
- **WIN5**（対象は2日前〜前日に netkeiba に出る。出ていれば日数に関係なく。土日2回ある週は両方）: `data/win5/<date>.json` の `races[]` を埋める。形式は `data/win5/2026-11-30.json` と同じ（馬ごとに `no`・`name`・`expert`（本紙印など）・`training`（調教短評と評価）・`note`、レースごとに `pace`（逃げ・先行候補と展開予想）・`sources`）。主な出典はデイリー・netkeiba の調教/厩舎コメント・競馬ラボの展開。
  - 馬番が決まる前でも、各レースの有力馬・前走内容・展開の見立ては `pace` に先に書いておく（`horses[].no` は馬番確定後に入れる）。
  - WIN5 の対象に G1 があるときは、画面がその G1 の `reviews.json` の結論（最終印・見立て勝率・評価・展開）と `experts.json` の本命数を自動で重ねて表示する。WIN5 側の G1 の馬メモは本紙印・調教だけでよい。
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

## D. レース後の記録（成績画面）
フェーズ A（毎日 20:00）の最初に毎回やる。
- `python scripts/record_results.py` を実行し、終わった G1 の払戻を `research/result.json` に保存してコミットする（成績画面で AI の回収率を計算する元データ）。
- 続けて `python scripts/calibrate_g1.py` を実行し、`data/common/g1_calibration.json`（見立てとオッズを混ぜる重み）を更新してコミットする。資金配分プランの勝率はこの重みでオッズと混ぜて使われる。
- `conclusion.win_probs` は「オッズと違うと考える根拠がある馬」だけオッズから動かす。根拠のない差を付けない（実績では、根拠の薄い差は回収率を下げた）。
- 発走後は `reviews.json` の `conclusion.bet_plan` を書き換えない。これが「AIの買い目」の記録になる（成績は前日版の結論の配分で計算する）。
- ユーザーが購入内容を伝えたら、G1 は `research/my_bets.json`（`lines`・`stake`・`payout`・`bought_at`・`result`）、WIN5 は `data/win5/tickets/<日付>.json`（`picks`・`stake`・結果が出たら `result.payout`）に保存する。

## サーバー側で自動で取っているもの（ルーティンでは取らなくてよい）
Render のサーバーが5分ごとに: 単勝・組合せオッズ、当日の馬体重（11時以降）、発表馬場（8時以降、`research/track.json`）、天気予報（30分ごと）。WIN5 画面はオッズ・馬体重・勝ち馬・馬場を表示のたびに netkeiba から取る。
これらは Render の一時ファイルなのでリポジトリには残らない。ルーティンは調査ファイル（research/・data/win5/）とレースの土台をコミットする役目。

## 抜けがあったとき
前の段階のファイルが無いまま次の段階に来たら（例: 前日なのに horses_*.json が無い）、足りない段階から順に全部やる。
一度のセッションで終わらない量なら、重要度順（本命候補・人気上位から）に進めて、途中でもコミットする。
