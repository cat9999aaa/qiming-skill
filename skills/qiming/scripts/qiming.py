#!/usr/bin/env python3
"""Read a Qiming JSON request and print exactly one JSON response."""

import json
from datetime import datetime, timezone
from pathlib import Path
import sys
import uuid

from qiming_core.protocol import dispatch, response, register
from qiming_core.discovery import discover, scope_check
from qiming_core.bootstrap import bootstrap
from qiming_core.scan import scan
from qiming_core.validate import validate
from qiming_core.plan import plan_changes
from qiming_core.transactions import apply_plan, reconcile
from qiming_core.index import reindex
from qiming_core.search import search
from qiming_core.materialize import materialize
from qiming_core.evolution import plan_profile_migration
from qiming_core.bundle import bundle
from qiming_core.restore import inspect_bundle, restore_preview, apply_restore, restore_record
from qiming_core.capabilities import capability_report
from qiming_core.host_binding import binding_preview, binding_status, ensure_project_entrypoints
from qiming_core.deletion import deletion_preview, apply_deletion
from qiming_core.retirement import record_redirect
from qiming_core.quick_log import log_event
from qiming_core.cli_locale import cli_parser, msg, select_language


EXIT_CODES = {"ok": 0, "ok_with_warnings": 0, "error": 2, "conflict": 3, "partial": 4}


def _inspect(request: dict[str, object]) -> dict[str, object]:
    args = request["args"]
    result = discover(Path(args["start_dir"]), Path(args["explicit_manifest"]) if args.get("explicit_manifest") else None, Path(args["boundary"]) if args.get("boundary") else None)
    return {"status": result["status"] if result["status"] != "none" else "ok", "result": result, "diagnostics": result["diagnostics"], "changed": []}


def _bootstrap(request: dict[str, object]) -> dict[str, object]:
    args = request["args"]
    return bootstrap(Path(args["root"]), Path(args["control_dir"]), args["manifest"], args["profile"], args["initialization_id"])


register("inspect", _inspect)
register("bootstrap", _bootstrap)


def _scan(request: dict[str, object]) -> dict[str, object]:
    args = request["args"]
    result = scan(Path(request["workspace_manifest"]), args.get("roots", []), args.get("relative_paths", []), args.get("budget", {}))
    return {"status": result["status"], "result": result, "diagnostics": [], "changed": []}


def _validate(request: dict[str, object]) -> dict[str, object]:
    args = request["args"]
    return validate(Path(request["workspace_manifest"]), args.get("targets", []), bool(args.get("include_references", False)))


register("scan", _scan)
register("validate", _validate)


def _plan(request: dict[str, object]) -> dict[str, object]:
    args = request["args"]
    return plan_changes(Path(request["workspace_manifest"]), args["changes"], args["intent_ref"], args["expected_profile_sha256"])


register("plan", _plan)


def _apply(request: dict[str, object]) -> dict[str, object]:
    args = request["args"]
    return apply_plan(Path(request["workspace_manifest"]), args["plan"])


def _reconcile(request: dict[str, object]) -> dict[str, object]:
    args = request["args"]
    return reconcile(Path(request["workspace_manifest"]), Path(args["journal_ref"]), args["mode"])


register("apply", _apply)
register("reconcile", _reconcile)


def _reindex(request: dict[str, object]) -> dict[str, object]:
    return reindex(Path(request["workspace_manifest"]), request["args"].get("collections", []))


def _search(request: dict[str, object]) -> dict[str, object]:
    return search(Path(request["workspace_manifest"]), request["args"])


register("reindex", _reindex)
register("search", _search)


def _materialize(request: dict[str, object]) -> dict[str, object]:
    args = request["args"]
    return materialize(Path(request["workspace_manifest"]), args.get("resource_plan", []), args.get("instance_manifest", {}), args["initialization_id"])


register("materialize", _materialize)


def _plan_migration(request: dict[str, object]) -> dict[str, object]:
    args = request["args"]
    return plan_profile_migration(Path(request["workspace_manifest"]), Path(args["new_profile_ref"]), args["affected_collections"], args["intent_ref"])


