#!/usr/bin/env python3
"""SSH tunnel to Fusion's MCP server on the Fusion host, plus keep-awake and launchd helpers.

  tunnel.py start        open  127.0.0.1:PORT -> fusion host 127.0.0.1:PORT (background ssh, pid in ~/.cache/claude-fusion)
  tunnel.py stop
  tunnel.py status       is the port held by an ssh tunnel, and does the MCP answer?
  tunnel.py launchd-plist      print a launchd agent plist that keeps the tunnel up (nothing is installed)
  tunnel.py install-launchd    write ~/Library/LaunchAgents/com.claude-fusion.tunnel.plist and load it (macOS)
  tunnel.py uninstall-launchd
  tunnel.py keepawake start [hours]|stop|status   hold the FUSION host awake (caffeinate over ssh); default 8 h

Fusion's MCP server accepts local connections only, so any machine that is not the Fusion host needs this tunnel.
If fusion_host is "local" there is nothing to do.
"""
import os
import shlex
import signal
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core import config as cfgmod, doctor, hostrun  # noqa: E402

STATE = Path("~/.cache/claude-fusion").expanduser()
LABEL = "com.claude-fusion.tunnel"
PLIST = Path("~/Library/LaunchAgents/%s.plist" % LABEL).expanduser()


def tunnel_argv(cfg, background_flags=()):
    h = cfg.fusion
    fwd = "127.0.0.1:%d:127.0.0.1:%d" % (cfg.fusion_port, cfg.fusion_port)
    base = h.ssh_base()[:-1]
    return base + ["-N", "-o", "ExitOnForwardFailure=yes", "-L", fwd] + list(background_flags) + [h.target]


def listener(cfg):
    p = hostrun.run(cfgmod.Host(cfgmod.LOCAL), "lsof -nP -iTCP:%d -sTCP:LISTEN 2>/dev/null" % cfg.fusion_port)
    return doctor.parse_listener(p.stdout)


def status(cfg):
    if cfg.fusion.is_local:
        print("fusion_host is local: no tunnel needed")
        return 0
    who = listener(cfg)
    info, err = doctor.mcp_initialize(cfg.fusion_url)
    print("port %d: %s; MCP: %s" % (cfg.fusion_port, who or "nothing listening", info or "no answer (%s)" % err[:100]))
    return 0 if who.startswith("ssh") and info else 1


def start(cfg):
    if cfg.fusion.is_local:
        print("fusion_host is local: no tunnel needed")
        return 0
    who = listener(cfg)
    if who.startswith("ssh"):
        print("a tunnel already holds port %d" % cfg.fusion_port)
        return status(cfg)
    if who:
        print("port %d is held by %r; refusing to start" % (cfg.fusion_port, who))
        return 1
    STATE.mkdir(parents=True, exist_ok=True)
    proc = subprocess.Popen(tunnel_argv(cfg), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    (STATE / "tunnel.pid").write_text(str(proc.pid))
    for _ in range(20):
        time.sleep(0.5)
        if proc.poll() is not None:
            print("ssh exited with %s; run it by hand to see why:\n  %s" % (proc.returncode, " ".join(shlex.quote(a) for a in tunnel_argv(cfg))))
            return 1
        if listener(cfg).startswith("ssh"):
            break
    return status(cfg)


def stop(cfg):
    pidf = STATE / "tunnel.pid"
    if pidf.exists():
        try:
            os.kill(int(pidf.read_text()), signal.SIGTERM)
            print("stopped tunnel pid %s" % pidf.read_text())
        except (ProcessLookupError, ValueError):
            print("tunnel pid file was stale")
        pidf.unlink()
        return 0
    print("no pid file (a tunnel started by launchd or by hand is not touched; unload/kill it yourself)")
    return 1


def plist(cfg):
    args = "\n".join("    <string>%s</string>" % a for a in ["/usr/bin/ssh"] + tunnel_argv(cfg)[1:])
    return """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>%s</string>
  <key>ProgramArguments</key><array>
%s
  </array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ThrottleInterval</key><integer>15</integer>
  <key>StandardErrorPath</key><string>%s/tunnel.log</string>
</dict></plist>
""" % (LABEL, args, STATE)


def keepawake(cfg, action, hours=8):
    h = cfg.fusion
    if action == "start":
        p = hostrun.run(h, "nohup caffeinate -dims -t %d >/dev/null 2>&1 & echo started pid $!" % (int(float(hours) * 3600)))
        print("%s on %s %s" % (p.stdout.strip() or "no output", h.name, p.stderr.strip()))
        return p.returncode
    if action == "stop":
        p = hostrun.run(h, "pkill -x caffeinate; echo stopped")
        print(p.stdout.strip())
        return 0
    p = hostrun.run(h, "pmset -g assertions | grep -E 'PreventUserIdleSystemSleep|PreventSystemSleep|caffeinate' | head -5")
    print(p.stdout.strip() or "no sleep-prevention assertions on %s (it can sleep)" % h.name)
    return 0


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 2
    cfg = cfgmod.load()
    cmd = argv[0]
    if cmd == "start":
        return start(cfg)
    if cmd == "stop":
        return stop(cfg)
    if cmd == "status":
        return status(cfg)
    if cmd == "launchd-plist":
        print(plist(cfg))
        return 0
    if cmd == "install-launchd":
        STATE.mkdir(parents=True, exist_ok=True)
        PLIST.parent.mkdir(parents=True, exist_ok=True)
        PLIST.write_text(plist(cfg))
        r = subprocess.run(["launchctl", "bootstrap", "gui/%d" % os.getuid(), str(PLIST)], capture_output=True, text=True)
        print("wrote %s; launchctl: %s" % (PLIST, (r.stdout + r.stderr).strip() or "loaded"))
        return r.returncode
    if cmd == "uninstall-launchd":
        r = subprocess.run(["launchctl", "bootout", "gui/%d/%s" % (os.getuid(), LABEL)], capture_output=True, text=True)
        PLIST.unlink(missing_ok=True) if hasattr(PLIST, "unlink") else None
        print((r.stdout + r.stderr).strip() or "unloaded")
        return 0
    if cmd == "keepawake":
        return keepawake(cfg, argv[1] if len(argv) > 1 else "status", argv[2] if len(argv) > 2 else 8)
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
