import argparse
import logging
import os
import sys
from pathlib import Path

if __package__:
    from .cache_utils import now_iso, write_cache
    from .company_resolver import resolve_company
    from .fetch_data import fetch_closing_prices
    from .fetch_news import fetch_news, save_news_results
else:
    from cache_utils import now_iso, write_cache
    from company_resolver import resolve_company
    from fetch_data import fetch_closing_prices
    from fetch_news import fetch_news, save_news_results

try:
    import markdown
except ImportError:
    markdown = None

if sys.platform == "win32":
    dll_directory = Path("C:/msys64/ucrt64/bin")
    if dll_directory.is_dir():
        os.environ.setdefault("WEASYPRINT_DLL_DIRECTORIES", str(dll_directory))

try:
    from weasyprint import HTML
except (ImportError, OSError) as error:
    HTML = None
    WEASYPRINT_IMPORT_ERROR = error
else:
    WEASYPRINT_IMPORT_ERROR = None


logger = logging.getLogger(__name__)
DATA_DIR = Path(__file__).resolve().parent.parent / "data"
PRICES_PATH = DATA_DIR / "closing_prices.csv"
NEWS_PATH = DATA_DIR / "news_analysis.json"
REPORT_PATH = DATA_DIR / "daily_report.md"
HTML_PATH = DATA_DIR / "daily_report.html"
PDF_PATH = DATA_DIR / "daily_report.pdf"
RISK_RULE_VERSION = "negative-news-v1"

RED = "\033[91m"
GREEN = "\033[92m"
RESET = "\033[0m"


def assess_risk(news_items, data_available=True):
    if not data_available:
        print("新闻数据不可用，无法确认舆情风险")
        return "DATA_UNAVAILABLE", None
    if not news_items:
        print("未获取到可分析的新闻，舆情风险未知")
        return "UNKNOWN", 0

    negative_count = sum(
        item.get("sentiment_score") == -1 for item in news_items
    )
    if negative_count >= 2:
        print(f"{RED}极高风险预警：发现多条负面新闻！{RESET}")
        return "HIGH", negative_count

    print(f"{GREEN}舆情平稳{RESET}")
    return "NORMAL", negative_count


def compute_risk_snapshot(symbol, news_items, news_status):
    risk_level, negative_count = assess_risk(
        news_items, data_available=news_status != "unavailable"
    )
    computed_at = now_iso()
    risk = {
        "negative_count": negative_count,
        "risk_level": risk_level,
        "rule_version": RISK_RULE_VERSION,
        "computed_at": computed_at,
        "news_status": news_status,
    }
    snapshot = {
        "symbol": symbol,
        "computed_at": computed_at,
        "source": "main.deterministic_negative_count",
        "risk": risk,
    }
    try:
        write_cache("risk", symbol, snapshot)
    except OSError as error:
        logger.warning("无法写入风险快照：%s", error)
    return snapshot


def _price_status_label(status):
    if status.get("status") == "live":
        return "实时行情"
    if status.get("status") == "cache":
        return f"缓存行情（更新时间：{status.get('cache_time') or '未知'}）"
    return "数据不可用"


def _news_status_label(status):
    if status.get("status") == "live":
        return "实时数据"
    if status.get("status") == "cache":
        return f"缓存数据（更新时间：{status.get('cache_time') or '未知'}）"
    return "数据不可用"


def build_report(
    prices,
    news_items,
    risk_level,
    negative_count,
    price_status=None,
    news_status=None,
):
    report_date, closing_prices = prices
    price_status = price_status or {}
    news_status = news_status or {}
    negative_text = (
        "不可统计" if negative_count is None else f"{negative_count} 条"
    )
    lines = [
        "# SentinelAI 每日客户报告",
        "",
        f"**报告日期：** {report_date or '未知'}",
        "",
        f"**风险等级：** {risk_level}（负面新闻 {negative_text}）",
        "",
        f"**行情状态：** {_price_status_label(price_status)}",
        "",
        f"**舆情状态：** {_news_status_label(news_status)}",
        "",
    ]
    if risk_level == "DATA_UNAVAILABLE":
        lines.extend(["**新闻数据不可用，无法确认舆情风险。**", ""])
    elif risk_level == "UNKNOWN":
        lines.extend(["**未获取到可分析的新闻，无法确认舆情风险。**", ""])

    lines.extend(["## 今日股票价格", ""])
    if closing_prices:
        lines.extend(["| 股票代码 | 收盘价 |", "| --- | ---: |"])
        lines.extend(
            f"| {symbol} | {price} |" for symbol, price in closing_prices.items()
        )
    else:
        lines.append("实时行情暂时不可用，且无可用缓存。")
    lines.extend(["", "## 新闻摘要", ""])

    if news_items:
        for item in news_items:
            sentiment = {
                -1: "负面",
                0: "中性",
                1: "正面",
            }.get(item.get("sentiment_score"), "未知")
            lines.append(
                f"- **{item['symbol']}｜{sentiment}** {item['title']}"
                f"（AI分析：{item['reason']}）"
                f"（{item['publish_time']}）"
            )
    elif news_status.get("status") == "unavailable":
        lines.append("新闻数据不可用，无法确认舆情风险。")
    else:
        lines.append("今日暂无相关新闻，舆情风险未知。")

    return "\n".join(lines) + "\n"


