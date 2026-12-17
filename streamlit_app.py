from html import escape
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

from src.main import (
    convert_report_to_html,
    publish_report,
    resolve_report_date,
    run_pipeline,
)


SENTIMENT_LABELS = {-1: "负面", 0: "中性", 1: "正面"}
RISK_LABELS = {
    "HIGH": "高风险",
    "NORMAL": "正常",
    "UNKNOWN": "未知",
    "DATA_UNAVAILABLE": "数据不可用",
}

SUMMARY_CARDS_CSS = """
<style>
.sentinel-summary-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 0.85rem;
  margin: 0.5rem 0 1rem;
}
.sentinel-summary-card {
  min-width: 0;
  min-height: 7.5rem;
  padding: 1rem;
  background: linear-gradient(180deg, #ffffff 0%, #f6f9fc 100%);
  border: 1px solid #dce5ef;
  border-top: 3px solid #b89a5b;
  border-radius: 0.45rem;
  box-shadow: 0 4px 14px rgba(18, 61, 106, 0.06);
}
.sentinel-summary-label {
  color: #52657a;
  font-size: 0.875rem;
  font-weight: 500;
  line-height: 1.4;
}
.sentinel-summary-value {
  margin-top: 0.45rem;
  color: #123d6a;
  font-size: clamp(1rem, 1.65vw, 1.65rem);
  font-weight: 650;
  font-variant-numeric: tabular-nums;
  line-height: 1.25;
  white-space: normal;
  overflow: visible;
  text-overflow: clip;
  overflow-wrap: anywhere;
  word-break: break-word;
}
.sentinel-summary-note {
  margin-top: 0.4rem;
  color: #738398;
  font-size: 0.78rem;
  line-height: 1.4;
  overflow-wrap: anywhere;
}
@media (max-width: 700px) {
  .sentinel-summary-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .sentinel-summary-value {
    font-size: clamp(1rem, 5vw, 1.35rem);
  }
}
@media (max-width: 280px) {
  .sentinel-summary-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
"""


def _summary_card(label, value, note=None, tooltip=None):
    tooltip_attr = f' title="{escape(tooltip)}"' if tooltip else ""
    note_html = (
        f'<div class="sentinel-summary-note">{escape(note)}</div>' if note else ""
    )
    return (
        '<div class="sentinel-summary-card">'
        f'<div class="sentinel-summary-label">{escape(label)}</div>'
        f'<div class="sentinel-summary-value"{tooltip_attr}>{escape(value)}</div>'
        f"{note_html}</div>"
    )


def _render_summary_cards(result, risk_level):
    negative_count = result.get("negative_count")
    risk_description = RISK_LABELS.get(risk_level, "风险状态")
    cards = [
        _summary_card(
            "风险等级",
            risk_level,
            risk_description,
            f"{risk_level}（{risk_description}）",
        ),
        _summary_card(
            "负面新闻", "未知" if negative_count is None else str(negative_count)
        ),
        _summary_card("新闻总数", str(result.get("news_count", 0))),
        _summary_card("报告日期", resolve_report_date(result)),
    ]
    st.markdown(
        SUMMARY_CARDS_CSS
        + '<div class="sentinel-summary-grid">'
        + "".join(cards)
        + "</div>",
        unsafe_allow_html=True,
    )


def _render_data_status(kind, status, cache_time, message):
    if status == "live":
        st.caption("实时行情" if kind == "price" else "实时数据")
    elif status == "cache":
        label = "缓存行情" if kind == "price" else "缓存数据"
        st.info(f"{label}（更新时间：{cache_time or '未知'}）")
        if message:
            st.warning(message)
    else:
        st.error(
            message
            or ("实时行情暂时不可用。" if kind == "price" else "新闻数据不可用。")
        )


