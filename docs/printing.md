# Printing: support policy, angles, orientation

## Support policy (Charlie's rule, 2026-11-30)

- Goal: parts that print nicely with **minimal supports**. Supports are acceptable; design them out wherever it is cheap.
- **Only the slicer's auto-generated supports.** Tuning them per object is fine: supports on/off, type (tree/normal, auto), threshold angle, build-plate-only, interface layers, distances.
- **Never custom supports:** no support painting, no enforcers or blockers, no modifier or negative volumes for supports, no support structures modelled into the part in Fusion. This includes the Bambu MCP tools that paint supports or edit regions: do not use them on real parts.
- When a part needs supports, report **where and how many grams** and fix it in the Fusion design, not in the slicer.
- **A per-object "supports off" setting is the right answer** when the only support a part would get is inside small bridgeable holes (a perforated shell: all its auto support sat inside 2.6 mm holes that bridge fine). It is a per-object setting of the auto supports, so it fits the policy. In `slicecheck` give that part `"auto_process": {"enable_support": "0"}`.

## Angles

- Design every downward face at **>= 45 degrees from horizontal**, aim **50-55**. Chamfer under lips and ledges; use teardrop (not round) horizontal holes; fill coves with solid sloping >= 45 degrees.
- **Bambu Studio's auto supports flag faces at EXACTLY 45.0 degrees.** A true 45 degree bevel made supports *worse* on the first project (cradles 3.3 g -> 4.6 g). Measured on a stretched copy of a shell: 45.6 degrees still gave 62 g, 46.4 degrees 35 g, 50 degrees 35 g. So **faces need about 46 degrees or more to clear the threshold**; use 50-56 for new ramps. printcheck's `min_angle` (config `CFG`) should be 46 for Bambu Studio.
- Mesh helpers: `printcheck/stl_overhangs.py bands DIR` (area by angle band, 40-47 is the "near the threshold" band) and `clusters DIR part` (connected clusters of near-threshold faces: where a support will grow).
- A steeper roof can be bounded by geometry (apex under a dome, base above a neighbouring part). When 50-55 is not reachable, move the neighbouring dimension (a tenon length, a part height) by parameter instead of accepting 45.

## Bridges
Flat ceilings up to ~10 mm across bridge acceptably on a well-tuned printer (printcheck lists them as BRIDGE, not overhang). A bed-side recess a few layers deep is a bridge over empty bed: drop it or move it. Insert bores (3-4 mm) are accepted small bridges. Closed cavities with a flat ceiling are not accepted: slope the ceiling.

## Orientation
Each printable part has a print orientation recorded in the project's printcheck config (`PARTS[...]['rot']`): the rotation that puts the intended face on the bed. Orient STLs (`printcheck/orient_stl.py`) with that same table so printcheck, the STLs and the slicer agree. Pick: the largest flat face down; layers running along the load (layer lines are the weak direction); no support-needing features facing down; thin cantilevers bending in the layer plane; sharp lips pointing up. Everything must fit the bed (256 mm for an X1C).

## Materials and settings (starting points only)
Slice with the Bambu system presets (X1 Carbon 0.4 nozzle, 0.20 mm Standard, Textured PEI, Bambu PLA Basic or PETG HF); `slicecheck --spec` changes them. Treat grams, time and support numbers as estimates; **nothing is verified until printed**.
