"""Launch the bundled tools and validate their public protocol replies."""
import json
import os
import sys

READ_ENGINE = 'qiming-scope'
WRITE_ENGINE = 'qiming-write'
EXIT_CODES = {'ok': 0, 'ok_with_warnings': 0, 'error': 2, 'conflict': 3, 'partial': 4}


def _binary(name):
    directory = os.path.join(os.path.dirname(os.path.realpath(__file__)), 'native-bin')
    path = os.path.join(directory, name)
    if (sys.platform != 'linux' or os.path.islink(directory) or os.path.islink(path)
            or not os.path.isfile(path) or not os.access(path, os.X_OK)):
        return None
    return path


def _valid_reply(reply, request_id, returncode):
    return (isinstance(reply, dict) and reply.get('protocol') == 'qiming.tool/1'
            and reply.get('request_id') == request_id and isinstance(reply.get('status'), str)
            and EXIT_CODES.get(reply['status']) == returncode and 'result' in reply and 'run_id' in reply
            and isinstance(reply.get('changed'), list) and isinstance(reply.get('diagnostics'), list)
            and all(isinstance(d, dict) for d in reply['diagnostics']))


def _run_engine(binary, flags, payload, scope):
    # A small scope request fits in one POSIX pipe write before spawn. Large
    # requests and all other operations keep subprocess's duplex transport.
    if scope and len(payload) <= 512 and hasattr(os, 'POSIX_SPAWN_CLOSEFROM'):
        read_input, write_input = os.pipe()
        try:
            with os.fdopen(write_input, 'wb') as stream:
                stream.write(payload)
            read_output, write_output = os.pipe()
            with os.fdopen(read_output, 'rb') as output:
                try:
                    actions = [(os.POSIX_SPAWN_DUP2, read_input, 0),
                               (os.POSIX_SPAWN_DUP2, write_output, 1),
                               (os.POSIX_SPAWN_OPEN, 2, os.devnull, os.O_WRONLY, 0),
                               (os.POSIX_SPAWN_CLOSEFROM, 3)]
                    import _signal
                    restored = tuple(getattr(_signal, s) for s in ('SIGPIPE', 'SIGXFZ', 'SIGXFSZ')
                                     if hasattr(_signal, s))
                    pid = os.posix_spawn(binary, [binary, *flags], os.environ,
                                         file_actions=actions, setsigdef=restored)
                finally:
                    os.close(write_output)
                try:
                    data = output.read()
                except BaseException:
                    try:
                        os.kill(pid, _signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    raise
                finally:
                    _, status = os.waitpid(pid, 0)
                return os.waitstatus_to_exitcode(status), data
        finally:
            os.close(read_input)
    import subprocess
    completed = subprocess.run([binary, *flags], input=payload, stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL, check=False)
    return completed.returncode, completed.stdout


def invoke(name, flags, raw, request_id, scope=False):
    """Return (validated reply, process ran). A write with a lost reply needs recovery."""
    binary = _binary(name)
    if binary is None:
        return None, False
    try:
        code, data = _run_engine(binary, flags, raw.encode('utf-8'), scope)
    except (OSError, UnicodeError):
        return None, False
    try:
        reply = json.loads(data)
    except (ValueError, UnicodeError):
        reply = None
    return (reply if _valid_reply(reply, request_id, code) else None), True


def unsupported(reply):
    return any(d.get('code') in {'UNSUPPORTED_INPUT', 'UNSUPPORTED_OPERATION'}
               for d in reply['diagnostics'])


def scope_reply(request, raw):
    """Return a native result or None when the existing Python scope handler should run."""
    if request.get('protocol') != 'qiming.tool/1' or not isinstance(request.get('args'), dict):
        return None
    request_id = request.get('request_id') if isinstance(request.get('request_id'), str) else ''
    reply, _ = invoke(READ_ENGINE, ['--stdin'], raw, request_id, scope=True)
    return None if reply is None or unsupported(reply) else reply
