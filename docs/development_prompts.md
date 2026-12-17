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

## 11. 动态公司查询与后端重构


Kimi，我准备把 SentinelAI 从命令行原型升级成可交互 Web 产品。现在先重构后端，让它支持用户输入任意公司名称或股票代码，而不是只支持 AAPL/MSFT。

请先阅读 `src/fetch_data.py`、`src/fetch_news.py`、`src/main.py`，然后完成以下修改：

1. 新增公司解析函数 `resolve_company(query) -> dict`，放在合适的位置，例如 `src/company_resolver.py`。
   - 输入可以是股票代码（如 AAPL、TSLA、NVDA）或公司名称（如 苹果、微软、特斯拉、英伟达、Apple、Tesla）。
   - 返回包含 `symbol`、`display_name`、`aliases` 的字典。
   - 先内置常见公司映射：AAPL/苹果/Apple、MSFT/微软/Microsoft、TSLA/特斯拉/Tesla、NVDA/英伟达/Nvidia、AMZN/亚马逊、GOOGL/谷歌、META、BABA/阿里巴巴、NFLX/奈飞 等。
   - 如果输入像美股代码（1–5 个大写字母），允许直接作为 symbol 处理，aliases 至少包含该代码和原输入。
   - 如果无法识别，抛出清晰错误，交给调用方处理。

2. 修改 `fetch_data.py` 和 `fetch_news.py`，让它们不再依赖硬编码的 `companies = {"AAPL": "苹果", "MSFT": "微软"}`，而是接收 `symbol` 和 `aliases/company_name` 参数。
   - 保留现有美股 akshare 接口可用（如 `stock_us_hist_em`）。
   - 新闻过滤逻辑改为：标题包含 symbol 或任意 alias 才保留。
   - 批量 LLM 打分、异常降级、`reason` 文案“采用本地金融关键词库判定”等逻辑保持不变。

3. 把 `main.py` 的核心流程重构为可调用函数，例如：
   `run_pipeline(query: str, require_cli_approval: bool = False) -> dict`
   返回风险等级、报告内容/路径、解析后的公司信息等。
   - `require_cli_approval=False` 时不要用 `input()` 阻塞，供 Web 后端调用。
   - 原命令行运行 `python src/main.py` 仍尽量可用，或通过参数切换 CLI 审批模式。

4. 保持错误处理：网络失败、akshare 限流、LLM 失败、无效公司输入都要被捕获，返回友好错误信息，不能崩溃。

修改后请运行语法检查，并说明改了哪些文件。

## 12. 早期 Flask Web 前端与网页审批流

Kimi，后端动态查询完成后，请为 SentinelAI 增加一个 Flask Web 前端，实现“用户输入公司 -> 生成报告预览 -> 人类老板审批发布”的交互流程。

要求：

1. 新增 `app.py`，使用 Flask，默认监听 127.0.0.1:5000。
2. 在 `templates/` 下新增：
   - `index.html`：输入公司名称或股票代码的页面，带简单金融风格 CSS。
   - `report_preview.html`：展示生成的价格摘要、新闻情绪列表（包含 AI reason）、风险等级、完整报告预览。
3. 新增路由：
   - `GET /`：显示输入表单。
   - `POST /run`：调用 `run_pipeline(query, require_cli_approval=False)`，生成预览页；如果输入无效或抓取失败，显示友好错误信息，不显示 traceback。
   - `POST /approve`：人类点击“批准发布”后，把报告正式保存到 `output/daily_report_<SYMBOL>.html` 和 `data/` 对应位置，并显示发布成功页。
   - `POST /cancel`：取消发布，显示已取消状态。
4. 审批机制：
   - Web 模式下不能使用命令行 `input()` 阻塞。
   - 审批动作通过网页按钮完成，并在页面显示“等待老板审批 / 已批准 / 已取消”。
   - 保留 CLI 模式作为备用。
5. 用户体验：
   - 首页输入框 placeholder 示例：`AAPL、TSLA、NVDA、苹果、特斯拉`。
   - 显示加载提示，避免用户以为卡死。
   - 复用现有专业 HTML/CSS 报告样式，不要破坏原有排版。
