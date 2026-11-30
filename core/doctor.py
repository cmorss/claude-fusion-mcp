"""doctor: work out which machine this is, what role(s) it has, and whether the configured topology works.

Every probe goes through ONE primitive, Probe.sh(command) -> (returncode, stdout), run on a host (local or over ssh),
so the logic is testable with a fake Probe (tests/test_doctor.py).
"""
import json
import re
import shlex
import urllib.request
from dataclasses import dataclass, field

from . import config as cfgmod
from . import hostrun

OK, WARN, FAIL, INFO = "ok", "warn", "FAIL", "info"


@dataclass
class Finding:
    level: str
    area: str
    msg: str
    fix: str = ""


@dataclass
class Facts:
    host: str = ""
    name: str = ""            # LocalHostName
    os: str = ""
    reachable: bool = True
    fusion_app: str = ""
    fusion_running: bool = False
    port_listener: str = ""   # process name listening on the Fusion port ("Autodesk", "ssh", "")
    studio_app: str = ""
    studio_version: str = ""
    claude: str = ""
    uv: str = ""
    git: str = ""
    bambu_repo_head: str = ""
    bambu_repo_origin: str = ""
    bambu_repo_branch: str = ""
    home: str = ""

    @property
    def roles(self):
        r = []
        if self.claude:
            r.append("claude")
        if self.fusion_app or self.fusion_running:
            r.append("fusion")
        if self.studio_version:
            r.append("slicer")
        return r


class Probe:
    """Runs probes on one host. Subclass and override sh() in tests."""

    def __init__(self, host):
        self.host = host

    def sh(self, command, timeout=25):
        try:
            p = hostrun.run(self.host, command, timeout=timeout)
            return p.returncode, p.stdout.strip()
        except Exception as e:           # ssh failure, timeout
            return 255, "ERR %s" % e

    def facts(self, cfg, studio_app, bambu_repo):
        f = Facts(host=self.host.name)
        rc, out = self.sh("echo ok")
        if rc != 0 or "ok" not in out:
            f.reachable = False
            return f
        f.name = (self.sh("scutil --get LocalHostName 2>/dev/null || hostname -s")[1].splitlines() or [""])[-1]
        f.os = self.sh("uname -sm")[1]
        f.home = self.sh("echo $HOME")[1]
        f.fusion_app = self.sh('ls -d "/Applications/Autodesk Fusion.app" "$HOME/Applications/Autodesk Fusion.app" 2>/dev/null | head -1')[1]
        f.fusion_running = bool(self.sh('pgrep -f "MacOS/Autodesk Fusion" | head -1')[1].strip())
        f.port_listener = parse_listener(self.sh("lsof -nP -iTCP:%d -sTCP:LISTEN 2>/dev/null" % cfg.fusion_port)[1])
        ver = self.sh("/usr/libexec/PlistBuddy -c 'Print CFBundleShortVersionString' %s/Contents/Info.plist 2>/dev/null" % shlex.quote(studio_app))
        f.studio_version = ver[1] if ver[0] == 0 else ""
        f.studio_app = studio_app if f.studio_version else ""
        f.claude = self.sh("command -v claude")[1]
        f.uv = self.sh("command -v uv")[1]
        f.git = self.sh("command -v git")[1]
        rc, out = self.sh("cd %s 2>/dev/null && git rev-parse --short HEAD && git rev-parse --abbrev-ref HEAD && git remote get-url origin" % bambu_repo.replace("~", "$HOME", 1))
        if rc == 0:
            lines = out.splitlines()
            if len(lines) >= 3:
                f.bambu_repo_head, f.bambu_repo_branch, f.bambu_repo_origin = lines[-3:]
        return f

    def claude_user_mcp(self):
        """dict of user-scope MCP servers from ~/.claude.json ({} if none or unreadable)"""
        rc, out = self.sh("cat ~/.claude.json 2>/dev/null")
        try:
            return json.loads(out).get("mcpServers", {}) if rc == 0 and out else {}
        except ValueError:
            return {}

    def mcp_initialize(self, url):
        """(server_name_version, error) from the Fusion MCP URL, as seen from THIS process (local only)."""
        return mcp_initialize(url)


def parse_listener(text):
    """first COMMAND column of an `lsof -iTCP -sTCP:LISTEN` listing (after the header), '' if none"""
    for line in text.splitlines():
        if line.startswith("COMMAND") or not line.strip():
            continue
        return line.split()[0]
    return ""


