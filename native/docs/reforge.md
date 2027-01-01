# 炼峰 / Reforge · Blood 原生核心

在已安装的统一版中运行 `qiming reforge --help`；独立构建把 `qiming reforge` 换成 `reforge`。Linux x86-64 的二进制直接启动，不依赖 Node、npm、Python 或模型 API。运行自己的研究命令时，只需要那些命令本身所用的工具。

```sh
qiming reforge audit reforge/examples/events.jsonl
qiming reforge route task-history.json fast strong --threshold 2
qiming reforge learn spec.json
qiming reforge compare < verified-pairs.json
qiming reforge --lang zh-TW learn --help
```

- `audit` 读取已分类事件。同任务、同范围重复请求才计入可节省时间；需要执行的控制单独计数，范围变化重置。结果只供复盘。示例是 1 次重复、1 次必要控制、1 次过度设计、4 分钟估计。
- `route` 对同一模型、任务、根因连续无进展的推理错误，建议下一已配置型号。它不调用模型、不重试服务拒绝。 `observe` 从 stdin 读取单条 JSON，只输出已验证的 task、scope、kind、minutes，不存储、不授予权限。
- `learn`（旧名 `rsi`）直接读取[原有研究配置](../../reforge/docs/rsi.md)。从同一个 seed 复制干净副本 → 运行每个模型配置的 runner → 使用独立 judge 评分 → proposer 的 stdin 只含开发集反馈 → 冻结候选，重新跑旧/新策略留出集。它只返回获选策略与实测分数；不会发布、改权限或启动训练。
- `compare` 保留既有 Blood 比较器的输入与输出格式：同一模型与同一案例的成对实测数据，输出 `candidate` 或 `baseline`；不可比数据返回非零，不把错误判成原策略胜出。某个模型完成数下降，不能用其他模型的成绩抵消。零通过不能因为更快失败得分。
- `orca` 是可选的现有 Orca CLI 适配，可转发明确指定的 `profile`、`send`、`wait`，单次调用、无自动重发。测试使用记录参数的临时程序，并没有向真实团队发送消息。Skill/MCP 是可选接入点；原生核心不依赖二者。旧 MCP 适配器仍是可选 Python 工具，不是 Blood 原生 MCP 服务。

**学习配置的边界。** 只执行操作者自己编写、信任的本地 spec 与命令；不要把下载的 spec 当作数据直接执行。seed 副本是可重现的工作区，不是 OS 沙箱。只允许普通文件及目录，拒绝符号链接和设备。使用常规开发账号、隔离的真实项目副本和独立裁判，勿让候选改写裁判。无须反复审批同一测试。旧配置的 `native_scorer` 仅作为强制案例 ID 的兼容标志：统一程序始终调用已链接的原生比较器，不执行该路径。没有明确案例 ID 的旧 judge 仅能核对同一 split 与总数，不证明案例身份。新 spec 应返回 `cases`。相同通过数仅比较已通过案例非零的模型耗时，不奖励快速失败。原生时间是实测进程时长，不是模型推理时长；提案输出上限 16 MiB。

**English.** Run `qiming reforge --lang en learn --help`. Audit only explicit metadata, compare measured outcomes, or run your trusted proposer, runners and independent judge. Frozen holdout results decide whether the candidate is selected. No automatic policy publication. Optional adapters do not make Python a runtime dependency.

**繁體中文。** 執行 `qiming reforge --lang zh-TW learn --help`。讀取既有開發快照與本機設定，先在開發集探索，再凍結策略接受獨立保留集檢驗。輸出實測結果與建議，不會發布策略或更動權限。

**日本語。** `qiming reforge --lang ja learn --help` で開始。自分で指定した実行コマンドと独立した判定器を使用します。開発用データで候補を探し、凍結後に未使用のケースで比較します。結果を返すだけで、自動公開や権限変更はしません。

## 再現 / Reproduce

来源：`cat9999aaa/qiming-skill` 的 #12 `1447b84544334efca48f6b5fb7ba723758d1e640`，Blood 0.0.28。四项原有原生比较器测试、原有固定外部 oracle 的 77 个案例，以及七组跨进程验收：审计、路由、四语、保留集学习、提案超时、观察钩子与可选 Orca 适配、公开匿名历史数据回放。提案、执行器、裁判为三个独立程序；双模型示例只用系统 shell 命令。历史回放不是一次新业务试验，不代表真实团队提速。

```sh
python3 native/tests/reforge_parity.py /absolute/path/to/qiming --unified
# 独立构建：在本分支 native/ 中执行 blood build -o /tmp/reforge
python3 native/tests/reforge_parity.py /tmp/reforge
python3 reforge/native/verify.py /tmp/reforge
```

