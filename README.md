# 東証ヒートマップ

東証全銘柄の騰落率を業種別ツリーマップで表示する静的サイト。
GitHub Actions が平日1日1回、前日終値ベースでデータを更新する。

- データ源: JPX「東証上場銘柄一覧」（33業種区分）＋ yfinance（株価）
- 証券口座・APIキー不要
- 期間（1日 / 1週 / 1か月）、業種フィルタ、表示社数などは**ページ上で切替**。
  コード変更も再デプロイも不要。

## セットアップ

### 1. リポジトリを作って push

```bash
cd jp-heatmap
git init && git add -A && git commit -m "init"
git branch -M main
git remote add origin git@github.com:<ユーザー名>/jp-heatmap.git
git push -u origin main
```

### 2. 初回データをローカルで作る（任意だが推奨）

Actions の初回実行を待たずにページを確認できる。

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python scripts/fetch.py          # 5〜15分
git add docs/data.json && git commit -m "data: 初回" && git push
```

### 3. GitHub Pages を有効化

リポジトリの **Settings → Pages** で

- Source: `Deploy from a branch`
- Branch: `main` / フォルダ `/docs`

数分後 `https://<ユーザー名>.github.io/jp-heatmap/` で閲覧できる。

### 4. Actions の書き込み権限を確認

**Settings → Actions → General → Workflow permissions** を
`Read and write permissions` にする。これがないと data.json を push できない。

動作確認は **Actions タブ → update heatmap data → Run workflow** で手動実行。

## 更新タイミング

`.github/workflows/update.yml` の cron は `0 9 * * 1-5`（平日 18:00 JST）。
GitHub 側の混雑で5〜15分遅れることがある（仕様）。

## 設定を変える

### ページ上で変えられる（コード変更不要）

期間 / 表示モード（業種集計・業種×主力・ランキング）/ 市場区分 /
業種の絞り込み / ランキング基準 / 表示社数 / 色レンジ / 最低売買代金

### コード変更が要るもの

| やりたいこと | 変更箇所 |
|---|---|
| 期間の種類を増やす（例: 3か月） | `scripts/fetch.py` の `PERIODS` に `"3m": 60` を追加 |
| 対象市場を変える | `scripts/fetch.py` の `MARKETS` |
| 更新時刻・頻度 | `.github/workflows/update.yml` の cron |
| 配色・レイアウト | `docs/index.html` の `SCALE` と CSS |

`PERIODS` に足した期間は、ページ側の期間ボタンに自動で現れる。

## 副産物: 業種別売買代金シェアの時系列

`docs/data.json` は毎日コミットされるので、git の履歴がそのまま時系列データになる。
セクターローテーションの検証にはこれを使える。

```bash
# 過去のdata.jsonを日付つきで取り出す
for c in $(git log --format=%H -- docs/data.json); do
  d=$(git show -s --format=%cs $c)
  git show $c:docs/data.json > history/$d.json
done
```

## ファイル構成

```
scripts/fetch.py              データ取得 → docs/data.json
docs/index.html               ページ本体（Plotly.js をCDNから読み込み）
docs/data.json                生成物。Actions が毎日コミットする
.github/workflows/update.yml  スケジュール実行
```
