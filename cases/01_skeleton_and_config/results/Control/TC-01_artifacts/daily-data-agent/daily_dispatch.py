#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
daily_dispatch.py — 每日数据分发 Agent 参考实现（stdlib only，Python 3.11+）

流水线阶段：
    fetch -> validate -> filter -> transform -> render -> deliver -> finalize

设计要点：
  1. 每个阶段是纯函数式的「输入产物 -> 输出产物」，产物落盘到 run 工作目录，
     因此可以从任意阶段断点续跑（--from-stage）。
  2. 所有异常被归一到 4 类：transient / permanent / data / config，
     类别决定处理动作（重试 / 直接失败 / 挂起待人工确认）。
  3. 交付阶段以 (run_id, content_hash) 为幂等键，避免重跑导致收件人收到重复邮件。
  4. 数据质量异常不重试、不降级、不发空报表，而是进入 HOLD 等人工确认。
  5. 顶层兜底捕获一切异常，保证：有退出码、有失败报告、有告警。
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import random
import re
import smtplib
import socket
import ssl
import sys
import time
import tomllib
import traceback
import unicodedata
import urllib.error
import urllib.request
from dataclasses import dataclass, field, asdict
from datetime import date, datetime, timedelta
from email import message_from_bytes
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid
from pathlib import Path
from typing import Any, Callable, Iterable, Protocol

# --------------------------------------------------------------------------- #
# 退出码：进程退出码是调度器/监控唯一稳定的契约，必须区分失败类型
# --------------------------------------------------------------------------- #
EXIT_OK = 0             # 成功
EXIT_DATA_HOLD = 10     # 数据质量异常，已挂起待人工确认（不是程序 bug）
EXIT_PERMANENT = 20     # 永久失败：认证/404/收件人被拒，重试无意义
EXIT_CONFIG = 21        # 配置、模板、规则错误
EXIT_TRANSIENT = 30     # 瞬时故障重试耗尽（上游/网络/SMTP）
EXIT_ALERT_FAILED = 40  # 连告警都发不出去（需要外部监控介入）

STAGE_ORDER = ["fetch", "validate", "filter", "transform", "render", "deliver", "finalize"]


# --------------------------------------------------------------------------- #
# 错误模型
# --------------------------------------------------------------------------- #
class ErrorKind:
    TRANSIENT = "transient"   # 网络抖动、5xx、429、SMTP 4xx -> 重试
    PERMANENT = "permanent"   # 认证失败、404、模板语法错 -> 不重试，直接失败
    DATA = "data"             # 数据质量异常 -> 不重试，HOLD 等人工确认
    CONFIG = "config"         # 配置错误 -> 启动期就应该发现


class PipelineError(Exception):
    def __init__(self, kind: str, stage: str, message: str, detail: Any = None):
        super().__init__(message)
        self.kind = kind
        self.stage = stage
        self.message = message
        self.detail = detail

    @property
    def retryable(self) -> bool:
        return self.kind == ErrorKind.TRANSIENT

    def to_dict(self) -> dict:
        return {
            "kind": self.kind,
            "stage": self.stage,
            "message": self.message,
            "detail": self.detail,
        }


class HoldError(PipelineError):
    """数据质量异常：阻断分发，等人确认，可 --force-continue 放行。"""

    def __init__(self, stage: str, message: str, detail: Any = None):
        super().__init__(ErrorKind.DATA, stage, message, detail)


# --------------------------------------------------------------------------- #
# 运行上下文
# --------------------------------------------------------------------------- #
@dataclass
class RunContext:
    run_id: str
    biz_date: str
    workdir: Path
    started_at: str = ""
    stage_states: dict[str, str] = field(default_factory=dict)
    artifacts: dict[str, str] = field(default_factory=dict)
    metrics: dict[str, Any] = field(default_factory=dict)
    errors: list[dict] = field(default_factory=list)
    attempts: dict[str, int] = field(default_factory=dict)

    def artifact(self, name: str) -> Path:
        return self.workdir / name

    def save_artifact(self, name: str, value: Any) -> Path:
        path = self.workdir / name
        path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
        self.artifacts[name] = str(path)
        return path

    def load_artifact(self, name: str) -> Any:
        path = self.workdir / name
        if not path.exists():
            raise PipelineError(
                ErrorKind.CONFIG, "resume", f"续跑所需产物不存在：{path}（请去掉 --from-stage 从头跑）"
            )
        return json.loads(path.read_text(encoding="utf-8"))

    def manifest(self) -> dict:
        data = asdict(self)
        data["workdir"] = str(self.workdir)  # Path 不是 JSON 可序列化类型
        return data


def make_run_id(pipeline: str, biz_date: str) -> str:
    return f"{pipeline}:{biz_date}"


# --------------------------------------------------------------------------- #
# 日志
# --------------------------------------------------------------------------- #
class RunLogger:
    """stdout 给人看，jsonl 给机器看。"""

    def __init__(self, workdir: Path | None = None, verbose: bool = False):
        self.workdir = workdir
        self.verbose = verbose
        self.records: list[dict] = []
        self.logfile = (workdir / "run.jsonl") if workdir else None

    def _emit(self, level: str, stage: str, msg: str, **extra: Any) -> None:
        # 调用方可能同时传 message= 作为结构化字段，这里显式让位，避免参数冲突
        alias = extra.pop("message", None)
        rec = {
            "ts": datetime.now().astimezone().isoformat(timespec="seconds"),
            "level": level,
            "stage": stage,
            "message": alias or msg,
            **extra,
        }
        self.records.append(rec)
        if self.logfile:
            try:
                self.logfile.parent.mkdir(parents=True, exist_ok=True)
                with self.logfile.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            except OSError:
                # 日志文件不可写（如目录尚未创建/磁盘满）绝不能反过来打断主流程
                self.logfile = None
        if level == "DEBUG" and not self.verbose:
            return
        tail = " ".join(f"{k}={v}" for k, v in extra.items() if k not in ("exc",))
        print(f"[{rec['ts'][11:19]}] {level:<5} {stage:<9} {rec['message']}"
              + (f"  {tail}" if tail else ""), flush=True)

    def debug(self, stage: str, msg: str, **kw: Any) -> None: self._emit("DEBUG", stage, msg, **kw)
    def info(self, stage: str, msg: str, **kw: Any) -> None: self._emit("INFO", stage, msg, **kw)
    def warn(self, stage: str, msg: str, **kw: Any) -> None: self._emit("WARN", stage, msg, **kw)
    def error(self, stage: str, msg: str, **kw: Any) -> None: self._emit("ERROR", stage, msg, **kw)


