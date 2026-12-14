# SentinelAI 开发提示词汇总

Founder: Yicheng Shen (Student ID: EMF27E006)  
Course: AI Coding in Finance (Fall 2026)  
Project: SentinelAI - AI-Native Portfolio Radar  
GitHub Repository: https://github.com/GraceShen666/SentinelAI

---

## 说明

本文档汇总了在开发 SentinelAI 原型过程中，与 Kimi Code 协作使用的关键提示词（Prompts）。文档用于展示项目设计思路、Agent 分工、容错机制与工作流演进过程，不包含任何 API Key、Token 或敏感配置。

---

## 1. 项目初始化与环境搭建

你好，Kimi。我现在要开发一个名为 SentinelAI 的金融监控项目。请帮我建立以下基础目录结构和文件：

1. 创建一个 `data` 文件夹。
2. 创建一个 `src` 文件夹。
3. 在 `src` 下创建一个 `fetch_data.py`，写一段简单的 Python 代码，利用 yfinance 抓取苹果(AAPL)和微软(MSFT)过去5天的收盘价，并保存为 CSV 文件放到 `data` 文件夹里。
4. 在根目录创建一个 `.gitignore` 文件，帮我忽略 `data/` 文件夹、`__pycache__/` 以及 `.env` 文件。
5. 在根目录创建一个 `README.md`，写上 `# SentinelAI - Your AI Portfolio Radar`。

Kimi，yfinance 的连接如果超时，换用 akshare 进行尝试，确认全流程可行。

## 2. News Agent 初版：规则打分

Kimi，现在公司进入了第二阶段。底层的数据源改用 akshare。现在请创建 `src/fetch_news.py`，完成 News Agent 的功能。

功能要求：

1. 导入 akshare，使用 `ak.stock_news_em(symbol="AAPL")` 抓取最新的 5 条新闻。
2. 提取新闻的标题（title）和发布时间（publish_time）。
3. 写一个基于规则的情绪分析函数 `analyze_sentiment(title)`：
   - 如果标题包含 `涨`、`增`、`突破`、`beat`、`growth` 等词，返回 Positive (1)；
   - 如果包含 `跌`、`亏`、`风险`、`miss`、`fall` 等词，返回 Negative (-1)；
   - 其他返回 Neutral (0)。
4. 将结果保存到 `data/news_analysis.json`，包含股票代码、新闻标题、时间和情绪评分。

## 3. 升级 Agent 智能：过滤噪音 + LLM 优先、规则兜底

Kimi，当前的 `analyze_sentiment` 纯规则函数有点小问题，很多利好新闻（比如“上调目标价”）都被打了 0 分。另外抓到的新闻有些是噪音（比如特斯拉）。我们需要升级 `fetch_news.py`，加入真正的 Agent 智能：

1. 在代码里过滤掉不含“苹果”或“AAPL”的标题，去掉噪音。
2. 废弃纯 if/else 规则。改为：将标题传递给大模型（你可以写一个伪代码占位，或者如果你支持直接调用，就调用 API），让模型输出 1（利好）、-1（利空）或 0（中性）。
3. 保留我们之前写的 if/else 规则作为 Fallback（兜底方案）。

## 4. 标准化 LLM 接入与异常降级

Kimi，现在的关键词打分太死板了。请修改 `src/fetch_news.py`，将打分逻辑升级为“大模型优先，规则兜底”的架构。具体要求如下：

1. 依赖与配置：引入 `openai` 官方 Python 库（如果没有安装，请在代码里提示）。从系统环境变量中读取 `LLM_API_KEY` 和 `LLM_BASE_URL`。
2. 封装 LLM 打分函数 `analyze_sentiment_with_llm(title)`：
   - 使用 OpenAI 兼容格式的客户端初始化。
   - 设定 System Prompt：“你是一个华尔街资深分析师，请阅读这条新闻标题，输出 JSON 格式：包含 sentiment（1代表利好，-1代表利空，0代表中性）和 reason（打分理由）。”
   - 使用 `response_format={"type": "json_object"}` 强制模型输出 JSON，并解析获取 sentiment 的整数。
3. 容错与降级（核心）：使用 `try-except` 包裹 LLM 调用。如果发生任何异常（网络超时、未配置 API Key、JSON 解析失败等），必须在 `except` 块中自动回退调用我们之前写的旧规则函数 `analyze_sentiment(title)`，并打印提示 `[Warning] LLM failed, falling back to rule-based.`
4. 保持原有过滤逻辑：遍历新闻时，过滤噪音的逻辑（没有公司名/代码直接跳过）保持不变，只替换打分环节。

## 5. 批处理重构：解决 429 限流问题

Kimi，为了彻底解决频繁请求触发的 429 限流问题，我们需要把 `fetch_news.py` 从“逐条调用 API”改为“批处理”。请重构该文件：

1. 先收集，后请求：遍历股票池和新闻列表，先完成原有的“过滤噪音”逻辑，把过滤后的有效新闻放入一个列表中，每条新闻带上 `id`（可以用索引）、`title`。
2. 批量调用 LLM：把收集到的新闻列表转换成 JSON 字符串，一次性发给大模型。
3. 修改 System Prompt：告诉大模型：“你是一个华尔街资深分析师，这里有一组新闻。请为每一条新闻判断情感，并返回一个 JSON 数组。数组中每项包含：id（对应输入）、sentiment（1, -1, 0）和 reason（15字以内）。”
4. 解析与匹配：收到大模型返回的 JSON 数组后，将其解析，并根据 id 将分数和理由匹配回原先的新闻数据中。
5. 整体容错（核心）：如果这唯一的一次 API 请求发生异常（比如超时、JSON 解析失败），必须捕获异常，并对整个列表降级调用原有的 `analyze_sentiment(title)` 规则打分，给出默认 reason。

