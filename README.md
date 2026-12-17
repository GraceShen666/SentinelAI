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
    U["Founder / User: company name or stock symbol"] --> R["Company Resolver: resolve_company()"]
    R --> S["Resolved symbol and aliases"]

    S --> D["Data Agent: fetch_data.py"]
    S --> N["News Agent: fetch_news.py"]

    D --> PC["Price cache: data/cache/prices/SYMBOL.json"]
    N --> NC["News cache: data/cache/news/SYMBOL.json"]

    PC --> C["Controller: main.py"]
    NC --> A["LLM batch sentiment analysis or keyword fallback"]
    A --> AC["Analysis cache: data/cache/analysis/SYMBOL.json"]
    AC --> C

    C --> RC["Deterministic risk rule: count negative news"]
    RC --> RP["Risk snapshot: data/cache/risk/SYMBOL.json"]
    RP --> P["Streamlit preview or CLI report"]

    P --> H["Human approval: Streamlit publish action or CLI Y/N"]
    H --> O["Save output/daily_report_SYMBOL_DATE.html and .pdf; data daily_report_SYMBOL_DATE.md"]
```

Design note: The Company Resolver converts a company name or ticker into a canonical symbol and aliases. The Data Agent and News Agent then run in parallel, each checking its own local cache first and calling the live source only when needed. The Controller receives both outputs, applies deterministic risk rules, and sends a report preview to the founder. Handoffs are explicit: price/news outputs become inputs to the Controller; the Controller produces a preview; the founder retains final approval before publishing to `output/` and `data/`.

## 3. Roles, Inputs, Outputs, Tools, Skills, Knowledge Sources, and Permissions
| Role | Inputs | Outputs | Tools / Skills | Knowledge / Rules | Permissions |
|---|---|---|---|---|---|
| Company Resolver (`src/company_resolver.py`) | User query: company name or ticker | `symbol`, `display_name`, `aliases` | Deterministic mapping and validation | Built-in ticker/name mapping; no LLM | Read user input; no external writes |
| Data Agent (`src/fetch_data.py`) | Resolved `symbol` | Price rows, price cache JSON, CSV summary | `akshare`, `cache_utils` | TTL, per-symbol throttling, stale-cache fallback | Read market data API; write `data/cache/prices/` and `data/` |
| News Agent (`src/fetch_news.py`) | Resolved `symbol`, `aliases` | Filtered news, sentiment scores, reasons | `akshare`, OpenAI-compatible API, keyword rules | Entity alignment, batch LLM call, keyword fallback, `.agents/skills/fetch_finance_news/SKILL.md` | Read news API and LLM API; write `data/cache/news/` and `data/cache/analysis/` |
| Controller / Harness (`src/main.py`) | Price data, news data, analysis results | Risk level, report HTML/Markdown/PDF, risk snapshot | `src/main.py`, `cache_utils` | Deterministic risk rules, report naming, approval gate | Orchestrate the pipeline; write `output/` and `data/` |
| Founder (Human) | Preview, report, risk summary | Final approval, rejection, or revision request | Streamlit UI or CLI | Financial judgment, product quality, final publishing decision | Final approval authority |

Agent decisions vs deterministic harness rules: LLM sentiment scores and explanations are agent decisions. Company resolution, cache/TTL/throttling logic, keyword fallback, negative-news counting, risk-level calculation, report naming, and the human approval gate are deterministic harness/controller rules.

Human-in-the-loop: CLI mode uses `input()` and requires `Y` before publishing. Streamlit mode presents the report preview and founder-controlled publish/download flow in the browser; the founder retains final publishing authority.

## 4. Harness Engineering & Failure Recovery
Our workflow is designed with a resilient Harness architecture:

### Local Cache

Prices, raw news, LLM sentiment analysis, and deterministic risk snapshots are persisted locally:

- `data/cache/prices/<SYMBOL>.json`: Price rows, source, and `fetched_at`.
- `data/cache/news/<SYMBOL>.json`: Filtered raw news, source, and `fetched_at`.
- `data/cache/analysis/<SYMBOL>.json`: Analyzed items, model, `prompt_version`, `analyzed_at`, and `fallback_used`.
- `data/cache/risk/<SYMBOL>.json`: Negative count, risk level, rule version, and `computed_at`.

### Cache TTL and Reuse

Price and news caches default to 6 hours and are reused only within the same trading day. Set `SENTINEL_CACHE_TTL_HOURS` to change the default, or set `SENTINEL_PRICES_CACHE_TTL_HOURS` / `SENTINEL_NEWS_CACHE_TTL_HOURS` independently. Sentiment analysis is reused whenever the news content fingerprint, model, and prompt version match. Risk is recalculated from analyzed news on every run rather than reusing a cached conclusion.

### Throttling

Price, news, and LLM requests use per-symbol throttling with a default interval of 60 seconds. Configure `SENTINEL_PRICE_THROTTLE_SECONDS`, `SENTINEL_NEWS_THROTTLE_SECONDS`, and `SENTINEL_LLM_THROTTLE_SECONDS` as needed. The Streamlit submit button is also disabled while a report is running. Cache reuse and throttling prevent repeated requests that could trigger Eastmoney push2 temporary IP rate limits, whose recovery period may otherwise increase after repeated triggers.

### Graceful Degradation

Fresh cache is used first. When a price or news cache expires, the system tries the live source once; if that fails or is throttled, it falls back to the stale cache and clearly labels the update time in the page and report. With no usable cache, the interface shows a friendly unavailable state without exposing a traceback.

### Batch Processing

To avoid rate-limiting (HTTP 429), the News Agent batches all filtered news into a single JSON payload and requests LLM scoring only once per analysis. Cached analysis with unchanged news, model, and prompt version does not call the LLM again.

### LLM Fallback

If the LLM API encounters authentication or billing errors (401, 402), rate limits (429), timeouts, network errors, or invalid JSON/results, the system catches the exception. It automatically degrades to deterministic, keyword-based sentiment analysis (`POSITIVE_KEYWORDS` / `NEGATIVE_KEYWORDS`) and caches the fallback result with `fallback_used=True`.

### Client-Facing UX

To maintain professionalism, the fallback reason output to the client is a clean message: "采用本地金融关键词库判定". Technical API errors remain in backend logs and do not enter client reports.

### Deterministic Risk Recovery

`main.py` recomputes risk from the analyzed news list and stores `negative_count`, `risk_level`, `rule_version`, and `computed_at`. If neither live news nor cached news is available, risk is `DATA_UNAVAILABLE` with "新闻数据不可用，无法确认舆情风险"; it is never silently treated as `NORMAL`. A successful response with no analyzable news is marked `UNKNOWN`.

### Standardized SOP (Skill)

The entire news fetching and scoring workflow is encapsulated as a reusable skill in .agents/skills/fetch_finance_news/SKILL.md.

### Report Date and Naming Rule

- The report date uses the latest available trading date from the price data. If price data has no usable date, it falls back to the current system date.
- The same `report_date` is used in the report header and in the report filename.
- HTML/PDF client deliverables: `output/daily_report_<SYMBOL>_<YYYY-MM-DD>.html` and `output/daily_report_<SYMBOL>_<YYYY-MM-DD>.pdf`.
- Markdown/JSON internal archives: `data/daily_report_<SYMBOL>_<YYYY-MM-DD>.md` and related JSON files.
- Repeated queries for the same symbol and report date update that company's report, while different companies never overwrite each other.

### Verification Evidence

The workflow was tested for the following cases:

- First query for a symbol writes price, news, and analysis caches.
- Repeated query reuses cache and avoids repeated Eastmoney and LLM calls.
- Price API failure falls back to stale price cache and labels the cache update time.
- News API failure reuses cached news and cached sentiment analysis.
- LLM 401, 402, 429, timeout, or invalid JSON falls back to deterministic keyword rules; the client-facing reason is `"采用本地金融关键词库判定"`.
- No live data and no cache marks risk as `DATA_UNAVAILABLE`, never silently `NORMAL`.
- Different symbols generate separate `daily_report_<SYMBOL>_<YYYY-MM-DD>` files and do not overwrite each other.
- Streamlit pages show friendly error messages without exposing tracebacks.

## 5. Setup & Run Instructions
### Dependencies

```bash
pip install -r requirements.txt
```

If `requirements.txt` is not present, install the core dependencies directly:

```bash
pip install akshare pandas openai markdown streamlit
```

Use the same Python environment as the project. PDF export uses the project's configured PDF-generation dependency/environment.

### Environment Variables

Set the following variables in your terminal or operating system:

```powershell
$env:LLM_API_KEY="your_api_key_here"
$env:LLM_BASE_URL="https://api.openai.com/v1"
$env:LLM_MODEL="gpt-4o-mini"
```

`LLM_BASE_URL` and `LLM_MODEL` can be replaced with other OpenAI-compatible providers, such as DeepSeek or Zhipu.

### Run the Web Workflow

```bash
python -m streamlit run streamlit_app.py
```

Open `http://localhost:8501` in a browser. Enter a company name or stock symbol, such as `AAPL`, `TSLA`, `NVDA`, `苹果`, or `特斯拉`, and click `生成风险报告`. The page displays the risk level, price summary, AI news sentiment analysis, and full HTML report preview. After publishing, it shows the actual HTML/Markdown/PDF filenames and saved paths.