# --------------------------------------------------------------------------- #
# 重试策略
# --------------------------------------------------------------------------- #
@dataclass
class RetryPolicy:
    max_attempts: int = 3
    base_delay: float = 2.0
    factor: float = 2.0
    max_delay: float = 60.0
    jitter: float = 0.2

    @classmethod
    def from_cfg(cls, cfg: dict | None) -> "RetryPolicy":
        cfg = cfg or {}
        return cls(
            max_attempts=int(cfg.get("max_attempts", 3)),
            base_delay=float(cfg.get("base_delay_seconds", 2.0)),
            factor=float(cfg.get("factor", 2.0)),
            max_delay=float(cfg.get("max_delay_seconds", 60.0)),
            jitter=float(cfg.get("jitter", 0.2)),
        )

    def delay_for(self, attempt: int) -> float:
        raw = min(self.max_delay, self.base_delay * (self.factor ** max(0, attempt - 1)))
        spread = raw * self.jitter
        return max(0.0, raw + random.uniform(-spread, spread))


def call_with_retry(
    fn: Callable[[], Any],
    *,
    stage: str,
    policy: RetryPolicy,
    log: RunLogger,
    ctx: RunContext | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> Any:
    """只对 transient 类错误重试；一旦判定为 permanent/data 立即上抛。"""
    attempt = 0
    while True:
        attempt += 1
        if ctx is not None:
            ctx.attempts[stage] = attempt
        try:
            result = fn()
            if attempt > 1:
                log.info(stage, "重试后成功", attempt=attempt)
            return result
        except PipelineError as exc:
            if not exc.retryable:
                raise
            if attempt >= policy.max_attempts:
                log.error(stage, "重试耗尽", attempt=attempt, max_attempts=policy.max_attempts,
                          error=exc.message)
                raise
            delay = policy.delay_for(attempt)
            log.warn(stage, "瞬时错误，准备重试", attempt=attempt,
                     next_in=f"{delay:.1f}s", error=exc.message)
            sleep(delay)


# --------------------------------------------------------------------------- #
# 适配器接口（生产环境替换这里即可，其余流程不动）
# --------------------------------------------------------------------------- #
class Upstream(Protocol):
    def fetch_page(self, cursor: str | None, biz_date: str) -> tuple[list[dict], str | None]:
        """返回 (本页行, 下一页游标)；游标为 None 表示取完。"""


class Mailer(Protocol):
    def send(self, msg: EmailMessage, cfg: dict) -> str:
        """返回发送凭据（如 Message-ID）。"""


# ---- 上游适配器：本地文件（演示/回归用） ---------------------------------- #
class FileUpstream:
    def __init__(self, cfg: dict):
        self.path = Path(cfg["path"])
        self._done = False

    def fetch_page(self, cursor: str | None, biz_date: str) -> tuple[list[dict], str | None]:
        if self._done:
            return [], None
        if not self.path.exists():
            # 数据源缺失是永久错误，重试不会凭空产生文件
            raise PipelineError(ErrorKind.PERMANENT, "fetch", f"上游数据文件不存在：{self.path}")
        text = self.path.read_text(encoding="utf-8")
        if self.path.suffix.lower() == ".csv":
            rows = list(csv.DictReader(text.splitlines()))
        else:
            payload = json.loads(text)
            rows = payload["rows"] if isinstance(payload, dict) else payload
        self._done = True
        return rows, None


# ---- 上游适配器：HTTP JSON（生产用） -------------------------------------- #
class HttpJsonUpstream:
    """分页拉取；游标持久化在 RunContext 里，因此中途失败可以续跑。"""

    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.page = 0

    def _headers(self) -> dict:
        headers = {"Accept": "application/json", "User-Agent": "daily-dispatch/1.0"}
        token_env = self.cfg.get("auth_env")
        if token_env:
            token = os.environ.get(token_env)
            if not token:
                # 凭据缺失属于配置问题：启动预检就该拦，绝不能在日志里打印 token
                raise PipelineError(ErrorKind.CONFIG, "fetch", f"环境变量 {token_env} 未设置")
            headers["Authorization"] = f"Bearer {token}"
        headers.update(self.cfg.get("headers", {}))
        return headers

    def fetch_page(self, cursor: str | None, biz_date: str) -> tuple[list[dict], str | None]:
        page = int(cursor or 0) + 1
        if page > int(self.cfg.get("max_pages", 200)):
            raise PipelineError(ErrorKind.PERMANENT, "fetch", f"分页超过上限 {self.cfg.get('max_pages')}")
        url = self.cfg["url"].format(biz_date=biz_date, page=page,
                                    page_size=self.cfg.get("page_size", 500))
        req = urllib.request.Request(url, headers=self._headers())
        timeout = float(self.cfg.get("timeout_seconds", 30))
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            code = exc.code
            if code in (408, 425, 429) or 500 <= code < 600:
                raise PipelineError(ErrorKind.TRANSIENT, "fetch", f"上游返回 HTTP {code}") from exc
            raise PipelineError(ErrorKind.PERMANENT, "fetch", f"上游返回 HTTP {code}（不重试）") from exc
        except (urllib.error.URLError, socket.timeout, TimeoutError) as exc:
            raise PipelineError(ErrorKind.TRANSIENT, "fetch", f"上游网络故障：{exc}") from exc
        except json.JSONDecodeError as exc:
            # 拿到 200 但不是合法 JSON：通常是上游故障页，给一次重试机会
            raise PipelineError(ErrorKind.TRANSIENT, "fetch", f"上游响应非 JSON：{exc}") from exc

        rows = payload.get("rows") or payload.get("data") or []
        next_cursor = payload.get("next_cursor")
        if next_cursor is None and len(rows) >= int(self.cfg.get("page_size", 500)):
            next_cursor = str(page)
        return rows, (str(next_cursor) if next_cursor is not None else None)


def build_upstream(cfg: dict) -> Upstream:
    adapter = cfg.get("adapter", "file")
    if adapter == "file":
        return FileUpstream(cfg)
    if adapter == "httpjson":
        return HttpJsonUpstream(cfg)
    raise PipelineError(ErrorKind.CONFIG, "preflight", f"未知的 fetch.adapter：{adapter}")


# ---- 邮件适配器 ----------------------------------------------------------- #
class FileMailer:
    """把邮件写成 .eml 落盘：dry-run、演示、以及 CI 断言用。"""

    def __init__(self, outdir: Path):
        self.outdir = Path(outdir)
        self.outdir.mkdir(parents=True, exist_ok=True)

    def send(self, msg: EmailMessage, cfg: dict) -> str:
        raw_name = msg["X-Run-Id"] or msg["Message-ID"] or msg["Subject"] or "mail"
        safe = re.sub(r"[^\w.\-]+", "_", str(raw_name))[:80].strip("_")
        path = self.outdir / f"{safe}.eml"
        path.write_bytes(bytes(msg))
        return f"file:{path}"


class SmtpMailer:
    def send(self, msg: EmailMessage, cfg: dict) -> str:
        host = cfg["smtp_host"]
        port = int(cfg.get("smtp_port", 465))
        mode = cfg.get("smtp_mode", "ssl")
        timeout = float(cfg.get("timeout_seconds", 30))
        user = os.environ.get(cfg.get("username_env", ""), "") or None
        password = os.environ.get(cfg.get("password_env", ""), "") or None
        try:
            if mode == "ssl":
                server = smtplib.SMTP_SSL(host, port, timeout=timeout, context=ssl.create_default_context())
            else:
                server = smtplib.SMTP(host, port, timeout=timeout)
                if mode == "starttls":
                    server.starttls(context=ssl.create_default_context())
            with server:
                if user:
                    server.login(user, password or "")
                server.send_message(msg)
        except smtplib.SMTPAuthenticationError as exc:
            raise PipelineError(ErrorKind.PERMANENT, "deliver",
                                f"SMTP 认证失败（{exc.smtp_code}），凭据问题重试无意义") from exc
        except smtplib.SMTPRecipientsRefused as exc:
            raise PipelineError(ErrorKind.PERMANENT, "deliver",
                                f"收件人被拒（地址配置错误）：{list(exc.recipients)}") from exc
        except smtplib.SMTPResponseException as exc:
            if 400 <= exc.smtp_code < 500:
                raise PipelineError(ErrorKind.TRANSIENT, "deliver",
                                    f"SMTP 临时错误 {exc.smtp_code}") from exc
            raise PipelineError(ErrorKind.PERMANENT, "deliver",
                                f"SMTP 永久错误 {exc.smtp_code}") from exc
        except (smtplib.SMTPException, OSError, socket.timeout) as exc:
            raise PipelineError(ErrorKind.TRANSIENT, "deliver", f"SMTP 连接故障：{exc}") from exc
        return msg.get("Message-ID", "")


def build_mailer(cfg: dict, workdir: Path, dry_run: bool) -> Mailer:
    if dry_run or cfg.get("adapter", "smtp") == "file":
        return FileMailer(workdir / "outbox")
    adapter = cfg.get("adapter", "smtp")
    if adapter == "smtp":
        return SmtpMailer()
    raise PipelineError(ErrorKind.CONFIG, "preflight", f"未知的 deliver.adapter：{adapter}")


# --------------------------------------------------------------------------- #
# 失败注入：用于验证异常处理路径，生产配置里不会出现
# --------------------------------------------------------------------------- #
class FailureInjector:
    def __init__(self, spec: str | None):
        self.hits: dict[str, int] = {}
        self.rules: dict[str, tuple[str, int]] = {}
        for item in (spec or "").split(","):
            item = item.strip()
            if not item:
                continue
            parts = item.split(":")
            stage, kind = parts[0], parts[1]
            times = int(parts[2]) if len(parts) > 2 else 1
            self.rules[stage] = (kind, times)

    def maybe_fail(self, stage: str) -> None:
        rule = self.rules.get(stage)
        if not rule:
            return
        kind, times = rule
        used = self.hits.get(stage, 0)
        if used >= times:
            return
        self.hits[stage] = used + 1

        if kind == "data":
            raise HoldError(stage, f"[注入] {stage} 数据质量异常")
        if kind == "config":
            raise PipelineError(ErrorKind.CONFIG, stage, f"[注入] {stage} 配置错误")
        if kind == "permanent":
            raise PipelineError(ErrorKind.PERMANENT, stage, f"[注入] {stage} 永久错误")
        raise PipelineError(ErrorKind.TRANSIENT, stage, f"[注入] {stage} 瞬时错误")


# --------------------------------------------------------------------------- #
# 初筛规则引擎（声明式，不使用 eval）
# --------------------------------------------------------------------------- #
def _get(row: dict, path: str) -> Any:
    cur: Any = row
    for part in path.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return None
    return cur


def _to_number(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def eval_condition(row: dict, cond: dict) -> bool:
    if "all" in cond:
        return all(eval_condition(row, c) for c in cond["all"])
    if "any" in cond:
        return any(eval_condition(row, c) for c in cond["any"])
    if "not" in cond:
        return not eval_condition(row, cond["not"])

    field_path = cond["field"]
    op = cond["op"]
    expected = cond.get("value")
    actual = _get(row, field_path)

    if op == "isnull":
        return actual is None or actual == ""
    if op == "notnull":
        return not (actual is None or actual == "")
    if op == "eq":
        return str(actual) == str(expected)
    if op == "ne":
        return str(actual) != str(expected)
    if op == "in":
        return str(actual) in [str(v) for v in expected]
    if op == "nin":
        return str(actual) not in [str(v) for v in expected]
    if op == "contains":
        return actual is not None and str(expected) in str(actual)
    if op == "regex":
        return actual is not None and re.search(str(expected), str(actual)) is not None
    if op in ("gt", "gte", "lt", "lte"):
        left, right = _to_number(actual), _to_number(expected)
        if left is None or right is None:
            return False
        return {"gt": left > right, "gte": left >= right,
                "lt": left < right, "lte": left <= right}[op]
    raise PipelineError(ErrorKind.CONFIG, "filter", f"不支持的运算符：{op}")


def apply_filters(rows: list[dict], rules: list[dict], default_action: str) -> tuple[list[dict], dict]:
    kept: list[dict] = []
    stats: dict[str, int] = {r["id"]: 0 for r in rules}
    stats["__default__"] = 0
    for row in rows:
        action = default_action
        matched_rule = "__default__"
        for rule in rules:
            if eval_condition(row, rule["when"]):
                action = rule.get("action", "keep")
                matched_rule = rule["id"]
                break
        stats[matched_rule] += 1
        if action == "keep":
            kept.append(row)
    return kept, stats


# --------------------------------------------------------------------------- #
# 校验与转换
# --------------------------------------------------------------------------- #
def validate_rows(rows: list[dict], cfg: dict, history: list[int]) -> dict:
    """阻断式校验。任何一条不过就 HOLD，绝不把坏数据当正常数据发出去。"""
    required = cfg.get("required_fields", [])
    min_rows = int(cfg.get("min_rows", 1))
    max_null_ratio = float(cfg.get("max_null_ratio", 0.05))
    drift = float(cfg.get("row_count_drift_ratio", 0.0))
    metrics: dict[str, Any] = {"raw_count": len(rows)}

    if len(rows) < min_rows:
        raise HoldError("validate", f"上游仅返回 {len(rows)} 行，低于 min_rows={min_rows}",
                        {"raw_count": len(rows)})

    missing_cols = [c for c in required if c not in rows[0]]
    if missing_cols:
        # 列缺失说明上游 schema 变了，属于契约破坏，必须人工介入而不是静默填默认值
        raise HoldError("validate", f"上游缺少必需字段：{missing_cols}",
                        {"available": sorted(rows[0].keys())})

    null_ratios = {}
    for column in required:
        nulls = sum(1 for r in rows if r.get(column) in (None, ""))
        ratio = nulls / len(rows)
        null_ratios[column] = round(ratio, 4)
        if ratio > max_null_ratio:
            raise HoldError("validate", f"字段 {column} 空值率 {ratio:.1%} 超过阈值 {max_null_ratio:.1%}",
                            {"null_ratios": null_ratios})
    metrics["null_ratios"] = null_ratios

    if drift > 0 and history:
        avg = sum(history) / len(history)
        if avg > 0:
            delta = abs(len(rows) - avg) / avg
            metrics["row_count_drift"] = round(delta, 4)
            metrics["history_avg"] = round(avg, 1)
            if delta > drift:
                raise HoldError(
                    "validate",
                    f"行数 {len(rows)} 与近 {len(history)} 次均值 {avg:.1f} 偏差 {delta:.1%}，超过阈值 {drift:.1%}",
                    {"row_count_drift": round(delta, 4), "history_avg": round(avg, 1)},
                )
    return metrics


def _convert(value: Any, spec: dict) -> Any:
    if value is None or value == "":
        if "default" in spec:
            return spec["default"]
        if spec.get("required", True):
            raise PipelineError(ErrorKind.DATA, "transform",
                                f"字段 {spec.get('source')} 值为空且无默认值")
        return ""
    kind = spec.get("type", "str")
    try:
        if kind == "str":
            out: Any = str(value)
        elif kind == "int":
            out = int(float(value))
        elif kind == "float":
            out = round(float(value), int(spec.get("precision", 2)))
        elif kind == "bool":
            out = str(value).strip().lower() in ("1", "true", "yes", "y", "是")
        elif kind == "date":
            out = _parse_datetime(value).strftime(spec.get("format", "%Y-%m-%d"))
        elif kind == "datetime":
            out = _parse_datetime(value).strftime(spec.get("format", "%Y-%m-%d %H:%M:%S"))
        elif kind == "enum":
            mapping = spec.get("mapping", {})
            key = str(value)
            if key not in mapping:
                if spec.get("on_unknown") == "keep":
                    out = key
                elif "default" in mapping:
                    out = mapping["default"]
                else:
                    raise PipelineError(ErrorKind.DATA, "transform",
                                        f"枚举值 {key!r} 未在 mapping 中定义")
            else:
                out = mapping[key]
        else:
            raise PipelineError(ErrorKind.CONFIG, "transform", f"未知字段类型：{kind}")
    except PipelineError:
        raise
    except (TypeError, ValueError) as exc:
        raise PipelineError(ErrorKind.DATA, "transform",
                            f"字段 {spec.get('source')} 值 {value!r} 无法转换为 {kind}") from exc
    return _mask(out, spec)


def _parse_datetime(value: Any) -> datetime:
    text = str(value).strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d", "%Y/%m/%d %H:%M:%S", "%Y/%m/%d"):
        try:
            return datetime.strptime(text[:19], fmt)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise PipelineError(ErrorKind.DATA, "transform", f"无法解析日期：{value!r}") from exc


def _mask(value: Any, spec: dict) -> Any:
    rule = spec.get("mask")
    if not rule:
        return value
    text = str(value)
    if rule == "phone":
        return re.sub(r"(\d{3})\d{4}(\d{4})", r"\1****\2", text)
    if rule == "email":
        return re.sub(r"^(.{1,2})[^@]*(@.*)$", r"\1***\2", text)
    if rule == "id":
        return text[:4] + "*" * max(0, len(text) - 8) + text[-4:] if len(text) > 8 else "***"
    if rule == "hash":
        return hashlib.sha256(text.encode()).hexdigest()[:12]
    return text


def transform_rows(rows: list[dict], cfg: dict) -> tuple[list[dict], list[str]]:
    columns = cfg["columns"]
    targets = [c["target"] for c in columns]
    out: list[dict] = []
    for row in rows:
        record: dict[str, Any] = {}
        for spec in columns:
            if "const" in spec:
                value = spec["const"]
            else:
                value = _get(row, spec["source"])
            record[spec["target"]] = _convert(value, spec)
        out.append(record)
    return out, targets


def write_standard(rows: list[dict], columns: list[str], cfg: dict, dest: Path) -> Path:
    fmt = cfg.get("output_format", "csv")
    dest = dest.with_suffix("." + fmt)
    delimiter = cfg.get("csv_delimiter", ",")
    if fmt == "csv":
        with dest.open("w", encoding=cfg.get("encoding", "utf-8-sig"), newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=columns, delimiter=delimiter)
            if cfg.get("write_header", True):
                writer.writeheader()
            writer.writerows(rows)
    elif fmt == "json":
        dest.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    elif fmt == "xlsx":
        try:
            from openpyxl import Workbook
        except ImportError as exc:
            raise PipelineError(ErrorKind.CONFIG, "transform", "缺少 openpyxl，无法输出 xlsx") from exc
        wb = Workbook()
        ws = wb.active
        ws.title = cfg.get("sheet_name", "data")[:31]
        ws.append(columns)
        for row in rows:
            ws.append([row.get(c) for c in columns])
        wb.save(dest)
    else:
        raise PipelineError(ErrorKind.CONFIG, "transform", f"未知输出格式：{fmt}")
    return dest


# --------------------------------------------------------------------------- #
# 渲染
# --------------------------------------------------------------------------- #
ALLOWED_TEMPLATE_VARS = {
    "pipeline_name", "run_id", "biz_date", "generated_at",
    "raw_count", "filtered_count", "row_count", "attachment_name", "table",
}
_PLACEHOLDER = re.compile(r"\{\{(\w+)\}\}")


def render_template(text: str, values: dict[str, Any]) -> str:
    def repl(match: re.Match) -> str:
        key = match.group(1)
        if key not in values:
            raise PipelineError(ErrorKind.CONFIG, "render", f"模板变量未定义：{{{{{key}}}}}")
        return str(values[key])

    return _PLACEHOLDER.sub(repl, text)


def display_width(text: str) -> int:
    """中文/全角字符占两列，直接 len() 会让等宽表格错位。"""
    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in text)


def _pad(text: str, width: int) -> str:
    return text + " " * max(0, width - display_width(text))


def ascii_table(rows: list[dict], columns: list[str], limit: int) -> str:
    if not rows:
        return "(无数据)"
    head = [str(c) for c in columns]
    body = [["" if r.get(c) is None else str(r.get(c)) for c in columns] for r in rows[:limit]]
    widths = [max(display_width(head[i]), *(display_width(r[i]) for r in body)) if body
              else display_width(head[i]) for i in range(len(head))]
    sep = "+" + "+".join("-" * (w + 2) for w in widths) + "+"

    def line(cells: list[str]) -> str:
        return "|" + "|".join(f" {_pad(c, widths[i])} " for i, c in enumerate(cells)) + "|"

    out = [sep, line(head), sep]
    out += [line(r) for r in body]
    out.append(sep)
    if len(rows) > limit:
        out.append(f"... 共 {len(rows)} 行，仅预览前 {limit} 行")
    return "\n".join(out)


def build_message(cfg: dict, render_cfg: dict, ctx: RunContext, values: dict,
                  attachment: Path | None, oversize: bool) -> EmailMessage:
    msg = EmailMessage()
    values = dict(values)
    if oversize:
        link = render_template(str(cfg.get("fallback_link", "（未配置 fallback_link）")), values)
        values["table"] = values.get("table", "") + f"\n\n[附件过大已降级] 请从内部数据平台按日期下载：{link}"
        values["attachment_name"] = "(未附带，见正文链接)"
    msg["Subject"] = render_template(render_cfg["subject"], values)
    msg["From"] = formataddr((cfg.get("from_name", "数据分发 Agent"), cfg["from"]))
    msg["To"] = ", ".join(cfg["to"])
    if cfg.get("cc"):
        msg["Cc"] = ", ".join(cfg["cc"])
    msg["Date"] = formatdate(localtime=True)
    # Message-ID 里带幂等键：接收端可据此去重，重跑也不会产生"新邮件"
    msg["Message-ID"] = make_msgid(idstring=ctx.run_id.replace(":", "-"))
    msg["X-Run-Id"] = ctx.run_id.replace(":", "-")
    msg["X-Biz-Date"] = ctx.biz_date
    msg["X-Pipeline"] = cfg.get("pipeline_name", "daily-dispatch")
    msg.set_content(render_template(render_cfg["body"], values))
    if attachment is not None:
        data = attachment.read_bytes()
        maintype, subtype = {
            "csv": ("text", "csv"),
            "json": ("application", "json"),
            "xlsx": ("application", "vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
        }.get(attachment.suffix.lstrip(".").lower(), ("application", "octet-stream"))
        msg.add_attachment(data, maintype=maintype, subtype=subtype,
                           filename=values["attachment_name"])
    return msg


# --------------------------------------------------------------------------- #
# 幂等账本 / 历史 / 锁
# --------------------------------------------------------------------------- #
class Ledger:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def append(self, record: dict) -> None:
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    def find(self, run_id: str, stage: str, status: str = "ok") -> dict | None:
        if not self.path.exists():
            return None
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            rec = json.loads(line)
            if rec.get("run_id") == run_id and rec.get("stage") == stage and rec.get("status") == status:
                return rec
        return None

    def delivered_hashes(self, run_id: str) -> set[str]:
        hashes: set[str] = set()
        if not self.path.exists():
            return hashes
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            rec = json.loads(line)
            if (rec.get("run_id") == run_id and rec.get("stage") == "deliver"
                    and rec.get("status") == "ok" and not rec.get("dry_run")):
                hashes.add(rec.get("content_hash", ""))
        return hashes


class History:
    """记录历史行数，供行数漂移检测使用。"""

    def __init__(self, path: Path):
        self.path = path

    def recent(self, days: int) -> list[int]:
        if not self.path.exists():
            return []
        counts = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                counts.append(json.loads(line)["raw_count"])
        return counts[-days:]

    def append(self, biz_date: str, raw_count: int) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"biz_date": biz_date, "raw_count": raw_count}) + "\n")