def convert_report_to_html(report):
    if markdown is None:
        print("缺少 markdown 库，请先运行：python -m pip install markdown")
        return None

    report_content = markdown.markdown(report, extensions=["tables"])
    template = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>SentinelAI 每日客户报告</title>
  <style>
    @page {
      size: A4;
      margin: 18mm;
    }
    * {
      box-sizing: border-box;
    }
    body {
      margin: 0;
      padding: 40px 24px;
      background: #ffffff;
      color: #263548;
      font-family: "Microsoft YaHei", "PingFang SC", Arial, sans-serif;
      font-size: 15px;
      line-height: 1.75;
    }
    .report {
      max-width: 960px;
      margin: 0 auto;
      padding: 44px 52px;
      background: #ffffff;
      border: 1px solid #dce5ef;
      border-top: 6px solid #123d6a;
      box-shadow: 0 12px 32px rgba(18, 61, 106, 0.08);
    }
    h1 {
      margin: 0 0 28px;
      padding-bottom: 18px;
      border-bottom: 2px solid #b89a5b;
      color: #123d6a;
      font-size: 30px;
      letter-spacing: 1px;
    }
    h2 {
      margin: 34px 0 16px;
      padding-left: 12px;
      border-left: 4px solid #b89a5b;
      color: #123d6a;
      font-size: 21px;
    }
    p {
      margin: 10px 0;
    }
    strong {
      color: #123d6a;
      font-weight: 700;
    }
    table {
      width: 100%;
      margin: 18px 0 28px;
      border-collapse: collapse;
      border: 1px solid #b9c9d9;
      font-variant-numeric: tabular-nums;
    }
    th {
      padding: 12px 16px;
      background: #123d6a;
      color: #ffffff;
      border: 1px solid #123d6a;
      text-align: left;
      font-weight: 600;
    }
    td {
      padding: 11px 16px;
      border: 1px solid #c9d6e3;
    }
    tbody tr:nth-child(even) {
      background: #f3f7fb;
    }
    ul {
      margin: 12px 0;
      padding-left: 24px;
    }
    li {
      margin: 0 0 12px;
      padding-left: 5px;
    }
    li::marker {
      color: #b89a5b;
    }
    .footer {
      margin-top: 36px;
      padding-top: 14px;
      border-top: 1px solid #dce5ef;
      color: #738398;
      font-size: 12px;
      text-align: right;
    }
    @media (max-width: 640px) {
      body {
        padding: 12px;
      }
      .report {
        padding: 26px 20px;
      }
      h1 {
        font-size: 24px;
      }
    }
    @media print {
      body {
        padding: 0;
      }
      .report {
        max-width: none;
        padding: 0;
        border: 0;
        box-shadow: none;
      }
      h2 {
        break-after: avoid;
      }
      table, li {
        break-inside: avoid;
      }
      li {
        margin-bottom: 8px;
      }
      .footer {
        display: none;
      }
    }
  </style>
</head>
<body>
  <main class="report">
{{report_content}}
    <footer class="footer">SentinelAI · Your AI Portfolio Radar</footer>
  </main>
