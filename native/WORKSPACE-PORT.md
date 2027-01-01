# 启明：原生工作区协议对照

本次原生统一构建已接入 19/34 个原 JSON 操作。此表记录的是工作区协议，不代表整个产品已完全移植。开发测试用旧实现作外部对照，原生程序运行时不启动 Python、Node 或 shell。不同 CLI 模块仍可单独合并。

原版有 **34 个 JSON 操作**（`skills/qiming/scripts/qiming.py` 的全部 register 调用）、4 个快捷命令（init、log、version、check-update）和文件/标准输入两个 JSON 入口。旧命令行的实例内记录、协议字段和用户的项目目录不应被移植改名或覆盖。

| 功能 | 统一程序已接入 | 尚待接入 |
|---|---|---|
| 实例及检查 | inspect, scope_check, version, capability_report, audit_constraints, bind, refresh_context | check_update, binding_preview, binding_status |
| 采集与查询 | scan, search（JSON 记录） | validate, reindex；YAML/Markdown 检索兼容性待补 |
| 创建与写入 | init, bootstrap, materialize, plan, apply, reconcile, log_event | lock_status, lock_break |
| 更新与迁移 | | upgrade_preview, upgrade, plan_migration |
| 打包与恢复 | inspect_bundle, restore_preview, restore_record | bundle, restore |
| 归档 | | deletion_preview, delete_member, record_redirect |

`version` 的 package 字段是与现有项目对照的旧发布元数据，不是原生工具发布号。统一可执行文件另以 `--version` 表示自身版本。

原生模块实际处理项目范围、嵌套项目、重复 JSON 键、实例身份、现成文件的规则审计、归档文件完整性和恢复的只读预览。原生 search 对 JSON 项目读当前源文件；有未解析的 YAML/frontmatter 文件会返回 partial 及其位置，未声称支持这些格式。未覆盖的旧操作返回错误，绝不暗中调用旧解释器。备份预览不写入目录；规则检查不改写用户的规则。

对照测试使用一次性的真实项目工作区：由旧 CLI 初始化和绑定 host 后，以相同参数及工作目录分别调用旧程序和编译后的 ELF。比较退出码和完整 JSON（恢复观察时间取 UTC 时间戳并验证，可不同）。用后复核原项目文件字节。

```sh
python3 native/tests/workspace_parity.py /path/to/qiming skills/qiming/scripts/qiming.py
```

平台：Linux x86_64，Blood 0.0.28。范围之外包括结构化错误的所有异常输入、原 CLI 每种帮助文案、Windows/macOS 回归；目前检查不能证明这些均已等价。
