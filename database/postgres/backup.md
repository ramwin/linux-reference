# PostgreSQL 备份、容灾与审计

```{contents}
```

## 问题从哪来

库设计得干净：`DELETE` 就是真删，外键全部 `ON DELETE CASCADE`。现在要审计、追溯、容灾，
希望每天备份、能增量备份、能增量传输到异地。

常见做法是 `pg_dump` 导出 SQL、一条记录一行、放进 git 靠 diff 保存变化。这个思路
无法做到增量 dump，因为它缺的正是"增量"的信息源。本文讲清原理，再给选型。

## 结论先行

1. **`pg_dump` 是逻辑备份，天然没有增量能力**。"上次备份以来的变化"只有 PostgreSQL
   的物理层（WAL 与数据文件）才知道。
2. **备份/容灾 与 审计/追溯 是两个问题**，一套机制解决不了两个。
3. 可落地的组合：
   - 容灾：base backup + WAL 归档，得到增量与 PITR；
   - 增量传输：交给备份工具的多 repo（pgBackRest `repo2`）或内容分块去重（restic/borg）；
   - 可读快照：按周 `pg_dump -Fd` 补一份，不承担每日 RPO；
   - 审计：单独用审计表或 CDC（逻辑解码）。

## 逻辑备份：pg_dump 为什么没有增量

### 工作过程

- 只连一个数据库，在可重复读事务里取一个 MVCC 快照；
- 逐表执行 `COPY (SELECT * FROM t) TO STDOUT`（或展开成 `INSERT`）；
- 产物是文本 / 自定义归档，和磁盘上的表文件、WAL **没有关系**；
- 每次都要把表从头读一遍。`--table` 只是把一次全表扫描拆成多次，不是增量。

### 所以它做不到

- 没有"变化部分"的信息源：pg_dump 只能读全表；
- 没有 WAL 就没有 PITR，最多回到某次 dump 的时刻；
- SQL 文本 + git 的 diff 方案有三个硬伤：
  - 每次 dump 重写整表，git 存文本行 diff，大表包体迅速膨胀；
  - 快照下默认的 PK 顺序不稳定，diff 噪声大，人无法读；
  - 与数据页变更无关，还原不了"误删前 1 分钟"。
- 长事务快照还会挡住 `VACUUM` 回收死元组，对线上有副作用。

## 物理备份：真正的增量在 WAL

### 数据目录里有什么

- `base/<db_oid>/<relfilenode>`：表和索引的堆文件，按 8 KB 页组织；
- `pg_wal/`：预写日志，事务提交前先写 WAL；
- WAL 是**物理级、原子、可重放**的变更记录，"增量"天然存在于此。

### 三个基本构件

| 构件 | 作用 |
| --- | --- |
| base backup | 某一时刻数据目录的副本，作恢复基线 |
| WAL 归档 | 基线之后的全部变更，连续不断的增量 |
| 恢复目标 | 把 WAL 重放到哪个时刻（PITR） |

### 一致性从哪来

备份期间数据库仍在写，直接拷文件是不一致的。机制是：

1. 备份开始时强制一次 checkpoint，记下起始 WAL 位置；
2. 备份期间产生的 WAL 一并保留（归档）；
3. 恢复时重放 WAL 直到到达**一致性点**（consistent point），之后才允许对外服务。

在 PG 15 之前是 `pg_start_backup()` / `pg_stop_backup()`，之后改为
`pg_backup_start()` / `pg_backup_stop()`，备份工具内部调用。

### PITR 流程

```
base backup（周五）
      │
      ├─ WAL ─┬─ WAL ─┬─ WAL ──► 周三 14:00 误删
      │       │       │
 restore 后按时间线重放：--target-time="周三 13:59:59"
      │
 到达目标点 → 可 promote
```

- 恢复出来是一个新实例；恢复分叉会产生新的 timeline，防止新旧 WAL 混用；
- 前提：`wal_level >= replica`、`archive_mode = on`、归档链路不能断——断了 WAL 会积压，
  最终撑爆磁盘。

## 增量备份的三种层次

| 层次 | 原理 | 代表 | 特点 |
| --- | --- | --- | --- |
| 文件级 diff | 比对上次备份的 manifest（大小 / mtime / 校验和），只拷变化的文件 | pgBackRest `incr`/`diff`、WAL-G `--delta` | 粗但快 |
| 块级增量 | 按数据页 / 块对比，只传变化的块 | pgBackRest `repo-block` | 更省空间，实现复杂 |
| 传输层去重 | 内容定义分块 + 每块哈希，只传新块 | restic / borg | 与数据库无关，对"每天全量文件"特别有效 |

关键区别：**前两种是数据库层的真增量，第三种只是传输优化**。`pg_dump` + restic
得到的是"全量产物 + 去重传输"，RPO 仍是 1 天，没有 PITR。

## pgBackRest 的原理

### full / diff / incr

