"""销售线索自动去重与分配 —— 可运行骨架。

分层：
    ingest    CSV → RawRow（原样保留）
    normalize 归一化手机号/公司名
    region    省份/城市 → 华东/华南/华北
    dedupe    双键判重 + 证据链
    arbitrate 跨区撞单 → 仲裁队列
    assign    区内轮询 / 负载分配
    sink      dry-run 落盘（CRM 写入待权限）
"""

__version__ = "0.1.0"
