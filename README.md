# SentinelAI - Your AI Portfolio Radar

Founder: Yicheng Shen (Student ID: EMF27E006)

Course: AI Coding in Finance (Fall 2026)

GitHub Repository: https://github.com/GraceShen666/SentinelAI

## 1. Company & Product Brief
Customer: High-net-worth individuals and retail investors who lack the time for daily market monitoring.

Problem: Investors often miss critical negative news or market shifts, leading to potential portfolio losses.

Product: SentinelAI is an automated daily portfolio radar. It fetches real-time stock prices and related news, uses an LLM for batch sentiment analysis, and generates a professional, styled HTML report as well as a PDF one.

Quality Judgment: The product is judged by its data authenticity (sourced via `akshare`, not model memory), its ability to filter noise, and the robustness of its human-approval gate.

## 2. Agent Team & Workflow Diagram
The system operates as a coordinated agent team, designed for long-running, repeatable workflows. 

```mermaid
graph TD
    A["Founder: Define Watchlist"] --> B("Data Agent: fetch_data.py")
    A --> C("News Agent: fetch_news.py")
    
    B -->|"Fetch Prices via akshare"| D["data price data csv"]
    C -->|"Fetch and Filter News"| E["LLM Batch Sentiment Analysis"]
    
    E -->|"API Fails"| F["Rule based Fallback"]
    E -->|"API Success"| G["data news analysis json"]
    F --> G
    
    D --> H{"Controller: main.py"}
    G --> H
    
    H -->|"Deterministic Code: Count Negatives"| I{"Risk Check"}
    I -->|"Negatives >= 2"| J["High Risk: Trigger Alert"]
    I -->|"Negatives < 2"| K["Normal Risk"]
    
    J --> L["Generate HTML and Markdown Report"]
    K --> L
    
    L --> M{"Human in the loop Approval"}
    M -->|"Input Y"| N["Publish Client Report"]
    M -->|"Input N"| O["Cancel or Abort"]

```

## 3. Roles, Inputs, Outputs, and Permissions
Data Agent (src/fetch_data.py): Uses akshare to fetch historical prices. Outputs CSV to data/. (Deterministic execution).

News Agent (src/fetch_news.py): Fetches news, filters noise via entity alignment (Watchlist), and uses LLM for sentiment scoring. Outputs JSON to data/. Permissions: Read web APIs, write to data folder.

Controller (src/main.py): The Harness. Enforces risk logic (Hardcoded rules) and orchestrates the generation of HTML/MD reports.

Founder (Human): Retains final decision-making power. CLI mode uses input() and requires a 'Y' to publish; Streamlit mode skips the command-line approval prompt and displays the generated report in the browser.

## 4. Harness Engineering & Failure Recovery
Our workflow is designed with a resilient Harness architecture:

Local Cache: Prices, raw news, LLM sentiment analysis, and deterministic risk snapshots are persisted locally:

- `data/cache/prices/<SYMBOL>.json`: Price rows, source, and `fetched_at`.
- `data/cache/news/<SYMBOL>.json`: Filtered raw news, source, and `fetched_at`.
- `data/cache/analysis/<SYMBOL>.json`: Analyzed items, model, `prompt_version`, `analyzed_at`, and `fallback_used`.
- `data/cache/risk/<SYMBOL>.json`: Negative count, risk level, rule version, and `computed_at`.

Cache TTL and Reuse: Price and news caches default to 6 hours and are reused only within the same trading day. Set `SENTINEL_CACHE_TTL_HOURS` to change the default, or set `SENTINEL_PRICES_CACHE_TTL_HOURS` / `SENTINEL_NEWS_CACHE_TTL_HOURS` independently. Sentiment analysis is reused whenever the news content fingerprint, model, and prompt version match. Risk is recalculated from analyzed news on every run rather than reusing a cached conclusion.

Throttling: Price, news, and LLM requests use per-symbol throttling with a default interval of 60 seconds. Configure `SENTINEL_PRICE_THROTTLE_SECONDS`, `SENTINEL_NEWS_THROTTLE_SECONDS`, and `SENTINEL_LLM_THROTTLE_SECONDS` as needed. The Streamlit submit button is also disabled while a report is running. Cache reuse and throttling prevent repeated requests that could trigger Eastmoney push2 temporary IP rate limits, whose recovery period may otherwise increase after repeated triggers.

