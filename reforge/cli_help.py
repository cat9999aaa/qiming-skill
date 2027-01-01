"""Localized human help; arguments and machine-readable results stay stable."""
import argparse
import os
import sys

LANGUAGES = ("zh-CN", "zh-TW", "en", "ja")
# All four languages have the same interface and semantics.
MESSAGES = {
    "audit": ("离线统计已分类的流程事件。","離線統計已分類的流程事件。","Analyze classified workflow events offline.","分類済みの作業イベントをオフラインで集計します。"),
    "events": ("事件文件路径","事件檔案路徑","Event file path","イベントファイルのパス"),
    "route": ("仅对重复且无进展的推理错误建议切换已配置模型。","僅對重複且無進展的推理錯誤建議切換已配置模型。","Suggest an existing model only for repeated no-progress reasoning errors.","進捗のない推論エラーが繰り返された場合のみ、既存モデルへの切り替えを提案します。"),
    "models": ("已配置的候选模型","已配置的候選模型","Already-configured models","設定済みのモデル"),
    "threshold": ("连续失败次数阈值","連續失敗次數閾值","Consecutive failure threshold","連続失敗のしきい値"),
    "rsi": ("外置学习循环：用独立裁判比较策略，不自动发布。","外置學習迴圈：用獨立裁判比較策略，不自動發布。","External learning loop: compare strategies with an independent judge; do not publish automatically.","外部学習ループ：独立した評価器で戦略を比較し、自動公開はしません。"),
    "spec": ("评测配置文件路径","評測設定檔路徑","Evaluation specification path","評価設定ファイルのパス"),
    "orca": ("Orca 原生 CLI 的轻量封装，不新增权限机制。","Orca 原生 CLI 的輕量封裝，不新增權限機制。","Thin wrapper around Orca CLI; no new permission mechanism.","Orca CLI の軽量ラッパー。新しい権限機構は追加しません。"),
    "binary": ("Orca 可执行文件；Linux 独立终端可用 orca-ide","Orca 執行檔；Linux 獨立終端可用 orca-ide","Orca executable; use orca-ide in a standalone Linux terminal","Orca 実行ファイル。Linux の独立端末では orca-ide を使用"),
    "profile": ("设置指定 Bot 的执行模式","設定指定 Bot 的執行模式","Set the execution mode for one named bot","指定した Bot の実行モードを設定"),
    "send": ("向指定聊天发送一条已获授权的消息","向指定聊天傳送一則已獲授權的訊息","Submit one authorized message to a chat","指定チャットへ承認済みメッセージを1件送信"),
    "wait": ("等待原请求编号对应的结果","等待原請求編號對應的結果","Wait for the original returned request ID","元のリクエスト ID の結果を待機"),
    "bot": ("Bot 名称","Bot 名稱","Bot name","Bot 名"),
    "mode": ("执行模式","執行模式","Execution mode","実行モード"),
    "environment": ("目标环境编号","目標環境編號","Target environment ID","対象環境 ID"),
    "session": ("聊天会话编号","聊天工作階段編號","Chat session ID","チャットセッション ID"),
    "text": ("要发送的内容","要傳送的內容","Message text","送信内容"),
    "request": ("原请求编号","原請求編號","Original request ID","元のリクエスト ID"),
    "timeout": ("等待上限（1–600 秒）","等待上限（1–600 秒）","Maximum wait (1–600 seconds)","待機上限（1〜600秒）"),
    "help": ("显示帮助并退出","顯示說明並結束","Show this help message and exit","ヘルプを表示して終了"),
    "lang": ("帮助语言（默认简中）","說明語言（預設簡中）","Help language (default Simplified Chinese)","ヘルプの言語（既定は簡体字中国語）"),
    "options": ("选项","選項","options","オプション"),
    "positionals": ("位置参数","位置參數","positional arguments","位置引数"),
}

def select(argv=None):
    """Read the global --lang option preceding command arguments, or shared environment."""
    args = list(sys.argv[1:] if argv is None else argv)
    probe = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    probe.add_argument("--lang", choices=LANGUAGES)
    # No argument reordering: global option must be first if present. Subcommand
    # data such as a message containing '--lang' remains unchanged.
    explicit = None
    if args and (args[0] == "--lang" or args[0].startswith("--lang=")):
        n = 2 if args[0] == "--lang" else 1
        explicit = probe.parse_args(args[:n]).lang
        args = args[n:]
    lang = explicit or os.getenv("QIMING_LANG") or LANGUAGES[0]
    if lang not in LANGUAGES:
        probe.error("QIMING_LANG must be one of " + ", ".join(LANGUAGES))
    return args, lambda key: MESSAGES[key][LANGUAGES.index(lang)]

def parser(t, key, **kwargs):
    p = argparse.ArgumentParser(description=t(key), add_help=False,
                               epilog="--lang {zh-CN,zh-TW,en,ja} · " + t("lang"), **kwargs)
    p.add_argument("-h", "--help", action="help", help=t("help"))
    p._optionals.title = t("options")
    p._positionals.title = t("positionals")
    return p
