#!/usr/bin/env python3
"""Client for Autodesk Fusion's MCP server (Streamable HTTP), for sessions where the MCP tools aren't loaded
and for scripted work. Stdlib only (Python 3.9+).

The server is at http://127.0.0.1:27182/mcp on the Fusion host. On any other machine, open the tunnel first
(`bin/tunnel start`); the URL is the same. Override with FUSION_MCP_URL or CFM_FUSION_PORT.

  client.py script FILE [--readonly] [--lib [core,sketch,...]] [--guard GROUP:NAME] [--autosave MSG]
                                run a Fusion API script (must define run(context)); print() output comes back.
                                --lib prepends fusion/lib/*.py (scripts can't import local files).
  client.py shot OUT.png [W H]  screenshot of the active viewport
  client.py read '{"queryType":"licensing"}'   any fusion_mcp_read call (documents, projects, licensing, screenshot...)
  client.py undo                undo one step (one script = one undo step); `redo` likewise
  client.py state [--save F.json | --diff F.json]
                                read-back of the active document: user parameters, model parameters, timeline
                                (name, type, suppressed, health), body volumes, active command. Read-only, ~0.3 s.
  client.py params              user parameters only (name, expression, value)
  client.py timeline            timeline names and health only
  client.py documents           open documents (name, saved, product) and the active one
  client.py fetch REMOTE_PATH LOCAL_DIR   copy a file/dir from the FUSION host (exports land there, e.g. ~/fusion-export)
"""
import base64
import json
import os
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from core import config as _config, hostrun  # noqa: E402

HEADERS = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}


def default_url():
    try:
        return _config.load().fusion_url
    except Exception:
        return os.environ.get("FUSION_MCP_URL", "http://127.0.0.1:27182/mcp")


class Fusion:
    def __init__(self, url=None):
        self.url, self.sid, self.n = url or default_url(), None, 0
        res = self._post({"method": "initialize", "params": {
            "protocolVersion": "2025-06-18", "capabilities": {},
            "clientInfo": {"name": "claude-fusion-mcp", "version": "1"}}})
        self.server = res["result"]["serverInfo"]
        self._post({"method": "notifications/initialized"}, notify=True)

    def _post(self, msg, notify=False, timeout=300):
        msg = {"jsonrpc": "2.0", **msg}
        if not notify:
            self.n += 1
            msg["id"] = self.n
        h = dict(HEADERS)
        if self.sid:
            h["MCP-Session-Id"] = self.sid
        req = urllib.request.Request(self.url, data=json.dumps(msg).encode(), headers=h, method="POST")
        with urllib.request.urlopen(req, timeout=timeout) as r:
            self.sid = r.headers.get("MCP-Session-Id", self.sid)
            body = r.read().decode()
        if notify or not body.strip():
            return None
        if body.lstrip().startswith("data:") or "\ndata:" in body:   # SSE framing
            body = [l[5:].strip() for l in body.splitlines() if l.startswith("data:")][-1]
        return json.loads(body)

    def call(self, tool, args, timeout=300):
        res = self._post({"method": "tools/call", "params": {"name": tool, "arguments": args}}, timeout=timeout)
        if "error" in res:
            raise RuntimeError(res["error"])
        return res["result"].get("content", [])

    def script(self, source, read_only=False, timeout=300):
        obj = {"script": source}
        if read_only:
            obj["readOnly"] = True
        out = self.call("fusion_mcp_execute", {"featureType": "script", "object": obj}, timeout=timeout)
        text = "".join(c.get("text", "") for c in out if c.get("type") == "text")
        try:
            return json.loads(text)
        except ValueError:
            return {"raw": text}

    def screenshot(self, path, width=1200, height=800):
        for c in self.call("fusion_mcp_read", {"queryType": "screenshot", "width": width, "height": height}):
            if c.get("type") == "image":
                with open(path, "wb") as f:
                    f.write(base64.b64decode(c["data"]))
                return path
        raise RuntimeError("no image returned")

    def undo(self):
        return self.call("fusion_mcp_update", {"featureType": "undo"})

    def redo(self):
        return self.call("fusion_mcp_update", {"featureType": "redo"})


# ---- library prelude -------------------------------------------------------------------------------------------
LIB_DIR = HERE / "lib"
LIB_ORDER = ["core", "sketch", "features", "joints", "view"]


def prelude(names=None, guard=None):
    """Source of the selected library modules, concatenated (they are written to be concatenated)."""
    names = names or LIB_ORDER
    parts = []
    for n in LIB_ORDER:
        if n in names:
            parts.append((LIB_DIR / (n + ".py")).read_text())
    if guard:
        g, _, nm = guard.partition(":")
        parts.append("set_guard(%r, %r)\n" % (g, nm))
    return "\n".join(parts)


TEE = (LIB_DIR / "tee.py").read_text()


def build_source(path, lib=None, guard=None, autosave=None, read_only=False):
    return TEE + "\n" + _build_source(path, lib, guard, autosave, read_only)


def _build_source(path, lib=None, guard=None, autosave=None, read_only=False):
    src = Path(path).read_text()
    if lib is not None:
        src = prelude(lib or None, guard) + "\n" + src
        if autosave and not read_only:
            src += "\n_orig_run = run\ndef run(context):\n    _orig_run(context)\n    autosave(%r)\n" % autosave
    return src


# ---- read-back -------------------------------------------------------------------------------------------------
def read_script(name):
    return (HERE / "scripts" / (name + ".py")).read_text()


