# 启明 × 炼峰：原生 CLI v1.2.0-rc.10（开发分支）

同一个 `qiming` 程序。一个入口查工作区的规则，一个入口统计重复审批、比较同一任务的执行结果。原工作区协议的 34 个操作和 4 个快捷命令均有原生入口；迁移记录及边界见[兼容性清单](WORKSPACE-PORT.md)。

参见[炼化原生策略与 Windows 构建](docs/refine.md)。新命令 `qiming reforge refine` 接收任务碎片、当前状态和范围内上下文，输出关联和下一步动作。

### 安装（Linux x86_64 / glibc 2.36+）

从 [GitHub Releases](https://github.com/cat9999aaa/qiming-skill/releases) 获取独立可执行文件；一行安装命令如下，不用 sudo、Python 或 npm：

```sh
curl -fsSL https://github.com/cat9999aaa/qiming-skill/releases/latest/download/install.sh | sh
```

v1.0.0 发行文件的 glibc 需求为 2.38；从 v1.0.1 起发行构建和独立安装测试在 Debian 12（glibc 2.36）执行。安装器先检查 glibc 版本，再核对二进制的 SHA-256，将它放到 `~/.local/bin/qiming`。如果目录不在 PATH 中，可直接执行 `"$HOME/.local/bin/qiming" --help`。目前没有验证 macOS 或 Windows 发布包。

### 两条真实命令（在项目仓库内）

```sh
# 找出原始注册表里的冗余/冲突规则；只读，不会修改规则。
printf '%s\n' '[{"id":"a","kind":"preference","scope":"myproject","key":"format","value":"json"},{"id":"b","kind":"preference","scope":"myproject","key":"format","value":"json"}]' | qiming rules audit-registry 2027-01-02
# 从项目的 JSONL 事件文件统计重复审批。没有真实事件就不会给出项目提速比例。
qiming reforge audit reforge/examples/events.jsonl
```

奖励不是测试轮数。对相同案例，先比较验收成功数，再比较同等成功时的耗时；不奖励“更快地失败”。`qiming reforge compare` 从标准输入读 JSON。模型切换建议是 `qiming reforge route` 的返回值，不会直接动模型账号、权限或配置。

可选的 `qiming check-update` 通过操作系统的 HTTPS 客户端 `/usr/bin/curl` 查询上游已发布版本，不安装、不写文件，不发送项目内容；离线返回未知。

### 原生学习环

`qiming reforge learn spec.json` 接收你指定的 runner、独立 judge、候选方案生成器和工作样本，在工作区副本里先比开发集，再比留出集，不自动改原工作区。外部 runner/judge 是由你提供的可执行命令；如其本身需要模型或其他运行时，这是任务需求，不是启明运行时依赖。只运行你信任的本地 spec 和命令。这不是权限沙箱。

### Build from source

Install Blood 0.0.28 and a supported Clang. Release builds use Debian 12 and Clang 19, so linking cannot silently select newer glibc symbols. Before packaging, run `native/scripts/check-linux-abi.sh /absolute/path/to/qiming`. Newer development distributions may produce executables that are not portable to Debian 12. Run `native/scripts/build.sh`, then `native/tests/smoke.sh "$PWD/native/build/qiming"` from the repository root. The default help language is 简体中文. Use `qiming --lang zh-TW --help`, `qiming --lang en --help`, or `qiming --lang ja --help`. See WORKSPACE-PORT.md for the tested protocol surface and platform limits.

**繁體中文：** 安裝後可執行 `qiming --lang zh-TW --help`，不依賴 Python 或 npm。
**English:** After installation run `qiming --lang en --help`, no Python/npm runtime.
**日本語：** インストール後に `qiming --lang ja --help` を実行。Python・npm は不要です。

AI 最严厉的父亲 · 王大神 · [dashen.wang](https://dashen.wang)。MIT；上游著作权和许可保留在 licenses 中。