请确保最终写入 `data/news_analysis.json` 的结构与原版保持一致。

## 6. Reason 字段透传与降级文案优化

Kimi，我发现 `src/fetch_news.py` 有个逻辑漏洞。`analyze_sentiment_with_llm` 函数目前只返回了 `sentiment` 分数，把大模型辛苦写出的 `reason`（打分理由）给丢掉了。

请帮我修改这个文件：

1. 修改 `analyze_sentiment_with_llm` 函数，让它同时返回 `sentiment` 和 `reason`（如果没有理由，给一个默认值如 `'无'`）。
2. 在 `except` 降级兜底的分支里，除了返回规则算出的分数，也要返回一句话作为 `reason`。降级时返回的 `reason` 文案为：`'采用本地金融关键词库判定'`。
3. 修改 `fetch_news` 函数，接收这两个返回值，并在生成的 JSON 字典里增加一个键值对：`"reason": reason`。

改完后，请在终端运行一下 `python src/fetch_news.py`，然后把生成的 `data/news_analysis.json` 打印出来给我看看，确保里面有 `reason` 字段。

## 7. 中央主控台 main.py：确定性风控与人类审批

Kimi，现在请在 `src` 目录下新建一个 `main.py`，作为 SentinelAI 的中央主控台。

工作流要求如下：

1. 导入并执行我们写好的抓价格（`fetch_data.py`）和抓新闻（`fetch_news.py`）模块。
2. 【确定性风控代码】：读取新闻分析结果，统计负面新闻（情绪分为 -1）的数量。如果负面新闻 >= 2 条，设置风险等级为 HIGH，并打印红色警告 `⚠️ 极高风险预警：发现多条负面新闻！`；否则风险等级为 NORMAL，打印绿色 `✅ 舆情平稳`。
3. 【生成报告】：写一段代码，把当天的股票价格（读 CSV）和新闻摘要，拼接成一段漂亮的 Markdown 格式文本。
4. 【人类老板审批（最重要）】：在最终保存 Markdown 报告（保存为 `data/daily_report.md`）之前，必须使用 `input()` 暂停程序，在终端询问老板：`【老板审批】以上为今日客户报告，是否同意发布？(输入 Y 批准 / 其他键取消)`。只有我输入 `Y` 时，才将文件真正写入硬盘并打印 `✅ 报告已保存并发布`；否则打印 `❌ 审批未通过，报告作废`。

## 8. 报告渲染升级：展示 AI 分析理由

Kimi，数据源 `news_analysis.json` 现在升级了，每条新闻不仅包含 `sentiment_score`，还包含了一个 `reason` 字段。

请修改 `src/main.py` 的生成报告逻辑，特别是 Markdown 和 HTML 的渲染部分。

我希望在报告里展示新闻时，不仅要有利好/利空的标签，还要把 AI 分析师的理由展示出来。

格式要求类似这样：

`- [利好] 苹果计划推出 HomeView 机器人 (AI 分析：展示了公司对未来智能家居的布局)`

请确保无论是生成 `.md` 还是带 CSS 样式的 `.html`，都能把 `reason` 字段清晰地展示给客户看。

## 9. Skill 封装：金融新闻情绪分析 SOP

Kimi，根据 Skill 规范，请在 `.agents/skills/` 目录下帮我建一个 `sentiment_analysis/SKILL.md`。里面写清楚我们分析金融新闻情绪的 SOP：

1. 过滤掉和股票代码及公司简称无关的噪音。
2. 优先使用大模型阅读标题，捕捉金融黑话（如：beat, miss, upgrade, downgrade, guidance）。
3. 打分必须包含 Evidence 字段。
4. 把打分结果写入 `data/news_analysis.json`。

然后，你在 `fetch_news.py` 里通过读取这个 `SKILL.md` 的要求来执行代码。

## 10. Skill 更新：批处理与优雅降级规范

Kimi，请帮我更新我们项目中已有的金融新闻情绪分析 Skill 文件（请找到对应的 `SKILL.md`，比如 `.agents/skills/sentiment_analysis/SKILL.md`）。

基于我们刚刚在代码中完成的最新重构，请更新该 `SKILL.md` 中的 Workflow 和 Rules，加入以下两条核心规范：

1. 批处理机制：在 Workflow 中明确写出，必须先收集并过滤噪音，然后将有效新闻打包成 JSON 列表，仅发起一次 API 请求。这用于避免触发 429 限流。
2. 优雅降级：在 Fallback 部分明确写出，如果遭遇 API 异常（如 401、402、429 错误），必须捕获异常。降级使用本地 `POSITIVE_KEYWORDS` 和 `NEGATIVE_KEYWORDS` 进行规则打分，并且此时返回给用户的 `reason` 字段统一固定为：`'采用本地金融关键词库判定'`，严禁暴露技术报错给终端客户。

修改完成后，请把更新后的 `SKILL.md` 内容打印出来给我确认。