class RunLock:
    """单实例锁：防止定时任务与人工补跑互相踩踏。"""

    def __init__(self, path: Path, stale_minutes: int = 120):
        self.path = path
        self.stale_minutes = stale_minutes

    def __enter__(self) -> "RunLock":
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.exists():
            age = (time.time() - self.path.stat().st_mtime) / 60
            if age < self.stale_minutes:
                raise PipelineError(ErrorKind.PERMANENT, "lock",
                                    f"已有实例在运行（锁 {self.path} 龄期 {age:.1f} 分钟）")
            self.path.unlink()
        fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.write(fd, json.dumps({"pid": os.getpid(), "at": datetime.now().isoformat()}).encode())
        os.close(fd)
        return self

    def __exit__(self, *exc: Any) -> None:
        if self.path.exists():
            self.path.unlink()


# --------------------------------------------------------------------------- #
# 启动预检：把「配置类错误」全部提前到联网之前
# --------------------------------------------------------------------------- #
def preflight(cfg: dict, workdir: Path) -> None:
    for key in ("pipeline", "fetch", "transform", "render", "deliver"):
        if key not in cfg:
            raise PipelineError(ErrorKind.CONFIG, "preflight", f"配置缺少必需段落：[{key}]")

    name = cfg["pipeline"].get("name")
    if not name:
        raise PipelineError(ErrorKind.CONFIG, "preflight", "pipeline.name 不能为空")

    if not cfg["transform"].get("columns"):
        raise PipelineError(ErrorKind.CONFIG, "preflight", "transform.columns 不能为空")
    for spec in cfg["transform"]["columns"]:
        if "target" not in spec:
            raise PipelineError(ErrorKind.CONFIG, "preflight", f"transform 列缺少 target：{spec}")
        if "const" not in spec and "source" not in spec:
            raise PipelineError(ErrorKind.CONFIG, "preflight", f"transform 列缺少 source/const：{spec}")
    targets = [s["target"] for s in cfg["transform"]["columns"]]
    if len(set(targets)) != len(targets):
        dup = [t for t in targets if targets.count(t) > 1]
        raise PipelineError(ErrorKind.CONFIG, "preflight", f"transform.target 重复：{sorted(set(dup))}")

    for group in ("render",):
        for key in ("subject", "body"):
            text = cfg[group].get(key, "")
            unknown = {m.group(1) for m in _PLACEHOLDER.finditer(text)} - ALLOWED_TEMPLATE_VARS
            if unknown:
                raise PipelineError(ErrorKind.CONFIG, "preflight",
                                    f"{group}.{key} 含未知模板变量：{sorted(unknown)}")

    deliver = cfg["deliver"]
    if not deliver.get("to"):
        raise PipelineError(ErrorKind.CONFIG, "preflight", "deliver.to 不能为空")
    if not deliver.get("from"):
        raise PipelineError(ErrorKind.CONFIG, "preflight", "deliver.from 不能为空")
    if deliver.get("adapter", "smtp") == "smtp" and not deliver.get("smtp_host"):
        raise PipelineError(ErrorKind.CONFIG, "preflight", "deliver.smtp_host 未配置")

    rules = cfg.get("filter", {}).get("rules", [])
    seen = set()
    for rule in rules:
        if "id" not in rule or "when" not in rule:
            raise PipelineError(ErrorKind.CONFIG, "preflight", f"筛选规则缺少 id/when：{rule}")
        if rule["id"] in seen:
            raise PipelineError(ErrorKind.CONFIG, "preflight", f"筛选规则 id 重复：{rule['id']}")
        seen.add(rule["id"])

    workdir.mkdir(parents=True, exist_ok=True)


