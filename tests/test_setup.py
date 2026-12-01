from core import config, setup_cmd


def cfg(fusion="m4", slicer="m4"):
    c = config.Config(fusion_host=fusion, slicer_host=slicer, bambu_allowed_versions="02.08.02.61")
    c.hosts["m4"] = config.Host("m4", target="me@m4.local", key="~/.ssh/k")
    return c


FACTS = {"slicer_home": "/Users/me", "slicer_uv": "/Users/me/.local/bin/uv", "slicer_repo_exists": True, "slicer_has_studio": True}


def commands(steps):
    return [s.command for s in steps]


def test_claude_elsewhere_gets_tunnel_and_ssh_bambu():
    steps = setup_cmd.plan(cfg(), "/repo", FACTS, {})
    cmds = commands(steps)
    assert "/repo/bin/tunnel start" in cmds
    assert any(c.startswith("claude mcp add -s user --transport http fusion http://127.0.0.1:27182/mcp") for c in cmds)
    bambu = [c for c in cmds if " bambu -- ssh " in c][0]
    assert "me@m4.local" in bambu and "BAMBUSTUDIO_ALLOWED_VERSIONS=02.08.02.61" in bambu and "/Users/me/.local/bin/uv run --frozen bambustudio-mcp" in bambu


def test_claude_on_the_fusion_and_slicer_host_needs_no_tunnel_and_runs_bambu_locally():
    c = cfg("local", "local")
    steps = setup_cmd.plan(c, "/repo", FACTS, {})
    cmds = commands(steps)
    assert not any("tunnel" in x for x in cmds)
    bambu = [x for x in cmds if " bambu " in x][0]
    assert "ssh" not in bambu and "run --directory" in bambu and "-e BAMBUSTUDIO_EXECUTABLE=" in bambu
    # the name must precede the variadic -e flags, or `claude mcp add` reads it as an env var
    assert bambu.index(" bambu ") < bambu.index(" -e ")


def test_existing_registration_is_skipped_unless_forced():
    steps = setup_cmd.plan(cfg("local", "local"), "/repo", FACTS, {"fusion": {}, "bambu": {}})
    assert not any(x.startswith("claude mcp add") for x in commands(steps))
    steps = setup_cmd.plan(cfg("local", "local"), "/repo", FACTS, {"fusion": {}}, force=True)
    assert "claude mcp remove -s user fusion" in commands(steps)


def test_missing_clone_is_fetched_from_the_fork():
    steps = setup_cmd.plan(cfg(), "/repo", dict(FACTS, slicer_repo_exists=False), {})
    assert "github.com/cmorss/bambustudio-mcp" in steps[0].command and steps[0].where.startswith("slicer")
