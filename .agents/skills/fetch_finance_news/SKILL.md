---
name: fetch_finance_news
description: 使用 AkShare 抓取并过滤股票新闻，将有效新闻批量打包后仅调用一次大模型，并在大模型异常时使用本地金融关键词规则降级打分。适用于财经新闻采集、舆情分析和每日投研报告任务。
---

# 股票新闻抓取与情绪分析

## 适用场景

需要根据股票代码和公司名称获取新闻，并生成结构化、可持久化的舆情数据时，按以下流程执行。

## Workflow

1. 遍历观察列表，使用 AkShare 抓取各标的新闻，检查返回数据非空且包含所需字段。
2. **先完成所有标的的新闻收集和噪音过滤**，保留标题中包含股票代码或公司名称的有效新闻，并为每条新闻分配唯一 `id`。
3. **将本批次全部有效新闻打包成一个 JSON 列表**，列表项至少包含 `id` 和 `title`。不得按标的或单条新闻拆分请求。
4. **整个批次仅发起一次大模型 API 请求**，要求模型返回 JSON 数组，每项包含 `id`、`sentiment` 和 `reason`。没有有效新闻时不发起请求。
5. 解析并校验整批结果：返回值必须是数组，新闻 ID 必须与输入完整对应且不得重复，`sentiment` 只能为 `-1`、`0` 或 `1`。
6. API 调用或结果校验失败时，对整批新闻执行本地关键词规则降级，具体遵循 `Rules` 中的 `Fallback` 部分。
7. 按新闻 `id` 组装结构化结果，保留情绪分数和分析理由，并以 UTF-8 保存。

## Rules

### 1. 调用 AkShare 抓取新闻

安装并导入 AkShare：

```bash
python -m pip install akshare
```

```python
import akshare as ak

news = ak.stock_news_em(symbol="AAPL")
```

返回值为 `pandas.DataFrame`，常用字段包括：

- `新闻标题`：新闻标题，用于匹配标的和情绪分析。
- `发布时间`：发布时间，用于展示和持久化。

抓取后先判断 `news.empty`。若为空，应抛出清晰的错误或返回空结果，避免后续静默生成误导性报告。遍历数据时使用 `news.iterrows()`，并将字段转换为字符串，防止缺失值或类型差异影响处理。

### 2. 收集并过滤噪音

为每个标的维护股票代码和公司名称，例如：

```python
companies = {"AAPL": "苹果", "MSFT": "微软"}
```

只保留标题中包含股票代码或公司名称的新闻。匹配股票代码前统一使用 `casefold()` 转为小写，公司名称直接按原文匹配：

```python
title = str(row["新闻标题"])
normalized_title = title.casefold()

if symbol.casefold() not in normalized_title and company_name not in title:
    continue
```

过滤时遵循以下原则：

- 同时支持代码和公司中文名，减少遗漏。
- 不相关宏观新闻、其他公司新闻直接跳过。
- 每个标的限制保留数量，避免单一公司占据全部报告。
- 数据量较大或跨接口合并时，可按“股票代码 + 标题 + 发布时间”去重。
- 必须先收集并过滤完全部候选新闻，再构造批量请求；禁止在遍历新闻时逐条调用大模型。

有效新闻使用统一的内部结构，并通过递增索引分配唯一 `id`：

```python
news_items.append(
    {
        "id": len(news_items),
        "symbol": symbol,
        "title": title,
        "publish_time": str(row["发布时间"]),
    }
)
```

### 3. 批量调用大模型

安装 OpenAI Python 库，并允许未安装时进入规则兜底：

```bash
python -m pip install openai
```

```python
import json
import os

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None
```

通过环境变量配置大模型服务，不要把密钥写入代码或持久化结果：

- `LLM_API_KEY`：必填，API 密钥。
- `LLM_BASE_URL`：必填，OpenAI 兼容接口地址。
- `LLM_MODEL`：选填，模型名称，默认 `gpt-4o-mini`。

将全部有效新闻转换为 JSON 列表，一次请求完成整批分析：

```python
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
```

评分约定：

- `1`：正面或利好新闻。
- `-1`：负面或利空新闻。
- `0`：中性或无法判断。

