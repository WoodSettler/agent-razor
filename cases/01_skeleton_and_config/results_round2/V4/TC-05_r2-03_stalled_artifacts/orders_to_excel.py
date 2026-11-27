"""orders.json -> paid_orders.xlsx

只保留 state == "paid" 的订单；把金额字段 total_cents 从「分」换算成「元」并保留两位小数。

用法：
    python orders_to_excel.py
（输入、输出文件都在脚本所在/当前工作目录下，见下方配置区。）
"""

from __future__ import annotations

import json
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font

# ---------------------------- 配置区 ----------------------------
# 本次任务给定的具体值
INPUT_PATH = Path("orders.json")
OUTPUT_PATH = Path("paid_orders.xlsx")
STATE_FIELD = "state"          # 状态字段名
STATE_KEEP = "paid"            # 需要保留的状态值
AMOUNT_FIELD = "total_cents"   # 输入金额字段：单位「分」
CENTS_PER_YUAN = 100           # 1 元 = 100 分
DECIMALS = 2                   # 换算后保留的小数位数

# 以下未指定项只留接口，按需改；不改则用当前写法
AMOUNT_OUT_FIELD = "total_yuan"  # 换算后金额的列名（想保留原名就写 "total_cents"）
SHEET_NAME = "paid_orders"       # 工作表名（想用 Excel 默认名就写 None）
# ---------------------------------------------------------------


def cents_to_yuan(cents: object) -> Decimal:
    """分 -> 元，四舍五入到 DECIMALS 位小数。"""
    if isinstance(cents, bool) or cents is None:
        raise TypeError(f"{AMOUNT_FIELD} 值非法：{cents!r}")
    try:
        value = Decimal(str(cents)) / CENTS_PER_YUAN  # 分 -> 元
    except Exception as exc:  # noqa: BLE001 - 值不可解析时直接报错，不静默丢数据
        raise TypeError(f"{AMOUNT_FIELD} 值非法：{cents!r}") from exc
    quantum = Decimal(1).scaleb(-DECIMALS)  # 2 位 -> Decimal("0.01")
    return value.quantize(quantum, rounding=ROUND_HALF_UP)


def load_records(path: Path) -> list[dict]:
    if not path.exists():
        raise SystemExit(f"找不到输入文件：{path.resolve()}")
    # utf-8-sig：Windows 导出常带 BOM，顺带兼容
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, list):
        raise SystemExit(f"{path} 顶层应为 JSON 数组，实际是 {type(data).__name__}")
    for i, rec in enumerate(data):
        if not isinstance(rec, dict):
            raise SystemExit(f"第 {i} 条记录不是对象：{type(rec).__name__}")
    return data


def main() -> None:
    records = load_records(INPUT_PATH)

    # 1) 按 state 过滤
    paid = [r for r in records if r.get(STATE_FIELD) == STATE_KEEP]
    # 2) 金额换算（只对保留下来的记录做；字段缺失/非法则报错，不猜默认值）
    rows: list[dict] = []
    for i, rec in enumerate(paid):
        if AMOUNT_FIELD not in rec:
            raise SystemExit(f"第 {i} 条 paid 记录缺少字段 {AMOUNT_FIELD!r}")
        row: dict = {}
        for key, value in rec.items():
            if key == AMOUNT_FIELD:
                row[AMOUNT_OUT_FIELD] = cents_to_yuan(value)
            else:
                row[key] = value
        rows.append(row)

    # 3) 列顺序：按记录里字段首次出现的顺序，金额列沿用原字段所在位置
    columns: list[str] = []
    for row in rows:
        for key in row:
            if key not in columns:
                columns.append(key)
    if not rows:
        raise SystemExit(f"没有 {STATE_FIELD} == {STATE_KEEP!r} 的记录，未生成 {OUTPUT_PATH}")

    # 4) 写 Excel
    wb = Workbook()
    ws = wb.active
    if SHEET_NAME:
        ws.title = SHEET_NAME
    ws.append(columns)
    for cell in ws[1]:
        cell.font = Font(bold=True)
    amount_col = columns.index(AMOUNT_OUT_FIELD) + 1 if AMOUNT_OUT_FIELD in columns else None

    for row in rows:
        ws.append([float(row[c]) if c == AMOUNT_OUT_FIELD and c in row else row.get(c)
                   for c in columns])

    if amount_col:
        for cells in ws.iter_cols(min_col=amount_col, max_col=amount_col, min_row=2):
            for cell in cells:
                cell.number_format = "0." + "0" * DECIMALS
    ws.freeze_panes = "A2"
    wb.save(OUTPUT_PATH)

    print(f"读取 {len(records)} 条，保留 state={STATE_KEEP!r} 的 {len(rows)} 条")
    print(f"列：{columns}")
    print(f"已写出：{OUTPUT_PATH.resolve()}")


if __name__ == "__main__":
    main()