register("plan_migration", _plan_migration)


def _bundle(request: dict[str, object]) -> dict[str, object]:
    args = request["args"]
    return bundle(Path(request["workspace_manifest"]), args["selection"], Path(args["destination"]), bool(args.get("include_history", False)))


register("bundle", _bundle)


def _inspect_bundle(request: dict[str, object]) -> dict[str, object]:
    return inspect_bundle(Path(request["args"]["bundle_root"]))


def _restore_preview(request: dict[str, object]) -> dict[str, object]:
    args = request["args"]
    return restore_preview(Path(args["bundle_root"]), Path(args["target_root"]), args["root_bindings"])


def _restore(request: dict[str, object]) -> dict[str, object]:
    return apply_restore(request["args"]["preview"])


def _restore_record(request: dict[str, object]) -> dict[str, object]:
    args = request["args"]
    return {"status": "ok", "result": restore_record(args["result"], args.get("checks", [])), "diagnostics": [], "changed": []}


register("inspect_bundle", _inspect_bundle)
register("restore_preview", _restore_preview)
register("restore", _restore)
register("restore_record", _restore_record)


def _capability_report(request: dict[str, object]) -> dict[str, object]:
    args = request["args"]
    return {"status": "ok", "result": capability_report(args["observations"], args["host"], args["model"], args["observed_at"]), "diagnostics": [], "changed": []}


def _binding_preview(request: dict[str, object]) -> dict[str, object]:
    args = request["args"]
    result = binding_preview(Path(request["workspace_manifest"]), args["host"], Path(args["host_root"]))
    return {"status": result["status"] if result["status"] in {"ok", "partial", "conflict"} else "ok", "result": result, "diagnostics": result.get("diagnostics", []), "changed": []}


def _binding_status(request: dict[str, object]) -> dict[str, object]:
    result = binding_status(Path(request["workspace_manifest"]), request["args"]["host"])
    return {"status": "ok", "result": result, "diagnostics": [], "changed": []}


register("capability_report", _capability_report)
register("binding_preview", _binding_preview)
register("binding_status", _binding_status)


def _scope_check(request: dict[str, object]) -> dict[str, object]:
    result = scope_check(Path(request["workspace_manifest"]), Path(request["args"]["start_dir"]))
    return {"status": "ok", "result": result, "diagnostics": [], "changed": []}


def _refresh_context(request: dict[str, object]) -> dict[str, object]:
    return ensure_project_entrypoints(Path(request["workspace_manifest"]))


register("scope_check", _scope_check)
register("refresh_context", _refresh_context)

def _audit_constraints(request: dict[str, object]) -> dict[str, object]:
    from qiming_core.constraint_audit import audit_constraints
    args = request["args"]
    return audit_constraints(Path(request["workspace_manifest"]), args.get("rules"), args.get("as_of"))


register("audit_constraints", _audit_constraints)


def _deletion_preview(request: dict[str, object]) -> dict[str, object]:
    args = request["args"]
    return deletion_preview(Path(request["workspace_manifest"]), args["member_ref"], args["requested_scope"])


def _delete_member(request: dict[str, object]) -> dict[str, object]:
    args = request["args"]
    return apply_deletion(args["preview"], args["plan_id"])


def _record_redirect(request: dict[str, object]) -> dict[str, object]:
    args = request["args"]
    return record_redirect(Path(request["workspace_manifest"]), args["old_ref"], args["new_ref"])


register("deletion_preview", _deletion_preview)
register("delete_member", _delete_member)
register("record_redirect", _record_redirect)


def _log_event(request: dict[str, object]) -> dict[str, object]:
    args = request["args"]
    return log_event(Path(request["workspace_manifest"]), args["work_ref"], args["event"], args["intent_ref"], args.get("expected_sha256"))


register("log_event", _log_event)


from qiming_core.initialize import initialize
from qiming_core.host_binding import bind

