# Fusion API pitfalls (learned the hard way, Fusion 2706.x)

Scripts run through `fusion_mcp_execute` with `featureType: "script"`: Python with `adsk.core`/`adsk.fusion`, must define `run(context)`, `print()` comes back. Scripts cannot import local files: `client.py script --lib` prepends `fusion/lib/*.py`.

## Units and expressions
- The API is in **cm and radians**; `fusion/lib` helpers take mm. `pv(name)` returns mm for lengths, radians for angles.
- **`pi` is not a constant in expressions**; it silently evaluates to 0. Write 3.14159265. `sqrt`, `sin(tilt)`, `floor`, `ceil`, `^` work.
- Unitless user parameters need unit `''`. Angles `deg`.
- `adsk` docs over MCP (`apiDocumentation`) return no text. Learn signatures from `obj.__doc__` / `help()` inside a read-only script.

## Sketches
- **XZ plane sign flip**: on an XZ-plane sketch, sketch y = -world Z. `addByEndPoints` for arcs sweeps counter-clockwise in *sketch* space. An elliptical arc drew the wrong quadrant for exactly this reason (it showed up as two profiles of odd area).
- Overlapping profiles: pick by area (`profile_by_area`), or make a separate cut. The neck polygon covered half a ring bore, so the bore had to be its own cut.
- Fully constrain sketches with named-parameter dimensions (`Sk.dim`, `fix_poly`); anchor to projected geometry (`anchor`). Raw coordinates go stale.

## Features
- **Symmetric extrude distance is the HALF length** each side, not the total.
- `Path.create` fails (`getObjectPath`) for sketch curves in any component but the root. Build plane chains from offset planes + `setByTwoPlanes` axis + `setByAngle` plane.
- **Pattern compute types**: circular patterns need `Identical` (Optimized silently drops holes with no error); rectangular patterns need `Optimized` (Identical fails "no pattern instances could be intersected"); `Adjust` is always right but 2-5x slower. A bad compute type fails **silently**: verify by removed volume. A rectangular pattern *of* a circular pattern fails; a circular pattern of a rectangular one works. Do not put a join and a cut in one pattern.
- Pattern instances near a feature cannot be suppressed one by one via the API ("Didn't roll editing feature back").
- `Hole` features need `isDefaultDirection = False` when the sketch normal points into the material ("No target body found").
- Chamfer is `addEqualDistanceChamferEdgeSet` (the error message tells you if you typo it). `Line3D` has no `.direction`.
- A feature whose rebuild fails leaves stray bodies and later features in error. **Undo; do not "set it back"** (it does not heal).
- Deleted components keep their name: the replacement becomes `Name (1)`. Occurrences pinned by joints or rigid groups are silently not deleted: delete the joints/groups first (`new_comp` does).
- Slow features (3,000-hole patterns, ~1 s each) go last and into a named, suppressible timeline group.

## Joints
- A revolute joint made from two **points** takes its angle about the joint **Z axis**, not the rotation axis. Make the joint geometry from the two hole **edges** (`circle_edge`, `revolute_joint`) so the axis is along the hole.
- `isFlipped` and the sign of the angle (`'-tilt'`) are found by reading `occurrence.transform2` back, not by looking. `offset` compensates a centre difference along the axis.
- `joint.angle` takes an expression, so the pose follows a user parameter. **Limits are plain numbers** (radians) measured from the build pose: they go stale if the parameter changes.
- `rigidGroups.add` once per group.

## Views, sections, exports
- `section()`: plane YZ with distance as a plain float, works headless. Camera `viewExtents` in cm.
- **`show_only()` switches light bulbs and the save keeps them**: a STEP exported afterwards contains only the visible parts (128 KB instead of 10 MB). Call `show_all()` before exporting.
- A STL export is per body in component space (print orientation is applied afterwards by `orient_stl.py`). Exports land on the Fusion host (`~/fusion-export`); copy them back with scp/rsync.
- Never leave a heavy group suppressed when exporting (the export then lacks those features): check before.

## UI and crashes
- **Never open or terminate dialogs/commands from scripts.** `ui.commandDefinitions.itemById('Extrude').execute()` then `ui.terminateActiveCommand()` from another script was the last thing done before Fusion exited. While a dialog is open, modifying scripts are refused (read-only still run).
- `ui.activeCommand` is `SelectCommand` when idle (it may read `OrbitCommand` while Charlie orbits).
- Save before any risky action; keep a `state --save` snapshot.
- Output is capped at 1 MiB (see workflow.md); keep prints small.

## Boolean checks on temporary bodies (assembly sweep)
- `TemporaryBRepManager.booleanOperation(target, tool, type)` changes the TARGET only; the tool can be reused across calls. Copy the moving part (`tbm.copy(body_proxy)`: a proxy is already in world position), `tbm.transform(copy, matrix)` to slide it, and intersect it with the (once-copied) other bodies. An empty intersection raises `RuntimeError`: treat that as 0.
- Intersection volume comes back in cm3 (x1000 for mm3). Face contact (a part sitting on another) gives 0, not noise; a 0.005 mm3 result is numeric noise.
- Do not name a config variable `_n` or `_v`: the engine's own loop leaves values in them.
