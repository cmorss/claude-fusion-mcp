from core import config


SAMPLE = '''
# comment
fusion_host = "m4"
slicer_host = "local"      # trailing comment
fusion_port = 28000
bambu_allowed_versions = "02.08.02.61"

[hosts.m4]
target = "me@box.local"
key = "~/.ssh/k"
port = 2222
'''


def test_fallback_parser_matches_tomllib():
    data = config.parse_toml(SAMPLE)
    assert data["fusion_host"] == "m4" and data["fusion_port"] == 28000
    assert data["hosts"]["m4"]["port"] == 2222
    try:
        import tomllib
    except ImportError:
        return
    assert tomllib.loads(SAMPLE) == data


def test_load_and_env_override(tmp_path):
    p = tmp_path / "hosts.toml"
    p.write_text(SAMPLE)
    cfg = config.load(p, environ={})
    assert cfg.fusion.target == "me@box.local" and cfg.slicer.is_local
    assert cfg.fusion_url == "http://127.0.0.1:28000/mcp"
    cfg = config.load(p, environ={"CFM_FUSION_HOST": "local", "CFM_FUSION_PORT": "27182"})
    assert cfg.fusion.is_local and cfg.fusion_port == 27182


def test_defaults_are_all_local(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "config_paths", lambda: [tmp_path / "nope.toml"])
    cfg = config.load(environ={})
    assert cfg.fusion.is_local and cfg.slicer.is_local and cfg.fusion_port == 27182


def test_unknown_host_is_an_error(tmp_path):
    p = tmp_path / "h.toml"
    p.write_text('fusion_host = "ghost"\n')
    try:
        config.load(p, environ={})
    except KeyError as e:
        assert "ghost" in str(e)
    else:
        raise AssertionError("expected KeyError")


def test_ssh_argv_has_key_and_port():
    h = config.Host("m4", target="me@box", key="~/.ssh/k", port=2222)
    argv = h.ssh_base()
    assert argv[-1] == "me@box" and "-p" in argv and "IdentitiesOnly=yes" in argv