</body>
</html>
"""
    return template.replace("{{report_content}}", report_content)


def export_report(report):
    REPORT_PATH.write_text(report, encoding="utf-8")
    paths = {"markdown": str(REPORT_PATH), "html": None, "pdf": None}

    html = convert_report_to_html(report)
    if html is None:
        return paths

    HTML_PATH.write_text(html, encoding="utf-8")
    paths["html"] = str(HTML_PATH)
    print(f"HTML 报告已保存：{HTML_PATH}")

    if HTML is None:
        print("PDF 未生成，请先运行：python -m pip install weasyprint")
        if WEASYPRINT_IMPORT_ERROR is not None:
            print(f"WeasyPrint 加载信息：{WEASYPRINT_IMPORT_ERROR}")
        return paths

    HTML(filename=str(HTML_PATH)).write_pdf(str(PDF_PATH))
    paths["pdf"] = str(PDF_PATH)
    print(f"PDF 报告已保存：{PDF_PATH}")
    return paths


def run_pipeline(query: str, require_cli_approval: bool = False) -> dict:
    try:
        company = resolve_company(query)
    except ValueError as error:
        return {
            "success": False,
            "error_type": "invalid_company",
            "error": str(error),
            "company": None,
        }

    symbol = company["symbol"]
    try:
        price_result = fetch_closing_prices(symbol, return_result=True)
    except Exception as error:
        logger.warning("%s 行情处理失败：%s", symbol, error)
        price_result = {
            "data": {"rows": [], "report_date": None, "prices": {}},
            "source": "unavailable",
            "used_cache": False,
            "cache_time": None,
            "status": "unavailable",
            "message": "实时行情暂时不可用，请稍后重试。",
        }

    try:
        news_result = fetch_news(
            symbol=symbol, aliases=company["aliases"], return_result=True
        )
    except Exception as error:
        logger.warning("%s 新闻处理失败：%s", symbol, error)
        news_result = {
            "items": [],
            "source": "unavailable",
            "used_cache": False,
            "cache_time": None,
            "status": "unavailable",
            "message": "新闻数据不可用，无法确认舆情风险",
            "analysis_used_cache": False,
            "analysis_cache_time": None,
            "analysis_status": "unavailable",
            "fallback_used": False,
        }

    news_items = news_result["items"]
    try:
        save_news_results(news_items, NEWS_PATH)
    except OSError as error:
        logger.warning("无法保存新闻分析结果：%s", error)

    risk_snapshot = compute_risk_snapshot(
        symbol, news_items, news_result["status"]
    )
    risk = risk_snapshot["risk"]
    risk_level = risk["risk_level"]
    negative_count = risk["negative_count"]
    price_data = price_result["data"]
    report_date = price_data.get("report_date")
    latest_prices = price_data.get("prices") or {}

    try:
        report = build_report(
            (report_date, latest_prices),
            news_items,
            risk_level,
            negative_count,
            price_status=price_result,
            news_status=news_result,
        )
    except Exception as error:
        logger.warning("%s 报告内容生成失败：%s", symbol, error)
        return {
            "success": False,
            "error_type": "report_generation_failed",
            "error": f"生成 {symbol} 报告失败，请稍后重试。",
            "company": company,
            "risk_level": risk_level,
            "negative_count": negative_count,
            "risk_snapshot": risk_snapshot,
        }

    print("\n" + report)
    price_available = price_result["status"] != "unavailable"
    result = {
        "success": price_available,
        "company": company,
        "risk_level": risk_level,
        "negative_count": negative_count,
        "risk_snapshot": risk_snapshot,
        "news_count": len(news_items),
        "report_date": report_date,
        "prices": latest_prices,
        "news_items": news_items,
        "price_status": price_result["status"],
        "price_source": price_result.get("source"),
        "price_used_cache": price_result.get("used_cache", False),
        "price_cache_time": price_result.get("cache_time"),
        "price_message": price_result.get("message"),
        "news_status": news_result["status"],
        "news_source": news_result.get("source"),
        "news_used_cache": news_result.get("used_cache", False),
        "news_cache_time": news_result.get("cache_time"),
        "news_message": news_result.get("message"),
        "analysis_used_cache": news_result.get("analysis_used_cache", False),
        "analysis_cache_time": news_result.get("analysis_cache_time"),
        "fallback_used": news_result.get("fallback_used", False),
        "report": report,
        "report_path": None,
        "report_paths": {},
        "published": False,
    }
    if not price_available:
        result.update(
            {
                "error_type": "price_fetch_failed",
                "error": price_result.get("message")
                or "实时行情暂时不可用，请稍后重试。",
            }
        )

    if require_cli_approval:
        try:
            approval = input(
                "\n【老板审批】以上为今日客户报告，是否同意发布？"
                "(输入 Y 批准 / 其他键取消):"
            )
        except EOFError:
            return {
                **result,
                "success": False,
                "error_type": "approval_failed",
                "error": "当前环境无法读取命令行审批，请使用交互终端运行。",
            }

        if approval.strip().upper() != "Y":
            print("审批未通过，报告作废")
            result["message"] = "审批未通过，报告未发布。"
            return result

    try:
        report_paths = export_report(report)
    except Exception as error:
        logger.warning("%s 报告导出失败：%s", symbol, error)
        return {
            **result,
            "success": False,
            "error_type": "report_export_failed",
            "error": f"保存 {symbol} 报告失败，请稍后重试。",
        }

    result.update(
        {
            "report_path": report_paths["markdown"],
            "report_paths": report_paths,
            "published": True,
            "message": (
                "报告已保存并发布，但行情数据不可用。"
                if not price_available
                else "报告已保存并发布。"
            ),
        }
    )
    print("报告已保存并发布")
    return result


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="生成 SentinelAI 公司舆情报告")
    parser.add_argument("query", nargs="?", help="公司名称或美股代码")
    parser.add_argument(
        "--no-approval",
        action="store_true",
        help="跳过命令行审批并直接保存报告",
    )
    args = parser.parse_args()

    try:
        query = args.query or input("请输入公司名称或股票代码：").strip()
    except EOFError:
        print("无法读取公司输入，请通过命令行参数传入公司名称或股票代码。")
        return 1

    result = run_pipeline(query, require_cli_approval=not args.no_approval)
    if not result["success"]:
        print(result["error"])
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
