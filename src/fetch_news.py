import hashlib
import json
import logging
import os
import sys
from pathlib import Path

import akshare as ak

if __package__:
    from .cache_utils import (
        SymbolThrottler,
        cache_ttl_hours,
        is_cache_fresh,
        now_iso,
        read_cache,
        write_cache,
    )
    from .company_resolver import resolve_company
else:
    from cache_utils import (
        SymbolThrottler,
        cache_ttl_hours,
        is_cache_fresh,
        now_iso,
        read_cache,
        write_cache,
    )
    from company_resolver import resolve_company

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None


logger = logging.getLogger(__name__)
DATA_DIR = Path(__file__).resolve().parent.parent / "data"
PROMPT_VERSION = "news-sentiment-v1"
FALLBACK_REASON = "采用本地金融关键词库判定"
NEWS_CACHE_MESSAGE = "实时新闻暂时不可用，当前展示最近一次缓存数据"
NEWS_UNAVAILABLE_MESSAGE = "新闻数据不可用，无法确认舆情风险"

POSITIVE_KEYWORDS = ("涨", "增", "突破", "beat", "growth", "上调", "超预期", "增持")
NEGATIVE_KEYWORDS = ("跌", "亏", "风险", "miss", "fall", "下调", "减持", "不及预期")


def _throttle_seconds(environment_name):
    try:
        return max(0.0, float(os.environ.get(environment_name, "60")))
    except ValueError:
        return 60.0


NEWS_THROTTLER = SymbolThrottler(
    _throttle_seconds("SENTINEL_NEWS_THROTTLE_SECONDS")
)
LLM_THROTTLER = SymbolThrottler(_throttle_seconds("SENTINEL_LLM_THROTTLE_SECONDS"))


class BatchAnalysisResult(dict):
    def __init__(self, values=None, fallback_used=False):
        super().__init__(values or {})
        self.fallback_used = fallback_used


def analyze_sentiment(title):
    normalized_title = title.casefold()
    if any(keyword in normalized_title for keyword in POSITIVE_KEYWORDS):
        return 1
    if any(keyword in normalized_title for keyword in NEGATIVE_KEYWORDS):
        return -1
    return 0


def _fallback_analysis(news_items):
    return BatchAnalysisResult(
        {
            item["id"]: (
                analyze_sentiment(item["title"]),
                FALLBACK_REASON,
            )
            for item in news_items
        },
        fallback_used=True,
    )


