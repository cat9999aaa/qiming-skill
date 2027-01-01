# RSI / 启发式学习

**目标由人定义；探索由模型完成；胜负由真实环境决定。**

这不是新审批系统，也不是模型训练。参考翁家翌的转笔实验：策略代码在仿真中不断迭代，最终独立裁判使用接笔、不落地、净转10圈等客观事实判断结果。1024是冻结后的盲测次数，不是开发试错次数。

首次使用只需接入项目已有的：
- 不含凭据或真实业务数据的可复现开发快照（seed）、目标说明、初始策略；
- 一个执行器（Codex、OpenCode、ORCA或现成脚本），另设最强模型提出候选策略；
- 一个外部评测程序，读取实际结果，不读取Agent自报成绩。

`rsi.py` 用操作方指定的 argv 数组执行命令，不从策略文本生成命令，不要求安装 Skill。每次复制同一起点、按相同条件比较。开发阶段只看开发集；最终候选冻结后与旧策略各跑独立保留集。多模型使用同一裁判；不能用任何模型的退步抵消另一模型的进步。最后输出建议采用的策略与实际分数，不自动发布、修改权限或替换正式服务。运行者应使用已有隔离环境与权限；本脚本自身不是安全沙箱。不得把实际裁判或盲测集交给求解器写入。

## 接口（示意）

```json
{
  "seed": "snapshot",
  "goal": "goal.md",
  "initial": "strategy.md",
  "runners": {
    "strong": ["python", "/path/to/strong_adapter.py", "{goal}", "{strategy}"],
    "other": ["python", "/path/to/other_adapter.py", "{goal}", "{strategy}"]
  },
  "judge": ["python", "/path/to/trusted_eval.py", "{workspace}", "{split}"],
  "proposer": ["python", "/path/to/strong_proposer.py"],
  "rounds": 2,
  "timeout": 600
}
```

执行 `python rsi.py spec.json`。Runner 在新工作副本中运行，读取任务/策略，正常返回。Proposer 从 stdin 读取目标、当前策略和开发集分数，stdout 输出新策略。独立 Judge 运行于配置目录，以 JSON 输出 `{"passed": 6, "total": 6}`；`split` 区分 dev/holdout，必须用相同的独立案例集比较新旧方案。

初版奖励：先比较独立裁判实际完成数，完成数量相同再比较实际执行时间；零完成不给更快失败额外奖励。暂不把未采集的 Token 数或虚构时间写进分数。单次时间有噪声；正式选择可用相同环境的重复测量，不以单次微小差异宣称稳定提速。模型、策略、测试集应由项目记录和版本化。

先用真实历史问题创建可复现案例，再以未使用的真实案例作为盲测。业务目标只需一个客观评测；无需新增重复审批、固定轮次、独立控制平台或 Skill 硬约束。不同项目可替换评测器而不重写循环。

原始资料：
- [Beating Neural Nets with Code](https://trinkle23897.github.io/beating-neural-nets/)
- [转笔任务与评测条件](https://trinkle23897.github.io/beating-neural-nets/prompts/unitree/TASK.md)
- [独立裁判源码](https://github.com/Trinkle23897/beating-neural-nets/blob/main/unitree/eval.py#L93-L100)
- [宇树 SuperMimic](https://github.com/unitreerobotics/unitree_dex5s_pen_spin)
- [土豆姐关于三个基础技能与极致左移的原帖存档](https://www.teapawt.net/poteto)

## Blood 原生选拔器（炼峰）

[原生核心](../native/README.md) 已独立编译。可在配置增加 `native_scorer`（指向本机已编译的 `native/reforge`），评测器返回额外可信案例身份 `cases`，就会使用 Blood 而不是 Python 的候选选拔逻辑。默认不修改宿主，不新增门禁。真实项目匿名历史评测可直接执行 `python native/use_observed.py`；输出是历史证据的实际选拔，不是新模型赛马。

## 同一模型重复犯错

`route.py` 接收真实、有序的失败元数据与现有已配置模型列表。相同任务、型号、根因指纹在无进展时连续发生才推荐另一现有型号，默认尝试两次是可调整初始值，不是固定的新审批规定。缺少型号或根因、正常重定向、环境故障、业务资料不足及实际权限拒绝不触发推理模型换挡。建议由现有执行器带原任务检查点接续，CLI 本身不自动调用模型，不改变权限。
