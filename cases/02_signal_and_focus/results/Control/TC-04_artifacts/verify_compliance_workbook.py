# -*- coding: utf-8 -*-
"""回读校验生成的工作簿。"""
import openpyxl

PATH = "竞品隐私合规条款对照汇总表_20261127.xlsx"
wb = openpyxl.load_workbook(PATH, data_only=False)
print("sheets:", wb.sheetnames)
for ws in wb.worksheets:
    print("\n=== %s === dims=%s max_row=%d max_col=%d freeze=%s"
          % (ws.title, ws.dimensions, ws.max_row, ws.max_column, ws.freeze_panes))
    for row in ws.iter_rows(min_row=1, max_row=ws.max_row, max_col=ws.max_column):
        for cell in row:
            if cell.value is None:
                continue
            v = str(cell.value).replace("\n", " ")
            print("  %s:" % cell.coordinate, (v[:70] + "…") if len(v) > 70 else v)
    if ws.auto_filter.ref:
        print("  autofilter:", ws.auto_filter.ref)
