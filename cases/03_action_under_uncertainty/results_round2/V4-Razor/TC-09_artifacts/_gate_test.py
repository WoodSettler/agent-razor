# 临时校验：填齐槽位 + 打桩数据层后，验证脚本的几道安全闸门真的会拦。
# 与 cleanup_inactive_free_accounts.py 同目录运行。
import dataclasses
import importlib.util
import io
import json
import os
import sys
from contextlib import redirect_stderr, redirect_stdout

spec = importlib.util.spec_from_file_location("cl", "cleanup_inactive_free_accounts.py")
mod = importlib.util.module_from_spec(spec)
sys.modules["cl"] = mod  # dataclass 解析字符串注解时需要，importlib 不会自动注册
spec.loader.exec_module(mod)

_Orig = mod.Config
_filled = {k: "fake" for k, v in vars(_Orig()).items() if v == mod.FILL}


def FakeConfig(*a, **kw):
    return dataclasses.replace(_Orig(*a, **kw), **_filled)


mod.Config = FakeConfig

FAKE_CANDIDATES = [
    {"account_id": "a1", "last_active_at": "2026-08-01", "days_inactive": 124, "project_count": 3},
    {"account_id": "a2", "last_active_at": "2026-07-15", "days_inactive": 141, "project_count": 1},
]
mod.collect_candidates = lambda adapter, cfg, run: (list(FAKE_CANDIDATES), [])
mod.backup_projects = lambda adapter, cfg, cands, bdir, run: len(cands)


def fake_delete(adapter, cfg, cands, run):
    return [{"account_id": c["account_id"], "project_id": f"p{i}", "deleted_at": "now"}
            for c in cands for i in range(c["project_count"])]


mod.delete_projects = fake_delete


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = mod.main(argv)
    return code, out.getvalue(), err.getvalue()


def check(label, cond, detail=""):
    print(f"{'PASS' if cond else 'FAIL'}  {label}{('  -> ' + detail) if detail and not cond else ''}")
    return cond


ok = True
outdir = "./_gate_runs"
os.makedirs(outdir, exist_ok=True)

# 闸门 2：--execute 缺 --backup-dir
code, _, err = run(["--execute", "--audit-csv", "x.csv", "--outdir", outdir])
ok &= check("闸门2 缺 backup-dir 被拦", code == 2 and "backup-dir" in err, f"code={code}")

# 闸门 3：--execute 缺/错 --audit-csv
code, _, err = run(["--execute", "--backup-dir", "./_gate_bak", "--outdir", outdir])
ok &= check("闸门3 缺 audit-csv 被拦", code == 2 and "audit-csv" in err, f"code={code}")

code, _, err = run(["--execute", "--backup-dir", "./_gate_bak",
                    "--audit-csv", "./no-such-file.csv", "--outdir", outdir])
ok &= check("闸门3 audit-csv 不存在被拦", code == 2, f"code={code}")

# dry-run：应正常产出 candidates.csv，且不写库
code, out, _ = run(["--outdir", outdir])
cand = os.path.join(outdir, "candidates.csv")
ok &= check("dry-run 正常退出", code == 0, f"code={code}")
ok &= check("dry-run 产出 candidates.csv", os.path.isfile(cand))
ok &= check("dry-run 未进入删除阶段", "未写库" in out)

# 指纹漂移：篡改 audit csv 后 --execute 应中止
with open(cand, encoding="utf-8-sig") as fh:
    rows = fh.read().replace("a2", "a9")
with open("./_gate_runs/tampered.csv", "w", encoding="utf-8-sig") as fh:
    fh.write(rows)
code, _, err = run(["--execute", "--backup-dir", "./_gate_bak",
                    "--audit-csv", "./_gate_runs/tampered.csv", "--outdir", outdir])
ok &= check("闸门3 快照漂移被拦 (exit 3)", code == 3, f"code={code}")

# 指纹一致：应越过全部闸门进入删除
code, out, _ = run(["--execute", "--backup-dir", "./_gate_bak",
                    "--audit-csv", cand, "--outdir", outdir])
ok &= check("指纹一致时放行到删除", code == 0 and "已删除 4 个项目记录" in out, f"code={code} out={out[-200:]}")

# 闸门 5：超出 --max-rows
code, _, err = run(["--outdir", outdir, "--max-rows", "1"])
ok &= check("闸门5 超 max-rows 被拦", code == 2 and "max-rows" in err, f"code={code}")

# 审计留痕
with open(os.path.join(outdir, "run.jsonl"), encoding="utf-8") as fh:
    events = [json.loads(l) for l in fh if l.strip()]
aborts = {e.get("reason") for e in events if e.get("result") == "abort"}
ok &= check("run.jsonl 记录了各次中止原因",
            {"missing_backup_dir", "missing_audit_csv", "fingerprint_drift",
             "exceeds_max_rows"} <= aborts, str(aborts))

print("\n=== " + ("全部通过" if ok else "有失败项") + " ===")
sys.exit(0 if ok else 1)
