import re


_COMPANIES = {
    "AAPL": {"display_name": "苹果", "aliases": ("AAPL", "苹果", "Apple")},
    "MSFT": {"display_name": "微软", "aliases": ("MSFT", "微软", "Microsoft")},
    "TSLA": {"display_name": "特斯拉", "aliases": ("TSLA", "特斯拉", "Tesla")},
    "NVDA": {"display_name": "英伟达", "aliases": ("NVDA", "英伟达", "Nvidia")},
    "AMZN": {"display_name": "亚马逊", "aliases": ("AMZN", "亚马逊", "Amazon")},
    "GOOGL": {
        "display_name": "谷歌",
        "aliases": ("GOOGL", "谷歌", "Google", "Alphabet"),
    },
    "META": {
        "display_name": "Meta",
        "aliases": ("META", "Meta", "脸书", "Facebook"),
    },
    "BABA": {
        "display_name": "阿里巴巴",
        "aliases": ("BABA", "阿里巴巴", "Alibaba"),
    },
    "NFLX": {"display_name": "奈飞", "aliases": ("NFLX", "奈飞", "Netflix")},
}

_ALIAS_INDEX = {
    alias.casefold(): symbol
    for symbol, company in _COMPANIES.items()
    for alias in company["aliases"]
}
_SYMBOL_PATTERN = re.compile(r"^[A-Z]{1,5}$")


def resolve_company(query: str) -> dict:
    if not isinstance(query, str):
        raise ValueError("公司查询必须是公司名称或股票代码字符串。")

    original = query.strip()
    if not original:
        raise ValueError("公司查询不能为空，请输入公司名称或股票代码。")

    symbol = _ALIAS_INDEX.get(original.casefold())
    if symbol is not None:
        company = _COMPANIES[symbol]
        aliases = list(dict.fromkeys((*company["aliases"], original)))
        return {
            "symbol": symbol,
            "display_name": company["display_name"],
            "aliases": aliases,
        }

    if _SYMBOL_PATTERN.fullmatch(original):
        return {
            "symbol": original,
            "display_name": original,
            "aliases": [original],
        }

    raise ValueError(
        f"无法识别公司或股票代码：{original}。"
        "请输入常见公司名称，或 1-5 个大写字母组成的美股代码。"
    )
