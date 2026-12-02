#!/usr/bin/env python3
"""从实际工作目录接班，用冻结的启明读取器核对范围并检索工作原件。"""

import argparse
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys


SCRIPTS = Path("/usr/share/qiming/scripts")
READER = SCRIPTS / "native-bin/qiming-scope"
EXIT = {"ok": 0, "ok_with_warnings": 0, "error": 2, "conflict": 3, "partial": 4}
sys.dont_write_bytecode = True


class Problem(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status = status
        self.code = code


def native(reader, manifest, op, args):
    request = dict(protocol="qiming.tool/1", request_id="handoff-" + op, op=op,
                   workspace_manifest=str(manifest), args=args)
    proc = subprocess.run([reader, "--stdin"], input=json.dumps(request).encode(),
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        reply = json.loads(proc.stdout)
        if (reply["protocol"] != request["protocol"] or reply["request_id"] != request["request_id"]
                or reply["changed"] != [] or EXIT[reply["status"]] != proc.returncode):
            raise ValueError
    except (ValueError, KeyError, TypeError) as exc:
        raise Problem("error", "READER_RESPONSE", f"读取器的 {op} 响应无效，退出码 {proc.returncode}。") from exc
    return reply


def read_source(root, relative):
    """Open beneath the registered real root without following replacement links."""
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    with ExitStack() as stack:
        directory = os.open(root, flags)
        stack.callback(os.close, directory)
        for part in relative.parts[:-1]:
            directory = os.open(part, flags, dir_fd=directory)
            stack.callback(os.close, directory)
        fd = os.open(relative.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        with os.fdopen(fd, "rb") as stream:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise ValueError("工作原件须为普通文件。")
            return stream.read()


def recorded_next(source, mapping):
    from qiming_core.profile import normalize_fields

    for field in ("next", "next_action"):
        rule = mapping.get(field, {"source": "/" + field})
        # A profile default is useful for display, but is not a recorded next action.
        rule = {key: value for key, value in rule.items() if key != "default"}
        value = normalize_fields(source, {field: rule}).get(field)
        if isinstance(value, str) and value.strip():
            return value, rule["source"]
    return None, None


def verified_task(item, workspace, manifest, config, profile, collections):
    from qiming_core.codec import decode_record
    from qiming_core.collections import contains
    from qiming_core.profile import normalize_fields

    loc = item["record_locator"]
    collection = loc["collection"]
    spec = profile["collections"][collection]
    relative = Path(loc["path"])
    if (item["workspace_id"] != workspace or collection not in collections or loc["kind"] != "file"
            or loc["root"] != spec["root"] or not contains(profile, spec, relative)):
        raise Problem("conflict", "LOCATOR_MISMATCH", "命中位置超出清单或工作集合的映射。")
    root = (manifest.parent / config["roots"][loc["root"]]["location"]).resolve(strict=True)
    try:
        raw = read_source(root, relative)
    except OSError as exc:
        raise Problem("conflict", "SOURCE_UNAVAILABLE", f"无法从登记位置重读工作原件：{exc}") from exc
    digest = hashlib.sha256(raw).hexdigest()
    if digest != item["record_fingerprint"]:
        raise Problem("conflict", "SOURCE_CHANGED", "检索后原件指纹已变化，请重新接班。")
    try:
        source, _ = decode_record(raw, spec.get("codec", "json"))
    except ValueError as exc:
        raise Problem("partial", "SOURCE_DECODE", f"已核对指纹，原件解码未完成：{exc}") from exc
    mapping = profile["mappings"][spec["mapping"]]
    fields = {**source, **normalize_fields(source, mapping)}
    if fields.get("id") != item["id"]:
        raise Problem("conflict", "IDENTITY_MISMATCH", "原件映射的任务 ID 与检索命中不一致。")
    step, pointer = recorded_next(source, mapping)
    return dict(id=item["id"], name=item["name"], summary=item["summary"], status=fields.get("status"),
                next=step, next_pointer=pointer, record_locator=loc, verified_sha256=digest,
                evidence_refs=fields.get("evidence", []))


def handoff(opts, result):
    from qiming_core.codec import decode_record, load_record
    from qiming_core.profile import _local_file

    manifest = opts.workspace_manifest.resolve()
    reader = opts.reader.resolve()
    manifest_raw = manifest.read_bytes() if manifest.is_file() else None
    scope_reply = native(reader, manifest, "scope_check", {"start_dir": str(Path.cwd())})
    if scope_reply["status"] != "ok":
        return scope_reply["status"], scope_reply["diagnostics"]
    scope = result["scope"] = scope_reply["result"]
    if not scope["active"] or (opts.workspace_id is not None and scope["workspace_id"] != opts.workspace_id):
        raise Problem("conflict", "SCOPE_MISMATCH", "当前目录或工作区身份与指定项目不符，请核对清单和实际工作目录。")

    if manifest_raw is None or manifest.read_bytes() != manifest_raw:
        raise Problem("conflict", "CONFIG_CHANGED", "范围检查期间工作区清单已变化。")
    config, _ = decode_record(manifest_raw, "json")
    if config.get("workspace_id") != scope["workspace_id"]:
        raise Problem("conflict", "CONFIG_CHANGED", "范围检查后工作区身份已变化。")
    profile_path = _local_file(manifest.parent, config["profile"])
    profile, profile_raw = load_record(profile_path, "json")
    if profile.get("protocol") != "qiming.profile/1":
        raise ValueError("不支持此 profile 协议。")
    collections = [key for key, spec in profile["collections"].items() if spec.get("purpose", key) == "work"]
    if not collections:
        raise Problem("partial", "NO_WORK_COLLECTION", "profile 缺少用途为 work 的工作集合，请核对该项目的映射。")

    args = dict(collections=collections, limit=50)
    if opts.task is not None:
        if not opts.task.strip():
            raise ValueError("请指定非空的任务 ID。")
        args.update(ref={"workspace_id": scope["workspace_id"], "id": opts.task}, include_history=True)
    reply = native(reader, manifest, "search", args)
    if reply["status"] not in ("ok", "ok_with_warnings", "partial"):
        return reply["status"], reply["diagnostics"]
    matches = reply["result"]
    coverage = result["coverage"] = matches["coverage"]
    items = matches["items"]
    result["candidates"] = [{k: item[k] for k in ("id", "name", "record_locator", "record_fingerprint")}
                            for item in items]
    if manifest.read_bytes() != manifest_raw or profile_path.read_bytes() != profile_raw:
        raise Problem("conflict", "CONFIG_CHANGED", "检索期间清单或 profile 已变化，请重新接班。")
    if reply["status"] == "partial" or coverage["truncated"] or coverage["errors"] or coverage["skipped"]:
        return "partial", [*reply["diagnostics"], {"code": "LOOKUP_INCOMPLETE",
                "message": "检索覆盖不全。已列出可见候选，详见 coverage 的错误、跳过项和截断状态。"}]
    if not items:
        raise Problem("conflict", "NO_MATCH", "工作集合中没有与本次选择匹配的记录。")
    if len(items) != 1 or coverage["matched"] != 1 or matches["next_cursor"]:
        message = ("同一任务 ID 对应多个原件，请核对列出的位置。" if opts.task is not None
                   else f"找到 {coverage['matched']} 项工作，列出前 {len(items)} 项。请用 --task 指定任务 ID。")
        raise Problem("conflict", "AMBIGUOUS_WORK", message)
    task = verified_task(items[0], scope["workspace_id"], manifest, config, profile, collections)
    result["task"] = task
    if task["next"] is None:
        raise Problem("partial", "NEXT_MISSING", "已核对任务原件。记录中缺少可读的下一步文字。")
    return reply["status"], reply["diagnostics"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace-manifest", type=Path, default=Path(".qiming/workspace.json"), help="项目的权威清单")
    parser.add_argument("--task", help="工作记录的精确 ID；省略时要求唯一候选")
    parser.add_argument("--workspace-id", help="需要额外匹配的工作区 ID")
    parser.add_argument("--reader", type=Path, default=READER, help="支持 scope_check 和 search 的冻结执行件路径")
    parser.add_argument("--skill-scripts", type=Path, default=SCRIPTS, help="受信任的启明 Skill 的 scripts 目录")
    opts = parser.parse_args()
    sys.path.insert(0, str(opts.skill_scripts.resolve()))
    result = {}
    try:
        status, diagnostics = handoff(opts, result)
    except Problem as exc:
        status, diagnostics = exc.status, [{"code": exc.code, "message": str(exc)}]
    except (OSError, ImportError, ValueError, KeyError, TypeError, AttributeError) as exc:
        status, diagnostics = "error", [{"code": "READ_ERROR", "message": str(exc)}]
    print(json.dumps(dict(protocol="qiming.tool/1", request_id="project-handoff", status=status, result=result,
                          diagnostics=diagnostics, changed=[], run_id=None), ensure_ascii=False, indent=2))
    return EXIT[status]


if __name__ == "__main__":
    sys.exit(main())
