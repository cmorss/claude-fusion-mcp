# Example: the tablet stand

The first project built with this setup (2026-11-30): a weighted stand with a tilting cradle for a Galaxy Tab, modelled in Fusion by Claude through the MCP server, 8 printable parts, parametric (about 170 user parameters), joints, a perforated shell. **The project lives in `~/code/home-assistant/kiosk/stand`** (`fusion/` build and edit scripts, `slicecheck/` reports, `FUSION-NOTES.md` with the full lessons and the verdict). This folder only points to it and keeps the printcheck config as an example.

- `printcheck_config.py`: the per-project config for `bin/printcheck`: print orientations of the 8 parts, must-be-in/out-of-solid probes (tunnel end, bolt seat, snap tongues, USB-C keep-out ...), allow-list, a tilt sweep 0/12/25 degrees, `min_angle = 46`.
- What the project teaches (all folded into `docs/`): turn-based editing with hand edits in between; parameter-driven mates; the review routine; the support policy; Studio's 45.0 degree support threshold (design 46+); the pattern compute types; joints from edges; suppressing a 3,000-hole group while editing; per-object "supports off" for a perforated shell.
- Its numbered scripts (`01_params.py` ... `31_arm_teardrop_and_neck.py`) are examples of a scripted build (rebuild from nothing) and of edits on top of a live design by feature name (`18_arm_mouth_fix.py`, `21_tongue_fix.py`, `28`-`31`).
