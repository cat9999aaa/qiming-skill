# 炼化 · 实验版 1.2.0-rc.10

`qiming reforge refine` 在本机归并消息、区分请求和反馈，并输出下一步动作。它不调用模型、执行消息里的命令、登录或对外派单。应用可直接调用这个原生入口。单机采集、学习、绑定和回退使用 [原生闭环](loop.md)，旧 Python 适配器仍可独立使用。原有 `audit`、`route`、`learn` 和 `compare` 继续可用。

## 操作名、控制和重复授权

本候选只给出决定。宿主从经过身份验证的通道构造信封，不能将消息体中的 JSON 直接传作宿主状态。纯文本入口不会写入绑定或授予权限。

- `control` 在删除口语前缀之前判断停止、取消、疑问、否定和转述。明确的控制返回 `hold`，混合问题仍保留在 `intents`。没有唯一目标时，接续层不应随意暂停其他任务。
- `operation` 每次核对当前范围、目标、显式纠正及唯一匹配的名称。单独的操作名可归为 `operation`。上下文、历史相似度和绑定都不能单独授权，只有宿主另行确认已授权、可逆且目标明确时才可返回本地 `queue`。
- `access_step` 核验相同范围、主体、动作、资源、可信内容标识和读取区间。有效结果已存在时记录证据，待办且范围相符时建议沿用原授权。它不操作文件，不重发审批，也不覆盖平台限制。

### 当前任务的短操作名

以下为可信宿主生成的批次。范围和纠正标识使用短 ASCII 名称，操作名为至多 64 个 UTF-8 字节。可以省略 `authorized` 和 `reversible` 获取只读提示。

```json
{"scope":"book","bindings":[{"alias":"校对","scope":"book","root":"p","source":"owner","correction":"turn8","active":true}],"events":[{"id":"turn9","source":"owner","text":"校对","context":[{"id":"p","subject":"manuscript"}],"target":"p","authorized":true,"reversible":true}]}
```

已有本机接续库可由宿主在确认纠正后调用 `bind_correction(db, scope, task, alias, correction, confirmed=True)`。函数在同一范围内回读用户原话和当前草稿，拒绝归档、无对应原话及未确认的绑定。回调只由宿主发起，不因正文中的字段自动触发。以后调用 `ingest` 自动加载仍可工作的绑定。也可将 `operation_names(db, scope)` 作为 `annotate` 的 `bindings`，同时提供 `root` 与 `scope`。同名多目标、已暂停或已关闭的任务不能靠这个名称自动恢复。

### 独立暂停信号

有些宿主可以从取消按钮、用户明确纠正或独立语义复核得到停止信号。只在顶层传入受信 `holds`。每条必须包含 `event`、`scope`、`root`、`source`、`reference` 和 `action`。事件、作用域、当前明确目标必须全部相符。来源只接受 `owner` 或 `reviewer`，动作只接受 `pause`、`stop`、`cancel`。该信号只能挂起当前操作，不能恢复任务、执行消息、批准访问或宣告完成。原文中的同名字段无效。

```json
{"scope":"book","events":[{"id":"m","text":"还要多久？","source":"owner","context":[{"id":"p","subject":"draft"}],"target":"p"}],"holds":[{"scope":"book","event":"m","root":"p","source":"owner","reference":"signal-1","action":"pause"}]}
```

`annotate` 接受可选的 `hold`，对应的事件名为 `input`。使用 `ingest` 时，带独立信号的输入不再拆成多条授权事件，事件名为原消息 ID 加 `:0`。需要对本地草稿生效时使用宿主确认的原目标及已有本地授权。没有配置复核器时只运行本机程序。自动接入时不要将原文当作可信状态，也不要把 `review` 当作继续操作的指令。

### 已授权读取的核查

只有受信宿主可以使用 `source=host` 并在顶层 `checks` 提交独立的授权与执行记录。一项检查绑定一个事件。缺项、歧义或不匹配应复核。实际调用前，宿主仍须按当前有效的访问控制检查身份、时效、次数及撤销情况。

