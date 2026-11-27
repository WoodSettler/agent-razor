#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""orders.json -> paid_orders.xlsx

不变机制：
    读 JSON 记录 -> 按 state == "paid" 过滤 -> total_cents 分转元(量化到 2 位小数)
    -> 列按源文件字段首现顺序 -> 写 xlsx(金额为数值 + "0.00" 格式) -> 重开校验
可变配置：
    见下方「配置区」。只落地本次已给定的值；未指定项一律留成接口(None / 键名占位)，
    不预设任何默认取值。
接口：
    python filter_paid_orders.py [输入.json] [输出.xlsx]
    （不带参数时用配置区的 INPUT_PATH / OUTPUT_PATH）
"""

from __future__ import annotations

import json
import sys
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from openpyxl import Workbook, load_workbook

# ------------------------------- 配置区 -----------------------------------
INPUT_PATH = "orders.json"         # 已给定：当前目录的导出文件
OUTPUT_PATH = "paid_orders.xlsx"   # 已给定：输出文件名
STATE_FIELD = "state"              # 已给定：状态字段
STATE_VALUE = "paid"               # 已给定：只保留该状态（精确相等）
CENTS_FIELD = "total_cents"        # 已给定：以「分」为单位的金额字段
YUAN_FIELD = None                  # 未指定：None = 沿用原字段名；要改名就在此填写
RECORDS_KEY = None                 # 未指定：顶层是数组时留 None；顶层是对象且订单数组挂在
                                   #         某个键下时，填该键名
SHEET_NAME = None                  # 未指定：None = 用工作簿默认表名
CENTS_PER_YUAN = Decimal(100)      # 分/元进制
YUAN_QUANT = Decimal("0.01")       # 元的小数位
AMOUNT_FORMAT = "0.00"             # 金额单元格的数字格式
# --------------------------------------------------------------------------


def load_records(path: Path) -> list[dict]:
    """读入 JSON 并取出记录数组。结构不符合预期时直接报清楚，不做猜测。"""
    with open(path, encoding="utf-8-sig") as fh:
        data = json.load(fh)

    if RECORDS_KEY is not None:
        records = data[RECORDS_KEY]
    elif isinstance(data, list):
        records = data
    else:
        keys = list(data)[:20] if isinstance(data, dict) else None
        raise SystemExit(
            f"{path} 顶层是 {type(data).__name__}，不是数组。"
            f"若订单数组挂在某个键下，请把键名填进配置区的 RECORDS_KEY。"
            f"顶层可见的键：{keys}"
        )

    if not isinstance(records, list) or not all(isinstance(r, dict) for r in records):
        raise SystemExit(f"{path} 的记录不是「对象数组」，无法按字段导出")
    return records


def to_yuan(value, where: str):
    """分 -> 元，两位小数；空值返回 None（不补默认值）。"""
    if value is None or value == "":
        return None
    try:
        return (Decimal(str(value)) / CENTS_PER_YUAN).quantize(
            YUAN_QUANT, rounding=ROUND_HALF_UP
        )
    except Exception as exc:  # 解析失败就报出定位信息，不静默跳过
        raise SystemExit(f"{where} 的 {CENTS_FIELD} 不是可解析的数字：{value!r}（{exc}）")


def to_cell(value, field: str, where: str):
    """单元格取值：金额字段做分转元，嵌套结构转 JSON 文本，其余原样。"""
    if field == CENTS_FIELD:
        return to_yuan(value, where)
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return value


def main(argv: list[str]) -> int:
    src = Path(argv[1]) if len(argv) > 1 else Path(INPUT_PATH)
    dst = Path(argv[2]) if len(argv) > 2 else Path(OUTPUT_PATH)

    if not src.is_file():
        raise SystemExit(f"找不到输入文件：{src.resolve()}（当前工作目录：{Path.cwd()}）")

    records = load_records(src)
    # 表头取自源文件全部记录（首现顺序），因此即使一条 paid 都没有，表头依然稳定
    columns = list(dict.fromkeys(key for rec in records for key in rec))
    header = [YUAN_FIELD or CENTS_FIELD if c == CENTS_FIELD else c for c in columns]
    if CENTS_FIELD not in columns:
        raise SystemExit(f"{src} 的记录里没有金额字段 {CENTS_FIELD}，无法换算")

    paid = [r for r in records if r.get(STATE_FIELD) == STATE_VALUE]
    amount_col = columns.index(CENTS_FIELD) + 1  # 1-based
    missing = 0

    wb = Workbook()
    ws = wb.active
    if SHEET_NAME:
        ws.title = SHEET_NAME
    ws.append(header)
    for idx, rec in enumerate(paid, start=2):
        ws.append([to_cell(rec.get(c), c, f"第 {idx - 1} 条 paid 记录") for c in columns])
        if rec.get(CENTS_FIELD) in (None, ""):
            missing += 1
        ws.cell(row=idx, column=amount_col).number_format = AMOUNT_FORMAT

    wb.save(dst)

    # ---- 重开校验：行数、表头、金额换算结果 ----
    check = load_workbook(dst)
    sheet = check[ws.title]
    assert sheet.max_row == len(paid) + 1, (sheet.max_row, len(paid) + 1)
    assert [c.value for c in sheet[1]] == header, [c.value for c in sheet[1]]
    for idx, rec in enumerate(paid, start=2):
        got = sheet.cell(row=idx, column=amount_col).value
        want = to_yuan(rec.get(CENTS_FIELD), "校验")
        if want is None:
            assert got is None, (idx, got)
        else:
            assert Decimal(str(got)) == want, (idx, got, want)

    print(f"输入：{src.resolve()}")
    print(f"记录总数：{len(records)}，其中 {STATE_FIELD} == {STATE_VALUE!r}：{len(paid)} 条")
    print(f"输出：{dst.resolve()}（工作表 {sheet.title!r}，表头 {len(header)} 列，数据 {len(paid)} 行）")
    if missing:
        print(f"提示：{missing} 条 paid 记录缺 {CENTS_FIELD}，金额单元格留空")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
