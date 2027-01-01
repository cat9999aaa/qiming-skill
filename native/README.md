# 启明 × 炼峰：原生开发版

同一个 `qiming` 程序。一个入口查工作区的规则，一个入口统计重复审批、比较同一任务的执行结果。**这是开发快照，不是旧版功能已经全部迁移的声明。**

### 下载后怎么用（Linux x86_64）

从同一来源取得压缩包和独立的摘要文件，在下载目录运行：

```sh
sha256sum -c qiming-native-dev-linux-x86_64.tar.gz.sha256
tar -xzf qiming-native-dev-linux-x86_64.tar.gz
cd qiming-native-dev-linux-x86_64
sha256sum -c SHA256SUMS
./install.sh ./qiming
"$HOME/.local/bin/qiming" --help
```

安装目标默认是 `~/.local/bin/qiming`；不需要 sudo、npm、Python、编译器或 AI 订阅，也可以不安装，直接运行解压出来的 `./qiming`。这个包是 Linux x86_64 / glibc 版本，不是 Windows 或 macOS 二进制文件。

### 两条真实命令（在项目仓库内）

```sh
# 找出原始注册表里的冗余/冲突规则；只读，不会修改规则。
printf '%s\n' '[{"id":"a","kind":"preference","scope":"myproject","key":"format","value":"json"},{"id":"b","kind":"preference","scope":"myproject","key":"format","value":"json"}]' | qiming rules audit-registry 2027-01-02
# 从项目的 JSONL 事件文件统计重复审批。没有真实事件就不会给出项目提速比例。
qiming reforge audit reforge/examples/events.jsonl
```

奖励不是测试轮数。对相同案例，先比较验收成功数，再比较同等成功时的耗时；不奖励“更快地失败”。`qiming reforge compare` 从标准输入读 JSON。模型切换建议是 `qiming reforge route` 的返回值，不会直接动模型账号、权限或配置。

### 原生学习环

`qiming reforge learn spec.json` 接收你指定的 runner、独立 judge、候选方案生成器和工作样本，在工作区副本里先比开发集，再比留出集，不自动改原工作区。外部 runner/judge 是由你提供的可执行命令；如其本身需要模型或其他运行时，这是任务需求，不是启明运行时依赖。只运行你信任的本地 spec 和命令。这不是权限沙箱。

### Build from source

Install Blood 0.0.28 and a supported Clang. Run `native/scripts/build.sh`, then `native/tests/smoke.sh "$PWD/native/build/qiming"` from the repository root. The default help language is 简体中文. Use `qiming --lang zh-TW --help`, `qiming --lang en --help`, or `qiming --lang ja --help`. For snapshots, check the executable's help and current validation notes; historical Python functionality is not automatically supported by the native CLI.

**繁體中文：** 解壓縮後可直接執行 `./qiming --lang zh-TW --help`，不依賴 Python 或 npm。
**English:** Extract and run `./qiming --lang en --help`, no Python/npm runtime.
**日本語：** 展開後に `./qiming --lang ja --help` を実行。Python・npm は不要です。

AI 最严厉的父亲 · 王大神 · [dashen.wang](https://dashen.wang)。MIT；上游著作权和许可保留在 licenses 中。
