"""Localized human presentation must not alter the existing JSON protocol."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "skills/qiming/scripts/qiming.py"

LANGS = {
    "zh-CN": ("启明本地工具协议", "启明接入", "仅预览", "工具包版本", "追加启明工作事件"),
    "zh-TW": ("啟明本機工具協定", "啟明接入", "僅預覽", "工具套件版本", "附加啟明工作事件"),
    "en": ("Qiming local tool protocol", "Qiming setup", "Preview only", "Package version", "Append a Qiming work event"),
    "ja": ("啓明ローカルツールプロトコル", "啓明セットアップ", "プレビューのみ", "パッケージバージョン", "啓明の作業イベントを追加"),
}

def invoke(*args, env_lang=None, cwd=None, stdin=None):
    env = os.environ.copy()
    env.pop("QIMING_LANG", None)
    if env_lang is not None:
        env["QIMING_LANG"] = env_lang
    return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=cwd, env=env,
                          input=stdin, encoding="utf-8", capture_output=True, timeout=30)

@pytest.mark.parametrize("lang,messages", LANGS.items())
def test_localized_help_and_real_preview(tmp_path, lang, messages):
    title, setup, preview, version, log = messages
    p = invoke("--lang",lang,"--help",cwd=tmp_path)
    assert p.returncode == 0 and title in p.stdout
    p = invoke("log","--help",env_lang=lang,cwd=tmp_path)
    assert p.returncode == 0 and log in p.stdout
    p = invoke("init","--lang="+lang,"--root",str(tmp_path),"--dry-run",cwd=tmp_path)
    assert p.returncode == 0 and setup in p.stderr and preview in p.stderr
    assert json.loads(p.stdout)["status"] == "ok"
    assert not (tmp_path/".qiming").exists()
    p = invoke("version",env_lang=lang,cwd=tmp_path)
    assert p.returncode == 0 and version in p.stderr
    assert json.loads(p.stdout)["status"] == "ok"

def test_default_env_and_explicit_override(tmp_path):
    assert LANGS["zh-CN"][0] in invoke("--help",cwd=tmp_path).stdout
    assert LANGS["en"][0] in invoke("--help",env_lang="en",cwd=tmp_path).stdout
    assert LANGS["ja"][0] in invoke("--lang","ja","--help",env_lang="en",cwd=tmp_path).stdout

def test_json_protocol_is_not_translated(tmp_path):
    raw=json.dumps({"protocol":"qiming.tool/1","request_id":"same","op":"version","args":{}})
    results=[]
    for lang in LANGS:
        p=invoke("--lang",lang,"--stdin",cwd=tmp_path,stdin=raw)
        assert p.returncode==0 and p.stderr==""
        result=json.loads(p.stdout)
        results.append({k:result[k] for k in ("status","result","diagnostics","changed")})
    assert all(r==results[0] for r in results)

@pytest.mark.parametrize("lang", LANGS)
def test_installed_instance_and_log_keep_user_text(tmp_path, lang):
    p=invoke("init","--root",str(tmp_path),"--entry","none","--goal","真实目标 / 実際の目標","--lang",lang,cwd=tmp_path)
    assert p.returncode == 0 and json.loads(p.stdout)["status"] == "ok"
    instance=tmp_path/".qiming/qiming-user/scripts/qiming.py"
    assert (instance.parent/"qiming_core/cli_locale.py").is_file()
    env=os.environ.copy()
    env["QIMING_LANG"]=lang
    pv=subprocess.run([sys.executable,str(instance),"version"],cwd=tmp_path,env=env,encoding="utf-8",capture_output=True,timeout=30)
    assert pv.returncode==0 and LANGS[lang][3] in pv.stderr
    event="保留原文 / 日本語 / English"
    p=invoke("log",".qiming/work/w-0001.json",event,"--workspace-manifest",str(tmp_path/".qiming/workspace.json"),"--event-id","localized-event","--lang",lang,cwd=tmp_path)
    assert p.returncode==0 and json.loads(p.stdout)["status"]=="ok"
    work=json.loads((tmp_path/".qiming/work/w-0001.json").read_text(encoding="utf-8"))
    assert work["events"][0]["summary"]==event and work["summary"]=="真实目标 / 実際の目標"

def test_invalid_explicit_language_rejected_without_writes(tmp_path):
    p=invoke("init","--root",str(tmp_path),"--lang","xx",cwd=tmp_path)
    assert p.returncode==2 and "--lang" in p.stderr
    assert not (tmp_path/".qiming").exists()
