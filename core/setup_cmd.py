"""setup: register the MCP servers with Claude Code at USER scope for this machine's topology, and make sure the
bambustudio-mcp fork is on the slicer host. `plan()` is pure (testable); `main()` prints or runs the plan."""
import shlex
import subprocess
import sys
from dataclasses import dataclass

from . import config as cfgmod
from . import hostrun


@dataclass
class Step:
    why: str
    command: str            # shell string
    where: str = "this machine"
    optional: bool = False


def bambu_env(cfg, home):
    ws = cfg.bambu_workspace.replace("~", home, 1)
    env = {"BAMBUSTUDIO_EXECUTABLE": "%s/Contents/MacOS/BambuStudio" % cfg.studio_app,
           "BAMBUSTUDIO_PROFILES": "%s/Contents/Resources/profiles" % cfg.studio_app,
           "BAMBUSTUDIO_WORKSPACE": "%s/workspace" % ws}
    if cfg.bambu_allowed_versions:
        env["BAMBUSTUDIO_ALLOWED_VERSIONS"] = cfg.bambu_allowed_versions
    return env


def fusion_add(cfg):
    return "claude mcp add -s user --transport http fusion %s" % shlex.quote(cfg.fusion_url)


def bambu_add(cfg, slicer_home, uv):
    """`claude mcp add` for the bambu server: stdio, run locally or through ssh on the slicer host"""
    env = bambu_env(cfg, slicer_home)
    repo = cfg.bambu_repo.replace("~", slicer_home, 1)
    sh = cfg.slicer
    if sh.is_local:
        envargs = " ".join("-e %s" % shlex.quote("%s=%s" % kv) for kv in env.items())
        # The server name must come BEFORE the -e flags: `-e` is variadic in `claude mcp add` and
        # would otherwise swallow the name as one more KEY=value ("Invalid environment variable format: bambu").
        return "claude mcp add -s user bambu %s -- %s run --directory %s --frozen bambustudio-mcp" % (envargs, shlex.quote(uv), shlex.quote(repo))
    remote_cmd = "cd %s && %s %s run --frozen bambustudio-mcp" % (
        shlex.quote(repo), " ".join("%s=%s" % (k, shlex.quote(v)) for k, v in env.items()), shlex.quote(uv))
    ssh = " ".join(shlex.quote(a) for a in sh.ssh_base()[:-1])
    return "claude mcp add -s user bambu -- %s %s %s" % (ssh, shlex.quote(sh.target), shlex.quote(remote_cmd))


def plan(cfg, repo_root, facts, existing_mcp, force=False):
    """Steps for this machine. facts: dict with slicer_home, slicer_uv, slicer_repo_exists (strings/bools)."""
    steps = []
    if not cfg.slicer.is_local or facts.get("slicer_has_studio", True):
        if not facts.get("slicer_repo_exists"):
            steps.append(Step("fetch the macOS-patched bambustudio-mcp fork onto the slicer host",
                              "git clone -b %s %s %s && cd %s && uv sync" % (cfg.bambu_branch, cfgmod.BAMBU_FORK, cfg.bambu_repo, cfg.bambu_repo),
                              where="slicer host (%s)" % cfg.slicer_host))
    if not cfg.fusion.is_local:
        steps.append(Step("open the SSH tunnel to Fusion on %s (127.0.0.1:%d here -> there)" % (cfg.fusion_host, cfg.fusion_port),
                          "%s/bin/tunnel start" % repo_root))
        steps.append(Step("OPTIONAL: keep the tunnel up across logins and reboots (launchd). Not installed by setup.",
                          "%s/bin/tunnel install-launchd" % repo_root, optional=True))
    for name, cmd in (("fusion", fusion_add(cfg)),
                      ("bambu", bambu_add(cfg, facts.get("slicer_home", "$HOME"), facts.get("slicer_uv", "uv")))):
        if name in existing_mcp:
            if force:
                steps.append(Step("replace the existing user-scope %r registration" % name, "claude mcp remove -s user %s" % name))
            else:
                steps.append(Step("%r is already registered at user scope (use --force to replace); skipped" % name, "true", optional=True))
                continue
        steps.append(Step("register the %r MCP server with Claude Code (user scope)" % name, cmd))
    return steps


def main(argv):
    from .doctor import Probe
    dry = "--dry-run" in argv
    force = "--force" in argv
    cfg = cfgmod.load()
    repo_root = str(cfgmod.REPO)
    local = Probe(cfgmod.Host(cfgmod.LOCAL))
    slicer = Probe(cfg.slicer)
    home = slicer.sh("echo $HOME")[1] or "$HOME"
    uv = slicer.sh("command -v uv")[1] or "uv"
    repo_ok = slicer.sh("test -d %s/.git && echo y" % cfg.bambu_repo.replace("~", "$HOME", 1))[1] == "y"
    has_studio = slicer.sh("test -x %s/Contents/MacOS/BambuStudio && echo y" % shlex.quote(cfg.studio_app))[1] == "y"
    facts = {"slicer_home": home, "slicer_uv": uv, "slicer_repo_exists": repo_ok, "slicer_has_studio": has_studio}
    steps = plan(cfg, repo_root, facts, local.claude_user_mcp(), force)
    print("claude-fusion-mcp setup for this machine (config: %s)" % cfg.source)
    print("  fusion host: %s   slicer host: %s   Claude host: this machine\n" % (cfg.fusion_host, cfg.slicer_host))
    if not has_studio:
        print("  note: Bambu Studio not found on the slicer host at %s; the bambu server would not start.\n" % cfg.studio_app)
    for i, s in enumerate(steps, 1):
        print("%d. %s%s\n   [%s] $ %s" % (i, s.why, "  (optional)" if s.optional else "", s.where, s.command))
    if dry:
        print("\n(dry run: nothing was executed)")
        return 0
    for s in steps:
        if s.optional:
            continue
        host = cfg.slicer if s.where.startswith("slicer") else cfgmod.Host(cfgmod.LOCAL)
        print("\n-> %s" % s.why)
        p = hostrun.run(host, s.command, timeout=300)
        print(p.stdout.strip(), p.stderr.strip())
        if p.returncode:
            print("step failed (exit %d); stopping" % p.returncode)
            return p.returncode
    print("\ndone. Start a NEW Claude Code session so it loads the servers; run bin/doctor to verify.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
