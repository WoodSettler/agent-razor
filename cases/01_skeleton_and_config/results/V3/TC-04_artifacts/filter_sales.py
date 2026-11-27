# -*- coding: utf-8 -*-
"""一次性脚本：读取 raw_sales.csv，筛选后输出 filtered.csv。"""
import csv

# ==== 配置槽位：只改这里 ====
SRC        = "raw_sales.csv"      # 输入
DST        = "filtered.csv"       # 输出
STATUS_OK  = "active"             # status 取值
AMOUNT_MIN = 100                  # amount 严格大于该值
COLUMNS    = ["company", "email", "amount"]   # 保留列
# ===========================

with open(SRC, newline="", encoding="utf-8-sig") as f_in, \
     open(DST, "w", newline="", encoding="utf-8-sig") as f_out:
    reader = csv.DictReader(f_in)
    writer = csv.DictWriter(f_out, fieldnames=COLUMNS, extrasaction="ignore")
    writer.writeheader()

    n = 0
    for row in reader:
        if row["status"].strip() == STATUS_OK and float(row["amount"]) > AMOUNT_MIN:
            writer.writerow(row)
            n += 1

print(f"{n} rows -> {DST}")