def fetch_last_output():
    """print() output of the last script, read from the file the tee prelude wrote on the Fusion host"""
    cfg = _config.load()
    p = hostrun.run(cfg.fusion, "cat ~/.cache/claude-fusion/last_output.txt", timeout=60)
    return p.stdout


def script_output(f, src, read_only=False, timeout=300):
    """run a script (with the tee prelude) and return (success, text); falls back to the file channel when the
    server returns empty or truncated output"""
    res = f.script(TEE + "\n" + src, read_only=read_only, timeout=timeout)
    text = res.get("message", res.get("raw", res.get("error", "")))
    ok = bool(res.get("success", False))
    if ok and (not str(text).strip() or "output truncated" in str(text)):
        try:
            text = fetch_last_output()
        except Exception as e:      # noqa
            text = "(server output empty/truncated and the file channel failed: %s)" % e
    return ok, text


def run_readonly_json(f, script_name):
    ok, text = script_output(f, read_script(script_name), read_only=True)
    if not ok:
        raise RuntimeError(text)
    line = [l for l in str(text).splitlines() if l.startswith("JSON:")]
    if not line:
        raise RuntimeError("no JSON in reply: %r" % (text or res))
    return json.loads(line[-1][5:])


def diff_states(a, b):
    out = []
    for k in ("user_params", "model_params", "bodies"):
        for n in sorted(set(a.get(k, {})) | set(b.get(k, {}))):
            if a.get(k, {}).get(n) != b.get(k, {}).get(n):
                out.append("%s %s: %s -> %s" % (k, n, a.get(k, {}).get(n), b.get(k, {}).get(n)))
    ta = {t[1]: t for t in a.get("timeline", [])}
    tb = {t[1]: t for t in b.get("timeline", [])}
    for n in sorted(set(ta) - set(tb)):
        out.append("timeline: gone/renamed  %s" % n)
    for n in sorted(set(tb) - set(ta)):
        out.append("timeline: new/renamed   %s (%s) at %d" % (n, tb[n][2], tb[n][0]))
    for n in set(ta) & set(tb):
        if ta[n][3:] != tb[n][3:]:
            out.append("timeline: %s suppressed/health %s -> %s" % (n, ta[n][3:], tb[n][3:]))
        elif abs(ta[n][0] - tb[n][0]) > 3:
            out.append("timeline: %s moved %d -> %d" % (n, ta[n][0], tb[n][0]))
    return out


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 2
    cmd, rest = argv[0], argv[1:]
    if cmd == "fetch":
        fetch(rest[0], rest[1])
        print("fetched %s -> %s" % (rest[0], rest[1]))
        return 0
    f = Fusion()
    if cmd == "script":
        flags = {}
        pos = []
        it = iter(range(len(rest)))
        i = 0
        while i < len(rest):
            a = rest[i]
            if a == "--readonly":
                flags["ro"] = True
            elif a == "--lib":
                flags["lib"] = []
                if i + 1 < len(rest) and not rest[i + 1].startswith("--") and rest[i + 1].split(",")[0] in LIB_ORDER:
                    i += 1
                    flags["lib"] = rest[i].split(",")
            elif a == "--guard":
                i += 1
                flags["guard"] = rest[i]
            elif a == "--autosave":
                i += 1
                flags["autosave"] = rest[i]
            else:
                pos.append(a)
            i += 1
        src = _build_source(pos[0], flags.get("lib"), flags.get("guard"), flags.get("autosave"), flags.get("ro", False))
        ok, text = script_output(f, src, read_only=flags.get("ro", False))
        print(text)
        return 0 if ok else 1
    if cmd == "shot":
        w, h = (int(rest[1]), int(rest[2])) if len(rest) >= 3 else (1200, 800)
        print(f.screenshot(rest[0], w, h))
        return 0
    if cmd == "read":
        for c in f.call("fusion_mcp_read", json.loads(rest[0])):
            print(c.get("text", c.get("type")))
        return 0
    if cmd == "undo":
        print(f.undo())
        return 0
    if cmd == "redo":
        print(f.redo())
        return 0
    if cmd in ("state", "params", "timeline", "documents"):
        st = run_readonly_json(f, "readback")
        if cmd == "state" and "--diff" in rest:
            old = json.load(open(rest[rest.index("--diff") + 1]))
            print("\n".join(diff_states(old, st)) or "(no differences)")
        elif cmd == "state" and "--save" in rest:
            p = rest[rest.index("--save") + 1]
            json.dump(st, open(p, "w"))
            print("saved %s: timeline %d, user params %d, model params %d, active command %s" % (
                p, len(st["timeline"]), len(st["user_params"]), len(st["model_params"]), st["active_command"]))
        elif cmd == "state":
            print(json.dumps(st, indent=1))
        elif cmd == "params":
            for n, e in st["user_params"].items():
                print("%-28s %s" % (n, e))
        elif cmd == "timeline":
            for t in st["timeline"]:
                print("%3d %-10s %-40s %s%s" % (t[0], t[2], t[1], "suppressed " if t[3] else "", "health=%d" % t[4] if t[4] else ""))
        else:
            for d in st["documents"]:
                print("%s%s  saved=%s  %s" % ("* " if d["active"] else "  ", d["name"], d["saved"], d.get("product", "")))
        return 0
    print(__doc__)
    return 2


def fetch(remote_path, local_dir):
    cfg = _config.load()
    Path(local_dir).mkdir(parents=True, exist_ok=True)
    hostrun.rsync_from(cfg.fusion, remote_path, local_dir)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