6. 依赖：
   - 如果需要 `flask`，在 README 的依赖说明中加入 `pip install flask`。
   - 不要写死任何 API Key，继续从环境变量读取。

修改完成后，请检查 Flask 路由和模板语法，并告诉我启动命令。

## 13. Streamlit 前端迁移(Flask Web 前端使用受阻，故改用Streanlit进行开发)

Kimi，请帮我把 SentinelAI 的 main.py 中的 run_pipeline 函数，改造成一个 Streamlit 应用。用户可以在网页上输入公司名称或代码，点击按钮后调用 run_pipeline，然后在页面上展示返回的风险等级、价格摘要、新闻情绪列表和完整的 HTML 报告。请把所有代码写在一个 streamlit_app.py 文件里。

## 14. 统一缓存、节流与降级恢复

Kimi，现在 SentinelAI 已经可以前后端联调，但测试时遇到两个稳定性问题：
1. 东方财富 push2 行情接口会临时限流，报错大意为“当前 IP 被临时限流，首次约 5 分钟恢复，反复触发可能 40 分钟以上，等待期间不要重复调用”。
2. 新闻接口也可能限流，LLM API 也可能出现 401 / 402 / 429 等异常。

请为整个项目统一增加“缓存 + 节流 + 降级恢复”机制，覆盖价格、新闻、LLM 情绪分析和舆情风险。请先阅读现有的 `fetch_data.py`、`fetch_news.py`、`main.py` 以及当前前端文件，再按现有架构修改，不要破坏现有 UI 风格和 CLI 模式。

一、统一缓存目录与工具
1. 在 `src/` 下新增缓存工具模块，例如 `src/cache_utils.py`，统一处理 JSON 读写、时间戳、TTL 判断。
2. 缓存目录：
   - 价格缓存：`data/cache/prices/<SYMBOL>.json`
   - 新闻缓存：`data/cache/news/<SYMBOL>.json`
   - 情绪分析缓存：`data/cache/analysis/<SYMBOL>.json`
   - 风险快照：`data/cache/risk/<SYMBOL>.json`
3. 所有缓存 JSON 至少包含：
   - symbol
   - fetched_at / analyzed_at / computed_at（ISO 时间）
   - source
   - data / items / risk 等业务字段
   - used_cache 标记由调用方返回，不要写死在缓存文件里。
4. TTL 可配置，默认建议 6 小时；同一交易日内可复用，避免短时间重复请求。

二、价格数据缓存与降级
1. 获取价格时先读 `data/cache/prices/<SYMBOL>.json`：
   - 缓存未过期：直接返回缓存，不调用东方财富接口。
   - 缓存过期：尝试实时抓取；抓取失败但旧缓存存在，返回旧缓存，并标记 `used_cache=True`、`cache_time`、友好提示“实时行情暂时不可用，当前展示最近一次缓存数据”。
   - 实时失败且无缓存：返回友好错误，不要抛出大段 traceback。
2. 增加请求节流：同一 symbol 短时间内不要重复调用行情接口；前端请求期间按钮保持 disabled，避免用户连点。
3. 页面与报告显示数据状态：
   - 实时行情：显示“实时行情”
   - 缓存行情：显示“缓存行情（更新时间：...）”
   - 不可用：显示红色友好提示。

三、新闻与 LLM 情绪缓存
1. 新闻抓取先读 `data/cache/news/<SYMBOL>.json`：
   - 未过期直接复用，不重复调用 `ak.stock_news_em`。
   - 过期后尝试实时抓取；失败但旧缓存存在时使用旧缓存，并标记 `used_cache=True`、`cache_time`。
   - 实时失败且无缓存时，不要让程序崩溃，进入“舆情数据不可用”状态。
2. LLM 情绪分析缓存到 `data/cache/analysis/<SYMBOL>.json`：
   - 保存 symbol、analyzed_at、model、prompt_version、items（title、sentiment_score、reason）、fallback_used。
   - 如果新闻列表未变化，且 model / prompt_version 一致，直接复用缓存，不重复调用 LLM。
   - 保留现有批处理机制：有效新闻打包成一次 JSON 请求。
