"""Dev-time only: refresh the Blood literals from library-owned MIT seed resources."""
import json
import re
import sys
from pathlib import Path
repo=Path(__file__).resolve().parents[2]
seed=repo/'skills/qiming'
sys.path.insert(0,str(seed/'scripts'))
from qiming_core.initialize import default_profile
def literal(s):
    return json.dumps(s,ensure_ascii=False).replace('$','$$')
sources={p.relative_to(seed).as_posix():p.read_text() for p in sorted([*seed.glob('references/*.md'),*seed.glob('assets/contracts/*.json')])}
native=dict(sources)
guides={
'quickstart.md':"""# 启明原生版：接入一个项目

在项目目录运行已安装的 `qiming`。它是原生可执行程序，不用 npm、Python 或安装 Skill。

```sh
qiming init --root . --dry-run
qiming init --root . --goal "交付第一版" --hosts codex
qiming version --workspace-manifest .qiming/workspace.json
```

第一条只预览。第二条建立项目自己的 .qiming 记录；已有文件保留，根目录说明只维护带启明标记的区块。只想手动使用，可加 `--entry none`。换宿主不会换掉工作区。

程序或 Agent 用 `qiming --stdin` 传一个 qiming.tool/1 JSON 请求。接着看 [操作参考](tools.md) 或 [English](quickstart.en.md) / [日本語](quickstart.ja.md) / [繁體中文](quickstart.zh-TW.md)。
""",
'quickstart.en.md':"""# Adopt a project with native Qiming

In the project folder, run the installed `qiming` executable. No Python, npm or installed Skill is needed.

```sh
qiming init --root . --dry-run
qiming init --root . --goal "Ship version one" --hosts codex
qiming version --workspace-manifest .qiming/workspace.json
```

Dry-run writes nothing. Keep user-owned files. Use `--entry none` for manual operation. Programs send one qiming.tool/1 JSON request to `qiming --stdin`. [Protocol reference](tools.en.md).
""",
'quickstart.ja.md':"""# プロジェクトで啓明を使う

プロジェクトのディレクトリで、インストール済みのネイティブ実行ファイル `qiming` を使います。Python・npm・Skill は不要です。

```sh
qiming init --root . --dry-run
qiming init --root . --goal "初版を公開する" --hosts codex
qiming version --workspace-manifest .qiming/workspace.json
```

最初のコマンドはプレビューのみです。手動で使う場合は `--entry none` を指定します。プログラムからは `qiming --stdin` に qiming.tool/1 の JSON リクエストを渡します。
""",
'quickstart.zh-TW.md':"""# 在自己的專案啟用啟明

在專案目錄執行已安裝的原生執行檔 `qiming`，不需要 Python、npm 或 Skill。

```sh
qiming init --root . --dry-run
qiming init --root . --goal "交付首版" --hosts codex
qiming version --workspace-manifest .qiming/workspace.json
```

第一條命令只預覽、不寫檔。手動使用可選 `--entry none`。其他程式用 `qiming --stdin` 傳入一個 qiming.tool/1 JSON 請求。
"""}
guides["updates.md"] = """# 版本与更新检查

在项目根运行 `qiming version`，离线查看本机程序版本 native_version 和上次采用的工作区种子版本 installed.version。workspace_status 比较两者。版本一致仍可能有本地改动。未记录的源码提交和发行链接保持未知。

`qiming check-update` 只比较当前程序与最近 100 条官方发行记录中的稳定版。显式传 `--channel preview` 才包含预发布。断网、限流、无符合条件的发行等情况返回 unknown。命令不安装或修改任何文件。

可用 `--workspace-manifest .qiming/workspace.json` 指定项目。更换程序不改变已有工作区。更新工作区请先核对 upgrade_preview 并使用审核过的 plan_id，保留本地修改。
"""
guides["updates.en.md"] = """# Version and update checks

Run `qiming version` offline to inspect the local executable (native_version) and adopted workspace seed (installed.version). workspace_status compares these versions. Local edits can exist even when versions match. Unverified source commits and release URLs stay unknown.

`qiming check-update` compares the executable with stable versions among the latest 100 official releases. Add `--channel preview` to include prereleases. Offline, rate limited or empty results stay unknown. Checks never install or change files.

Select a project with `--workspace-manifest .qiming/workspace.json`. Replacing the executable leaves the workspace intact. For workspace upgrades review upgrade_preview and apply the reviewed plan_id to preserve local edits.
"""
for name,text in guides.items():
    native['references/'+name]=text
for path,text in list(native.items()):
    if not path.endswith('.md') or path.split('/')[-1] in guides: continue
    updated=re.sub(r'(?:python3?|py -3)\s+[a-zA-Z0-9{}_.<>/$-]*qiming\.py\b', 'qiming',text)
    updated=updated.replace('`qiming.py','`qiming')
    if path.startswith('references/tools'):
        lang='The native entry is `qiming --stdin`. The reference below also lists legacy operations: a command not implemented by this build reports an error; installing Python does not enable it.' if '.en.' in path else '原生入口是 `qiming --stdin`。下方也记录旧版协议：当前版本未实现的操作会返回错误，安装 Python 不会解锁它。'
        updated=updated.split('\n',1)[0]+'\n\n'+lang+'\n\n'+updated.split('\n',1)[1]
    native[path]=updated
def table(name,data):
    def value(k,v):
        if name=='text' and k=='assets/contracts/version.json':
            return r'"${qiming_native.workspace.native_package()}\n"'
        return literal(v)
    return 'pub fn '+name+'(p:str)->str { match p {\n'+''.join(literal(k)+' => '+value(k,v)+'\n' for k,v in sorted(data.items()))+'_ => ""\n} }\n'
def paths(name,data):
    return 'pub fn '+name+'()->Vec<str> { ['+','.join(literal(k) for k in sorted(data))+'] }\n'
out=repo/'native/src/workspace_onboard_seed.blood'
profiles={k:json.dumps(default_profile(k),ensure_ascii=False,separators=(',',':')) for k in ('general','dev','writing')}
legacy={k:v for k,v in sources.items() if native.get(k)!=v or k=='assets/contracts/version.json'}
# The version contract depends on the native executable. Include its actual bytes.
digest="""pub fn digest()->str {
    let pairs:Vec<str>=[]
    for name in paths() {pairs.push("${std.json.encode(name)}:${std.json.encode(text(name))}")}
    std.enc.hex_32(std.crypto.sha256("{${std.text.join(pairs,",")}}"))
}
"""
out.write_text('namespace qiming_native.onboard_seed\n// Generated by native/tools/refresh_onboard_seed.py (maintainer only). No interpreter at runtime.\n'+table('profile',profiles)+paths('paths',native)+table('text',native)+table('legacy_text',legacy)+digest)
