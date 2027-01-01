# 启明：原生工作区协议对照

本次原生统一构建已接入 34/34 个原 JSON 操作。此表列出统一可执行文件的工作区协议；炼峰的学习、比较和路由另见[炼峰原生用法](docs/reforge.md)。开发测试用旧实现作外部对照，原生程序运行时不启动 Python、Node 或 shell。

原版有 **34 个 JSON 操作**（`skills/qiming/scripts/qiming.py` 的全部 register 调用）、4 个快捷命令（init、log、version、check-update）和文件/标准输入两个 JSON 入口。旧命令行的实例内记录、协议字段和用户的项目目录不应被移植改名或覆盖。

| 功能 | 统一程序已接入 | 尚待接入 |
|---|---|---|
| 实例及检查 | inspect, scope_check, version, capability_report, audit_constraints, bind, refresh_context, check_update, binding_preview, binding_status | — |
| 采集与查询 | scan, search（JSON、YAML、带 frontmatter 的 Markdown）, validate, reindex | — |
| 创建与写入 | init, bootstrap, materialize, plan, apply, reconcile, log_event, lock_status, lock_break | — |
| 更新与迁移 | plan_migration, upgrade_preview, upgrade | — |
| 打包与恢复 | bundle, inspect_bundle, restore_preview, restore, restore_record | — |
| 归档 | deletion_preview, delete_member, record_redirect | — |

`version` 的 package 字段是与现有项目对照的旧发布元数据，不是原生工具发布号。统一可执行文件另以 `--version` 表示自身版本。

原生模块实际处理项目范围、嵌套项目、重复 JSON 键、实例身份、现成文件的规则审计、归档文件完整性和恢复的只读预览。原生 search 读取 JSON、YAML 和 Markdown frontmatter，错误记录返回部分覆盖信息。协议之外的未知操作返回错误，绝不暗中调用旧解释器。备份预览不写入目录；规则检查不改写用户的规则。

对照测试使用一次性的真实项目工作区：由旧 CLI 初始化和绑定 host 后，以相同参数及工作目录分别调用旧程序和编译后的 ELF。比较退出码和完整 JSON（恢复观察时间取 UTC 时间戳并验证，可不同）。用后复核原项目文件字节。

```sh
python3 native/tests/workspace_parity.py /path/to/qiming skills/qiming/scripts/qiming.py
```

平台：Linux x86_64，Blood 0.0.28。范围之外包括结构化错误的所有异常输入、原 CLI 每种帮助文案、Windows/macOS 回归；目前检查不能证明这些均已等价。
