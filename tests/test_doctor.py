from core import config, doctor


class FakeProbe(doctor.Probe):
    """canned answers by substring of the command; no ssh, no processes"""
    ANSWERS = {}

    def __init__(self, host, answers):
        super().__init__(host)
        self.answers = answers

    def sh(self, command, timeout=25):
        for key, (rc, out) in self.answers.items():
            if key in command:
                return rc, out
        return 0, ""

    def mcp_initialize(self, url):
        return self.answers.get("__mcp__", ("", "no answer"))

    def claude_user_mcp(self):
        return self.answers.get("__reg__", {})


M5 = {"echo ok": (0, "ok"), "LocalHostName": (0, "DeathStar"), "uname": (0, "Darwin arm64"), "echo $HOME": (0, "/Users/x"),
      "command -v claude": (0, "/u/claude"), "lsof": (0, "COMMAND PID\nssh 1 x")}
M4 = {"echo ok": (0, "ok"), "LocalHostName": (0, "M4"), "uname": (0, "Darwin arm64"), "Autodesk Fusion.app": (0, "/Applications/Autodesk Fusion.app"),
      "pgrep": (0, "123"), "lsof": (0, "COMMAND PID\nAutodesk 1 x"), "PlistBuddy": (0, "02.08.02.61"), "command -v uv": (0, "/u/uv"),
      "rev-parse": (0, "abc1234\nmacos-experiment\ngit@github.com:cmorss/bambustudio-mcp.git")}


def cfg_remote():
    c = config.Config(fusion_host="m4", slicer_host="m4", bambu_allowed_versions="02.08.02.61")
    c.hosts["m4"] = config.Host("m4", target="x@m4")
    c.source = "test.toml"
    return c


def probe_for(m5, m4):
    return lambda host: FakeProbe(host, m5 if host.is_local else m4)


def test_roles_and_topology_ok():
    m5 = dict(M5, __mcp__=("MCP Server 1", ""), __reg__={"fusion": {"url": "http://127.0.0.1:27182/mcp"}, "bambu": {"command": "ssh"}})
    rep = doctor.diagnose(cfg_remote(), probe_for(m5, M4), "/repo")
    assert rep.machine.roles == ["claude"]
    assert rep.ok, doctor.render(rep)
    areas = {f.area: f.level for f in rep.findings}
    assert areas["tunnel"] == doctor.OK and areas["slicer host"] == doctor.OK


def test_no_tunnel_gives_the_fix_command():
    m5 = dict(M5, lsof=(0, ""), __mcp__=("", "refused"))
    rep = doctor.diagnose(cfg_remote(), probe_for(m5, M4), "/repo")
    tun = [f for f in rep.findings if f.area == "tunnel"][0]
    assert tun.level == doctor.FAIL and tun.fix == "/repo/bin/tunnel start"
    assert not rep.ok


def test_local_fusion_host_on_a_machine_without_fusion_fails_with_a_hint():
    cfg = config.Config(fusion_host="local", slicer_host="local")
    cfg.source = "test.toml"
    rep = doctor.diagnose(cfg, probe_for(M5, M5), "/repo", mcp_check=False)
    f = [f for f in rep.findings if f.area == "fusion host"][0]
    assert f.level == doctor.FAIL and "fusion_host" in f.fix


def test_unreachable_host_is_a_finding_not_a_crash():
    dead = {"echo ok": (255, "ERR timeout")}
    rep = doctor.diagnose(cfg_remote(), probe_for(M5, dead), "/repo")
    assert any(f.level == doctor.FAIL and "cannot reach" in f.msg for f in rep.findings)


def test_wrong_bambu_origin_is_flagged():
    m4 = dict(M4, **{"rev-parse": (0, "abc\nmain\nhttps://github.com/subhashdasyam/bambustudio-mcp")})
    rep = doctor.diagnose(cfg_remote(), probe_for(M5, m4), "/repo", mcp_check=False)
    assert any(f.level == doctor.WARN and "macOS-patched fork" in f.msg for f in rep.findings)


def test_parse_listener_and_suggested_config():
    assert doctor.parse_listener("COMMAND PID\nAutodesk 9 me\n") == "Autodesk"
    assert doctor.parse_listener("") == ""
    f = doctor.Facts(claude="/c")
    assert "<name" in doctor.suggest_config(f)
    f = doctor.Facts(fusion_running=True, studio_version="1")
    assert 'fusion_host = "local"' in doctor.suggest_config(f)
