#!/usr/bin/env python3
"""sync-to-slicer: rsync part files to the slicer host (no-op copy for a local slicer)."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core import config as cfgmod, hostrun  # noqa: E402


def main(argv):
    dest = None
    if "--to" in argv:
        i = argv.index("--to")
        dest = argv[i + 1]
        del argv[i:i + 2]
    if not argv:
        print(__doc__)
        return 2
    cfg = cfgmod.load()
    host = cfg.slicer
    home = hostrun.run(host, "echo $HOME").stdout.strip()
    dest = (dest or cfg.bambu_workspace.rstrip("/") + "/parts").replace("~", home, 1)
    hostrun.run(host, "mkdir -p %s" % dest)
    for p in argv:
        src = Path(p).expanduser()
        if not src.exists():
            print("missing: %s" % p)
            return 1
        hostrun.rsync_to(host, str(src) + ("/" if src.is_dir() else ""), dest + "/" + (src.name if src.is_dir() else ""))
        print("%s  ->  %s:%s/%s" % (src, host.name, dest, src.name))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
