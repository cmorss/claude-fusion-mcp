# fusion/lib/tee.py -- the client prepends this to EVERY script. print() output is also written to a file on the Fusion
# host, because the Fusion MCP server caps its returned output (1 MiB, apparently cumulative: once exceeded, later scripts
# come back with EMPTY output until Fusion is restarted). The client reads the file back when the reply is empty or truncated.
import builtins as _b, os as _os
_TEE = _os.path.expanduser('~/.cache/claude-fusion/last_output.txt')
try:
    _os.makedirs(_os.path.dirname(_TEE), exist_ok=True)
    open(_TEE, 'w').close()
except Exception:
    _TEE = None


def print(*args, **kw):
    _b.print(*args, **kw)
    if _TEE:
        try:
            with open(_TEE, 'a') as _f:
                _f.write(kw.get('sep', ' ').join(str(a) for a in args) + kw.get('end', '\n'))
        except Exception:
            pass
# ---- end tee.py ----
