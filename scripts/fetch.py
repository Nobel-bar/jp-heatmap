"""東証全銘柄の騰落率・売買代金を取得して docs/data.json を書き出す。

GitHub Actions から1日1回実行される想定。ローカルでも `python scripts/fetch.py` で動く。
"""
from __future__ import annotations

import datetime as dt
import json
import ssl
import sys
import time
import urllib.request
from pathlib import Path

import certifi
import numpy as np
import pandas as pd
import yfinance as yf

# ----------------------------------------------------------------- 設定
MARKETS = ["プライム", "スタンダード", "グロース"]  # 対象市場区分（部分一致）
PERIODS = {"1d": 1, "1w": 5, "1m": 20}              # 表示する期間（営業日）
MIN_TURNOVER = 10.0                                  # 百万円/日 未満は除外
CHUNK = 150                                          # yfinance 1回あたり銘柄数
HISTORY = "3mo"                                      # 取得期間

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
CACHE = ROOT / ".cache"
JPX_URL = ("https://www.jpx.co.jp/markets/statistics-equities/misc/"
           "tvdivq0000001vg2-att/data_j.xlsx")


# ----------------------------------------------------------------- 銘柄マスタ
def load_master() -> pd.DataFrame:
    CACHE.mkdir(exist_ok=True)
    path = CACHE / "data_j.xlsx"
    # JPXは毎月更新。7日より古ければ取り直す
    stale = (not path.exists()
             or time.time() - path.stat().st_mtime > 7 * 86400)
    if stale:
        req = urllib.request.Request(JPX_URL, headers={"User-Agent": "Mozilla/5.0"})
        # macOSのpython.org版Pythonはルート証明書を持たないことがあるため明示指定
        ctx = ssl.create_default_context(cafile=certifi.where())
        with urllib.request.urlopen(req, timeout=60, context=ctx) as r:
            path.write_bytes(r.read())

    m = pd.read_excel(path, dtype={"コード": str})
    m = m[m["市場・商品区分"].str.contains("|".join(MARKETS), na=False)]
    m = m[m["33業種区分"] != "-"]                     # ETF/REIT等を除外
    m["市場"] = m["市場・商品区分"].str.extract(r"(プライム|スタンダード|グロース)")
    m = m[["コード", "銘柄名", "33業種区分", "市場", "規模区分"]]
    m.columns = ["code", "name", "sector", "market", "size"]
    return m.reset_index(drop=True)


# ----------------------------------------------------------------- 株価
def fetch_prices(codes: list[str]) -> pd.DataFrame:
    need = max(PERIODS.values()) + 1
    tickers = [f"{c}.T" for c in codes]
    rows = []
    for i in range(0, len(tickers), CHUNK):
        part = tickers[i:i + CHUNK]
        try:
            raw = yf.download(part, period=HISTORY, interval="1d",
                              group_by="ticker", auto_adjust=True,
                              threads=True, progress=False, ignore_tz=True)
        except Exception as e:                        # 1チャンク落ちても全体は続行
            print(f"  chunk {i} failed: {e}", file=sys.stderr)
            continue
        for t in part:
            try:
                sub = raw[t].dropna(subset=["Close"])
            except KeyError:
                continue
            if len(sub) < need:
                continue
            close, vol = sub["Close"], sub["Volume"]
            rec = {
                "code": t[:-2],
                "date": sub.index[-1].date().isoformat(),
                "close": round(float(close.iloc[-1]), 1),
                # 直近5営業日の平均売買代金（百万円/日）
                "turnover": round(float((close * vol).iloc[-5:].mean()) / 1e6, 1),
            }
            for key, n in PERIODS.items():
                prev = float(close.iloc[-1 - n])
                rec[key] = round((float(close.iloc[-1]) / prev - 1) * 100, 2) if prev else None
            rows.append(rec)
        print(f"  {min(i + CHUNK, len(tickers)):>5} / {len(tickers)}", flush=True)
        time.sleep(0.4)
    return pd.DataFrame(rows)


# ----------------------------------------------------------------- 出力
def main() -> None:
    print("銘柄マスタ取得中…")
    master = load_master()
    print(f"  {len(master):,} 銘柄 / {master['sector'].nunique()} 業種")

    print("株価取得中…")
    prices = fetch_prices(master["code"].tolist())
    if prices.empty:
        raise SystemExit("株価が1件も取得できませんでした")

    df = master.merge(prices, on="code", how="inner")
    df = df[df["turnover"] >= MIN_TURNOVER]
    df = df.dropna(subset=list(PERIODS))

    asof = df["date"].max()
    df = df[df["date"] == asof]                       # 基準日が揃わない銘柄は落とす

    stocks = [{
        "c": r["code"], "n": r["name"], "s": r["sector"], "m": r["market"],
        "t": r["turnover"], "p": r["close"],
        "r": {k: r[k] for k in PERIODS},
    } for r in df.to_dict("records")]

    out = {
        "asof": asof,
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "periods": {"1d": "1日", "1w": "1週", "1m": "1か月"},
        "sectors": sorted(df["sector"].unique().tolist()),
        "markets": [m for m in MARKETS if m in set(df["market"])],
        "stocks": stocks,
    }

    DOCS.mkdir(exist_ok=True)
    (DOCS / "data.json").write_text(
        json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"docs/data.json を書き出しました（{len(stocks):,} 銘柄 / 基準日 {asof}）")


if __name__ == "__main__":
    main()