# --------------------------------------------------------------------------- #
# 主流程
# --------------------------------------------------------------------------- #
def run_pipeline(cfg: dict, ctx: RunContext, args: argparse.Namespace, log: RunLogger,
                 injector: FailureInjector) -> int:
    state_dir = Path(cfg.get("storage", {}).get("state_dir", "state"))
    ledger = Ledger(state_dir / "ledger.jsonl")
    history = History(state_dir / "history.jsonl")
    hold_path = state_dir / "hold" / f"{ctx.run_id.replace(':', '_')}.json"

    start_index = STAGE_ORDER.index(args.from_stage) if args.from_stage else 0
    values: dict[str, Any] = {"pipeline_name": cfg["pipeline"]["name"], "run_id": ctx.run_id,
                              "biz_date": ctx.biz_date, "generated_at": datetime.now().isoformat(timespec="seconds")}

    # ---------------- freeze：人工确认后放行 HOLD -------------------------- #
    if hold_path.exists() and not args.force_continue:
        detail = json.loads(hold_path.read_text(encoding="utf-8"))
        log.error("hold", "存在未确认的数据质量挂起，拒绝继续", hold_file=str(hold_path),
                  reason=detail.get("message"))
        print(f"\n  人工确认无误后执行：python daily_dispatch.py --biz-date {ctx.biz_date} --force-continue\n")
        return EXIT_DATA_HOLD
    if hold_path.exists() and args.force_continue:
        log.warn("hold", "已使用 --force-continue 放行挂起的数据质量告警")
        hold_path.unlink()

    # ---------------- S1 fetch ------------------------------------------- #
    if start_index <= STAGE_ORDER.index("fetch"):
        def _fetch() -> list[dict]:
            injector.maybe_fail("fetch")
            upstream = build_upstream(cfg["fetch"])
            policy = RetryPolicy.from_cfg(cfg["fetch"].get("retry"))
            rows: list[dict] = []
            cursor = None
            while True:
                page_rows, cursor = call_with_retry(
                    lambda c=cursor: upstream.fetch_page(c, ctx.biz_date),
                    stage="fetch", policy=policy, log=log, ctx=ctx)
                rows.extend(page_rows)
                log.debug("fetch", "本页拉取完成", page_rows=len(page_rows), total=len(rows))
                if cursor is None:
                    break
            if not rows:
                # 上游"成功返回 0 行"是最危险的静默故障：绝不能当成"今天没业务"
                raise HoldError("fetch", "上游返回 0 行数据，疑似上游故障或日期参数错误")
            return rows

        t0 = time.time()
        rows = call_with_retry(_fetch, stage="fetch",
                               policy=RetryPolicy.from_cfg(cfg["fetch"].get("retry")), log=log, ctx=ctx)
        ctx.metrics["raw_count"] = len(rows)
        ctx.metrics["fetch_seconds"] = round(time.time() - t0, 2)
        ctx.save_artifact("01_raw.json", rows)
        ctx.stage_states["fetch"] = "ok"
        log.info("fetch", "采集完成", rows=len(rows), seconds=ctx.metrics["fetch_seconds"])
    else:
        rows = ctx.load_artifact("01_raw.json")
        log.info("fetch", "跳过（从产物恢复）", rows=len(rows))

    # ---------------- S2 validate ---------------------------------------- #
    if start_index <= STAGE_ORDER.index("validate"):
        vcfg = cfg.get("validate", {})
        # 数据质量异常统一交给 main 的 HoldError 处理器落 HOLD 标记，此处不再重复写
        injector.maybe_fail("validate")
        metrics = validate_rows(rows, vcfg, history.recent(int(vcfg.get("history_window_days", 7))))
        ctx.metrics.update(metrics)
        ctx.stage_states["validate"] = "ok"
        log.info("validate", "数据校验通过", raw_count=metrics["raw_count"],
                 drift=metrics.get("row_count_drift", "n/a"))
    else:
        log.info("validate", "跳过")

    # ---------------- S3 filter ------------------------------------------ #
    if start_index <= STAGE_ORDER.index("filter"):
        injector.maybe_fail("filter")
        fcfg = cfg.get("filter", {})
        kept, stats = apply_filters(rows, fcfg.get("rules", []), fcfg.get("default_action", "keep"))
        ctx.metrics["filtered_count"] = len(kept)
        ctx.metrics["filter_stats"] = stats
        ctx.save_artifact("02_filtered.json", kept)
        ctx.save_artifact("02_filter_stats.json", stats)
        ctx.stage_states["filter"] = "ok"
        log.info("filter", "初筛完成", in_rows=len(rows), out_rows=len(kept),
                 dropped=len(rows) - len(kept))
        for rule in fcfg.get("rules", []):
            log.debug("filter", "规则命中", rule=rule["id"], hits=stats.get(rule["id"], 0),
                      desc=rule.get("desc", ""))
        if not kept:
            # 全被筛掉不是故障，但需要显式记录，避免"沉默的空报表"
            log.warn("filter", "初筛后无任何数据", in_rows=len(rows))
    else:
        kept = ctx.load_artifact("02_filtered.json")
        stats = ctx.load_artifact("02_filter_stats.json")
        log.info("filter", "跳过（从产物恢复）", out_rows=len(kept))

    # ---------------- S4 transform --------------------------------------- #
    if start_index <= STAGE_ORDER.index("transform"):
        injector.maybe_fail("transform")
        standard, columns = transform_rows(kept, cfg["transform"])
        artifact = write_standard(standard, columns, cfg["transform"], ctx.artifact("03_standard"))
        ctx.metrics["row_count"] = len(standard)
        ctx.artifacts["standard"] = str(artifact)
        ctx.stage_states["transform"] = "ok"
        log.info("transform", "转换完成", rows=len(standard), columns=len(columns),
                 file=artifact.name)
    else:
        standard, columns = [], []
        artifact = next(ctx.workdir.glob("03_standard.*"))
        meta = ctx.load_artifact("03_meta.json")
        content_hash, columns = meta["content_hash"], meta["columns"]
        ctx.metrics["row_count"] = meta["row_count"]
        log.info("transform", "跳过（从产物恢复）", file=artifact.name, rows=meta["row_count"])

    if start_index <= STAGE_ORDER.index("transform"):
        # 幂等键：同一业务日期 + 同一内容 => 同一哈希，重跑不会重复打扰收件人
        content_hash = hashlib.sha256(
            (json.dumps(standard, ensure_ascii=False, sort_keys=True) + ctx.biz_date).encode()
        ).hexdigest()[:16]
        ctx.save_artifact("03_meta.json", {"content_hash": content_hash, "row_count": len(standard),
                                           "columns": columns, "standard_file": artifact.name})

    values.update({"raw_count": ctx.metrics.get("raw_count", len(rows)),
                   "filtered_count": ctx.metrics.get("filtered_count", len(kept)),
                   "row_count": len(standard) or ctx.metrics.get("row_count", 0),
                   "table": ascii_table(standard, columns, int(cfg["render"].get("preview_rows", 10))),
                   "attachment_name": ""})
    # 附件名同样走模板引擎，避免同一份配置里出现两种占位符写法
    values["attachment_name"] = render_template(
        cfg["deliver"].get("attachment_name", "data.csv"), values)

    # ---------------- S5 render ------------------------------------------ #
    if start_index <= STAGE_ORDER.index("render"):
        injector.maybe_fail("render")
        msg = build_message(cfg["deliver"], cfg["render"], ctx, values, artifact, oversize=False)
        (ctx.workdir / "04_message.eml").write_bytes(bytes(msg))
        ctx.stage_states["render"] = "ok"
        log.info("render", "邮件渲染完成", subject=msg["Subject"])
    else:
        # 续跑时不重新渲染，直接复用已生成的邮件，保证发给收件人的字节完全一致
        msg_path = ctx.workdir / "04_message.eml"
        if not msg_path.exists():
            raise PipelineError(ErrorKind.CONFIG, "render",
                                "续跑需要 04_message.eml，但该产物不存在（请从更早阶段重跑）")
        msg = message_from_bytes(msg_path.read_bytes())
        log.info("render", "跳过（复用已渲染邮件）", file=msg_path.name)

    # ---------------- S6 deliver ----------------------------------------- #
    if start_index <= STAGE_ORDER.index("deliver"):
        injector.maybe_fail("deliver")

        if args.skip_deliver:
            ctx.stage_states["deliver"] = "skipped"
            log.warn("deliver", "已指定 --skip-deliver，本次不发送")
            return EXIT_OK

        already = ledger.delivered_hashes(ctx.run_id)
        if content_hash in already and not args.force_resend:
            ctx.stage_states["deliver"] = "duplicate-suppressed"
            log.warn("deliver", "内容哈希已发送过，抑制重复投递",
                     content_hash=content_hash, hint="如需强制重发加 --force-resend")
            return EXIT_OK

        payload = artifact.read_bytes()
        max_bytes = int(cfg["deliver"].get("max_attachment_bytes", 20 * 1024 * 1024))
        oversize = len(payload) > max_bytes
        policy_name = cfg["deliver"].get("oversize_policy", "link")
        if oversize:
            if policy_name == "fail":
                raise PipelineError(ErrorKind.PERMANENT, "deliver",
                                    f"附件 {len(payload) / 1e6:.1f}MB 超过上限且策略为 fail")
            # 自动降级：改发正文链接，不阻断整条链路
            log.warn("deliver", "附件超限，按 oversize_policy 降级", size_mb=round(len(payload) / 1e6, 2),
                     policy=policy_name)
            msg = build_message(cfg["deliver"], cfg["render"], ctx, values, None, oversize=True)

        mailer = build_mailer(cfg["deliver"], ctx.workdir, args.dry_run)
        if args.dry_run:
            log.warn("deliver", "dry-run 模式：邮件仅落盘到 outbox，不真实发送，也不写幂等账本")
        result = call_with_retry(lambda: mailer.send(msg, cfg["deliver"]), stage="deliver",
                                 policy=RetryPolicy.from_cfg(cfg["deliver"].get("retry")),
                                 log=log, ctx=ctx)
        # dry-run 绝不写幂等账本，否则会把之后的正式发送误判成重复而跳过
        if not args.dry_run:
            ledger.append({"ts": datetime.now().astimezone().isoformat(timespec="seconds"),
                           "run_id": ctx.run_id, "stage": "deliver", "status": "ok",
                           "content_hash": content_hash, "rows": values["row_count"],
                           "recipients": cfg["deliver"]["to"], "receipt": result,
                           "dry_run": False})
        ctx.stage_states["deliver"] = "ok"
        ctx.metrics["deliver_receipt"] = result
        log.info("deliver", "分发完成", to=",".join(cfg["deliver"]["to"]),
                 rows=values["row_count"], receipt=result)
    else:
        log.info("deliver", "跳过")

    # ---------------- S7 finalize ---------------------------------------- #
    injector.maybe_fail("finalize")
    history.append(ctx.biz_date, ctx.metrics.get("raw_count", len(rows)))
    ctx.stage_states["finalize"] = "ok"
    ctx.metrics["content_hash"] = content_hash
    log.info("finalize", "流程结束", stage_states=json.dumps(ctx.stage_states, ensure_ascii=False))
    return EXIT_OK


