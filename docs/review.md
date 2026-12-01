# The review routine (after every build or edit step)

**Numbers do not replace looking.** Interference, bounding boxes, volumes and printcheck passed on three real problems on the first project (the arm built on the wrong side, enlarged windows that ate 70% of a snap tongue, coves and near-flat overhangs inside a socket) and a human found each by eye. Do all the parts below, every time, in this order, and report each.

## 1. Looks right (whole assembly, then every interface)
- Screenshot the WHOLE assembly from **fixed, repeatable cameras** (front 3/4, side, plan; `set_camera`/`bin/fusion shot`), beside a reference render or photo if there is one. Ask plainly: *does this look right?* Wrong side, wrong height, mirrored, missing, oversized, parts floating.
- Then **close-ups of every interface** where one part meets or enters another (screwed, pinned, glued, snapped, sliding). Look for gaps, steps, leftover cuts sized for an earlier version of the other part, unwanted see-through. Use section views through the interface (`section('x', offset)`).
- The viewport draws shells semi-transparent ("shaded with hidden edges"): good for debugging, bad for judging a surface; use a section or the plain shaded style.
- **Mating features are driven from the same parameters** so one cannot change without the other. If an interface needed two edits, make it one parameter.

## 1b. Can it be assembled? (insertion paths and tool access)
A static interference check of the assembled pose says nothing about getting there: on the first project (a tablet stand) the ballast cup had no overlap with the shell in place and still could not be pushed in (a sleeve stepped round each shell boss at the bottom and came back out above it: 15 mm3 of overlap after 1 mm of travel, ~290 mm3 mid-way). A human found it; the numbers had all passed.
- **Sweep every insertion path** with the printcheck assembly sweep (`printcheck/sweep.py`; config `MOVES` in the project's printcheck config, one entry per part that slides, screws, snaps or presses on: `part` (or a list of parts that move as one group), `direction` (world axis, vector or callable: a component's own axis), `distance_mm`, `step_mm`, `relative_to` = the parts already assembled at that point). The sweep copies the part with `TemporaryBRepManager`, slides it step by step from `distance_mm` away to its modelled position and measures the intersection volume with every other visible solid. Any step above the tolerance (0.01 mm3) prints `SWEEP FAIL ...` (first step, peak, which part) and makes `bin/printcheck` exit 3. Read-only, headless, ~1 s per move.
- **Follow the assembly order**: `relative_to` lists only what is in place when the move happens (the lid goes on the cup before the cup is in the shell; the arm goes in before the disc is fitted).
- **Snap-fits and press-fits are meant to overlap**: give the move `expect_mm3` (a budget a little above the measured overlap) and a `note`; the sweep then fails only if something else gets in the way or the overlap grows. Write down why the number is that number.
- **Calibrate on a known-bad case**: before trusting a new move, run it with a deliberately wrong direction (it must FAIL), and when you fix a defect, run the sweep on the old geometry first (it must FAIL) and on the new one (PASS).
- **Every fastener must be reachable with a tool, in assembly order.** For each screw, bolt, nut, insert and glue joint: say which step it is done in, from which side, which tool (driver, hex key, nut driver, soldering iron for heat-set inserts) and that the tool and your hand can get there with the parts that are already in place (a head under a part that goes on later is a defect; a nut pocket you cannot reach is a defect). Section the interface once with the tool drawn in if in doubt.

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
Looks: what you looked at (which views, which interfaces) and what you saw. Assembly: the sweep line per move (clear or the SWEEP FAIL line) and the fastener order. Strength: the load path and the weakest point with the number. Printability: printcheck line, slicer grams/where. Then what is **not** verified (no test print, assumptions).