3. LLM 异常降级：
   - 401、402、429、超时、JSON 解析失败等都要捕获。
   - 降级到本地 `POSITIVE_KEYWORDS` / `NEGATIVE_KEYWORDS` 规则打分。
   - 客户端展示的 reason 统一为：“采用本地金融关键词库判定”。
   - 真实技术报错只写入后端日志或内部字段，不要暴露给客户报告。
   - 降级结果也要写入 analysis 缓存，并记录 `fallback_used=True`。

四、风险等级必须由确定性代码计算
1. 风险等级不要直接缓存一个黑盒结论。
2. 风险等级必须由 `main.py` 或 controller 中的确定性代码，根据已分析的新闻列表重新计算：
   - negative_count
   - risk_level（HIGH / NORMAL / UNKNOWN 或 DATA_UNAVAILABLE）
   - rule_version
   - computed_at
3. 关键原则：
   - 如果无实时新闻且无缓存，风险不能显示为 NORMAL。
   - 必须显示 `UNKNOWN` 或 `DATA_UNAVAILABLE`，并提示“新闻数据不可用，无法确认舆情风险”。
   - “没查到”不等于“没风险”。

五、前端展示与请求控制
1. 页面上为价格和新闻/舆情分别显示数据状态：
   - 实时数据
   - 缓存数据（时间）
   - 数据不可用
2. 新闻列表继续展示：
   - sentiment 标签
   - 标题
   - AI reason
   - 发布时间
3. 风险卡片在数据不可用时显示“未知/不可用”，不能用绿色 NORMAL 误导。
4. 前端提交按钮在请求期间 disabled，避免重复点击；后端也做同 symbol 短时间节流。

六、测试
请实际检查以下场景：
1. 第一次查询 TSLA：成功抓取价格和新闻，调用 LLM，写入缓存。
2. 第二次查询 TSLA：优先复用缓存，不重复请求行情、新闻和 LLM。
3. 模拟价格接口失败但存在旧缓存：页面显示缓存行情，报告仍能生成。
4. 模拟新闻接口失败但存在旧缓存：使用缓存新闻和缓存情绪。
5. 模拟 LLM 失败：降级关键词规则，reason 为“采用本地金融关键词库判定”。
6. 模拟无缓存且价格/新闻失败：页面显示友好错误，不崩溃；舆情风险为 UNKNOWN / DATA_UNAVAILABLE，不能当作 NORMAL。
7. 重复点击查询不会连续触发东方财富接口。

七、更新 README
在 README 的 Failure Recovery / Harness Engineering 部分补充：
- 价格、新闻、LLM 分析、风险快照均有本地缓存。
- 数据源限流时自动使用缓存并明确标注。
- LLM 失败时自动降级到本地关键词规则。
- 无缓存且数据不可用时，风险标记为 DATA_UNAVAILABLE，绝不静默视为正常。
- 缓存和节流用于避免触发东方财富临时 IP 限流。

完成后请告诉我：
- 修改了哪些文件；
- 缓存路径和 TTL；
- 降级顺序；
- 测试结果。

## 15. Streamlit 报告日期与摘要卡片修复

Kimi，Streamlit 页面现在有两个小问题，请检查 `streamlit_app.py` 和 `src/main.py` 并修复，保持现有金融风格，不要重写整个页面。

问题一：报告日期显示为“未知”
截图里顶部四个摘要卡片中，“报告日期”显示为“未知”。
请修复：
1. 报告日期优先取价格数据里最新交易日的日期（例如价格 CSV/DataFrame 中的 `Date` 或 `日期` 列）。
2. 如果价格数据没有日期字段、或行情来自缓存但没有日期，则回退使用当前系统日期，格式统一为 `YYYY-MM-DD`。
3. 确保 `report_date` 从 `main.py` 的 pipeline 返回结果，并正确传给 `streamlit_app.py`，同时也写入生成的 Markdown/HTML 报告。
4. 不要简单用“未知”作为默认展示；只有在完全没有报告生成时间时，才显示当前日期。

