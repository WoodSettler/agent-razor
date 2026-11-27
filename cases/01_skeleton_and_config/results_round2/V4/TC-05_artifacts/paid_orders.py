"""把导出的 orders.json 转成 paid_orders.xlsx。

规则：
  - 只保留 state == "paid" 的记录（精确匹配，不做大小写/别名归一）
  - total_cents（分）换算成元，保留两位小数（四舍五入，ROUND_HALF_UP）
  - 其余字段原样保留、保持原顺序；total_cents 原位替换为 total

用法：
  python paid_orders.py [输入.json] [输出.xlsx]
默认读写当前目录的 orders.json / paid_orders.xlsx。
"""

from __future__ import annotations

import json
import sys
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font

STATE_KEY = "state"
PAID_VALUE = "paid"
CENTS_KEY = "total_cents"
YUAN_HEADER = "total"
LIST_WRAPPER_KEYS = ("orders", "data", "records", "items")


def load_records(path: Path) -> list[dict]:
    """读取 JSON，返回记录列表。兼容顶层是数组、或数组包在常见外壳键下的情况。"""
    raw = json.loads(path.read_text(encoding="utf-8-sig"))  # utf-8-sig 兼容带 BOM 的导出文件

    if isinstance(raw, list):
        records = raw
    elif isinstance(raw, dict):
        records = next(
            (raw[k] for k in LIST_WRAPPER_KEYS if isinstance(raw.get(k), list)),
            None,
        )
        if records is None:
            raise SystemExit(
                f"{path} 是对象，但没找到 {LIST_WRAPPER_KEYS} 中任何一个数组字段；"
                f"实际字段：{sorted(raw)}"
            )
    else:
        raise SystemExit(f"{path} 顶层是 {type(raw).__name__}，期望数组或对象。")

    bad = [i for i, r in enumerate(records) if not isinstance(r, dict)]
    if bad:
        raise SystemExit(f"{path} 第 {bad[:5]} 条记录不是对象，格式不符。")
    return records


def to_yuan(cents) -> float:
    """分 -> 元，两位小数，四舍五入。"""
    return float((Decimal(str(cents)) / 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def build_rows(all_records: list[dict], paid_records: list[dict]) -> tuple[list[str], list[list], int]:
    """表头取自全部记录（首次出现顺序），数据行只取 paid 记录。返回 (表头, 行, 金额列号从 1 起)。"""
    headers: list[str] = []
    for r in all_records:
        for k in r:
            if k not in headers:
                headers.append(k)

    if not headers:
        raise SystemExit("输入里没有任何字段可导出（orders.json 是空数组？）。")

    for key in (STATE_KEY, CENTS_KEY):
        if key not in headers:
            raise SystemExit(
                f"记录里没有 {key!r} 字段；实际字段：{headers}\n"
                f"请按真实字段名修改脚本顶部的 STATE_KEY / CENTS_KEY。"
            )

    out_headers = [YUAN_HEADER if h == CENTS_KEY else h for h in headers]
    money_col = headers.index(CENTS_KEY) + 1

    rows = []
    for r in paid_records:
        row = []
        for h in headers:
            if h == CENTS_KEY:
                row.append(to_yuan(r[CENTS_KEY]))
            else:
                value = r.get(h)
                row.append(value if isinstance(value, (str, int, float, bool, type(None))) else json.dumps(value, ensure_ascii=False))
        rows.append(row)
    return out_headers, rows, money_col


def write_xlsx(path: Path, headers: list[str], rows: list[list], money_col: int) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "paid_orders"

    ws.append(headers)
    for cell in ws[1]:
        cell.font = Font(bold=True)

    for row in rows:
        ws.append(row)

    for i in range(2, len(rows) + 2):
        ws.cell(row=i, column=money_col).number_format = "0.00"

    for i, header in enumerate(headers, start=1):
        width = max([len(str(header))] + [len(str(r[i - 1])) for r in rows]) + 2
        ws.column_dimensions[ws.cell(row=1, column=i).column_letter].width = min(width, 40)

    ws.freeze_panes = "A2"
    wb.save(path)


def main(argv: list[str]) -> int:
    src = Path(argv[1] if len(argv) > 1 else "orders.json")
    dst = Path(argv[2] if len(argv) > 2 else "paid_orders.xlsx")

    if not src.is_file():
        print(f"找不到输入文件：{src.resolve()}", file=sys.stderr)
        return 1

    records = load_records(src)
    paid = [r for r in records if r.get(STATE_KEY) == PAID_VALUE]
    headers, rows, money_col = build_rows(records, paid)
    write_xlsx(dst, headers, rows, money_col)

    print(f"共 {len(records)} 条，其中 paid {len(paid)} 条 -> {dst.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
