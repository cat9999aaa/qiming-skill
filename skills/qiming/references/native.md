# 从项目入口读取和交班

先从项目自己的短入口确认清单。新项目从安装的种子执行 `qiming.py init`，之后使用项目内的 `.qiming/qiming-user/scripts/qiming.py`。已接入的项目继续用原实例；切换版本时，从新种子预演 `upgrade_preview`，逐项核对定制内容后按选定方案升级。

在项目根的 shell 中运行：

```sh
entry="$PWD/.qiming/qiming-user/scripts/qiming.py"
manifest="$PWD/.qiming/workspace.json"
python3 "$entry" scope --workspace-manifest "$manifest"
python3 "$entry" version --workspace-manifest "$manifest"
python3 "$entry" search "交班" --workspace-manifest "$manifest"
```

范围响应中看 `result.active`。版本响应中的 `result.package` 属于运行中的工具，`result.installed` 属于显式指定的工作区。搜索按原件、集合与覆盖提示读回；只收到 `partial` 时，检查诊断与覆盖范围。自动化可继续使用 `--stdin` 或 `--request FILE` 输入 `qiming.tool/1` JSON。[检索与输入协议](tools.md)

站点接班的输入为管理工作区清单、已登记的站点会员 ID 和当前站点目录。先在管理项目根设置上面的 `entry` 和 `manifest`，再从登记的站点源码目录运行：

```sh
python3 "$entry" handoff-summary "$member_id" --workspace-manifest "$manifest"
```

`member_id` 使用该站会员档的稳定 ID。站点须有 `extensions.site_handoff` 登记，本机 Orca 须能核对当前目录、项目 ID 和工作区。需要历史报告时，加 `--report-catalog` 和管理项目内登记的相对路径。先看 `status`，再核对 `result.done`、`result.next` 和证据指纹。

Linux 可从产品仓根运行 `python3 native/build.py` 生成锁定版本的读取器与隔离写入器。已缓存依赖时可加 `--offline`。新建或按计划升级项目后，两个工具位于本实例的 `scripts/native-bin/`。平台、二进制或输入不适合原生处理时，范围和检索可回到项目 Python。版本始终由产品版本接口读取。缺少可用的原生接班摘要时会返回能力诊断。

隔离验证使用同一 `qiming.py --isolated-root "$PWD" --stdin`，从已标记的副本根发请求；副本标记 `.qiming-write-fixture.json` 中的 `protocol` 为 `qiming.write-fixture/1`，`workspace_id` 必须与副本清单相同。支持 `log_event`、`handoff_save` 和 `reconcile`。只在隔离副本演练；普通项目的交班继续使用原 Python 写入。遇到进程中断，先用 `reconcile` 的 `inspect` 查看目标和日志，再选择继续或回滚。原生写入响应不确定时，入口返回恢复诊断并保留现场。