def _init(request):
    args=request['args']
    return initialize(Path(args['root']),args.get('preset','general'),args.get('name'),args.get('goal'),args.get('hosts','auto'),bool(args.get('dry_run',False)),args.get('entry','all'))

register('init', _init)
register('bind', lambda request: bind(Path(request['workspace_manifest']),request['args']['host']))

from qiming_core.locks import lock_status, lock_break
from qiming_core.upgrade import upgrade_preview, upgrade
register('lock_status', lambda r: lock_status(Path(r['workspace_manifest'])))
register('lock_break', lambda r: lock_break(Path(r['workspace_manifest']),r['args']['run_id'],r['args']['expected_sha256']))
register('upgrade_preview', lambda r: upgrade_preview(Path(r['workspace_manifest']),Path(r['args']['seed_dir'])))
register('upgrade', lambda r: upgrade(Path(r['workspace_manifest']),r['args']['preview'],r['args']['plan_id']))

from qiming_core.updates import version_info, check_updates
register('version', lambda r: version_info(Path(r['workspace_manifest']) if r.get('workspace_manifest') else None))
register('check_update', lambda r: check_updates(Path(r['workspace_manifest']) if r.get('workspace_manifest') else None,r['args'].get('channel')))


def _short_version(argv, check=False, lang="zh-CN"):
    parser=cli_parser("version_cmd", lang)
    parser.add_argument('--workspace-manifest',type=Path,help=msg('manifest',lang))
    if check:
        parser.add_argument('--channel',choices=['stable','preview'],help=msg('channel',lang))
    options=parser.parse_args(argv)
    manifest=options.workspace_manifest
    if manifest is None:
        observed=discover(Path.cwd())
        if observed['status']=='conflict':
            output=response('version','conflict',None,observed['diagnostics'],[],None)
            print(json.dumps(output,ensure_ascii=False))
            return EXIT_CODES['conflict']
        if observed.get('manifest_path'):
            manifest=Path(observed['manifest_path'])
    request={'protocol':'qiming.tool/1','request_id':'check-update' if check else 'version','op':'check_update' if check else 'version','args':{'channel':options.channel} if check else {}}
    if manifest is not None:
        request['workspace_manifest']=str(manifest)
    output=dispatch(request)
    print(json.dumps(output,ensure_ascii=False))
    info=output.get('result') or {}
    if check:
        print(msg('update',lang)+str(info.get('comparison','unknown')),file=sys.stderr)
        if info.get('latest'):
            print(msg('official',lang)+info['latest']['version']+' · '+info['channel'],file=sys.stderr)
        for diagnostic in output.get('diagnostics',[]):
            print(diagnostic.get('message',''),file=sys.stderr)
    else:
        print(msg('package',lang)+str(info.get('package',{}).get('version','unknown')),file=sys.stderr)
        print(msg('instance',lang)+str((info.get('installed') or {}).get('version',msg('no_instance',lang))),file=sys.stderr)
    return EXIT_CODES[output['status']]


def _short_init(argv, lang='zh-CN'):
    parser=cli_parser('init_cmd',lang)
    parser.add_argument('--root',type=Path,default=Path.cwd(),help=msg('root',lang))
    parser.add_argument('--preset',choices=['general','dev','writing'],default='general',help=msg('preset',lang))
    parser.add_argument('--name',help=msg('name',lang))
    parser.add_argument('--goal',help=msg('goal',lang))
    parser.add_argument('--hosts',default='auto',help=msg('hosts',lang))
    parser.add_argument('--entry',choices=['all','agents','none'],default='all',help=msg('entry',lang))
    parser.add_argument('--dry-run',action='store_true',help=msg('dry_run',lang))
    args=vars(parser.parse_args(argv)); args.pop('lang',None); args['root']=str(args['root'])
    result=dispatch({'protocol':'qiming.tool/1','request_id':'init','op':'init','args':args})
    print(json.dumps(result,ensure_ascii=False))
    info=result.get('result') or {}
    print(msg('setup',lang)+result['status'],file=sys.stderr)
    print(msg('directory',lang)+str(Path(args['root']).resolve()),file=sys.stderr)
    if info.get('dry_run'):
        print(msg('root_files',lang)+(', '.join(info.get('root_entry_files',[])) or msg('none',lang)),file=sys.stderr)
        print(msg('preview',lang),file=sys.stderr)
    elif result['status'] in {'ok','ok_with_warnings'}:
        print(msg('retained',lang) if info.get('already_initialized') else msg('created',lang),file=sys.stderr)
        print(msg('binding',lang)+', '.join(row['host'] for row in info.get('bound_hosts',[])),file=sys.stderr)
        print(msg('next',lang),file=sys.stderr)
    else:
        for diagnostic in result.get('diagnostics',[]):
            print(msg('handle',lang)+diagnostic.get('message',''),file=sys.stderr)
        print(msg('retry',lang),file=sys.stderr)
    return EXIT_CODES[result['status']]