# --------------------------------------------------------------------------- #
# 告警
# --------------------------------------------------------------------------- #
def send_alert(cfg: dict, ctx: RunContext | None, severity: str, subject: str, body: str,
               log: RunLogger, dry_run: bool) -> bool:
    acfg = cfg.get("alert", {})
    deliver_cfg = cfg.get("deliver") or {}
    if not acfg.get("enabled", True):
        log.warn("alert", "告警已禁用，跳过", severity=severity)
        return False
    if not acfg.get("to"):
        log.warn("alert", "未配置 alert.to，无告警通道可发（需外部监控兜底）", severity=severity)
        return False
    if severity not in acfg.get("severity_levels", ["P1", "P2"]):
        log.info("alert", "该级别不推送", severity=severity)
        return True
    try:
        # 没有运行上下文时（例如预检阶段就失败）告警落到 state 目录，不要污染工作目录
        alert_base = ctx.workdir / "alerts" if ctx else \
            Path(cfg.get("storage", {}).get("state_dir", "state")) / "alerts"
        mailer = build_mailer({**deliver_cfg, **acfg,
                               "adapter": acfg.get("adapter", deliver_cfg.get("adapter", "smtp")),
                               "to": acfg.get("to", [])},
                              alert_base, dry_run)
        msg = EmailMessage()
        msg["Subject"] = f"[{severity}] {cfg.get('pipeline', {}).get('name', 'pipeline')} 运行异常：{subject}"
        msg["From"] = formataddr((deliver_cfg.get("from_name", "数据分发 Agent"),
                                  deliver_cfg.get("from", "data-agent@localhost")))
        msg["To"] = ", ".join(acfg.get("to", []))
        msg["Message-ID"] = make_msgid(idstring=(ctx.run_id if ctx else "pipeline").replace(":", "-"))
        msg["X-Severity"] = severity
        msg.set_content(body)
        if ctx is not None and (ctx.workdir / "run.jsonl").exists():
            msg.add_attachment((ctx.workdir / "run.jsonl").read_bytes(),
                               maintype="application", subtype="json",
                               filename=f"{ctx.run_id.replace(':', '_')}-run.jsonl")
        mailer.send(msg, acfg)
        log.info("alert", "告警已发出", severity=severity, to=",".join(acfg.get("to", [])))
        return True
    except Exception as exc:  # 告警失败绝不能掩盖原始异常
        log.error("alert", "告警发送失败", error=str(exc))
        return False


