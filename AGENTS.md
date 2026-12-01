# AGENTS.md: rules for agents using this repo

Applies to any agent (Claude Code, a subagent, another tool) that designs or checks 3D-printable parts with Fusion and Bambu Studio. A Claude Code skill with the same content is in `skills/fusion-cad` (`bin/install-skill`).

## First: which machine is this?
Run `bin/doctor`. Roles: **Claude host** (where you run), **Fusion host** (Autodesk Fusion with its MCP server on, `127.0.0.1:27182/mcp`, local connections only), **slicer host** (Bambu Studio installed). One machine can hold several. Config: `~/.config/claude-fusion/hosts.toml` (`local` or an ssh host). Charlie's machines: M5 `DeathStar` (Claude only), M4 `M4-Max-64G-Macbook.local` (Fusion + Bambu Studio + Claude). Fusion elsewhere = `bin/tunnel start`. All Bambu MCP tool paths are slicer-host paths: `bin/sync-to-slicer`. Do not start work while doctor reports FAIL; do not edit hosts.toml to hide a failure.

## Do
- **Read state first** (`bin/fusion state`), diff against your last snapshot, keep hand edits.
- **Edit by feature/parameter name**, never by timeline index. Unique names for new features.
- **Mates are parameter-driven**: dimensions as expressions of named user parameters; anchor sketches to projected geometry.
- **One script = one undo step.** Say how many undos you did.
- **Save often** (`--autosave`, or `autosave()` at the end of a script). Snapshot with `state --save`.
- **Suppress heavy features while editing** (named timeline group), unsuppress before inspecting, printcheck or exporting.
- **Review after every step** (docs/review.md): (1) looks right: whole-assembly fixed-camera views AND a close-up/section of every interface; (2) strength: load path, sharp corners, thin sections; (3) printability: sections of hollow parts, `bin/printcheck`, `bin/slicecheck`. **Numbers do not replace looking.**
- **Check it can be assembled** (review step 1b): list every insertion path in the project's printcheck `MOVES` (`printcheck/sweep.py` slides each part into place and measures the overlap; `SWEEP FAIL` = fix the geometry), and check every fastener is reachable with a tool in assembly order. A clean interference check of the final pose does not mean the parts go together.
- **Joints:** when a feature merges into a wall or another feature, sink it in at least about half its radius or fillet the joint (a cylinder that only grazes a surface leaves knife-edge slivers and narrow crevices); fillet inside corners on anything in the load path. Accept a printcheck knife/crevice finding only per item (`ACCEPT_ITEMS`: reason + evidence, after a close-up render and a load-path check), never by region.
- Verify every pattern by removed volume (a wrong compute type drops holes silently).
- Keep script output small (the server returns at most 1 MiB, cumulatively; the client reads a file fallback).
- Report what you did, what the review found, and what is **not** verified. Nothing is verified until printed.

## Support policy (Charlie's rule)
Minimal supports; supports are acceptable. **Only the slicer's auto-generated supports**; per-object settings (on/off, type, threshold, build-plate-only, interface) are fine. **Never** support painting, enforcers/blockers, modifier or negative volumes for supports, or supports modelled into the part. Do not use the Bambu MCP's support-painting or region-editing tools on real parts. Fix flagged overhangs in the CAD model: >= 45 degrees from horizontal, but Studio flags exactly 45.0, so design **46+ (aim 50-55)**; chamfers; teardrop holes. Report support grams and where. See docs/printing.md.

## Don't
- **Don't open or terminate dialogs/commands from scripts** (probable cause of the one Fusion crash). If `activeCommand` is not `SelectCommand`, ask Charlie to close the dialog.
- **Don't paint, enforce or model supports**; don't call `open_in_studio` (launches the GUI on the slicer host); don't use `edit_regions` with `layer_heights`/`height_range` on Studio 02.08.02.61 (segfault).
- **Don't rebuild from scratch over a hand-edited model.** Build scripts that call `new_comp()` delete and recreate components: empty documents only.
- **Don't "set a parameter back" after a failed rebuild**; undo instead.
- **Don't touch documents other than the one in hand.** Use `--guard`. Don't close or save over Charlie's documents unasked. New work: new document.
- **Don't relaunch Fusion** if it crashes. Pause all agents, stop, report to Charlie (docs/machines.md). Don't retry in a loop.
- **Don't run two agents that write to Fusion at once**, and don't leave `show_only()` visibility changes in a document you will export (call `show_all()`).
- Don't change MCP registrations of other projects; `bin/setup` registers at user scope under the names `fusion` and `bambu` only.
- Don't commit tokens, ssh keys or `hosts.toml`.

## Subagents
They do not see these rules. Put in their brief: this file's path, `bin/doctor` first, the Do/Don't lists above (especially the support policy, "never open dialogs", "never relaunch Fusion", "one Fusion writer at a time"), and the review routine.

## Where things are
- Fusion client/CLI `fusion/client.py`; helper library `fusion/lib/` (core, sketch, features, joints, view; mm units; concatenated before your script by `--lib`).
- Print check `printcheck/` (config per project, example in `examples/tablet-stand/printcheck_config.py`; `sweep.py` = assembly insertion-path sweep, `MOVES` in the config); slice check `slicecheck/`.
- Bambu MCP server: fork https://github.com/cmorss/bambustudio-mcp (branch `macos-experiment`), clone `~/code/bambustudio-mcp` on the slicer host; docs/bambu-mcp.md.
- Tests: `make check` (no Fusion needed). Keep `fusion/lib` and `printcheck/engine.py` compiling (a test checks it) and never add imports of local files to Fusion-side code.