def _short_log(argv: list[str], lang="zh-CN") -> int:
    parser = cli_parser("log_cmd",lang)
    parser.add_argument("work_path", help=msg("work_path",lang))
    parser.add_argument("summary", help=msg("summary",lang))
    parser.add_argument("--workspace-manifest", type=Path, required=True, help=msg("manifest",lang))
    parser.add_argument("--kind", choices=("observation", "decision", "action", "handoff"), default="observation", help=msg("kind",lang))
    parser.add_argument("--intent-ref", default=None, help=msg("intent",lang))
    parser.add_argument("--event-id", default=None, help=msg("event",lang))
    options = parser.parse_args(argv)
    event = {"id": options.event_id or f"evt-{uuid.uuid4()}", "kind": options.kind,
             "summary": options.summary, "observed_at": datetime.now(timezone.utc).isoformat()}
    try:
        manifest = json.loads(options.workspace_manifest.read_text(encoding="utf-8"))
        profile = json.loads((options.workspace_manifest.parent / manifest["profile"]).read_text(encoding="utf-8"))
        work_root = profile["collections"]["work"]["root"]
        output = log_event(options.workspace_manifest,
                           {"kind": "file", "root": work_root, "path": options.work_path},
                           event, options.intent_ref)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        output = {"status": "error", "result": None, "diagnostics": [
            {"code": "INVALID_INPUT", "message": str(exc), "locator": None, "retryable": False, "details": {}}], "changed": []}
    sys.stdout.write(json.dumps(response("log", output["status"], output.get("result"),
                                         output.get("diagnostics", []), output.get("changed", []),
                                         output.get("run_id")), ensure_ascii=False, separators=(",", ":")) + "\n")
    return EXIT_CODES[output["status"]]


def main() -> int:
    lang, argv = select_language(sys.argv[1:])
    if argv[:1] == ['version']:
        return _short_version(argv[1:],lang=lang)
    if argv[:1] == ['check-update']:
        return _short_version(argv[1:],check=True,lang=lang)
    if argv[:1] == ["init"]:
        return _short_init(argv[1:],lang)
    if argv[:1] == ["log"]:
        return _short_log(argv[1:],lang)
    parser = cli_parser("protocol",lang,commands=True)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--request", type=Path, help=msg("request",lang))
    source.add_argument("--stdin", action="store_true", help=msg("stdin",lang))
    options = parser.parse_args(argv)
    try:
        raw = sys.stdin.read() if options.stdin else options.request.read_text(encoding="utf-8")
        request = json.loads(raw)
        if not isinstance(request, dict):
            raise ValueError("Request must be an object")
        output = dispatch(request)
    except (OSError, ValueError, json.JSONDecodeError):
        output = response("", "error", None, [{"code": "INVALID_INPUT", "message": "Unable to read a valid JSON request", "locator": None, "retryable": False, "details": {}}], [], None)
    sys.stdout.write(json.dumps(output, ensure_ascii=False, separators=(",", ":")) + "\n")
    return EXIT_CODES[output["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