问题二：摘要卡片文字被截断
截图里“风险等级”显示为 `NORMAL（正...`，后面被省略号截断。原因是卡片宽度不足或样式设置了不换行/溢出隐藏。
请修复：
1. 检查四个摘要卡片（风险等级、负面新闻、新闻总数、报告日期）的列宽比例和 CSS，避免使用固定过小宽度、`white-space: nowrap`、`overflow: hidden`、`text-overflow: ellipsis` 导致截断。
2. 建议将风险等级主值缩短为 `NORMAL` / `HIGH` / `UNKNOWN` / `DATA_UNAVAILABLE`，中文解释放在下方小字或 tooltip，不要塞进同一个大字号值里。
3. 保证在常见窗口宽度和窄屏下，四个卡片文字都能完整显示；必要时允许换行或调整字号。
4. 保持四个卡片视觉平衡，不要因为风险等级文字太长挤掉其他卡片。

修改后请实际检查：
1. 输入 TSLA 或 苹果，顶部“报告日期”显示为 `YYYY-MM-DD`，不是“未知”。
2. “风险等级”完整显示，不再出现 `NORMAL（正...` 这样的截断。
3. 窄窗口或移动端宽度下也不截断。
4. 生成的 Markdown/HTML 报告中日期也一致。

最后告诉我修改了哪些文件、日期来源逻辑和布局调整方式。

## 16. 报告按公司代码和日期命名

Kimi，还有一个关键问题：现在保存报告时文件名固定使用 `daily_report`，例如 `daily_report.html` / `daily_report.md`。这样查询不同公司时会互相覆盖，不符合“支持任意公司查询”的产品设计。

请统一修复报告保存逻辑，要求如下：

一、报告文件名必须包含公司代码和日期
1. 不要把不同公司的报告都保存成同一个 `daily_report.html` 或 `daily_report.md`。
2. 文件名规则改为：
   - HTML：`daily_report_<SYMBOL>_<YYYY-MM-DD>.html`
   - Markdown：`daily_report_<SYMBOL>_<YYYY-MM-DD>.md`
   - 如需保存报告数据：`daily_report_<SYMBOL>_<YYYY-MM-DD>.json`
3. `<SYMBOL>` 使用解析后的股票代码，例如 `AAPL`、`TSLA`、`NVDA`；做大小写统一和非法字符清理。
4. `<YYYY-MM-DD>` 优先使用报告日期；如果报告日期不可用，则使用当前系统日期。
5. 例如查询特斯拉后应保存为：
   - `output/daily_report_TSLA_2026-12-17.html`
   - `data/daily_report_TSLA_2026-12-17.md`
   不要把苹果和特斯拉的报告互相覆盖。

二、兼容旧路径
1. 可以额外保存或更新“最新报告”副本，但不要所有公司共用同一个 `daily_report` 文件。
   如果需要 latest，可使用：
   - `output/latest_<SYMBOL>.html`
   - `data/latest_<SYMBOL>.md`
2. 旧的 `daily_report.html` / `daily_report.md` 逻辑可以保留为 CLI 默认输出，但不能作为 Web 查询的唯一输出路径，避免覆盖。

三、页面和返回值
1. pipeline 返回值中明确包含实际保存路径：
   - `output_path`
   - `data_path`
   - `report_filename`
2. Streamlit 页面发布成功后，显示本次实际保存的文件名和路径，而不是固定显示 `daily_report.html`。
3. 在报告列表/历史记录中，可以按 symbol 和日期区分。
4. 如果同一个 symbol 同一天重复生成，允许覆盖自己的同名报告，但不能覆盖其他公司的报告；可在页面提示“已更新今日报告”。

四、CLI 与 Streamlit 保持一致
1. `main.py` 的 CLI 模式和 `streamlit_app.py` 的 Web 模式都使用同一套命名函数，例如 `build_report_filename(symbol, report_date, ext)`。
2. 不要在两处各写一套文件名逻辑。

五、README 更新
在 File Guide 和运行说明中补充：
- 报告按 `<SYMBOL>_<YYYY-MM-DD>` 命名。
- `output/` 保存客户交付 HTML/PDF。
- `data/` 保存 Markdown/JSON 等内部归档。
- 不同公司的报告不会互相覆盖。

六、测试
1. 连续查询 `AAPL` 和 `TSLA`，确认生成两个不同文件，互不覆盖。
2. 同一天再次查询 `TSLA`，只覆盖 `TSLA` 当日文件。
3. Streamlit 页面显示实际保存路径。
4. CLI 模式仍可运行。