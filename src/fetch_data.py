import sys
from datetime import datetime, timedelta
from pathlib import Path

import akshare as ak
import pandas as pd
import yfinance as yf


DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def fetch_from_yahoo(tickers):
    prices = yf.download(
        tickers,
        period="5d",
        interval="1d",
        auto_adjust=False,
        progress=False,
    )["Close"]

    if prices.empty:
        raise RuntimeError("Yahoo Finance returned no closing prices.")

    return prices[tickers].tail(5)


def fetch_from_akshare(tickers):
    end_date = datetime.today()
    start_date = end_date - timedelta(days=30)
    closing_prices = []

    for ticker in tickers:
        history = ak.stock_us_hist_em(
            symbol=f"105.{ticker}",
            period="daily",
            start_date=start_date.strftime("%Y%m%d"),
            end_date=end_date.strftime("%Y%m%d"),
            adjust="",
        )
        if history.empty:
            raise RuntimeError(f"akshare returned no closing prices for {ticker}.")

        close = history.set_index("日期")["收盘"].tail(5).rename(ticker)
        close.index = pd.to_datetime(close.index)
        closing_prices.append(close)

    prices = pd.concat(closing_prices, axis=1).sort_index()
    prices.index.name = "Date"
    return prices


def fetch_closing_prices(symbol: str):
    ticker = str(symbol).strip().upper()
    if not ticker:
        raise ValueError("股票代码不能为空。")

    tickers = [ticker]
    try:
        prices = fetch_from_yahoo(tickers)
    except Exception as error:
        print(f"Yahoo Finance download failed: {error}")
        print("Trying akshare...")
        prices = fetch_from_akshare(tickers)

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    output_path = DATA_DIR / "closing_prices.csv"
    prices.to_csv(output_path)
    print(f"Closing prices saved to {output_path}")
    return output_path


def main():
    if len(sys.argv) != 2:
        print("用法：python src/fetch_data.py <股票代码>")
        return 2

    try:
        fetch_closing_prices(sys.argv[1])
    except Exception as error:
        print(f"获取行情失败：{error}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