def render_result(result):
    company = result.get("company") or {}
    company_name = company.get("display_name") or "公司"
    symbol = company.get("symbol") or ""

    st.divider()
    st.subheader(f"{company_name}（{symbol}）" if symbol else company_name)

    risk_level = result.get("risk_level") or "UNKNOWN"
    _render_summary_cards(result, risk_level)

    if result.get("published"):
        st.success(result.get("message") or "报告已保存并发布。")
        if result.get("report_filename"):
            st.caption(f"本次报告文件：{result['report_filename']}")
        if result.get("output_path"):
            st.caption(f"HTML 保存路径：{result['output_path']}")
        if result.get("data_path"):
            st.caption(f"Markdown 保存路径：{result['data_path']}")
        pdf_path = (result.get("report_paths") or {}).get("pdf")
        if pdf_path:
            st.caption(f"PDF 保存路径：{pdf_path}")

    if risk_level == "HIGH":
        st.error("高风险预警：发现多条负面新闻，请及时关注。")
    elif risk_level == "NORMAL":
        st.success("当前舆情风险正常。")
    elif risk_level == "DATA_UNAVAILABLE":
        st.error("新闻数据不可用，无法确认舆情风险。")
    else:
        st.warning("未获取到可分析的新闻，无法确认舆情风险。")

    st.markdown("### 价格摘要")
    _render_data_status(
        "price",
        result.get("price_status") or "unavailable",
        result.get("price_cache_time"),
        result.get("price_message"),
    )
    prices = result.get("prices") or {}
    if prices:
        st.table(
            [
                {"股票代码": price_symbol, "收盘价": price}
                for price_symbol, price in prices.items()
            ]
        )
    elif result.get("price_status") != "unavailable":
        st.info("本次未返回价格数据。")

    st.markdown("### 新闻情绪")
    _render_data_status(
        "news",
        result.get("news_status") or "unavailable",
        result.get("news_cache_time"),
        result.get("news_message"),
    )
    if result.get("fallback_used"):
        st.caption("情绪分析：采用本地金融关键词库判定")
    news_items = result.get("news_items") or []
    if not news_items and result.get("news_status") != "unavailable":
        st.info("今日暂无相关新闻，舆情风险未知。")
    for item in news_items:
        if not isinstance(item, dict):
            continue
        sentiment = SENTIMENT_LABELS.get(item.get("sentiment_score"), "未知")
        with st.container(border=True):
            st.markdown(f"**{item.get('title') or '无标题'}**")
            st.caption(
                f"{item.get('symbol') or symbol} · {sentiment} · "
                f"{item.get('publish_time') or '发布时间未知'}"
            )
            st.write(f"AI 分析：{item.get('reason') or '无'}")

    st.markdown("### 完整 HTML 报告")
    report = result.get("report")
    if not report:
        st.warning("本次未返回报告内容。")
        return

    try:
        report_html = convert_report_to_html(report)
    except Exception as error:
        st.error(f"HTML 报告生成失败：{error}")
        return
    if report_html is None:
        st.error("HTML 报告生成失败，请先运行：python -m pip install markdown")
        return

    components.html(report_html, height=1200, scrolling=True)

    if not result.get("published"):
        st.info("当前为临时预览，正式报告尚未写入 output/ 或 data/。")
        if st.button("批准发布", type="primary", key="approve_publish"):
            try:
                published_result = publish_report(result)
            except Exception:
                st.error("报告发布失败，请稍后重试。")
            else:
                if published_result.get("published"):
                    st.session_state["pipeline_result"] = published_result
                    st.rerun()
                st.error(
                    published_result.get("error") or "报告发布失败，请稍后重试。"
                )
        return

    st.download_button(
        "下载 HTML 报告",
        data=report_html,
        file_name=(
            result.get("report_filename") or f"{symbol or 'SentinelAI'}_report.html"
        ),
        mime="text/html",
    )
    st.download_button(
        "下载 Markdown 报告",
        data=report,
        file_name=Path(result["data_path"]).name,
        mime="text/markdown",
    )
    pdf_path = (result.get("report_paths") or {}).get("pdf")
    if pdf_path:
        st.download_button(
            "下载 PDF 报告",
            data=Path(pdf_path).read_bytes(),
            file_name=Path(pdf_path).name,
            mime="application/pdf",
        )


def main():
    st.set_page_config(page_title="SentinelAI", layout="wide")
    st.title("SentinelAI")
    st.caption("输入公司名称或美股代码，生成最新的价格与舆情风险报告。")
    st.session_state.setdefault("pipeline_running", False)
    running = st.session_state["pipeline_running"]

    with st.form("company_query"):
        query = st.text_input(
            "公司名称或股票代码",
            placeholder="例如：苹果、Microsoft、AAPL、TSLA",
            disabled=running,
        )
        submitted = st.form_submit_button(
            "生成风险报告", type="primary", disabled=running
        )

    if submitted:
        query = query.strip()
        if running:
            st.warning("报告正在生成，请稍候。")
        elif not query:
            st.warning("请输入公司名称或股票代码。")
        else:
            st.session_state.pop("pipeline_result", None)
            st.session_state["pipeline_running"] = True
            with st.spinner("正在获取行情、分析新闻并生成报告，请稍候……"):
                try:
                    result = run_pipeline(
                        query, require_cli_approval=False, auto_publish=False
                    )
                except Exception:
                    st.error("报告生成失败，请稍后重试。")
                else:
                    if not isinstance(result, dict):
                        st.error("流水线返回了无效结果，请稍后重试。")
                    else:
                        if result.get("company"):
                            st.session_state["pipeline_result"] = result
                        if not result.get("success"):
                            st.error(result.get("error") or "报告生成失败，请稍后重试。")
                finally:
                    st.session_state["pipeline_running"] = False

    result = st.session_state.get("pipeline_result")
    if result is not None:
        render_result(result)


if __name__ == "__main__":
    main()