def analyze_news_batch(news_items):
    if not news_items:
        return BatchAnalysisResult()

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
        model = os.environ.get("LLM_MODEL", "gpt-4o-mini")
        client = OpenAI(api_key=api_key, base_url=base_url, timeout=30.0)
        response = client.chat.completions.create(
            model=model,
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
        return BatchAnalysisResult(analyses)
    except Exception as error:
        logger.warning("批量 LLM 分析失败，启用本地关键词规则：%s", error)
        print("[Warning] Batch LLM failed, falling back to rule-based for all news.")
        print(f"[Warning] {error}")
        return _fallback_analysis(news_items)


def _news_fingerprint(news_items):
    canonical_items = [
        {
            "id": item["id"],
            "symbol": item.get("symbol", ""),
            "title": item.get("title", ""),
            "publish_time": item.get("publish_time", ""),
        }
        for item in news_items
    ]
    serialized = json.dumps(
        canonical_items, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def _analysis_cache_matches(payload, news_hash, model):
    return bool(
        payload
        and payload.get("news_hash") == news_hash
        and payload.get("model") == model
        and payload.get("prompt_version") == PROMPT_VERSION
        and isinstance(payload.get("items"), list)
        and isinstance(payload.get("analyzed_at"), str)
    )


def analyze_news_with_cache(symbol: str, news_items):
    model = os.environ.get("LLM_MODEL", "gpt-4o-mini")
    news_hash = _news_fingerprint(news_items)
    cached = read_cache("analysis", symbol)
    if _analysis_cache_matches(cached, news_hash, model):
        return {
            "items": cached["items"],
            "used_cache": True,
            "cache_time": cached["analyzed_at"],
            "fallback_used": bool(cached.get("fallback_used", False)),
            "status": "cache",
        }

    if news_items and not LLM_THROTTLER.acquire(symbol):
        logger.warning("%s LLM 请求过于频繁，启用本地关键词规则", symbol)
        analyses = _fallback_analysis(news_items)
    else:
        analyses = analyze_news_batch(news_items)

    items = []
    for item in news_items:
        sentiment, reason = analyses[item["id"]]
        items.append(
            {
                "id": item["id"],
                "symbol": item["symbol"],
                "title": item["title"],
                "publish_time": item["publish_time"],
                "sentiment_score": sentiment,
                "reason": reason,
            }
        )

    fallback_used = bool(getattr(analyses, "fallback_used", False))
    payload = {
        "symbol": symbol,
        "analyzed_at": now_iso(),
        "model": model,
        "prompt_version": PROMPT_VERSION,
        "news_hash": news_hash,
        "source": "local_keywords" if fallback_used else "llm",
        "items": items,
        "fallback_used": fallback_used,
    }
    try:
        write_cache("analysis", symbol, payload)
    except OSError as error:
        logger.warning("无法写入情绪分析缓存：%s", error)
    return {
        "items": items,
        "used_cache": False,
        "cache_time": None,
        "fallback_used": fallback_used,
        "status": "fallback" if fallback_used else "live",
    }


def _filter_terms(symbol, aliases=None, company_name=None):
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
    return filter_terms


def _filter_news(news, symbol, filter_terms, limit):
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
    return news_items


def _cached_news_items(payload, limit):
    items = payload.get("items")
    if not isinstance(items, list):
        return None
    normalized_items = []
    for index, item in enumerate(items[:limit]):
        if not isinstance(item, dict) or not item.get("title"):
            return None
        normalized_items.append(
            {
                "id": index,
                "symbol": str(item.get("symbol") or payload.get("symbol")),
                "title": str(item["title"]),
                "publish_time": str(item.get("publish_time") or "发布时间未知"),
            }
        )
    return normalized_items


def _news_base_result(symbol, payload, items, used_cache, status, message=None):
    return {
        "symbol": symbol,
        "source": payload.get("source") if payload else "unavailable",
        "raw_items": items,
        "used_cache": used_cache,
        "cache_time": payload.get("fetched_at") if used_cache and payload else None,
        "status": status,
        "message": message,
    }


def fetch_news_result(
    symbol: str, aliases=None, company_name=None, limit=5, ttl_hours=None
):
    symbol = str(symbol).strip().upper()
    if not symbol:
        raise ValueError("股票代码不能为空。")
    if limit < 1:
        raise ValueError("新闻数量限制必须大于 0。")

    filter_terms = _filter_terms(symbol, aliases, company_name)
    cached = read_cache("news", symbol)
    cached_items = _cached_news_items(cached, limit) if cached else None
    ttl = cache_ttl_hours("news") if ttl_hours is None else ttl_hours
    if cached_items is not None and is_cache_fresh(
        cached, "fetched_at", ttl_hours=ttl, same_day=True
    ):
        news_result = _news_base_result(
            symbol, cached, cached_items, True, "cache"
        )
    else:
        acquired = NEWS_THROTTLER.acquire(symbol)
        news_result = None
        if acquired:
            try:
                raw_news = ak.stock_news_em(symbol=symbol)
                news_items = _filter_news(raw_news, symbol, filter_terms, limit)
                payload = {
                    "symbol": symbol,
                    "fetched_at": now_iso(),
                    "source": "akshare.stock_news_em",
                    "items": news_items,
                }
                try:
                    write_cache("news", symbol, payload)
                except OSError as error:
                    logger.warning("无法写入新闻缓存：%s", error)
                news_result = _news_base_result(
                    symbol, payload, news_items, False, "live"
                )
            except Exception as error:
                logger.warning("%s 实时新闻获取失败：%s", symbol, error)

        if news_result is None and cached_items is not None:
            news_result = _news_base_result(
                symbol, cached, cached_items, True, "cache", NEWS_CACHE_MESSAGE
            )

    if news_result is None:
        return {
            "symbol": symbol,
            "source": "unavailable",
            "items": [],
            "raw_items": [],
            "used_cache": False,
            "cache_time": None,
            "status": "unavailable",
            "message": NEWS_UNAVAILABLE_MESSAGE,
            "analysis_used_cache": False,
            "analysis_cache_time": None,
            "analysis_status": "unavailable",
            "fallback_used": False,
        }

    analysis = analyze_news_with_cache(symbol, news_result["raw_items"])
    news_result.update(
        {
            "items": analysis["items"],
            "analysis_used_cache": analysis["used_cache"],
            "analysis_cache_time": analysis["cache_time"],
            "analysis_status": analysis["status"],
            "fallback_used": analysis["fallback_used"],
        }
    )
    return news_result


def fetch_news(
    symbol: str,
    aliases=None,
    company_name=None,
    limit=5,
    return_result=False,
    ttl_hours=None,
):
    result = fetch_news_result(
        symbol,
        aliases=aliases,
        company_name=company_name,
        limit=limit,
        ttl_hours=ttl_hours,
    )
    return result if return_result else result["items"]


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
    result = fetch_news_result(symbol, aliases, company_name, limit)
    output_path = save_news_results(result["items"])
    if result["status"] == "unavailable":
        print(result["message"])
    else:
        print(f"Saved {len(result['items'])} news items to {output_path}")
    return result["items"]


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
