"""Route the public CLI to the optional engines shipped alongside this entry."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys

from .protocol import dispatch, response

READ_ENGINE = 'qiming-scope'
WRITE_ENGINE = 'qiming-write'
ENGINE_RESOURCES = tuple(f'scripts/native-bin/{name}' for name in (READ_ENGINE, WRITE_ENGINE))
_READ = {'scope_check', 'search', 'handoff_summary'}
_WRITE = {'log_event', 'handoff_save', 'reconcile'}
_EXIT = {'ok': 0, 'ok_with_warnings': 0, 'error': 2, 'conflict': 3, 'partial': 4}


def is_engine_resource(path):
    return '/'.join(path.parts[-3:]) in ENGINE_RESOURCES


def _problem(request_id, code, message, *, status='error', hint):
    diag = {'code': code, 'message': message, 'locator': None, 'retryable': False,
            'details': {}, 'hint': hint}
    return response(request_id, status, None, [diag], [], None)


def _binary(name):
    directory = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), 'native-bin')
    path = os.path.join(directory, name)
    if (sys.platform != 'linux' or os.path.islink(directory) or os.path.islink(path)
            or not os.path.isfile(path) or not os.access(path, os.X_OK)):
        return None
    return path


def _python_compatible(op, request):
    if op == 'scope_check':
        return True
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


def _valid_reply(reply, request_id, returncode):
    return (isinstance(reply, dict) and reply.get('protocol') == 'qiming.tool/1'
            and reply.get('request_id') == request_id and isinstance(reply.get('status'), str)
            and _EXIT.get(reply['status']) == returncode and 'result' in reply and 'run_id' in reply
            and isinstance(reply.get('changed'), list) and isinstance(reply.get('diagnostics'), list)
            and all(isinstance(d, dict) for d in reply['diagnostics']))


def route(request, raw, isolated_root=None, *, python_dispatch=dispatch):
    """Reuse Python only for equivalent reads or pre-existing non-isolated operations."""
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

    fallback = op in {'search', 'scope_check'} and not writing
    binary = _binary(name)
    unavailable = f'The installed {name} engine is unavailable on this platform'
    if binary is not None:
        try:
            completed = subprocess.run([str(binary), *flags], input=raw.encode('utf-8'),
                                       stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=False)
        except (OSError, UnicodeError):
            pass  # exec failed before the native engine could run
        else:
            try:
                reply = json.loads(completed.stdout)
            except (ValueError, UnicodeError):
                reply = None
            if _valid_reply(reply, request_id, completed.returncode):
                unsupported = any(d.get('code') in {'UNSUPPORTED_INPUT', 'UNSUPPORTED_OPERATION'}
                                  for d in reply['diagnostics'])
                # Older interpreters have different error strings and ISO date parsing.
                # A successful page without review dates does not depend on either.
                if op == 'search' and sys.version_info.minor < 14 and (
                        reply['status'] != 'ok' or not isinstance(reply['result'], dict)
                        or not isinstance(reply['result'].get('items'), list)
                        or any(not isinstance(item, dict) or item.get('review_status') != 'not-scheduled'
                               for item in reply['result']['items'])):
                    return python_dispatch(request)
                if fallback and unsupported:
                    return python_dispatch(request)
                return reply
            if writing:
                return _problem(request_id, 'RECOVERY_REQUIRED',
                                'The isolated writer ended without a valid response', status='partial',
                                hint='Inspect the marked fixture journal before retrying the write.')
            unavailable = f'{name} did not return a valid qiming.tool/1 response'
    if fallback:
        return python_dispatch(request)
    return _problem(request_id, 'CAPABILITY_MISSING', unavailable,
                    hint=f'Build or install the {name} binary for this Qiming package.')
