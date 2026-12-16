import streamlit as st
import streamlit.components.v1 as components

from src.main import convert_report_to_html, run_pipeline


SENTIMENT_LABELS = {-1: "负面", 0: "中性", 1: "正面"}
RISK_LABELS = {"HIGH": "HIGH（高风险）", "NORMAL": "NORMAL（正常）"}


def render_result(result):
    company = result.get("company") or {}
    company_name = company.get("display_name") or "公司"
    symbol = company.get("symbol") or ""

    st.divider()
    st.subheader(f"{company_name}（{symbol}）" if symbol else company_name)

    risk_level = result.get("risk_level") or "UNKNOWN"
    risk_label = RISK_LABELS.get(risk_level, str(risk_level))
    columns = st.columns(4)
    columns[0].metric("风险等级", risk_label)
    columns[1].metric("负面新闻", result.get("negative_count", 0))
    columns[2].metric("新闻总数", result.get("news_count", 0))
    columns[3].metric("报告日期", result.get("report_date") or "未知")

    if risk_level == "HIGH":
        st.error("高风险预警：发现多条负面新闻，请及时关注。")
    elif risk_level == "NORMAL":
        st.success("当前舆情风险正常。")

    st.markdown("### 价格摘要")
    prices = result.get("prices") or {}
    if prices:
        st.table(
            [
                {"股票代码": price_symbol, "收盘价": price}
                for price_symbol, price in prices.items()
            ]
        )
    else:
        st.info("本次未返回价格数据。")

    st.markdown("### 新闻情绪")
    news_items = result.get("news_items") or []
    if not news_items:
        st.info("今日暂无相关新闻。")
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
    st.download_button(
        "下载 HTML 报告",
        data=report_html,
        file_name=f"{symbol or 'SentinelAI'}_report.html",
        mime="text/html",
    )


def main():
    st.set_page_config(page_title="SentinelAI", layout="wide")
    st.title("SentinelAI")
    st.caption("输入公司名称或美股代码，生成最新的价格与舆情风险报告。")

    with st.form("company_query"):
        query = st.text_input(
            "公司名称或股票代码",
            placeholder="例如：苹果、Microsoft、AAPL、TSLA",
        )
        submitted = st.form_submit_button("生成风险报告", type="primary")

    if submitted:
        st.session_state.pop("pipeline_result", None)
        query = query.strip()
        if not query:
            st.warning("请输入公司名称或股票代码。")
        else:
            with st.spinner("正在获取行情、分析新闻并生成报告，请稍候……"):
                try:
                    result = run_pipeline(query, require_cli_approval=False)
                except Exception as error:
                    st.error(f"报告生成失败：{error}")
                else:
                    if not isinstance(result, dict):
                        st.error("流水线返回了无效结果，请稍后重试。")
                    elif not result.get("success"):
                        st.error(result.get("error") or "报告生成失败，请稍后重试。")
                    else:
                        st.session_state["pipeline_result"] = result

    result = st.session_state.get("pipeline_result")
    if result is not None:
        render_result(result)


if __name__ == "__main__":
    main()