Reports use the shared `daily_report_<SYMBOL>_<YYYY-MM-DD>` naming rule. Client-facing HTML/PDF files are saved in `output/`; Markdown and internal JSON archives are saved in `data/`. Repeating a query for the same symbol and report date updates that company's report, while reports for different companies never overwrite each other.

### Run the CLI Workflow (backup)

```bash
python src/main.py
```

When prompted `[老板审批] 是否同意发布今日的客户报告？(Y/N):`, type `Y` to generate and save the final report. CLI mode uses the same `daily_report_<SYMBOL>_<YYYY-MM-DD>` filenames and the same `output/` and `data/` destinations as the Web workflow.


## 6. File Guide
- `streamlit_app.py`: Streamlit Web entry point. Handles company queries, pipeline execution, report previews, status display, and downloads.
- `src/company_resolver.py`: Deterministic company-name and ticker resolver. Converts inputs such as `苹果`, `特斯拉`, `AAPL`, or `TSLA` into `symbol` and `aliases` for news filtering.
- `src/cache_utils.py`: Shared JSON cache persistence, ISO timestamps, TTL checks, atomic writes, and per-symbol request throttling.
- `src/fetch_data.py`: Data Agent. Fetches market prices with cache reuse, throttling, and stale-cache fallback.
- `src/fetch_news.py`: News Agent. Fetches news, filters noise using symbol and aliases, and performs LLM or rule-based sentiment analysis.
- `src/main.py`: Controller / Harness. Aggregates data, enforces deterministic risk rules, handles approval flow, and builds the shared company/date report filenames.
- `.agents/skills/fetch_finance_news/SKILL.md`: The standardized SOP for the News Agent.
- `docs/development_prompts.md`: Summary of key development prompts used to build the SentinelAI prototype.
- `data/`: Internal archives and runtime cache. Includes price, news, analysis, and risk cache under `data/cache/`, plus company/date Markdown/JSON archives.
- `output/`: Final client deliverables, including HTML/PDF reports named `daily_report_<SYMBOL>_<YYYY-MM-DD>.<ext>`.# SentinelAI - Your AI Portfolio Radar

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
    U["Founder / User: company name or stock symbol"] --> R["Company Resolver: resolve_company()"]
    R --> S["Resolved symbol and aliases"]

    S --> D["Data Agent: fetch_data.py"]
    S --> N["News Agent: fetch_news.py"]

    D --> PC["Price cache: data/cache/prices/SYMBOL.json"]
    N --> NC["News cache: data/cache/news/SYMBOL.json"]

    PC --> C["Controller: main.py"]
    NC --> A["LLM batch sentiment analysis or keyword fallback"]
    A --> AC["Analysis cache: data/cache/analysis/SYMBOL.json"]
    AC --> C

    C --> RC["Deterministic risk rule: count negative news"]
    RC --> RP["Risk snapshot: data/cache/risk/SYMBOL.json"]
    RP --> P["Streamlit preview or CLI report"]

    P --> H["Human approval: Streamlit publish action or CLI Y/N"]
    H --> O["Save output/daily_report_SYMBOL_DATE.html and .pdf; data daily_report_SYMBOL_DATE.md"]
