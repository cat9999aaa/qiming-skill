# 炼峰 / Reforge：Blood 原生最小核心

定位：在每个项目已有开发执行器（Codex/OpenCode/ORCA）与客观验收之间加入一小段**可替换的比较器**，不是新审批流程、不是独立服务器。启明保留可接续的有效策略，炼峰比较真实成果，只有更好的策略才值得替换旧版。实际业务仍照常开发。

## 直接运行

Blood 0.0.28，Linux x86-64，Clang 19 已实际编译成功。用项目目录中的 `package.blood` 和 `main.blood` 构建：

```sh
blood check
blood build -o reforge
blood test
blood lint
```

可信项目评测器提供同一组案例的两份完成计数和真实耗时：

```sh
printf '%s\n' '[{"model":"runner-a","baseline":{"cases":"fixed-suite-A","passed":6,"total":6,"elapsed_ns":1000000000},"candidate":{"cases":"fixed-suite-A","passed":6,"total":6,"elapsed_ns":800000000}}]' | ./reforge compare
# candidate
```

帮助：`./reforge --help` 默认简中；`./reforge --lang zh-TW|en|ja --help` 可选择繁中、英文、日文（只影响帮助，不影响比较器）。

结果只是一行 `candidate` 或 `baseline`；空输入、重复模型、案例集不一致、计数无效等退出非零（不表示通过）。`cases` 是**已有独立裁判报告的冻结案例集身份**，不要由候选自行编造；`elapsed_ns` 是真实测量，未知不要伪填。无需模型自行给自己评分。多模型的真实完成数不能互相抵消退步；不奖励零完成但更快的失败；各模型完成数相同时，比较非零完成模型的合计耗时。并不禁止为了完成更多真实目标而多耗时。

`host_adapter.py` 是供原有宿主流程直接导入的最小可选适配器：接收原来 `seconds` 单位和可信案例标识，调用本地二进制。现有 `rsi.py` 可通过配置 `native_scorer` 启用，具体参数见 [接入说明](../docs/rsi.md)。**两层角色独立**：提出策略的 Agent 只看开发反馈，外部裁判验证冻结策略的留出集，选拔器比较真实结果；启明可保存胜出版本，不能让候选修改终极目标或裁判。现有 Python runner 仍负责调模型、复制合成工作区、记录历史；替换/发布由现有项目流程决定。原生比较器无权执行命令、模型、网络或自动发布，没有新增审批/授权点。

## 实际使用与限制

- 当前可用：一次构建后的原生比较 CLI；任何 Agent 或 CI 可供给可信、结构化证据。已提供 Python 薄适配器。不需要 Skill 强制读取。
- 尚未完成：任意宿主自动注入的 `enable/status/disable`、真实多模型调用、自动优化过程奖励、自动升级启明绑定；不声明已接管所有开发 Agent。现有平台有各自 Hook 能力，须用经验证的宿主接入点，不修改宿主安全设置，也不造新阻断项。
- 复用同一个项目原有 CI、浏览器实登、真实业务验收，不把重复审批次数、测试数量、提交数量当真实完成。真实项目的历史数据可以用来评测，但未见留出集才能算新的泛化验证。

## 证据

Blood 原生 4/4 测试，独立 Python oracle 77/77，0 lint findings。项目原有真实本地工作区的同工作负载历史匿名测量（各 5 次有效状态查询，非新的模型赛马）由 `verify.py` 对照：5/5→5/5，中位 9.563966ms→8.599972ms，输出 candidate。该结果只证明比较器对真实历史证据按预期选择，不代表整个项目提速或此次历史测量具有统计显著性。源码可复现，构建产物为 Linux x86-64，不保证 Windows/macOS 当前版本开箱即用。

独立合成测试：`python verify.py ./reforge`。可指定第二个路径作为私有的真实历史测量 JSON，仅在本地读取。