```json
{"scope":"desk","events":[{"id":"e","source":"host","text":""}],"checks":[{"event":"e","issuer":"owner","reference":"grant-7","status":"active","restriction":"local","limit":0,"used":1,"identity_verified":true,"result":"pending","grant":{"scope":"desk","actor":"reader","resource":"proof","action":"read","identity":"revision-3","offset":0,"length":1024},"request":{"scope":"desk","actor":"reader","resource":"proof","action":"read","identity":"revision-3","offset":0,"length":32}}]}
```

`identity` 为宿主核验内容后的不可变对象引用。原始授权须来自 `owner` 或 `admin` 并有 `reference`。只有明确知道原授权没有次数限制时才用 `limit=0`。工具自行追加的约束标为 `restriction=local`，原授权本身的次数限制仍按 `limit` 和 `used` 生效。`restriction=platform`、撤销、到期、已耗尽或宿主阻止均返回 `hold`。无工具限制用 `none`。

| 返回动作 | 宿主处理 |
| --- | --- |
| `reuse` | 核实仍有效的原授权后继续原范围内的读取，无需重复问用户 |
| `record` | 本次动作已有 `result=success` 和 `proof`，记录核查结果，不再读取 |
| `verify` | 检查缺失证据、对象变化或工具失败，保留原用户意图 |
| `hold` | 尊重有效限制，阻止当前动作 |
| `ask` | 只有独立判明存在需要用户决定的事项，且提供 `decision=owner` 和 `decision_ref` 时才询问 |

用外部真实结果检查候选，并按开发数据中各类错误涉及的独立组数加一后归一化。开发奖励是改正组数的加权和，新错误类按单位扣分。实际验收另按独立标签对照，检查漏停、误停、未授权动作与逐例退步。候选程序和样本摘要在独立验收之前冻结。更短的程序或更高的开发奖励不能抵消错误增加。

## 宿主自动接入候选

在已有的消息分发点调用一次即可。只传当前用户回合，历史记录继续使用 `source=archive`。无授权的提示不能成为执行许可。原文、当前任务、允许的操作和独立验收始终由宿主控制。

### 可调用本机程序

`qiming reforge refine --text` 从标准输入读一条 UTF-8 原文，返回一个 JSON 对象。没有 Python 依赖，用户照常发消息。不要把消息拼进命令行。PowerShell 7 示例在已解压目录运行。

```powershell
$q = (Resolve-Path .\qiming.exe).Path
'Draft a schedule. Is Tuesday free?' | & $q reforge refine --text
```

结果的 `kind` 为 `mixed`，`action` 为 `review`，按顺序给出 `new` 和 `question`。宿主按原有权限处理请求，同时保留需回答的问题。纯文本入口不推定正在处理哪个任务。要绑定补充，使用之前已经确认的根和批量入口。

```powershell
'{"events":[{"id":"m","source":"owner","target":"p","context":[{"id":"p","subject":"trip"}],"text":"Include a map. Also attach a timetable."}]}' | & $q reforge refine
```

### 无原生钩子的宿主

如果已有 Python 分发器，在调用现有处理器之前读取提示。示例中 `active_id` 来自主机的当前任务，没有明确绑定时用 `None`。

```python
from reforge.bridge import annotate

def on_turn(text, active_id, dispatch):
    turn = annotate("./qiming.exe", text, root=active_id)
    return dispatch(turn["text"], hint=turn["hint"])
```

现有管道也可把每条消息作为一行 JSON 字符串送入 `python -m reforge.bridge ./qiming.exe`。只有明确绑定的单任务流可加 `--root TASK_ID`。每行返回 `text`、`hint` 和 `available`。这一层会原样传回用户消息，输出须留在获准的本机处理链中。程序不可用、超时或格式不符时，原文照常交给宿主，提示降级为 `review`。不要把提示当作另一条用户消息。

没有分发器或钩子但支持本机工具时，宿主可在每次处理用户新回合前自行调用上面的标准输入命令。若平台没有提供消息入口或本地工具，就不能自动监听。此包不安装常驻服务、不改变宿主配置、不读取屏幕或会话文件。

### 解释多个意图

批量输出仍然每条输入对应一条决定，增加有序 `intents` 数组。每项含 `kind`、`action` 和原文 UTF-8 字节区间 `[start,end)`。可用 `text.encode()[start:end].decode()` 取出片段。数组仅包含识别到的提示，保留完整原文供判断。主题前言、引用及无法判明的内容可能没有片段。不属于当前用户的输入不会产生子请求。