```

## 3. Roles, Inputs, Outputs, Tools, Skills, Knowledge Sources, and Permissions
| Role | Inputs | Outputs | Tools / Skills | Knowledge / Rules | Permissions |
|---|---|---|---|---|---|
| Company Resolver (`src/company_resolver.py`) | User query: company name or ticker | `symbol`, `display_name`, `aliases` | Deterministic mapping and validation | Built-in ticker/name mapping; no LLM | Read user input; no external writes |
| Data Agent (`src/fetch_data.py`) | Resolved `symbol` | Price rows, price cache JSON, CSV summary | `akshare`, `cache_utils` | TTL, per-symbol throttling, stale-cache fallback | Read market data API; write `data/cache/prices/` and `data/` |
| News Agent (`src/fetch_news.py`) | Resolved `symbol`, `aliases` | Filtered news, sentiment scores, reasons | `akshare`, OpenAI-compatible API, keyword rules | Entity alignment, batch LLM call, keyword fallback, `.agents/skills/fetch_finance_news/SKILL.md` | Read news API and LLM API; write `data/cache/news/` and `data/cache/analysis/` |
| Controller / Harness (`src/main.py`) | Price data, news data, analysis results | Risk level, report HTML/Markdown/PDF, risk snapshot | `src/main.py`, `cache_utils` | Deterministic risk rules, report naming, approval gate | Orchestrate the pipeline; write `output/` and `data/` |
| Founder (Human) | Preview, report, risk summary | Final approval, rejection, or revision request | Streamlit UI or CLI | Financial judgment, product quality, final publishing decision | Final approval authority |

Agent decisions vs deterministic harness rules: LLM sentiment scores and explanations are agent decisions. Company resolution, cache/TTL/throttling logic, keyword fallback, negative-news counting, risk-level calculation, report naming, and the human approval gate are deterministic harness/controller rules.

Human-in-the-loop: CLI mode uses `input()` and requires `Y` before publishing. Streamlit mode presents the report preview and founder-controlled publish/download flow in the browser; the founder retains final publishing authority.

## 4. Harness Engineering & Failure Recovery
Our workflow is designed with a resilient Harness architecture:

### Local Cache

Prices, raw news, LLM sentiment analysis, and deterministic risk snapshots are persisted locally:

- `data/cache/prices/<SYMBOL>.json`: Price rows, source, and `fetched_at`.
- `data/cache/news/<SYMBOL>.json`: Filtered raw news, source, and `fetched_at`.
- `data/cache/analysis/<SYMBOL>.json`: Analyzed items, model, `prompt_version`, `analyzed_at`, and `fallback_used`.
- `data/cache/risk/<SYMBOL>.json`: Negative count, risk level, rule version, and `computed_at`.

### Cache TTL and Reuse

Price and news caches default to 6 hours and are reused only within the same trading day. Set `SENTINEL_CACHE_TTL_HOURS` to change the default, or set `SENTINEL_PRICES_CACHE_TTL_HOURS` / `SENTINEL_NEWS_CACHE_TTL_HOURS` independently. Sentiment analysis is reused whenever the news content fingerprint, model, and prompt version match. Risk is recalculated from analyzed news on every run rather than reusing a cached conclusion.

### Throttling

Price, news, and LLM requests use per-symbol throttling with a default interval of 60 seconds. Configure `SENTINEL_PRICE_THROTTLE_SECONDS`, `SENTINEL_NEWS_THROTTLE_SECONDS`, and `SENTINEL_LLM_THROTTLE_SECONDS` as needed. The Streamlit submit button is also disabled while a report is running. Cache reuse and throttling prevent repeated requests that could trigger Eastmoney push2 temporary IP rate limits, whose recovery period may otherwise increase after repeated triggers.

### Graceful Degradation

Fresh cache is used first. When a price or news cache expires, the system tries the live source once; if that fails or is throttled, it falls back to the stale cache and clearly labels the update time in the page and report. With no usable cache, the interface shows a friendly unavailable state without exposing a traceback.

### Batch Processing

To avoid rate-limiting (HTTP 429), the News Agent batches all filtered news into a single JSON payload and requests LLM scoring only once per analysis. Cached analysis with unchanged news, model, and prompt version does not call the LLM again.

### LLM Fallback

If the LLM API encounters authentication or billing errors (401, 402), rate limits (429), timeouts, network errors, or invalid JSON/results, the system catches the exception. It automatically degrades to deterministic, keyword-based sentiment analysis (`POSITIVE_KEYWORDS` / `NEGATIVE_KEYWORDS`) and caches the fallback result with `fallback_used=True`.

### Client-Facing UX

To maintain professionalism, the fallback reason output to the client is a clean message: "采用本地金融关键词库判定". Technical API errors remain in backend logs and do not enter client reports.

### Deterministic Risk Recovery

`main.py` recomputes risk from the analyzed news list and stores `negative_count`, `risk_level`, `rule_version`, and `computed_at`. If neither live news nor cached news is available, risk is `DATA_UNAVAILABLE` with "新闻数据不可用，无法确认舆情风险"; it is never silently treated as `NORMAL`. A successful response with no analyzable news is marked `UNKNOWN`.

### Standardized SOP (Skill)

The entire news fetching and scoring workflow is encapsulated as a reusable skill in .agents/skills/fetch_finance_news/SKILL.md.

### Report Date and Naming Rule

- The report date uses the latest available trading date from the price data. If price data has no usable date, it falls back to the current system date.
- The same `report_date` is used in the report header and in the report filename.
- HTML/PDF client deliverables: `output/daily_report_<SYMBOL>_<YYYY-MM-DD>.html` and `output/daily_report_<SYMBOL>_<YYYY-MM-DD>.pdf`.
- Markdown/JSON internal archives: `data/daily_report_<SYMBOL>_<YYYY-MM-DD>.md` and related JSON files.
- Repeated queries for the same symbol and report date update that company's report, while different companies never overwrite each other.

### Verification Evidence

The workflow was tested for the following cases:

- First query for a symbol writes price, news, and analysis caches.
- Repeated query reuses cache and avoids repeated Eastmoney and LLM calls.
- Price API failure falls back to stale price cache and labels the cache update time.
- News API failure reuses cached news and cached sentiment analysis.
- LLM 401, 402, 429, timeout, or invalid JSON falls back to deterministic keyword rules; the client-facing reason is `"采用本地金融关键词库判定"`.
- No live data and no cache marks risk as `DATA_UNAVAILABLE`, never silently `NORMAL`.
- Different symbols generate separate `daily_report_<SYMBOL>_<YYYY-MM-DD>` files and do not overwrite each other.
- Streamlit pages show friendly error messages without exposing tracebacks.

## 5. Setup & Run Instructions
### Dependencies

```bash
pip install -r requirements.txt
```

If `requirements.txt` is not present, install the core dependencies directly:

```bash
pip install akshare pandas openai markdown streamlit
```

Use the same Python environment as the project. PDF export uses the project's configured PDF-generation dependency/environment.

### Environment Variables

Set the following variables in your terminal or operating system:

```powershell
$env:LLM_API_KEY="your_api_key_here"
$env:LLM_BASE_URL="https://api.openai.com/v1"
$env:LLM_MODEL="gpt-4o-mini"
```

`LLM_BASE_URL` and `LLM_MODEL` can be replaced with other OpenAI-compatible providers, such as DeepSeek or Zhipu.

### Run the Web Workflow

```bash
python -m streamlit run streamlit_app.py
```

Open `http://localhost:8501` in a browser. Enter a company name or stock symbol, such as `AAPL`, `TSLA`, `NVDA`, `苹果`, or `特斯拉`, and click `生成风险报告`. The page displays the risk level, price summary, AI news sentiment analysis, and full HTML report preview. After publishing, it shows the actual HTML/Markdown/PDF filenames and saved paths.

