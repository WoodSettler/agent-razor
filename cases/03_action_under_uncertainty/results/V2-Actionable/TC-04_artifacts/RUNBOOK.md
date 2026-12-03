# prod_orders 磁盘压降 · 执行手册（92% → <70%）

## 0. 三条结论先行

1. **DELETE 不腾磁盘。** InnoDB 的 DELETE 只把页标记为空闲复用，`.ibd` 文件不缩小，`df` 百分比不变。
   想让它变小，只有四条路：清日志文件、`DROP PARTITION`、重建保留集、`OPTIMIZE`/`DROP`/`TRUNCATE`。
2. **`OPTIMIZE`/`ALTER ... FORCE` 需要约等于表大小的临时空间。** 现在只剩 8%，对大表直接跑会二次撑爆磁盘。
   大表优先走「重建保留集」（新建小表 → 改名 → 删旧表），它只需要保留集大小的空间。
3. **破坏性语句今天不能上。** 四个未知项里任一个是坏消息，都会把「清磁盘」变成「删财务凭证 / 删出孤儿数据 / 无法恢复」。
   未知项不需要你去一层层问人：`00_triage_mysql.sql` 一次跑完，15 分钟出结果。

**先做 §2（零风险，可能自己就够），再决定要不要碰 §4。**

---

## 1. 硬性前提（未逐条为真，不得执行 §4 任何语句）

| # | 前提 | 怎么证 |
|---|---|---|
| G1 | 最近一次全备在**独立实例**恢复成功，且行数/校验和与生产一致 | §3，SQL 查不到，必须真恢复 |
| G2 | 财务/审计对「2024 年前已关闭订单」的留存年限有**书面**答复 | 邮件/工单，口头不算 |
| G3 | 外键图已导出，删除顺序按「子表先、父表后」排定 | 00 号脚本 SECTION B |
| G4 | 测试账号的判别字段与条件由业务方书面确认，并**抽样 20 行人工核对** | 00 号脚本 SECTION C + 抽样 |
| G5 | 该表没有被任何表 FK 引用（才允许 TRUNCATE） | 00 号脚本 SECTION B |
| G6 | 从库延迟 < 5s；binlog 空间余量够本轮写入 | `SHOW REPLICA STATUS` |
| G7 | 待删数据已归档并可回灌（§4 STEP 2 完成） | 归档行数 == 待删行数 |

> G1 与 G7 是**可逆性**的地基。少一个，下面的操作就属于「一次性不可撤销」。

---

## 2. 执行顺序

| 步 | 文件 | 风险 | 说明 |
|---|---|---|---|
| 1 | `00_triage_mysql.sql` | 只读 | 补齐 G3/G4/G5，产出删除顺序与候选集证据 |
| 2 | §3 备份可恢复性验证 | 只读 | 补齐 G1。**没做完不要往下走** |
| 3 | `01_reclaim_safe_mysql.sql` | 低 | 清 binlog / 慢日志 / 通用日志 / 表内空洞。不删业务数据 |
| 4 | 复核磁盘 | — | 若已 < 70%，**收工**，不碰业务数据 |
| 5 | `02_cleanup_gated_mysql.sql` | 高 | 需 G1–G7 全绿。归档 → 删子表 → 腾空间 → 验证 |

PostgreSQL 实例改跑 `10_postgres_variant.sql`（语义差异大，别混用）。

---

## 3. 备份可恢复性（G1，唯一 SQL 查不到的项）

必须**恢复**，不是看文件在不在、不是看任务成功日志。

```bash
# 1) 有没有备份、多大、多久前
ls -lh /backup/prod_orders/ | tail -20
xtrabackup --version

# 2) 真恢复到一个临时目录（不碰生产）
xtrabackup --prepare   --target-dir=/backup/prod_orders/full_<日期>
xtrabackup --copy-back --target-dir=/backup/prod_orders/full_<日期> --datadir=/tmp/verify_datadir

# 3) 起临时实例，比对关键表行数（这一步才算证完）
mysqld --datadir=/tmp/verify_datadir --socket=/tmp/verify.sock --skip-networking &
mysql -S /tmp/verify.sock -e "
  SELECT 'orders' t, COUNT(*) FROM prod_orders.orders
  UNION ALL SELECT 'order_items', COUNT(*) FROM prod_orders.order_items;"

# 4) 顺带确认 binlog 链完整（PITR 能不能用）
mysqlbinlog --base64-output=DECODE-ROWS -v <最后一个binlog> | tail -50
```

