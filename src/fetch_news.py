import json
from pathlib import Path

import akshare as ak


companies = {"AAPL": "苹果", "MSFT": "微软"}

POSITIVE_KEYWORDS = ("涨", "增", "突破", "beat", "growth", "上调", "超预期", "增持")
NEGATIVE_KEYWORDS = ("跌", "亏", "风险", "miss", "fall", "下调", "减持", "不及预期")


def analyze_sentiment(title):
    normalized_title = title.casefold()
    if any(keyword in normalized_title for keyword in POSITIVE_KEYWORDS):
        return 1
    if any(keyword in normalized_title for keyword in NEGATIVE_KEYWORDS):
        return -1
    return 0


def fetch_news(watchlist=companies, limit=5):
    results = []
    for symbol, company_name in watchlist.items():
        news = ak.stock_news_em(symbol=symbol)
        if news.empty:
            raise RuntimeError(f"akshare returned no news for {symbol}.")

        company_results = []
        for _, row in news.iterrows():
            title = str(row["新闻标题"])
            normalized_title = title.casefold()
            if (
                symbol.casefold() not in normalized_title
                and company_name not in title
            ):
                continue

            company_results.append(
                {
                    "symbol": symbol,
                    "title": title,
                    "publish_time": str(row["发布时间"]),
                    "sentiment_score": analyze_sentiment(title),
                }
            )
            if len(company_results) >= limit:
                break
        results.extend(company_results)
    return results


def main():
    results = fetch_news()
    data_dir = Path(__file__).resolve().parent.parent / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    output_path = data_dir / "news_analysis.json"
    output_path.write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Saved {len(results)} news items to {output_path}")


if __name__ == "__main__":
    main()
