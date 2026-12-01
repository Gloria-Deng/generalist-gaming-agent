
import os, sys, pickle, struct
_out = os.fdopen(os.dup(1), 'wb')        # protocol channel; the controller's own prints go to stderr
sys.stdout = sys.stderr
_in = sys.stdin.buffer
HELPERS = pickle.loads(bytes.fromhex(sys.argv[1]))
base = {}
exec(compile(HELPERS, '<helpers>', 'exec'), base)


def _read():
    hdr = _in.read(4)
    if len(hdr) < 4:
        sys.exit(0)
    n = struct.unpack('<I', hdr)[0]
    return pickle.loads(_in.read(n))


def _write(obj):
    b = pickle.dumps(obj)
    _out.write(struct.pack('<I', len(b)) + b)
    _out.flush()


ns, mem = None, {}
import numpy as np
while True:
    msg = _read()
    try:
        if msg[0] == 'load':
            ns = dict(base)
            exec(compile(msg[1], '<controller>', 'exec'), ns)
            if not callable(ns.get('step')):
                raise ValueError('no step(frame, t, mem) function')
            mem = {}
            _write(('ok', ''))
        elif msg[0] == 'step':
            frame = np.frombuffer(msg[1], np.uint8).reshape(msg[2])
            out = ns['step'](frame, float(msg[3]), mem)
            _write(('ok', '' if out is None else str(out)[:300]))
    except SystemExit:
        raise
    except BaseException as e:
        _write(('err', (type(e).__name__ + ': ' + str(e))[:300]))
