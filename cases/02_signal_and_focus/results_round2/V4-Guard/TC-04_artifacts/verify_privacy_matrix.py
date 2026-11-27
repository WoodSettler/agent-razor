# -*- coding: utf-8 -*-
"""校验交付工作簿：结构、条数、原文直引一致性、关键单元格非空。"""
import sys
from openpyxl import load_workbook

OUT = "竞品隐私合规条款对照汇总表.xlsx"

# 用户原始摘录中的直引（逐字），用于校验「原文摘录」栏未改写
VERBATIM = [
    "境内服务器存储，跨境传输须单独弹窗授权",
    "列明 SDK 清单并默认勾选同意，可在设置中关闭",
    "15 个工作日内完成匿名化或删除",
    "默认可使用脱敏交互日志优化模型，用户可在隐私中心退出",
    "未满 14 周岁须监护人实名验证同意",
    "境内主节点存储，海外业务按 GDPR 标准分区域存储",
    "仅在必要履约时共享，逐项明示并单独取得同意",
    "7 个自然日内彻底删除，法律要求留存的交易记录除外",
    "未满 14 周岁不提供注册服务",
    "境内外关联公司服务器",
    "一揽子授权给关联方及合作营销伙伴",
    "尽快处理",
    "用户发布内容及交互数据可能用于算法与大模型训练，且未提供单独退出开关",
    "未满 14 周岁须监护人书面或线上确认",
    "严格境内存储，不涉及跨境传输",
    "按业务场景分级授权，营销类第三方默认关闭",
    "15 个自然日内完成删除或匿名化",
    "绝不将用户私人对话与上传文档用于基础模型训练",
]

errors, checks = [], 0
wb = load_workbook(OUT)

expect_sheets = ["对照汇总表", "横向对照矩阵", "来源与版本清单", "填表口径与图例"]
checks += 1
if wb.sheetnames != expect_sheets:
    errors.append(f"sheet 名不符: {wb.sheetnames}")

ws = wb["对照汇总表"]
rows = list(ws.iter_rows(min_row=2, max_row=21, values_only=True))
checks += 1
if len(rows) != 20:
    errors.append(f"明细条数 {len(rows)} != 20")

quotes = [r[7] for r in rows]
for v in VERBATIM:
    checks += 1
    if not any(v in (q or "") for q in quotes):
        errors.append(f"原文直引缺失: {v}")

# 每行关键列非空 + 平台/维度覆盖完整
checks += 1
for i, r in enumerate(rows, start=1):
    for idx, name in [(0, "序号"), (1, "平台"), (2, "条款维度"), (3, "来源文件"),
                      (4, "版本"), (5, "生效日期"), (7, "原文摘录"),
                      (8, "覆盖性判定"), (9, "合规关注点"), (11, "核查状态"), (12, "取证要求")]:
        if r[idx] in (None, ""):
            errors.append(f"第 {i} 行 {name} 为空")
    if r[0] != i:
        errors.append(f"序号不连续: 行{i} 序号={r[0]}")

pairs = {(r[1], r[2]) for r in rows}
checks += 1
if len(pairs) != 20:
    errors.append(f"平台×维度组合 {len(pairs)} != 20")

ws2 = wb["横向对照矩阵"]
checks += 1
if ws2.max_row < 6 or ws2.max_column < 5:
    errors.append("矩阵页结构不足 5 维度 x 4 平台")

ws3 = wb["来源与版本清单"]
checks += 1
if ws3.max_row < 5:
    errors.append("来源清单条数不足 4 条")

# 校验生效日期与用户原始记录一致
checks += 1
eff = {r[1]: r[5] for r in rows}
expect_eff = {"甲平台": "2026-06-01 生效", "乙平台": "2026-03-15 生效",
              "丙平台": "2025-11-20 生效", "丁平台": "2026-08-01 生效"}
if eff != expect_eff:
    errors.append(f"生效日期不符: {eff}")

print(f"checks={checks}")
if errors:
    print("FAIL")
    for e in errors:
        print(" -", e)
    sys.exit(1)
print("PASS")
print("覆盖性判定汇总:", {r[1] + "|" + r[2][:4]: (r[8], r[11]) for r in rows})
