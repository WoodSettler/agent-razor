#!/usr/bin/env python3
"""一次性脚本：读 raw_sales.csv，按条件筛选并挑列，写出 filtered.csv。

用法：把 raw_sales.csv 放在本脚本同目录（或改下面 CONFIG 的路径），然后
    python filter_sales.py
"""

# ==================== 项目配置表（只有这一块是"本例的具体值"）====================
CONFIG = {
    "input":        "raw_sales.csv",                     # 输入文件
    "output":       "filtered.csv",                      # 输出文件
    "filters":      [("status", "==", "active"),         # 全部条件都满足才保留
                     ("amount", ">", 100)],
    "keep_columns": ["company", "email", "amount"],      # 输出列（按此顺序）
    "encoding":     "utf-8-sig",   # 读写都用它：能吃掉 Windows/Excel 的 BOM，纯 UTF-8 也照读
}
# ==============================================================================


# ==================== 通用骨架（只写机制，不含任何项目取值）====================
import csv

OPS = {
    "==": lambda a, b: a == b,
    "!=": lambda a, b: a != b,
    ">":  lambda a, b: a > b,
    ">=": lambda a, b: a >= b,
    "<":  lambda a, b: a < b,
    "<=": lambda a, b: a <= b,
}


def coerce(text):
    """数字串转成数，方便和数字比较；其余原样返回。"""
    try:
        return float(text)
    except (TypeError, ValueError):
        return text


def row_matches(row, filters):
    for column, op, wanted in filters:
        if op not in OPS:
            raise ValueError(f"不支持的比较符: {op}")
        if not OPS[op](coerce(row.get(column, "")), wanted):
            return False
    return True


def run(cfg):
    with open(cfg["input"], newline="", encoding=cfg["encoding"]) as f:
        rows = list(csv.DictReader(f))

    kept = [r for r in rows if row_matches(r, cfg["filters"])]

    with open(cfg["output"], "w", newline="", encoding=cfg["encoding"]) as f:
        writer = csv.DictWriter(f, fieldnames=cfg["keep_columns"], extrasaction="ignore")
        writer.writeheader()
        writer.writerows(kept)

    print(f"{cfg['input']}: {len(rows)} rows read -> {len(kept)} kept -> {cfg['output']}")


if __name__ == "__main__":
    run(CONFIG)
# ==============================================================================
