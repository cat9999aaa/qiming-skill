"""Route the public CLI to the optional engines shipped alongside this entry."""
from __future__ import annotations

import os
import re
import sys


from qiming_transport import READ_ENGINE, WRITE_ENGINE, invoke, scope_reply, unsupported
ENGINE_RESOURCES = tuple(f'scripts/native-bin/{name}' for name in (READ_ENGINE, WRITE_ENGINE))
_READ = {'scope_check', 'search', 'handoff_summary'}
_WRITE = {'log_event', 'handoff_save', 'reconcile'}


def is_engine_resource(path):
    return '/'.join(path.parts[-3:]) in ENGINE_RESOURCES


def _problem(request_id, code, message, *, status='error', hint):
    from .protocol import response
    diag = {'code': code, 'message': message, 'locator': None, 'retryable': False,
            'details': {}, 'hint': hint}
    return response(request_id, status, None, [diag], [], None)


def _python_compatible(op, request):
    if sys.implementation.name != 'cpython' or not (11 <= sys.version_info.minor <= 14
                                                   and sys.version_info.major == 3):
        return False
    if sys.version_info.minor < 14:
        # 3.11–3.13 use Unicode 14.0–15.1. None of their case-fold changes
        # through Unicode 16 produces ASCII or a basic Han ideograph.
        query = request['args'].get('query', '')
        if not isinstance(query, str) or not all(c.isascii() or '\u4e00' <= c <= '\u9fff' for c in query):
            return False
    from importlib.util import find_spec
    if find_spec('yaml') is not None:
        return True
    # Optional PyYAML may be absent. A JSON-only search still has native parity.
    from pathlib import Path
    from .profile import load_profile
    try:
        profile = load_profile(Path(request['workspace_manifest']))
        collections = profile['collections']
        selected = request['args'].get('collections') or collections
        return all(collections[key].get('codec', 'json') == 'json' for key in selected)
    except (KeyError, TypeError, ValueError, OSError):
        return False


def route(request, raw, isolated_root=None, *, python_dispatch=None):
    """Reuse Python only for equivalent reads or pre-existing non-isolated operations."""
    if python_dispatch is None:
        from .protocol import dispatch as python_dispatch
    op = request.get('op')
    args = request.get('args')
    request_id = request.get('request_id') if isinstance(request.get('request_id'), str) else ''
    if request.get('protocol') != 'qiming.tool/1' or not isinstance(args, dict) or not isinstance(op, str):
        return python_dispatch(request)
    writing = isolated_root is not None
    if writing:
        if op not in _WRITE:
            return _problem(request_id, 'INVALID_INPUT', 'Unsupported isolated operation',
                            hint='Use log_event, handoff_save or reconcile with --isolated-root.')
        name = WRITE_ENGINE
        flags = ['--isolated-root', str(isolated_root), '--stdin']
    elif op == 'scope_check':
        reply = scope_reply(request, raw)
        return python_dispatch(request) if reply is None else reply
    elif op in _READ:
        if op != 'handoff_summary' and not _python_compatible(op, request):
            return python_dispatch(request)
        name = READ_ENGINE
        flags = ['--stdin']
    else:
        # A native journal and a Python journal have distinct recovery protocols.
        journal = args.get('journal_ref')
        native_journal = isinstance(journal, str) and re.fullmatch(
            r'qiming-write-[a-f0-9]{64}-[a-f0-9]{64}\.json', os.path.basename(journal))
        native_reconcile = op == 'reconcile' and (native_journal or ('event_id' in args and journal is None))
        if op == 'handoff_save' or native_reconcile or (op in _WRITE and
                any('isolated_root' in item for item in (request, args))):
            return _problem(request_id, 'INVALID_INPUT', 'An isolated write requires --isolated-root',
                            hint='Run from the marked fixture and pass its absolute path on the command line.')
        return python_dispatch(request)

    reply, ran = invoke(name, flags, raw, request_id)
    if reply is not None:
        if op == 'search':
            # Older interpreters have different error strings and ISO date parsing.
            if unsupported(reply) or (sys.version_info.minor < 14 and (
                    reply['status'] != 'ok' or not isinstance(reply['result'], dict)
                    or not isinstance(reply['result'].get('items'), list)
                    or any(not isinstance(item, dict) or item.get('review_status') != 'not-scheduled'
                           for item in reply['result']['items']))):
                return python_dispatch(request)
        return reply
    if op == 'search':
        return python_dispatch(request)
    if writing and ran:
        return _problem(request_id, 'RECOVERY_REQUIRED', 'The isolated writer ended without a valid response',
                        status='partial', hint='Inspect the marked fixture journal before retrying the write.')
    unavailable = (f'{name} did not return a valid qiming.tool/1 response' if ran else
                   f'The installed {name} engine is unavailable on this platform')
    return _problem(request_id, 'CAPABILITY_MISSING', unavailable,
                    hint=f'Build or install the {name} binary for this Qiming package.')