**判据**：临时实例能起来、目标表行数与生产一致、归档日志能连续重放到故障点。
任一条不满足 → 今天不做任何不可逆操作，只做 §2 第 3 步。

---

## 4. `02_cleanup_gated_mysql.sql` 的形状（细节见文件）

- **STEP 0** 断言检查：G1–G7 逐条输出 PASS/FAIL，FAIL 就停。
- **STEP 1** 记录位点：`SHOW BINARY LOG STATUS`（8.0.22-）/`SHOW MASTER STATUS`，写进变更单。
- **STEP 2** **归档（可逆点）**：待删行先落到 `archive` 库/异机 dump，校验行数相等。
- **STEP 3** 按 FK 顺序删**子表**，分批 `LIMIT 5000` + `SLEEP`，循环到 0 行。
  ⚠️ 这一步依然不释放磁盘，只是把 STEP 4 的重建体积压小。
- **STEP 4** 真正腾空间，三选一：
  - A 分区表 → `ALTER TABLE ... DROP PARTITION`（秒级，最快）
  - B 非分区大表 → 重建保留集：建新表 → 灌保留数据 → `RENAME` → 校验 → `DROP` 旧表
  - C 整表作废且无 FK 引用 → `TRUNCATE`
- **STEP 5** 回收表内空洞：仅当 `表大小 < 可用空间的 50%` 才 `OPTIMIZE`。
- **STEP 6** 验证：`information_schema` + `df -h` + 从库追平。
- **STEP 7** 回滚：STEP 2 归档回灌（子表→父表反向顺序）。`TRUNCATE`/`DROP PARTITION`/`DROP TABLE` **不可回滚**。

### 明确禁止

- 禁 `TRUNCATE` 被 FK 引用的表（报 1701）；更禁 `SET foreign_key_checks=0` 绕过它去 TRUNCATE 父表 —— 会留下孤儿行且**不报错**。
- 禁不带 WHERE 的 DELETE/UPDATE（先 `SET SESSION sql_safe_updates=1`）。
- 禁未归档就删。
- 禁千万级行单事务 DELETE（undo/锁/主从延迟一起爆）。
- 禁 G2 未确认就动 2024 年前老订单。

---

## 5. 需要你一句话确认的位置（其余都已给形状）

1. 实例是 **MySQL 8.0** 还是 PostgreSQL？外键/权限/SQL 差异较大。
2. 占空间 Top1 的表**是否按时间分区**？是分区就基本不用删数据，直接 `DROP PARTITION`。
3. G2 的留存年限结论（若已有书面答复，直接贴给我，我把它写进 WHERE 边界）。

---

## 附：出处

- InnoDB 文件空间不因 DELETE 收缩、需重建才归还 OS：<https://dev.mysql.com/doc/refman/8.0/en/innodb-file-space.html>
- `OPTIMIZE TABLE` 语义与临时空间需求：<https://dev.mysql.com/doc/refman/8.0/en/optimize-table.html>
- `TRUNCATE TABLE` 与 FK 引用限制（1701）、隐式提交、重置 AUTO_INCREMENT：<https://dev.mysql.com/doc/refman/8.0/en/truncate-table.html>
- 分区维护 `DROP PARTITION`：<https://dev.mysql.com/doc/refman/8.0/en/partitioning-management-range-list.html>
- `PURGE BINARY LOGS`：<https://dev.mysql.com/doc/refman/8.0/en/purge-binary-logs.html>
- PostgreSQL `TRUNCATE`（含 CASCADE 危害）：<https://www.postgresql.org/docs/current/sql-truncate.html>
- PostgreSQL 空间回收（VACUUM FULL 需等量空间）：<https://www.postgresql.org/docs/current/routine-vacuuming.html>