Reports use the shared `daily_report_<SYMBOL>_<YYYY-MM-DD>` naming rule. Client-facing HTML/PDF files are saved in `output/`; Markdown and internal JSON archives are saved in `data/`. Repeating a query for the same symbol and report date updates that company's report, while reports for different companies never overwrite each other.

### Run the CLI Workflow (backup)

```bash
python src/main.py
```

When prompted `[老板审批] 是否同意发布今日的客户报告？(Y/N):`, type `Y` to generate and save the final report. CLI mode uses the same `daily_report_<SYMBOL>_<YYYY-MM-DD>` filenames and the same `output/` and `data/` destinations as the Web workflow.


## 6. File Guide
- `streamlit_app.py`: Streamlit Web entry point. Handles company queries, pipeline execution, report previews, status display, and downloads.
- `src/company_resolver.py`: Deterministic company-name and ticker resolver. Converts inputs such as `苹果`, `特斯拉`, `AAPL`, or `TSLA` into `symbol` and `aliases` for news filtering.
- `src/cache_utils.py`: Shared JSON cache persistence, ISO timestamps, TTL checks, atomic writes, and per-symbol request throttling.
- `src/fetch_data.py`: Data Agent. Fetches market prices with cache reuse, throttling, and stale-cache fallback.
- `src/fetch_news.py`: News Agent. Fetches news, filters noise using symbol and aliases, and performs LLM or rule-based sentiment analysis.
- `src/main.py`: Controller / Harness. Aggregates data, enforces deterministic risk rules, handles approval flow, and builds the shared company/date report filenames.
- `.agents/skills/fetch_finance_news/SKILL.md`: The standardized SOP for the News Agent.
- `docs/development_prompts.md`: Summary of key development prompts used to build the SentinelAI prototype.
- `data/`: Internal archives and runtime cache. Includes price, news, analysis, and risk cache under `data/cache/`, plus company/date Markdown/JSON archives.
- `output/`: Final client deliverables, including HTML/PDF reports named `daily_report_<SYMBOL>_<YYYY-MM-DD>.<ext>`.
- `requirements.txt`: Python dependency list, if present.