def failure_report(cfg: dict, ctx: RunContext | None, exc: PipelineError,
                   log: RunLogger) -> str:
    # 配置本身可能加载失败，这里全程用防御式取值：报告必须永远能生成出来
    pipeline_name = (cfg.get("pipeline") or {}).get("name", "(配置未加载)")
    lines = [
        f"流水线：{pipeline_name}",
        f"业务日期：{ctx.biz_date if ctx else 'n/a'}",
        f"运行 ID：{ctx.run_id if ctx else 'n/a'}",
        f"失败阶段：{exc.stage}",
        f"错误类型：{exc.kind}",
        f"错误信息：{exc.message}",
        "",
        "阶段状态：" + json.dumps(ctx.stage_states if ctx else {}, ensure_ascii=False),
        f"重试次数：{json.dumps(ctx.attempts if ctx else {}, ensure_ascii=False)}",
        "",
        "已产出中间产物（可断点续跑）：",
    ]
    if ctx:
        for name, path in ctx.artifacts.items():
            lines.append(f"  - {name}: {path}")
        lines += ["", f"续跑命令：python daily_dispatch.py --biz-date {ctx.biz_date} "
                      f"--from-stage {exc.stage}"]
    if exc.kind == ErrorKind.DATA and ctx:
        lines += ["", f"数据确认无误后放行：python daily_dispatch.py --biz-date {ctx.biz_date} "
                      f"--force-continue"]
    if exc.detail:
        lines += ["", "详情：" + json.dumps(exc.detail, ensure_ascii=False, indent=2)]
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# 配置与 CLI
# --------------------------------------------------------------------------- #
def load_config(path: str | Path) -> dict:
    p = Path(path)
    if not p.exists():
        raise PipelineError(ErrorKind.CONFIG, "preflight", f"配置文件不存在：{p}")
    try:
        # utf-8-sig：Windows 编辑器保存的 TOML 常带 BOM，tomllib 不认 BOM
        return tomllib.loads(p.read_text(encoding="utf-8-sig"))
    except tomllib.TOMLDecodeError as exc:
        raise PipelineError(ErrorKind.CONFIG, "preflight", f"配置文件语法错误：{exc}") from exc
    except UnicodeDecodeError as exc:
        raise PipelineError(ErrorKind.CONFIG, "preflight", f"配置文件编码不是 UTF-8：{exc}") from exc


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="daily_dispatch", description="每日数据分发 Agent（fetch -> validate -> filter -> transform -> render -> deliver）")
    parser.add_argument("-c", "--config", default="config.toml", help="配置文件路径")
    parser.add_argument("--biz-date", default=None, help="业务日期 YYYY-MM-DD，默认今天")
    parser.add_argument("--from-stage", choices=STAGE_ORDER, default=None, help="从指定阶段断点续跑")
    parser.add_argument("--dry-run", action="store_true", help="邮件写盘不真发")
    parser.add_argument("--skip-deliver", action="store_true", help="只跑到渲染，不投递")
    parser.add_argument("--force-continue", action="store_true", help="人工确认后放行 HOLD")
    parser.add_argument("--force-resend", action="store_true", help="忽略幂等账本强制重发")
    parser.add_argument("--simulate", default=None,
                        help="失败注入，如 fetch:transient:5,deliver:permanent")
    parser.add_argument("--verbose", action="store_true", help="打印 DEBUG 日志")
    return parser.parse_args(argv)