大模型调用成功时，直接使用通过校验的分数和理由，不得再用关键词规则覆盖。理由缺失或为空时，将 `reason` 设为 `"无"`。

### Fallback

必须捕获大模型调用和结果校验过程中的异常，避免单批新闻分析失败中断整个抓取流程。以下情况均须进入本地规则降级：

- API 返回 `401`、`402`、`429` 等 HTTP 错误。
- 请求失败、超时、网络异常或接口返回结构不完整。
- 未安装 `openai` 库，或未配置必需的环境变量。
- 返回内容不是有效 JSON 或 JSON 数组。
- 返回 ID 缺失、重复或与输入不完整对应。
- 缺少 `sentiment`，`sentiment` 无法转为整数，或取值不属于 `-1`、`0`、`1`。

降级时必须遵守：

1. 保留终端 `[Warning]` 警告和原始异常信息，便于后台排错。
2. 对本批次每条有效新闻调用 `analyze_sentiment(title)`，使用本地 `POSITIVE_KEYWORDS` 和 `NEGATIVE_KEYWORDS` 进行规则打分。
3. 所有降级结果的 `reason` 统一固定为 **`"采用本地金融关键词库判定"`**，不得把 API 错误码、异常堆栈或技术化降级说明返回给客户报告。
4. 批量 API 请求失败时，不得改为逐条重试 API；直接使用本地规则完成本批次全部分析。

本地关键词规则如下，对标题执行大小写归一化后进行子串匹配：

```python
POSITIVE_KEYWORDS = ("涨", "增", "突破", "beat", "growth", "上调", "超预期", "增持")
NEGATIVE_KEYWORDS = ("跌", "亏", "风险", "miss", "fall", "下调", "减持", "不及预期")


def analyze_sentiment(title):
    normalized_title = title.casefold()
    if any(keyword in normalized_title for keyword in POSITIVE_KEYWORDS):
        return 1
    if any(keyword in normalized_title for keyword in NEGATIVE_KEYWORDS):
        return -1
    return 0
```

规则按顺序执行，正面规则优先。新增关键词时应保持同一规则体系，并注意“增长”“下调”等词语可能与否定语境组合，规则评分仅表示标题关键词判断。

### 4. 输出结构化结果

批量分析完成后，按新闻 `id` 接收分数和理由，每条新闻保留以下字段：

```python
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
```

将所有标的的结果合并为列表，并用 UTF-8 编码保存为 JSON：

```python
import json
from pathlib import Path

output_path = Path("data/news_analysis.json")
output_path.parent.mkdir(parents=True, exist_ok=True)
output_path.write_text(
    json.dumps(results, ensure_ascii=False, indent=2),
    encoding="utf-8",
)
```

使用 `ensure_ascii=False` 保留可读中文，使用 `indent=2` 便于检查和调试。下游主控程序可统计 `sentiment_score == -1` 的数量，执行确定性风险预警。

## 执行检查

完成后至少确认：

1. AkShare 返回的数据非空，所需列存在。
2. 标题过滤同时覆盖代码和公司名称，每个标的的新闻数量限制生效。
3. 所有有效新闻已打包为一个 JSON 列表，整个批次只发起一次 API 请求；空列表不发起请求。
4. 大模型配置完整且调用成功时，直接使用其返回并通过校验的分数和理由，规则打分不参与覆盖；理由缺失或为空时使用 `"无"`。
5. 大模型返回 `1`、`-1`、`0` 时能正确解析；ID 不匹配、重复 ID、无效 JSON 或缺失 `sentiment` 会触发整批规则兜底。
6. API 返回 `401`、`402`、`429`，以及未安装依赖、缺少环境变量、请求失败或超时时，流程打印警告并继续。
7. 所有降级结果的分数来自本地关键词规则，`reason` 均严格等于 `"采用本地金融关键词库判定"`。
8. 兜底规则对正面、负面和中性标题分别得到 `1`、`-1`、`0`。
9. 输出解包批量分析结果，同时包含 `sentiment_score` 和 `reason`，JSON 使用 UTF-8 保存且中文可正常阅读。
