import json
import sys
from dataclasses import asdict

from . import config as cfgmod
from . import doctor


def main(argv):
    cfg = cfgmod.load()
    rep = doctor.diagnose(cfg, doctor.Probe, str(cfgmod.REPO), mcp_check="--no-mcp" not in argv)
    if "--json" in argv:
        print(json.dumps({"machine": asdict(rep.machine) | {"roles": rep.machine.roles}, "config": rep.config_source,
                          "findings": [asdict(f) for f in rep.findings], "ok": rep.ok}, indent=1))
    else:
        print(doctor.render(rep))
    return 0 if rep.ok else 1
