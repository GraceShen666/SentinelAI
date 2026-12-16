import logging
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

import akshare as ak
import pandas as pd
import yfinance as yf

if __package__:
    from .cache_utils import (
        SymbolThrottler,
        cache_ttl_hours,
        is_cache_fresh,
        now_iso,
        read_cache,
        write_cache,
    )
else:
    from cache_utils import (
        SymbolThrottler,
        cache_ttl_hours,
        is_cache_fresh,
        now_iso,
        read_cache,
        write_cache,
    )


logger = logging.getLogger(__name__)
DATA_DIR = Path(__file__).resolve().parent.parent / "data"
PRICE_CACHE_MESSAGE = "实时行情暂时不可用，当前展示最近一次缓存数据"
PRICE_UNAVAILABLE_MESSAGE = "实时行情暂时不可用，请稍后重试。"


def _throttle_seconds():
    try:
        return max(
            0.0, float(os.environ.get("SENTINEL_PRICE_THROTTLE_SECONDS", "60"))
        )
    except ValueError:
        return 60.0


PRICE_THROTTLER = SymbolThrottler(_throttle_seconds())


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


def _fetch_live_prices(ticker):
    tickers = [ticker]
    try:
        return fetch_from_yahoo(tickers), "yahoo_finance"
    except Exception as error:
        logger.warning("Yahoo Finance 行情获取失败：%s", error)
        print("Yahoo Finance download failed; trying akshare.")
        return fetch_from_akshare(tickers), "akshare.stock_us_hist_em"


def _price_data_from_frame(prices):
    rows = []
    for index, row in prices.tail(5).iterrows():
        values = {}
        for symbol, value in row.items():
            values[str(symbol)] = None if pd.isna(value) else float(value)
        rows.append(
            {
                "Date": pd.Timestamp(index).strftime("%Y-%m-%d"),
                **values,
            }
        )
    if not rows:
        raise RuntimeError("行情接口未返回收盘价。")
    return _price_data_from_rows(rows)


def _price_data_from_rows(rows):
    if not isinstance(rows, list) or not rows or not isinstance(rows[-1], dict):
        raise ValueError("行情缓存缺少有效数据。")
    latest = dict(rows[-1])
    report_date = str(latest.pop("Date"))
    if not report_date or not latest:
        raise ValueError("行情缓存缺少日期或收盘价。")
    return {"rows": rows, "report_date": report_date, "prices": latest}


def _cached_data(payload):
    try:
        return _price_data_from_rows(payload.get("data", {}).get("rows"))
    except (AttributeError, TypeError, ValueError) as error:
        logger.warning("行情缓存内容无效：%s", error)
        return None


def _save_price_csv(data):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    output_path = DATA_DIR / "closing_prices.csv"
    pd.DataFrame(data["rows"]).set_index("Date").to_csv(output_path)
    return output_path


def _price_result(payload, data, used_cache, status, message=None):
    cache_time = payload.get("fetched_at") if payload else None
    return {
        "symbol": payload.get("symbol") if payload else None,
        "source": payload.get("source") if payload else "unavailable",
        "data": data,
        "used_cache": used_cache,
        "cache_time": cache_time if used_cache else None,
        "status": status,
        "message": message,
        "output_path": str(_save_price_csv(data)) if data["rows"] else None,
    }


def fetch_price_data(symbol: str, ttl_hours=None):
    ticker = str(symbol).strip().upper()
    if not ticker:
        raise ValueError("股票代码不能为空。")

    cached = read_cache("prices", ticker)
    cached_data = _cached_data(cached) if cached else None
    ttl = cache_ttl_hours("prices") if ttl_hours is None else ttl_hours
    if cached_data and is_cache_fresh(
        cached, "fetched_at", ttl_hours=ttl, same_day=True
    ):
        return _price_result(cached, cached_data, True, "cache")

    acquired = PRICE_THROTTLER.acquire(ticker)
    if acquired:
        try:
            prices, source = _fetch_live_prices(ticker)
            data = _price_data_from_frame(prices)
            payload = {
                "symbol": ticker,
                "fetched_at": now_iso(),
                "source": source,
                "data": data,
            }
            try:
                write_cache("prices", ticker, payload)
            except OSError as error:
                logger.warning("无法写入行情缓存：%s", error)
            return _price_result(payload, data, False, "live")
        except Exception as error:
            logger.warning("%s 实时行情获取失败：%s", ticker, error)

    if cached_data:
        return _price_result(
            cached, cached_data, True, "cache", PRICE_CACHE_MESSAGE
        )

    return {
        "symbol": ticker,
        "source": "unavailable",
        "data": {"rows": [], "report_date": None, "prices": {}},
        "used_cache": False,
        "cache_time": None,
        "status": "unavailable",
        "message": PRICE_UNAVAILABLE_MESSAGE,
        "output_path": None,
    }


def fetch_closing_prices(symbol: str, return_result=False, ttl_hours=None):
    result = fetch_price_data(symbol, ttl_hours=ttl_hours)
    if return_result:
        return result
    if result["status"] == "unavailable":
        raise RuntimeError(result["message"])
    print(f"Closing prices saved to {result['output_path']}")
    return Path(result["output_path"])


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
