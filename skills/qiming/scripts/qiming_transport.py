"""Launch the bundled tools and validate their public protocol replies."""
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


def invoke(name, flags, raw, request_id, scope=False, loads=None):
    """Return (validated reply, process ran). A write with a lost reply needs recovery."""
    binary = _binary(name)
    if binary is None:
        return None, False
    try:
        code, data = _run_engine(binary, flags, raw.encode('utf-8'), scope)
    except (OSError, UnicodeError):
        return None, False
    if loads is None:
        from json import loads
    try:
        reply = loads(data)
    except (ValueError, UnicodeError):
        reply = None
    return (reply if _valid_reply(reply, request_id, code) else None), True


def unsupported(reply):
    return any(d.get('code') in {'UNSUPPORTED_INPUT', 'UNSUPPORTED_OPERATION'}
               for d in reply['diagnostics'])


def scope_reply(request, raw, *, loads=None):
    """Return a native result or None when the existing Python scope handler should run."""
    if request.get('protocol') != 'qiming.tool/1' or not isinstance(request.get('args'), dict):
        return None
    request_id = request.get('request_id') if isinstance(request.get('request_id'), str) else ''
    reply, _ = invoke(READ_ENGINE, ['--stdin'], raw, request_id, scope=True, loads=loads)
    return None if reply is None or unsupported(reply) else reply


class _ScannerOptions:
    # CPython 3.14's json.JSONDecoder passes these same attributes to _json.
    strict = True
    object_hook = object_pairs_hook = None
    parse_int = int
    parse_float = float

    @staticmethod
    def parse_constant(token):
        raise ValueError("Use the standard decoder for non-finite constants")


def short_scope(request, python_dispatch):
    """Use CPython's standard C JSON codec for this small, known command shape."""
    accelerator = None
    if sys.implementation.name == 'cpython' and sys.version_info[:2] == (3, 14):
        try:
            import _json as accelerator
        except ImportError:
            pass

    def encode(value, compact):
        if accelerator is not None:
            try:
                quote = accelerator.encode_basestring if compact else accelerator.encode_basestring_ascii
                encode_value = accelerator.make_encoder({}, None, quote, None, ':' if compact else ': ',
                                                       ',' if compact else ', ', False, False, False)
                return ''.join(encode_value(value, 0))
            except (AttributeError, TypeError, ValueError, OverflowError, RecursionError):
                pass
        from json import dumps
        return dumps(value, ensure_ascii=not compact, separators=(',', ':') if compact else None)

    def decode(data):
        nonlocal accelerator
        # Ordinary engine output is a UTF-8 object. All other byte encodings,
        # unusual headers, trailing content and parser limits use json.loads.
        if accelerator is not None and data.startswith(b'{') and b'\0' not in data[:4]:
            try:
                text = data.decode('utf-8')
                value, end = accelerator.make_scanner(_ScannerOptions)(text, 0)
                if not text[end:].strip(' \t\r\n'):
                    return value
            except (AttributeError, TypeError, ValueError, StopIteration, OverflowError, RecursionError):
                pass
        accelerator = None
        from json import loads
        return loads(data)

    reply = scope_reply(request, encode(request, compact=False), loads=decode)
    if reply is None:
        accelerator = None
        reply = python_dispatch(request)
    sys.stdout.write(encode(reply, compact=True) + '\n')
    return EXIT_CODES[reply['status']]
