#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把当前目录的 orders.json 转成 paid_orders.xlsx。

规则（本次给定值集中在下面的「配置」区，改这里即可，无需动逻辑）：
  1. 只保留 state == "paid" 的记录；
  2. total_cents 由「分」换算为「元」，保留两位小数；
  3. 其余字段原样保留，列顺序沿用记录中首次出现的顺序。

运行方式（需已安装 openpyxl）：
    python orders_to_excel.py
"""

from __future__ import annotations

import json
import sys
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font

# ------------------------------- 配置 -------------------------------
INPUT_PATH = Path("orders.json")        # 输入：当前目录导出的 orders.json
OUTPUT_PATH = Path("paid_orders.xlsx")  # 输出文件名

STATE_FIELD = "state"                   # 状态字段
STATE_VALUE = "paid"                    # 只保留该状态值

AMOUNT_FIELD = "total_cents"            # 源金额字段（单位：分）
AMOUNT_HEADER = "total_yuan"            # 换算后列名（单位已变，不再沿用 *_cents）
AMOUNT_FORMAT = "0.00"                  # 单元格显示格式：两位小数

SHEET_TITLE = None                      # 未指定工作表名：None 用 Excel 默认表名，需要时填字符串
# --------------------------------------------------------------------

CENTS_PER_YUAN = Decimal(100)
QUANT = Decimal("0.01")


def load_records(path: Path) -> list[dict]:
    """读取 JSON，返回记录列表；接受顶层数组或含数组的对象（如 {"orders": [...]}）。"""
    with path.open("r", encoding="utf-8-sig") as fh:
        data = json.load(fh)

    if isinstance(data, dict):
        data = next((v for v in data.values() if isinstance(v, list)), None)

    if not isinstance(data, list):
        raise ValueError(f"{path} 的结构无法识别：顶层既不是数组，也没有数组字段")

    if not all(isinstance(item, dict) for item in data):
        raise ValueError(f"{path} 中存在非对象元素，无法按记录处理")

    return data


def cents_to_yuan(value, where: str):
    """分 -> 元，四舍五入保留两位小数；空值返回 None。"""
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        raise ValueError(f"{where} 的 {AMOUNT_FIELD} 不是数字：{value!r}")
    try:
        yuan = (Decimal(str(value)) / CENTS_PER_YUAN).quantize(QUANT, rounding=ROUND_HALF_UP)
    except InvalidOperation as exc:
        raise ValueError(f"{where} 的 {AMOUNT_FIELD} 不是数字：{value!r}") from exc
    return float(yuan)


def cell_value(value):
    """把 JSON 值转成 openpyxl 能写入的标量。"""
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return value


def build_sheet(records: list[dict], title):
    workbook = Workbook()
    sheet = workbook.active
    if title:
        sheet.title = title

    columns = list(dict.fromkeys(key for record in records for key in record))
    headers = [AMOUNT_HEADER if key == AMOUNT_FIELD else key for key in columns]

    if columns:
        sheet.append(headers)
        for cell in sheet[1]:
            cell.font = Font(bold=True)

        amount_col = columns.index(AMOUNT_FIELD) + 1 if AMOUNT_FIELD in columns else None

        for index, record in enumerate(records, start=2):
            row = []
            for key in columns:
                if key == AMOUNT_FIELD:
                    row.append(cents_to_yuan(record.get(key), f"第 {index - 1} 条记录"))
                else:
                    row.append(cell_value(record.get(key)))
            sheet.append(row)

        for column_cells in sheet.columns:
            letter = column_cells[0].column_letter
            width = max(len(str(cell.value)) for cell in column_cells if cell.value is not None) if any(
                cell.value is not None for cell in column_cells
            ) else 0
            sheet.column_dimensions[letter].width = min(max(width + 2, 10), 40)

        if amount_col:
            letter = sheet.cell(row=1, column=amount_col).column_letter
            for cell in sheet[letter][1:]:
                cell.number_format = AMOUNT_FORMAT

    return workbook


def main() -> int:
    if not INPUT_PATH.exists():
        print(f"找不到输入文件：{INPUT_PATH.resolve()}", file=sys.stderr)
        return 1

    records = load_records(INPUT_PATH)
    paid = [record for record in records if record.get(STATE_FIELD) == STATE_VALUE]

    workbook = build_sheet(paid, SHEET_TITLE)
    workbook.save(OUTPUT_PATH)

    print(f"读取 {len(records)} 条，保留 {STATE_FIELD}={STATE_VALUE!r} 的 {len(paid)} 条，"
          f"跳过 {len(records) - len(paid)} 条")
    print(f"已写出：{OUTPUT_PATH.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
