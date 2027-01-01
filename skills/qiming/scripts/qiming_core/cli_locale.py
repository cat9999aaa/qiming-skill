"""Human CLI presentation only; protocol payloads and user records stay unchanged."""
from __future__ import annotations

import argparse
import os

LANGUAGES = ("zh-CN", "zh-TW", "en", "ja")
# Keys are internal presentation identifiers, never protocol fields.
_MESSAGES = {
    "protocol": ("启明本地工具协议", "啟明本機工具協定", "Qiming local tool protocol", "啓明ローカルツールプロトコル"),
    "version_cmd": ("检查启明版本，不修改项目文件", "檢查啟明版本，不修改專案檔案", "Check Qiming versions without changing project files", "プロジェクトのファイルを変更せず啓明のバージョンを確認"),
    "init_cmd": ("仅在本项目接入启明", "僅在本專案接入啟明", "Initialize Qiming in this project only", "このプロジェクトにのみ啓明を設定"),
    "log_cmd": ("追加启明工作事件", "附加啟明工作事件", "Append a Qiming work event", "啓明の作業イベントを追加"),
    "lang": ("界面语言（仅影响帮助和人读提示）", "介面語言（僅影響說明與人讀提示）", "Presentation language (help and human-readable messages only)", "表示言語（ヘルプと人向けメッセージのみ）"),
    "request": ("JSON 请求文件", "JSON 請求檔案", "JSON request file", "JSON リクエストファイル"),
    "stdin": ("从标准输入读取 JSON 请求", "從標準輸入讀取 JSON 請求", "Read the JSON request from standard input", "標準入力から JSON リクエストを読み込む"),
    "commands": ("快捷命令：init、log、version、check-update", "捷徑命令：init、log、version、check-update", "Short commands: init, log, version, check-update", "ショートコマンド：init、log、version、check-update"),
    "root": ("项目根目录", "專案根目錄", "Project root directory", "プロジェクトのルートディレクトリ"),
    "preset": ("项目预设", "專案預設", "Project preset", "プロジェクトのプリセット"),
    "name": ("项目名称", "專案名稱", "Project name", "プロジェクト名"),
    "goal": ("初始目标", "初始目標", "Initial goal", "初期目標"),
    "hosts": ("宿主列表（逗号分隔）或 auto", "宿主清單（逗號分隔）或 auto", "Host list (comma-separated) or auto", "ホスト一覧（カンマ区切り）または auto"),
    "entry": ("根入口生成策略", "根入口產生策略", "Root entry policy", "ルート入口の生成方針"),
    "dry_run": ("只预览，不写文件", "僅預覽，不寫入檔案", "Preview without writing files", "ファイルを書き込まずにプレビュー"),
    "manifest": ("项目权威清单路径", "專案權威清單路徑", "Project workspace manifest path", "プロジェクトのワークスペースマニフェストのパス"),
    "channel": ("更新渠道", "更新管道", "Update channel", "更新チャンネル"),
    "work_path": ("相对于工作根的已有任务 JSON 路径", "相對於工作根的既有任務 JSON 路徑", "Existing work JSON path relative to the project root", "作業ルートからの既存タスク JSON 相対パス"),
    "summary": ("一行事件摘要", "一行事件摘要", "One-line event summary", "イベントの一行要約"),
    "kind": ("事件类型", "事件類型", "Event kind", "イベントの種類"),
    "intent": ("默认为目标任务记录的 ID", "預設為目標任務紀錄的 ID", "Defaults to the target work record ID", "既定値は対象作業レコードの ID"),
    "event": ("用于安全重试的稳定 ID", "用於安全重試的穩定 ID", "Stable ID for safe retries", "安全な再試行のための固定 ID"),
    "update": ("启明更新检查：", "啟明更新檢查：", "Qiming update check: ", "啓明の更新確認："),
    "official": ("官方版本：", "官方版本：", "Official version: ", "公式バージョン："),
    "package": ("工具包版本：", "工具套件版本：", "Package version: ", "パッケージバージョン："),
    "instance": ("项目实例版本：", "專案實例版本：", "Project instance version: ", "プロジェクトインスタンスのバージョン："),
    "no_instance": ("未选择实例", "未選擇實例", "No instance selected", "インスタンス未選択"),
    "setup": ("启明接入：", "啟明接入：", "Qiming setup: ", "啓明セットアップ："),
    "directory": ("项目目录：", "專案目錄：", "Project directory: ", "プロジェクトディレクトリ："),
    "root_files": ("根入口文件（将创建或检查保留）：", "根入口檔案（將建立或檢查保留）：", "Root entry files (create or verify/preserve): ", "ルート入口ファイル（作成または確認・保持）："),
    "none": ("无", "無", "None", "なし"),
    "preview": ("仅预览，未写入文件。下一步：去掉 --dry-run 执行接入。", "僅預覽，未寫入檔案。下一步：移除 --dry-run 執行接入。", "Preview only; no files written. Remove --dry-run to initialize.", "プレビューのみ。ファイルは未書き込みです。--dry-run を外して設定してください。"),
    "retained": ("已有实例已保留。", "既有實例已保留。", "Existing instance preserved.", "既存のインスタンスは保持されています。"),
    "created": ("已建立本项目的启明实例。", "已建立本專案的啟明實例。", "Created this project's Qiming instance.", "このプロジェクトの啓明インスタンスを作成しました。"),
    "binding": ("宿主绑定：", "宿主綁定：", "Host bindings: ", "ホストのバインド："),
    "next": ("下一步：读取 .qiming/START.md，接续当前任务。", "下一步：讀取 .qiming/START.md，接續目前任務。", "Next: read .qiming/START.md and resume the current task.", "次に .qiming/START.md を読み、現在の作業を再開してください。"),
    "handle": ("需要处理：", "需要處理：", "Needs attention: ", "要対応："),
    "retry": ("下一步：核对上方诊断；保留现有目录后重试。", "下一步：核對上方診斷；保留既有目錄後重試。", "Next: check the diagnostics above; preserve existing files before retrying.", "上の診断を確認し、既存ファイルを保持してから再試行してください。"),
}

def msg(key: str, lang: str) -> str:
    return _MESSAGES[key][LANGUAGES.index(lang)]

def cli_parser(key: str, lang: str, *, commands: bool = False) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=msg(key, lang),
                                     epilog=msg("commands", lang) if commands else None)
    parser.add_argument("--lang", choices=LANGUAGES, help=msg("lang", lang))
    return parser

def select_language(argv: list[str]) -> tuple[str, list[str]]:
    """A global flag may occur before or after a short command, until '--'."""
    env = os.environ.get("QIMING_LANG", "")
    lang = env if env in LANGUAGES else "zh-CN"
    result = []
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--":
            result.extend(argv[i:])
            break
        if arg == "--lang" or arg.startswith("--lang="):
            if arg == "--lang":
                i += 1
                value = argv[i] if i < len(argv) else ""
            else:
                value = arg.split("=", 1)[1]
            if value not in LANGUAGES:
                cli_parser("protocol", lang).error("--lang: choose zh-CN, zh-TW, en or ja")
            lang = value
        else:
            result.append(arg)
        i += 1
    return lang, result
