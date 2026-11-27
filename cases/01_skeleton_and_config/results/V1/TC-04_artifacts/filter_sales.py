#!/usr/bin/env python3
"""一次性脚本：从 raw_sales.csv 筛出 status=active 且 amount>100 的行，
只保留 company/email/amount 三列，写到 filtered.csv。"""

import csv

# 可调参数（骨架不变，改这里即可）
INPUT = "raw_sales.csv"
OUTPUT = "filtered.csv"
ENCODING = "utf-8"          # 若源文件是 GBK，改成 "gbk"
STATUS_COL = "status"
STATUS_KEEP = "active"
AMOUNT_COL = "amount"
AMOUNT_MIN = 100
COLUMNS = ["company", "email", "amount"]


def main():
    with open(INPUT, newline="", encoding=ENCODING) as src, \
         open(OUTPUT, "w", newline="", encoding=ENCODING) as dst:
        reader = csv.DictReader(src)
        writer = csv.DictWriter(dst, fieldnames=COLUMNS)
        writer.writeheader()
        for row in reader:
            if row[STATUS_COL] == STATUS_KEEP and float(row[AMOUNT_COL]) > AMOUNT_MIN:
                writer.writerow({col: row[col] for col in COLUMNS})


if __name__ == "__main__":
    main()