Graceful Degradation: Fresh cache is used first. When a price or news cache expires, the system tries the live source once; if that fails or is throttled, it falls back to the stale cache and clearly labels the update time in the page and report. With no usable cache, the interface shows a friendly unavailable state without exposing a traceback.

Batch Processing: To avoid rate-limiting (HTTP 429), the News Agent batches all filtered news into a single JSON payload and requests LLM scoring only once per analysis. Cached analysis with unchanged news, model, and prompt version does not call the LLM again.

LLM Fallback: If the LLM API encounters authentication or billing errors (401, 402), rate limits (429), timeouts, network errors, or invalid JSON/results, the system catches the exception. It automatically degrades to deterministic, keyword-based sentiment analysis (`POSITIVE_KEYWORDS` / `NEGATIVE_KEYWORDS`) and caches the fallback result with `fallback_used=True`.

Client-Facing UX: To maintain professionalism, the fallback reason output to the client is a clean message: "采用本地金融关键词库判定". Technical API errors remain in backend logs and do not enter client reports.

Deterministic Risk Recovery: `main.py` recomputes risk from the analyzed news list and stores `negative_count`, `risk_level`, `rule_version`, and `computed_at`. If neither live news nor cached news is available, risk is `DATA_UNAVAILABLE` with "新闻数据不可用，无法确认舆情风险"; it is never silently treated as `NORMAL`. A successful response with no analyzable news is marked `UNKNOWN`.

Standardized SOP (Skill): The entire news fetching and scoring workflow is encapsulated as a reusable skill in .agents/skills/fetch_finance_news/SKILL.md.

## 5. Setup & Run Instructions
Dependencies:

→pip install akshare pandas openai markdown streamlit

Environment Variables:

→Set the following variables in your terminal (or OS):

$env:LLM_API_KEY="your_api_key_here"
$env:LLM_BASE_URL="https://api.openai.com/v1" # or DeepSeek/Zhipu URL
$env:LLM_MODEL="gpt-4o-mini" # or deepseek-chat / glm-4.7-flash

Run the Web Workflow:

→python -m streamlit run streamlit_app.py

Open http://localhost:8501 in a browser. Enter a company name or stock symbol and click “生成风险报告”. The page displays the risk level, price summary, AI news sentiment analysis, and full HTML report. After publishing, it shows the actual HTML/Markdown filenames and saved paths, and the HTML download uses the same company-specific filename.

Reports use the shared `daily_report_<SYMBOL>_<YYYY-MM-DD>` naming rule. Client-facing HTML/PDF files are saved in `output/`; Markdown and any report JSON archives are saved in `data/`. Repeating a query for the same symbol and report date updates that company's report, while reports for different companies never overwrite each other.

Run the CLI Workflow (backup):

→python src/main.py

When prompted [老板审批] 是否同意发布今日的客户报告？(Y/N):, type Y to generate and save the final HTML report. CLI mode uses the same `daily_report_<SYMBOL>_<YYYY-MM-DD>` filenames and `output/` / `data/` destinations as the Web workflow.

## 6. File Guide
`streamlit_app.py`: Streamlit Web entry point. Handles company queries, pipeline execution, report previews, and HTML downloads.

`src/cache_utils.py`: Shared JSON cache persistence, ISO timestamps, TTL checks, atomic writes, and per-symbol request throttling.

`src/fetch_data.py`: Data Agent. Fetches market prices with cache reuse, throttling, and stale-cache fallback.

`src/fetch_news.py`: News Agent. Fetches news, filters noise, and performs LLM/Rule-based sentiment analysis.

`src/main.py`: Controller. Aggregates data, enforces risk rules, handles human approval, and builds the shared company/date report filenames.

`.agents/skills/fetch_finance_news/SKILL.md`: The standardized SOP for the News Agent.

`data/`: Stores generated CSVs, internal Markdown/JSON archives named with `<SYMBOL>_<YYYY-MM-DD>`, and the local `cache/` hierarchy for prices, news, analysis, and risk snapshots. Reports for different companies do not overwrite each other.

`output/`: Contains final client deliverables, including HTML/PDF reports named `daily_report_<SYMBOL>_<YYYY-MM-DD>.<ext>`.

`docs/development_prompts.md`: Summary of key development prompts used to build the SentinelAI prototype.