def mcp_initialize(url, timeout=6):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
        "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "doctor", "version": "1"}}}).encode()
    req = urllib.request.Request(url, data=body, method="POST",
                                 headers={"Content-Type": "application/json", "Accept": "application/json, text/event-stream"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            text = r.read().decode()
        if "data:" in text:
            text = [l[5:].strip() for l in text.splitlines() if l.startswith("data:")][-1]
        info = json.loads(text)["result"]["serverInfo"]
        return "%s %s" % (info.get("name"), info.get("version")), ""
    except Exception as e:
        return "", str(e)


def suggest_config(local_facts):
    """a starting hosts.toml for a machine whose own roles are known"""
    fusion = "local" if "fusion" in local_facts.roles else "<name of the Fusion host>"
    slicer = "local" if "slicer" in local_facts.roles else "<name of the slicer host>"
    lines = ["fusion_host = \"%s\"" % fusion, "slicer_host = \"%s\"" % slicer, "fusion_port = 27182"]
    if fusion != "local" or slicer != "local":
        lines += ["", "[hosts.<name>]", "target = \"user@host.local\"", "key = \"~/.ssh/<key>\""]
    return "\n".join(lines)


@dataclass
class Report:
    machine: Facts = None
    config_source: str = ""
    findings: list = field(default_factory=list)

    def add(self, level, area, msg, fix=""):
        self.findings.append(Finding(level, area, msg, fix))

    @property
    def ok(self):
        return not any(f.level == FAIL for f in self.findings)


def diagnose(cfg, probe_for, repo_root, mcp_check=True):
    """probe_for(host) -> Probe. Returns a Report. Never raises on a missing host: that is a finding."""
    rep = Report(config_source=cfg.source)
    local = probe_for(cfgmod.Host(cfgmod.LOCAL))
    lf = local.facts(cfg, cfg.studio_app, cfg.bambu_repo)
    rep.machine = lf
    rep.add(INFO, "machine", "this machine: %s (%s), roles here: %s" % (lf.name or "?", lf.os or "?", ", ".join(lf.roles) or "none detected"))
    if cfg.source.startswith("(defaults"):
        rep.add(WARN, "config", "no hosts.toml found; assuming everything is local",
                "mkdir -p ~/.config/claude-fusion && cat > ~/.config/claude-fusion/hosts.toml   # suggested content:\n%s" % suggest_config(lf))
    else:
        rep.add(OK, "config", "config %s: fusion_host=%s slicer_host=%s port=%d" % (cfg.source, cfg.fusion_host, cfg.slicer_host, cfg.fusion_port))

    # ---- Fusion host --------------------------------------------------------------------------------------------
    fh = cfg.fusion
    ff = lf if fh.is_local else probe_for(fh).facts(cfg, cfg.studio_app, cfg.bambu_repo)
    if not ff.reachable:
        rep.add(FAIL, "fusion host", "cannot reach host %r over ssh (%s)" % (fh.name, fh.target),
                "ssh %s   # check the key, that the machine is awake, and that Remote Login is on" % " ".join(fh.ssh_base()[1:]))
    else:
        if not (ff.fusion_app or ff.fusion_running):
            rep.add(FAIL if fh.is_local else WARN, "fusion host", "no Autodesk Fusion found on %s (%s)" % (fh.name, ff.name),
                    "set fusion_host in %s to the machine that runs Fusion (this machine has roles: %s)" % (cfg.source, ", ".join(lf.roles) or "none"))
        elif not ff.fusion_running:
            rep.add(WARN, "fusion host", "Fusion is installed on %s but not running" % ff.name, "open -a 'Autodesk Fusion'   # on %s; sign in if asked" % ff.name)
        else:
            rep.add(OK, "fusion host", "Fusion is running on %s" % ff.name)
        if fh.is_local:
            if ff.port_listener and ff.port_listener.lower().startswith("autodesk"):
                rep.add(OK, "fusion mcp", "Fusion listens on 127.0.0.1:%d" % cfg.fusion_port)
            elif ff.fusion_running:
                rep.add(WARN, "fusion mcp", "Fusion runs but nothing listens on 127.0.0.1:%d" % cfg.fusion_port,
                        "In Fusion: Preferences > General > API > switch on 'Fusion MCP Server'")
        else:
            if ff.port_listener and ff.port_listener.lower().startswith("autodesk"):
                rep.add(OK, "fusion mcp", "Fusion listens on 127.0.0.1:%d on %s" % (cfg.fusion_port, ff.name))
            else:
                rep.add(WARN, "fusion mcp", "nothing from Fusion listens on port %d on %s" % (cfg.fusion_port, ff.name),
                        "On %s: Fusion > Preferences > General > API > switch on 'Fusion MCP Server'. If the port changed: lsof -nP -iTCP -sTCP:LISTEN | grep -i autodesk" % ff.name)
            if lf.port_listener.lower().startswith("ssh"):
                rep.add(OK, "tunnel", "an ssh tunnel listens on 127.0.0.1:%d" % cfg.fusion_port)
            elif lf.port_listener:
                rep.add(WARN, "tunnel", "port %d is held by %r, not an ssh tunnel" % (cfg.fusion_port, lf.port_listener), "lsof -nP -iTCP:%d -sTCP:LISTEN" % cfg.fusion_port)
            else:
                rep.add(FAIL, "tunnel", "no tunnel: nothing listens on local port %d" % cfg.fusion_port, "%s/bin/tunnel start" % repo_root)
        if mcp_check and (fh.is_local or lf.port_listener):
            info, err = local.mcp_initialize(cfg.fusion_url)
            if info:
                rep.add(OK, "fusion mcp", "MCP initialize answered: %s at %s" % (info, cfg.fusion_url))
            else:
                rep.add(FAIL, "fusion mcp", "no MCP answer from %s (%s)" % (cfg.fusion_url, err[:120]),
                        "Is %s awake with Fusion signed in and the MCP server switched on? Then: %s/bin/doctor" % (ff.name or fh.name, repo_root))

    # ---- slicer host --------------------------------------------------------------------------------------------
    sh = cfg.slicer
    sf = lf if sh.is_local else (ff if (not fh.is_local and sh.name == fh.name) else probe_for(sh).facts(cfg, cfg.studio_app, cfg.bambu_repo))
    if not sf.reachable:
        rep.add(FAIL, "slicer host", "cannot reach host %r over ssh" % sh.name)
    else:
        if not sf.studio_version:
            rep.add(FAIL, "slicer host", "Bambu Studio not found at %s on %s" % (cfg.studio_app, sf.name),
                    "install Bambu Studio there, or set slicer_host / studio_app in %s" % cfg.source)
        else:
            extra = "" if sf.studio_version in (cfg.bambu_allowed_versions or "").split(",") or sf.studio_version == "02.08.04.57" else " (not the pinned 02.08.04.57)"
            rep.add(OK, "slicer host", "Bambu Studio %s on %s%s" % (sf.studio_version, sf.name, extra))
            if extra and sf.studio_version not in (cfg.bambu_allowed_versions or ""):
                rep.add(WARN, "bambu mcp", "Studio %s is not in bambu_allowed_versions, the MCP server will say incompatible" % sf.studio_version,
                        "add bambu_allowed_versions = \"%s\" to %s" % (sf.studio_version, cfg.source))
        if not sf.uv:
            rep.add(WARN, "bambu mcp", "uv not found on %s" % sf.name, "curl -LsSf https://astral.sh/uv/install.sh | sh   # on %s" % sf.name)
        if not sf.bambu_repo_head:
            rep.add(FAIL, "bambu mcp", "no git clone at %s on %s" % (cfg.bambu_repo, sf.name),
                    "git clone -b %s %s %s   # on %s, then: cd there && uv sync" % (cfg.bambu_branch, cfgmod.BAMBU_FORK, cfg.bambu_repo, sf.name))
        else:
            if "cmorss/bambustudio-mcp" not in sf.bambu_repo_origin:
                rep.add(WARN, "bambu mcp", "the clone's origin is %s, not the macOS-patched fork" % sf.bambu_repo_origin,
                        "git -C %s remote set-url origin git@github.com:cmorss/bambustudio-mcp.git && git -C %s fetch origin && git -C %s checkout %s" % (cfg.bambu_repo, cfg.bambu_repo, cfg.bambu_repo, cfg.bambu_branch))
            else:
                rep.add(OK, "bambu mcp", "bambustudio-mcp clone on %s: %s @ %s (origin %s)" % (sf.name, sf.bambu_repo_branch, sf.bambu_repo_head, sf.bambu_repo_origin))

    # ---- Claude host registrations (this machine) ---------------------------------------------------------------
    if not lf.claude:
        rep.add(INFO, "claude", "Claude Code is not installed on this machine (roles here: %s)" % (", ".join(lf.roles) or "none"))
    else:
        reg = local.claude_user_mcp()
        for name, hint in (("fusion", cfg.fusion_url), ("bambu", "ssh/stdio to the slicer host")):
            if name in reg:
                rep.add(OK, "mcp registration", "user-scope MCP server %r is registered (%s)" % (name, reg[name].get("url") or reg[name].get("command", "")))
            else:
                rep.add(WARN, "mcp registration", "no user-scope MCP server %r on this machine (project-scope ones may exist)" % name,
                        "%s/bin/setup --dry-run   # shows the exact `claude mcp add` commands; run without --dry-run to apply" % repo_root)
        if "fusion" in reg and reg["fusion"].get("url") and reg["fusion"]["url"] != cfg.fusion_url:
            rep.add(WARN, "mcp registration", "registered fusion URL %s differs from the configured %s" % (reg["fusion"]["url"], cfg.fusion_url))
    rep.add(INFO, "keep awake", "a laptop Fusion/slicer host sleeps with the lid shut and everything stops",
            "%s/bin/tunnel keepawake start   # holds the Fusion host awake for 8 h (caffeinate over ssh); plug it in" % repo_root)
    return rep


def render(rep):
    sym = {OK: " ok ", WARN: "WARN", FAIL: "FAIL", INFO: "info"}
    lines = []
    for f in rep.findings:
        lines.append("[%s] %-17s %s" % (sym[f.level], f.area, f.msg))
        if f.fix and f.level != OK:
            for i, l in enumerate(f.fix.splitlines()):
                lines.append("       %s %s" % ("fix:" if i == 0 else "    ", l))
    lines.append("")
    lines.append("result: %s" % ("no failures" if rep.ok else "%d failure(s)" % sum(1 for f in rep.findings if f.level == FAIL)))
    return "\n".join(lines)