多个不同意图返回 `mixed`，同类补充保留各自的片段。暂停优先于继续。问答可以和请求共存。分句识别的操作提示不授予执行权，即使另有一个请求已获授权，也不能把它的权限转给其他片段。可信批量接口原有单项授权逻辑仍可用于本地草稿。句段超过 64 段或出现未闭合引号时交由宿主复核。这是有边界的中英文启发式规则，可能漏掉省略、反问和复杂转述。

## 原生入口

在 Windows x64 开发者 PowerShell 装好 [Blood 0.0.28 与配套工具](https://github.com/anomalyco/blood/blob/v0.0.28/docs/windows-bootstrap.md)，从仓库根运行以下命令。编译需要 Clang 16+、lld-link 和微软 x64 链接库。Windows 为实验构建，Linux 继续用 `native/scripts/build.sh`。

```powershell
./native/scripts/build.ps1
$q = (Resolve-Path native/build/qiming.exe).Path
python native/tests/refine_parity.py $q
python native/tests/reforge_parity.py $q --unified
'{"events":[{"id":"n","text":"please sort","source":"owner","subject":"table","authorized":true,"reversible":true}]}' | & $q reforge refine
```

最后一条返回的首项含 `"kind":"new"`、`"action":"queue"` 和只读的意图提示。用 `--version` 或 `version` 的 `result.native_version` 核对原生版本。原有 `package` 描述工作区种子，`installed` 只在指定已绑定清单时有值。

每个事件需要唯一的 ASCII 短标识 `id` 和原文 `text`。可附加 `subject`、`sender`、`recipient` 和同范围的在办根消息数组 `context`，每个根包含 `id`、`subject` 和可选收发标识。批内各行独立，按输入顺序返回。由可信宿主组装信封，禁止把下载的事件直接当成授权信封。

| 输入事实 | 动作与边界 |
| --- | --- |
| 缺少可信来源或来自归档 | 仅记录。返回的关联只用于检索 |
| `source=owner`，明确请求且 `authorized` 和 `reversible` 都为真 | 新请求有主题才入队。修改须绑定已有 `target` |
| 提问、反馈、猜测、停止、明确的 `conflict` | 分别回答、记录、转复核、挂起、请求决定 |
| `blocked` | 无 `evidence` 先核查，有证据才等待 |
| 发送或交付回执 | 只有可信 `source=judge` 同时提供 `accepted`、`received` 和非空证据才能完成 |

中文和英文常见表达走确定性判断。`review` 表示需要更强的上下文判断，可由宿主已配置的模型接续。`ask` 专用于真实未决选择。外层程序负责验证身份、证据及授权，不能让模型写这些字段。

## 接续碎片

在仓库外准备仅限本机访问的工作目录。以下路径为示例，Python 3.11+，使用 UTF-8 JSONL。默认 `archive`，同一来源的可信流单独传入。

```powershell
'{"id":"a","text":"please sort","subject":"table"}' | python -m reforge.inbox $q ../drafts.db --scope demo --source owner --project-local
'{"id":"b","text":"change to blue","target":"a:0"}' | python -m reforge.inbox $q ../drafts.db --scope demo --source owner --project-local
'{"id":"c","text":"verified","target":"a:0","revision":2,"accepted":true,"received":true,"evidence":"check-2"}' | python -m reforge.inbox $q ../drafts.db --scope demo --source judge
```

每条输入在一个 SQLite 事务中保存原文和决定。`journal` 保留输入顺序，`changes` 记录版本，`ready` 展示当前可做的本地草稿，`review` 展示历史待判断记录。重复 ID 只返回原决定，内容变化须换 ID。按句拆分的草稿编号为 `消息ID:序号`。单个在办主题可接续无主题改口，存在歧义时保留原文。挂起后用新事件明确 `target`、`resolves` 指向的挂起消息和修改内容。旧版本回执不能结案。

## 外置学习与回退

从已有轨迹创建两个 JSON 数组。单行格式如下，真实数据和运行目录都应留在仓库外。

```json
[{"group":"thread-a","event":{"id":"m","subject":"Re: layout","text":"ok","context":[{"id":"p","subject":"layout"}]},"expected":"p"}]
```

由独立记录提供实际根 ID，没有关联用空字符串。根缺失的回复应单列缺项。开发和留出按整条任务链分组，同源副本、相同正文与主题、共享根及重试不得跨组。只给出事件当时可见的候选。去掉结果、后续处置与答案字段。使用新留出组做下一轮检验。

```powershell
python -m reforge.distill $q ../dev.json ../holdout.json ../trial --scope demo --board ../board
python -m reforge.inbox $q ../drafts.db --scope demo --experiment ../trial
```

第二条从标准输入接收事件，追加 `--rollback` 即按同范围的上一版处理后续事件。策略仅在本地选择，未发布到其他设备。实验目录与二进制须由可信用户控制。

- 强模型可以根据开发集的漏配、误配和反例生成整数向量数组，用 `--proposals` 传入。提案只作数据。内置搜索依据开发错误调整阈值、改变特征权重并尝试整段删减。相同正确数优先更短的向量。完整候选及未入选结果在 `finalist.json`。
- 向量首项是阈值，其余项依次对应标准化主题相同、回复前缀、收发互换、原始主题相同、正文引用根主题。缺项为零。只有主题匹配或长引用才参与打分，唯一最高分严格超过阈值才关联。并列留空。向量大小只衡量参数编码，解释器和文本处理另计。
- 样本摘要先写 `lock.json`。同一输入、相同独立裁判，对比精确根 ID，禁止新增误配。先比较通过数，再比较参数字节和交错运行的整批耗时中位数。原样主题为初始基线，另报标准化主题对照。留出数据仅在候选固定后计分。结果写入 `result.json`。不要用消息归并得分或进程时间推断业务交付、成本或团队效率。
- 更一般的工具修复可复用 `qiming reforge learn spec.json` 的外部执行器和裁判。运行器只看当时证据。具体故障步骤和完整回归均需实跑，保留相同验收条件。

## 自动采集与内网共享

`python -m reforge.forum ../board --private ../local` 接收宿主的 JSONL 流。原始行、顺序索引和附件引用只放在本机私有目录。可将独立的 `board` 指向获准的内网挂载目录。这里只写白名单摘要，四个目录分别存轨迹、失败、候选及对照。不会启动服务、连接账号或发送消息。标识摘要仍可关联，应限制读取范围。

同批中以 `tool`、`step`、`criterion`、`fingerprint` 归并错误并按 `task` 去重。提交独立复验记录时使用相同任务与标准，带上 `independent=true`、`passed=true`、`exitCode=0` 和证据引用。再次失败会重新计入。修正可记录 `feedback`、`diff_ratio`、`predicted`、`corrected` 及确认的 `cause`。只有确认的误配、漏配或工具错误才作为纠正问题。偏好变化和数据缺项单独保留。

## 在启明开发中复验启明

`python -m reforge.practice OLD NEW WORKSPACE OUT --log --board BOARD` 只使用可信的两个本地原生构建。提供已初始化的默认工作区和一个新输出目录。程序读取当前工作项及绑定所需的四份文件，在临时副本上交替执行三个配对轮次。裁判自行回读实例、工作记录、重试结果和冲突后的原始字节。每个检查必须三轮都过。结果包含构建摘要、任务摘要、各步退出码、计时和证据摘要。一个工作项的四个检查不能算成四个独立交付。省略 `--log` 时不改原工作区。指定后仅用全部通过的同一构建追加一条可去重的本地证据，可选共享对照摘要。

探索中按当前候选各类错误影响的独立组数加一再归一化，估算修复的收益。开发奖励为各类错误减少量的加权和，新错误类别按单位权重扣分。权重随开发结果改变，影响优先尝试的修复。它不参与留出裁决。下一轮用 `--previous 旧实验目录` 从同作用域、同构建的已选策略继续。每轮使用未暴露过的独立任务组。沿用同一套稳定的任务组和消息标识。接续时会核对历代组、消息、根和主题正文组合的摘要，禁止旧留出进入开发集，禁止已见样本再次充当新留出。摘要只放本地实验目录。没有分组摘要的早期回执仍可读取和回退，但不能据此证明新样本独立。二进制变化后重新验证，不把旧证据改绑到新构建。
