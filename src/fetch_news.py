import json
import os
from pathlib import Path

import akshare as ak

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None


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


def analyze_news_batch(news_items):
    if not news_items:
        return {}

    try:
        if OpenAI is None:
            raise ImportError(
                "openai 库未安装，请运行：python -m pip install openai"
            )

        api_key = os.environ.get("LLM_API_KEY")
        base_url = os.environ.get("LLM_BASE_URL")
        if not api_key or not base_url:
            raise ValueError("请配置环境变量 LLM_API_KEY 和 LLM_BASE_URL")

        request_items = [
            {"id": item["id"], "title": item["title"]} for item in news_items
        ]
        client = OpenAI(api_key=api_key, base_url=base_url, timeout=30.0)
        response = client.chat.completions.create(
            model=os.environ.get("LLM_MODEL", "gpt-4o-mini"),
            messages=[
                {
                    "role": "system",
                    "content": (
                        "你是一个华尔街资深分析师，这里有一组新闻。"
                        "请为每一条新闻判断情感，并返回一个 JSON 数组。"
                        "数组中每项包含：id（对应输入），sentiment (1, -1, 0) "
                        "和 reason（15字以内）。只返回 JSON 数组，不要包含其他内容。"
                    ),
                },
                {
                    "role": "user",
                    "content": json.dumps(request_items, ensure_ascii=False),
                },
            ],
        )
        batch_results = json.loads(response.choices[0].message.content)
        if not isinstance(batch_results, list):
            raise ValueError("LLM 返回值不是 JSON 数组")

        analyses = {}
        for result in batch_results:
            news_id = int(result["id"])
            if news_id in analyses:
                raise ValueError(f"LLM 返回了重复的新闻 ID：{news_id}")
            sentiment = int(result["sentiment"])
            if sentiment not in (-1, 0, 1):
                raise ValueError(f"无效的 sentiment 值：{sentiment}")
            reason = str(result.get("reason") or "无")
            analyses[news_id] = (sentiment, reason)

        expected_ids = {item["id"] for item in news_items}
        if set(analyses) != expected_ids:
            raise ValueError("LLM 返回的新闻 ID 与输入不匹配")
        return analyses
    except Exception as error:
        print("[Warning] Batch LLM failed, falling back to rule-based for all news.")
        print(f"[Warning] {error}")
        return {
            item["id"]: (
                analyze_sentiment(item["title"]),
                "采用本地金融关键词库判定",
            )
            for item in news_items
        }


def fetch_news(watchlist=companies, limit=5):
    news_items = []
    for symbol, company_name in watchlist.items():
        news = ak.stock_news_em(symbol=symbol)
        if news.empty:
            raise RuntimeError(f"akshare returned no news for {symbol}.")

        company_news_count = 0
        for _, row in news.iterrows():
            title = str(row["新闻标题"])
            normalized_title = title.casefold()
            if (
                symbol.casefold() not in normalized_title
                and company_name not in title
            ):
                continue

            news_items.append(
                {
                    "id": len(news_items),
                    "symbol": symbol,
                    "title": title,
                    "publish_time": str(row["发布时间"]),
                }
            )
            company_news_count += 1
            if company_news_count >= limit:
                break

    analyses = analyze_news_batch(news_items)
    results = []
    for item in news_items:
        sentiment, reason = analyses[item["id"]]
        results.append(
            {
                "symbol": item["symbol"],
                "title": item["title"],
                "publish_time": item["publish_time"],
                "sentiment_score": sentiment,
                "reason": reason,
            }
        )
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
