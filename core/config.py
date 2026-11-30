"""Per-machine host config.

Where it lives (first hit wins):
  $CFM_CONFIG, ~/.config/claude-fusion/hosts.toml, <repo>/hosts.toml (git-ignored)

Format (see hosts.example.toml):

    fusion_host = "m4"          # "local" or a name from [hosts.*]; where Fusion Desktop runs
    slicer_host = "m4"          # "local" or a name; where Bambu Studio is installed
    fusion_port = 27182
    bambu_repo  = "~/code/bambustudio-mcp"      # path ON the slicer host
    bambu_workspace = "~/bambu-mcp-work"        # path ON the slicer host
    studio_app = "/Applications/BambuStudio.app"  # path ON the slicer host
    bambu_allowed_versions = "02.08.02.61"
    [hosts.m4]
    target = "cmorss@M4-Max-64G-Macbook.local"
    key = "~/.ssh/id_ed25519_m4max"

Env overrides: CFM_FUSION_HOST, CFM_SLICER_HOST, CFM_FUSION_PORT, CFM_BAMBU_REPO, CFM_BAMBU_WORKSPACE,
CFM_BAMBU_ALLOWED_VERSIONS. FUSION_MCP_URL overrides the client URL outright.
Missing config = everything local.
"""
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
LOCAL = "local"
DEFAULT_PORT = 27182
BAMBU_FORK = "https://github.com/cmorss/bambustudio-mcp"


def config_paths():
    env = os.environ.get("CFM_CONFIG")
    paths = [Path(env).expanduser()] if env else []
    paths += [Path("~/.config/claude-fusion/hosts.toml").expanduser(), REPO / "hosts.toml"]
    return paths


def find_config():
    for p in config_paths():
        if p.is_file():
            return p
    return None


def parse_toml(text):
    """tomllib when present (3.11+); otherwise a parser for the small subset the config uses
    (tables, 'key = "string" | int | true/false', comments)."""
    try:
        import tomllib
        return tomllib.loads(text)
    except ImportError:
        pass
    out, cur = {}, None
    cur = out
    for raw in text.splitlines():
        line = re.sub(r"\s+#.*$", "", raw.strip()) if not raw.strip().startswith("#") else ""
        if not line:
            continue
        m = re.match(r"^\[([A-Za-z0-9_.\-\"]+)\]$", line)
        if m:
            cur = out
            for part in m[1].replace('"', "").split("."):
                cur = cur.setdefault(part, {})
            continue
        m = re.match(r"^([A-Za-z0-9_\-]+)\s*=\s*(.+)$", line)
        if not m:
            raise ValueError("cannot parse config line: %r" % raw)
        k, v = m[1], m[2].strip()
        if (v.startswith('"') and v.endswith('"')) or (v.startswith("'") and v.endswith("'")):
            val = v[1:-1]
        elif v in ("true", "false"):
            val = v == "true"
        else:
            try:
                val = int(v)
            except ValueError:
                raise ValueError("unsupported value in config: %r" % raw)
        cur[k] = val
    return out


@dataclass
class Host:
    name: str
    target: str = ""         # user@host for ssh; empty for local
    key: str = ""
    port: int = 22

    @property
    def is_local(self):
        return self.name == LOCAL

    def ssh_base(self):
        """ssh argv up to (not including) the remote command"""
        argv = ["ssh", "-o", "BatchMode=yes", "-o", "ServerAliveInterval=30"]
        if self.key:
            argv += ["-i", str(Path(self.key).expanduser()), "-o", "IdentitiesOnly=yes"]
        if self.port != 22:
            argv += ["-p", str(self.port)]
        return argv + [self.target]


@dataclass
class Config:
    fusion_host: str = LOCAL
    slicer_host: str = LOCAL
    fusion_port: int = DEFAULT_PORT
    bambu_repo: str = "~/code/bambustudio-mcp"
    bambu_workspace: str = "~/bambu-mcp-work"
    bambu_allowed_versions: str = ""
    bambu_branch: str = "macos-experiment"
    studio_app: str = "/Applications/BambuStudio.app"      # path ON the slicer host
    hosts: dict = field(default_factory=dict)
    source: str = "(defaults: everything local)"

    def host(self, name):
        if name == LOCAL:
            return Host(LOCAL)
        if name not in self.hosts:
            raise KeyError("host %r is not defined under [hosts.%s] in the config (%s)" % (name, name, self.source))
        return self.hosts[name]

    @property
    def fusion(self):
        return self.host(self.fusion_host)

    @property
    def slicer(self):
        return self.host(self.slicer_host)

    @property
    def fusion_url(self):
        return os.environ.get("FUSION_MCP_URL") or "http://127.0.0.1:%d/mcp" % self.fusion_port


def load(path=None, environ=None):
    env = os.environ if environ is None else environ
    cfg = Config()
    p = Path(path).expanduser() if path else find_config()
    data = {}
    if p and p.is_file():
        data = parse_toml(p.read_text())
        cfg.source = str(p)
    for k in ("fusion_host", "slicer_host", "bambu_repo", "bambu_workspace", "bambu_allowed_versions", "bambu_branch", "studio_app"):
        if k in data:
            setattr(cfg, k, str(data[k]))
    if "fusion_port" in data:
        cfg.fusion_port = int(data["fusion_port"])
    for name, h in (data.get("hosts") or {}).items():
        cfg.hosts[name] = Host(name, target=h.get("target", ""), key=h.get("key", ""), port=int(h.get("port", 22)))
    for k, e in (("fusion_host", "CFM_FUSION_HOST"), ("slicer_host", "CFM_SLICER_HOST"), ("bambu_repo", "CFM_BAMBU_REPO"),
                 ("bambu_workspace", "CFM_BAMBU_WORKSPACE"), ("bambu_allowed_versions", "CFM_BAMBU_ALLOWED_VERSIONS")):
        if env.get(e):
            setattr(cfg, k, env[e])
    if env.get("CFM_FUSION_PORT"):
        cfg.fusion_port = int(env["CFM_FUSION_PORT"])
    for which in (cfg.fusion_host, cfg.slicer_host):
        if which != LOCAL and which not in cfg.hosts:
            raise KeyError("host %r is named in the config but has no [hosts.%s] table" % (which, which))
    return cfg