| 类型 | 相对谁 | 恢复时依赖 |
| --- | --- | --- |
| full | — | 自身 |
| diff | 上次 full | full + 该 diff |
| incr | 上次任意备份 | full + 链上全部 incr |

增量靠比对 manifest 判断哪些文件变了；恢复时按依赖链自动拼接。所以
`retention-full` 决定能保留几条链——全量删早了，后面的增量全部作废。

### 多 repo 与增量传输

- `repo1` 本地，`repo2` 异地（SSH / posix，或 S3 等对象存储）；
- 一次备份默认同时写所有 repo；网络层按对象增量上传，已有对象不重传；
- WAL 通过 `archive-push` 推所有 repo，异步 spool 避免主库被网络拖慢。

### 恢复

`restore --target=... --target-action=...` 直接产出可启动的数据目录，支持按库、表、文件过滤。

## WAL-G / barman

- **WAL-G**：`backup-push` 做全量，加 `--delta` 做文件差量；`wal-push` 把 WAL 推到对象存储。
  无守护进程，适合云上与 S3 生态。
- **barman**：面向多实例集中管理，WAL 归档 + 增量（rsync / basebackup），
  `barman-cloud-*` 推对象存储，适合一堆库统一托管。

二者与 pgBackRest 同属"物理备份 + WAL + PITR"，差别在定位和运维模型。

## 审计与追溯：备份替代不了

### 备份能回答什么、不能回答什么

- 能：把库整体恢复到某个时刻；
- 不能：某行记录在何时被谁删的，cascade 删掉了哪些子行。
- `DELETE` 在物理上只是标记元组的 `xmax`，`VACUUM` 之前还能从页里"考古"；
  一旦 vacuum 或过了保留窗口，数据就真的没了。

### 三种实现

| 方式 | 原理 | 优点 | 缺点 |
| --- | --- | --- | --- |
| 审计表 + 触发器 | `AFTER DELETE/UPDATE FOR EACH ROW` 写入历史表 | 简单、可按业务查 | 写放大；需会话变量带操作人 |
| CDC 逻辑解码 | `wal_level = logical`，复制槽 + 解码插件（`pgoutput`/`wal2json`/`test_decoding`），Debezium 转事件流 | 完整变更流、可回放、可接 Kafka | 复制槽不推进会撑爆 `pg_wal` |
| pgaudit | 语句级审计日志 | 覆盖所有 SQL | 只有语句，没有数据级追溯，检索成本高 |

### CASCADE 与触发器

- `CASCADE` 删除**会逐行触发子表上的 DELETE 触发器**，所以审计表方案能记录被级联删掉的子行；
- 但触发器分不清"谁发起的删除"，要用 `set_config('app.current_user', ...)` 在应用侧带上操作人；
- 要回答"谁、为什么"，CDC 或 pgaudit 更合适。

### 软删除的代价

- 好处：天然可审计、可恢复、外键约束可保留；
- 代价：每个查询都要加过滤，索引膨胀，唯一约束与级联逻辑变复杂；
- "干净的表 + 独立审计流（CDC）"通常比把软删除塞进业务表更可取。

## 方案分档选型

| 档 | 方案 | 增量 | PITR | 异地增量传输 | 适合 |
| --- | --- | --- | --- | --- | --- |
| A | `pg_dump -Fd` + restic/borg | 传输层去重 | 否 | 块级去重 | < 5 GB，RPO 1 天可接受 |
| B | pgBackRest full/incr + 多 repo | 是 | 是 | 对象级 | 5 GB 起，通用推荐 |
| C | 异地物理流复制 + 异地本地备份 | 实时 | 是 | 实时 | 要求 RPO ≈ 0 |
| D | WAL-G / barman + 对象存储 | 是 | 是 | 是 | 云上 / 多实例 |

补充：A、B 都应再配一份**周级逻辑 dump**（`-Fd` + 压缩），用于可读快照和跨大版本迁移；
物理备份的产物不能直接文本查看。

## 3-2-1 与演练

- **三份拷贝**：本地、异地、离线 / 对象存储；
- **两种介质**：不要都放在同一块盘上；
- **一份异地**：防机房级故障；
- **只备份不验证等于没备份**：定期 `pgbackrest verify`（WAL-G 有 `wal-verify`），
  并按季度做一次真实恢复演练；
- **监控**：归档失败、复制槽延迟、备份失败都要告警，否则链路断了没人知道。

## 参考

- PostgreSQL 文档：连续归档与 PITR（WAL）、`pg_dump`、逻辑解码
- pgBackRest 文档：多 repo、retention、恢复目标
- WAL-G、barman 文档

## 版本记录

| 版本 | 日期 | 变更 |
| --- | --- | --- |
| v1 | 2026-12-03 | 初稿：逻辑/物理备份原理、增量层次、审计与选型 |

- 使用模型：DeepSeek（deepseek-flash）
- 本次消耗：约 715k token（输入 58k / 输出 21k / 缓存命中 636k，按 `~/.dsh/sessions` 解压汇总 `usage`）
