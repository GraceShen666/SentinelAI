# SentinelAI - Your AI Portfolio Radar

Founder: [Yicheng Shen] (Student ID: [EMF27E006])
Course: AI Coding in Finance (Fall 2026)

# 1. Company & Product Brief
Customer: High-net-worth individuals and retail investors who lack the time for daily market monitoring.
Problem: Investors often miss critical negative news or market shifts, leading to potential portfolio losses.
Product: SentinelAI is an automated daily portfolio radar. It fetches real-time stock prices and related news, uses an LLM for batch sentiment analysis, and generates a professional, styled HTML report as well as a PDF one.
Quality Judgment: The product is judged by its data authenticity (sourced via `akshare`, not model memory), its ability to filter noise, and the robustness of its human-approval gate.

# 2. Agent Team & Workflow Diagram
The system operates as a coordinated agent team, designed for long-running, repeatable workflows. 

```mermaid
graph TD
    A[Founder: Define Watchlist] --> B(Data Agent: fetch_data.py)
    A --> C(News Agent: fetch_news.py)
    
    B -->|Fetch Prices via akshare| D[data/price_data.csv]
    C -->|Fetch & Filter News| E[LLM Batch Sentiment Analysis]
    
    E -->|API Fails?| F[Rule-based Fallback]
    E -->|API Success| G[data/news_analysis.json]
    F --> G
    
    D --> H{Controller: main.py}
    G --> H
    
    H -->|Deterministic Code: Count Negatives| I{Risk Check}
    I -->|Negatives >= 2| J[High Risk: Trigger Alert]
    I -->|Negatives < 2| K[Normal Risk]
    
    J --> L[Generate HTML/Markdown Report]
    K --> L
    
    L --> M{Human-in-the-loop Approval}
    M -->|Input 'Y'| N[Publish Client Report]
    M -->|Input 'N'| O[Cancel & Abort]

# 3. Roles, Inputs, Outputs, and Permissions
Data Agent (src/fetch_data.py): Uses akshare to fetch historical prices. Outputs CSV to data/. (Deterministic execution).

News Agent (src/fetch_news.py): Fetches news, filters noise via entity alignment (Watchlist), and uses LLM for sentiment scoring. Outputs JSON to data/. Permissions: Read web APIs, write to data folder.

Controller (src/main.py): The Harness. Enforces risk logic (Hardcoded rules) and orchestrates the generation of HTML/MD reports.

Founder (Human): Retains final decision-making power. The workflow halts using input() and requires a 'Y' to publish the report.