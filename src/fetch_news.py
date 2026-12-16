import json
import os
import sys
from pathlib import Path

import akshare as ak

if __package__:
    from .company_resolver import resolve_company
else:
    from company_resolver import resolve_company

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None


DATA_DIR = Path(__file__).resolve().parent.parent / "data"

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


def fetch_news(symbol: str, aliases=None, company_name=None, limit=5):
    symbol = str(symbol).strip().upper()
    if not symbol:
        raise ValueError("股票代码不能为空。")
    if limit < 1:
        raise ValueError("新闻数量限制必须大于 0。")

    raw_terms = [symbol, company_name]
    if aliases:
        raw_terms.extend([aliases] if isinstance(aliases, str) else aliases)

    filter_terms = []
    for value in raw_terms:
        if value is None:
            continue
        term = str(value).strip().casefold()
        if term and term not in filter_terms:
            filter_terms.append(term)

    news = ak.stock_news_em(symbol=symbol)
    if news.empty:
        raise RuntimeError(f"akshare returned no news for {symbol}.")

    required_columns = {"新闻标题", "发布时间"}
    missing_columns = required_columns.difference(news.columns)
    if missing_columns:
        raise RuntimeError(
            f"akshare news for {symbol} is missing columns: "
            f"{', '.join(sorted(missing_columns))}"
        )

    news_items = []
    for _, row in news.iterrows():
        title = str(row["新闻标题"])
        normalized_title = title.casefold()
        if not any(term in normalized_title for term in filter_terms):
            continue

        news_items.append(
            {
                "id": len(news_items),
                "symbol": symbol,
                "title": title,
                "publish_time": str(row["发布时间"]),
            }
        )
        if len(news_items) >= limit:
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


def save_news_results(results, output_path=None):
    path = (
        Path(output_path)
        if output_path is not None
        else DATA_DIR / "news_analysis.json"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return path


def main(symbol: str, aliases=None, company_name=None, limit=5):
    results = fetch_news(symbol, aliases, company_name, limit)
    output_path = save_news_results(results)
    print(f"Saved {len(results)} news items to {output_path}")
    return results


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("用法：python src/fetch_news.py <公司名称或股票代码>")
        raise SystemExit(2)

    try:
        company = resolve_company(sys.argv[1])
        main(company["symbol"], aliases=company["aliases"])
    except Exception as error:
        print(f"获取新闻失败：{error}")
        raise SystemExit(1) from None
