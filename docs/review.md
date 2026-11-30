# The review routine (after every build or edit step)

**Numbers do not replace looking.** Interference, bounding boxes, volumes and printcheck passed on three real problems on the first project (the arm built on the wrong side, enlarged windows that ate 70% of a snap tongue, coves and near-flat overhangs inside a socket) and a human found each by eye. Do all three parts below, every time, in this order, and report each.

## 1. Looks right (whole assembly, then every interface)
- Screenshot the WHOLE assembly from **fixed, repeatable cameras** (front 3/4, side, plan; `set_camera`/`bin/fusion shot`), beside a reference render or photo if there is one. Ask plainly: *does this look right?* Wrong side, wrong height, mirrored, missing, oversized, parts floating.
- Then **close-ups of every interface** where one part meets or enters another (screwed, pinned, glued, snapped, sliding). Look for gaps, steps, leftover cuts sized for an earlier version of the other part, unwanted see-through. Use section views through the interface (`section('x', offset)`).
- The viewport draws shells semi-transparent ("shaded with hidden edges"): good for debugging, bad for judging a surface; use a section or the plain shaded style.
- **Mating features are driven from the same parameters** so one cannot change without the other. If an interface needed two edits, make it one parameter.

## 2. Strength
- Follow the **load path** from where the load enters to where it leaves (e.g. tablet > cradle > disc > screws > pivot > arm > tenon > base). Name the weak points.
- Look for: thin or cut-away sections, features that remove load-bearing material, tiny bridges, sharp inside corners on loaded parts (fillet them), the layer direction versus the load (layers are weak across), short engagement lengths, single fasteners.
- Do the arithmetic for the one or two critical sections (bending stress or strain at the root of a snap tongue, bearing on a short tenon) and state the assumptions (material, modulus, deflection). Mark it as an estimate: nothing here is a test print.

## 3. Printability (in print orientation)
- A **section through every hollow part**: coves, pockets, flat ceilings, slivers, closed cavities, anything that needs supports.
- `bin/printcheck CONFIG.py` (read-only, <1 s with heavy groups suppressed): overhangs, knife edges, thin walls, must-be-in/out-of-solid probes, interference across the joint range. A triage list, not a gate; accepted exceptions go in the project's allow-list with a reason.
- `bin/slicecheck STL_DIR` on the slicer host: grams of auto supports and where. Fix what it flags **in the CAD model** (steeper faces, chamfers, teardrops), not in the slicer. See docs/printing.md for the support policy.
- Design to need no supports: fill coves with solid that slopes at >= 45 degrees (aim 50-55) and meets the wall cleanly rather than leaving pockets.

## Report format
Looks: what you looked at (which views, which interfaces) and what you saw. Strength: the load path and the weakest point with the number. Printability: printcheck line, slicer grams/where. Then what is **not** verified (no test print, assumptions).