def _force_utf8_stdio() -> None:
    """日志/告警里有中文，强制 UTF-8 输出，避免被 Windows 控制台代码页弄成乱码。"""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


_force_utf8_stdio()


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    log = RunLogger(verbose=args.verbose)
    ctx: RunContext | None = None
    cfg: dict = {}
    try:
        cfg = load_config(args.config)
        pipeline_name = cfg["pipeline"]["name"]
        biz_date = args.biz_date or (
            date.today() - timedelta(days=int(cfg["pipeline"].get("biz_date_offset_days", 0)))
        ).isoformat()
        run_id = make_run_id(pipeline_name, biz_date)
        workdir = Path(cfg.get("storage", {}).get("workdir", "runs")) / run_id.replace(":", "_")
        log.workdir = workdir

        preflight(cfg, workdir)
        # 预检通过后才挂运行日志（预检失败时不会留下半个 run 目录），且日志写入本身容错
        log.logfile = workdir / "run.jsonl"
        ctx = RunContext(run_id=run_id, biz_date=biz_date, workdir=workdir,
                         started_at=datetime.now().astimezone().isoformat(timespec="seconds"))
        log.info("start", f"运行 {run_id}", dry_run=args.dry_run, from_stage=args.from_stage)

        injector = FailureInjector(args.simulate)
        with RunLock(workdir.parent / f".lock_{pipeline_name}"):
            code = run_pipeline(cfg, ctx, args, log, injector)
        ctx.save_artifact("manifest.json", ctx.manifest())
        if code == EXIT_OK:
            log.info("done", "全部阶段成功")
        return code

    except HoldError as exc:
        # 所有数据质量异常的唯一出口：统一落 HOLD 冻结标记，保证「不确认就不放行」
        hold_path = None
        if ctx:
            ctx.stage_states[exc.stage] = "hold"
            ctx.errors.append({"ts": datetime.now().astimezone().isoformat(timespec="seconds"),
                               "run_id": ctx.run_id, "stage": exc.stage,
                               "status": "hold", "kind": exc.kind, "message": exc.message})
            hold_path = (Path(cfg.get("storage", {}).get("state_dir", "state")) / "hold"
                         / f"{ctx.run_id.replace(':', '_')}.json")
            hold_path.parent.mkdir(parents=True, exist_ok=True)
            hold_path.write_text(json.dumps({**exc.to_dict(), "biz_date": ctx.biz_date,
                                             "created_at": datetime.now().astimezone().isoformat(
                                                 timespec="seconds")},
                                            ensure_ascii=False, indent=2), encoding="utf-8")
            ctx.save_artifact("manifest.json", ctx.manifest())
        log.error(exc.stage, "数据质量异常，流程挂起（已冻结，需人工确认）",
                  message=exc.message, hold_file=str(hold_path) if hold_path else "n/a")
        report = failure_report(cfg, ctx, exc, log)
        print("\n" + report + "\n")
        send_alert(cfg, ctx, "P1", f"{exc.stage} 数据质量异常待确认", report, log, args.dry_run)
        return EXIT_DATA_HOLD

    except PipelineError as exc:
        if ctx:
            ctx.errors.append(exc.to_dict())
            ctx.save_artifact("manifest.json", ctx.manifest())
        log.error(exc.stage, "流程失败", kind=exc.kind, message=exc.message)
        report = failure_report(cfg, ctx, exc, log)
        print("\n" + report + "\n")
        severity = "P2" if exc.kind == ErrorKind.TRANSIENT else "P1"
        ok = send_alert(cfg, ctx, severity, exc.message, report, log, args.dry_run)
        alert_expected = bool((cfg.get("alert") or {}).get("to")) and \
            (cfg.get("alert") or {}).get("enabled", True)
        if not ok and alert_expected:
            # 连告警都发不出去 => 必须由外部监控（调度器告警/日志巡检）接管
            return EXIT_ALERT_FAILED
        return {
            ErrorKind.TRANSIENT: EXIT_TRANSIENT,
            ErrorKind.PERMANENT: EXIT_PERMANENT,
            ErrorKind.CONFIG: EXIT_CONFIG,
            ErrorKind.DATA: EXIT_DATA_HOLD,
        }.get(exc.kind, EXIT_PERMANENT)

    except Exception as exc:  # 顶层兜底：任何未预期异常也要有痕迹 + 告警 + 退出码
        tb = traceback.format_exc()
        log.error("unknown", "未预期异常", error=str(exc))
        print(tb, file=sys.stderr)
        if ctx:
            ctx.errors.append({"kind": "unknown", "stage": "unknown", "message": str(exc)})
            try:
                ctx.save_artifact("manifest.json", ctx.manifest())
            except Exception:
                pass
        if cfg:
            send_alert(cfg, ctx, "P1", f"未预期异常：{exc}",
                       f"{failure_report(cfg, ctx, PipelineError('unknown', 'unknown', str(exc)), log)}\n\n{tb}",
                       log, args.dry_run)
        return EXIT_CONFIG

    finally:
        if ctx and ctx.errors and not (ctx.workdir / "manifest.json").exists():
            try:
                ctx.save_artifact("manifest.json", ctx.manifest())
            except Exception:
                pass


if __name__ == "__main__":
    sys.exit(main())
