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

Batch Processing: To avoid rate-limiting (HTTP 429), the News Agent batches all filtered news into a single JSON payload and requests LLM scoring only once per run.

Graceful Fallback: If the LLM API encounters unrecoverable errors (401, 402) or rate limits (429), the system catches the exception. It automatically degrades to a deterministic, keyword-based sentiment analysis (POSITIVE_KEYWORDS / NEGATIVE_KEYWORDS).

Client-Facing UX: To maintain professionalism, the fallback reason output to the client is a clean message: "采用本地金融关键词库判定", preventing technical errors from leaking into the final report.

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

Open http://localhost:8501 in a browser. Enter a company name or stock symbol and click “生成风险报告”. The page displays the risk level, price summary, AI news sentiment analysis, and full HTML report. You can also download the HTML report.

Run the CLI Workflow (backup):

→python src/main.py

When prompted [老板审批] 是否同意发布今日的客户报告？(Y/N):, type Y to generate and save the final HTML report.

## 6. File Guide
`streamlit_app.py`: Streamlit Web entry point. Handles company queries, pipeline execution, report previews, and HTML downloads.

`src/fetch_data.py`: Data Agent. Fetches market prices.

`src/fetch_news.py`: News Agent. Fetches news, filters noise, and performs LLM/Rule-based sentiment analysis.

`src/main.py`: Controller. Aggregates data, enforces risk rules, and handles human approval.

`.agents/skills/fetch_finance_news/SKILL.md`: The standardized SOP for the News Agent.

`data/`: Stores generated CSVs, JSONs, and Markdown/HTML/PDF reports.

`output/`: Contains final client deliverables.

`docs/development_prompts.md`: Summary of key development prompts used to build the SentinelAI prototype.