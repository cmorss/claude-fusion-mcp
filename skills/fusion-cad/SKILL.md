---
name: fusion-cad
description: Design, model, edit, review, slice or 3D print a part or assembly with Autodesk Fusion (via its MCP server) and Bambu Studio, for any project. Use whenever the request is to design/model/CAD a part, change a Fusion design, check printability, supports or overhangs, slice with Bambu Studio, drive Fusion from Claude, or set up Fusion/Bambu MCP on a machine (local or over SSH). Covers which machine runs what, the turn-based edit loop, the three-part review, the support policy and Fusion API pitfalls.
---

# fusion-cad: design 3D-printable parts with Claude + Fusion + Bambu Studio

Project-independent. The tooling lives in **`~/code/claude-fusion-mcp`** (read its `AGENTS.md`, it has the same rules in repo form). The Bambu Studio MCP server is the macOS-patched fork **`cmorss/bambustudio-mcp`** (public, default branch `macos-experiment`, clone at `~/code/bambustudio-mcp` on the slicer host). Both are on GitHub: the tooling is the **private** repo `cmorss/claude-fusion-mcp`. If it is missing on this machine: `git clone git@github.com:cmorss/claude-fusion-mcp.git ~/code/claude-fusion-mcp && ~/code/claude-fusion-mcp/bin/install-skill`. If it is there but may be stale: `git -C ~/code/claude-fusion-mcp pull --ff-only`. Per-machine config (`~/.config/claude-fusion/hosts.toml`) is never in git; `bin/doctor` says how to create it.

## Step 1 (always): find out which machine you are on
```
~/code/claude-fusion-mcp/bin/doctor
```
It prints this machine's name and roles and checks config, tunnel, Fusion, Bambu Studio, the clone and the MCP registrations, with the exact fix command for each problem. Do not guess the topology; do not start work while it reports FAIL.

There are three **roles**, and one machine can hold several:
- **Claude host**: where Claude Code runs (this machine).
- **Fusion host**: runs Fusion Desktop with Preferences > General > API > Fusion MCP Server on. Serves `127.0.0.1:27182/mcp`, local connections only.
- **Slicer host**: has Bambu Studio installed; the Bambu MCP server and `slicecheck` run there.

Today: **M5 `DeathStar`** = Claude host only. **M4 `M4-Max-64G-Macbook.local`** = Fusion host + slicer host (+ Claude host if Claude runs there). Charlie may run Claude on either; per-machine config is `~/.config/claude-fusion/hosts.toml` (`fusion_host`/`slicer_host` = `local` or an ssh host name). Details and the two setups: [reference/machines.md](reference/machines.md).
- Claude on the Fusion host: connect to `http://127.0.0.1:27182/mcp` directly.
- Claude elsewhere: `bin/tunnel start` (ssh -L to the Fusion host), same URL. Bambu MCP runs over stdio through ssh; part files must be synced to the slicer host (`bin/sync-to-slicer`), and **all Bambu tool paths are slicer-host paths**.
- First time on a machine: `bin/setup --dry-run` shows the `claude mcp add -s user ...` commands; `bin/setup` applies them (then start a new session). The tunnel as a launchd agent is optional (`bin/tunnel install-launchd`); never install it unasked.

## Tools (all under `~/code/claude-fusion-mcp/bin`)
| Command | Does |
|---|---|
| `fusion state [--save F / --diff F]`, `params`, `timeline`, `documents` | read-only read-back of the live document |
| `fusion script FILE [--lib] [--readonly] [--autosave MSG] [--guard G:N]` | run a Fusion API script (`--lib` prepends `fusion/lib`: sketches, features, joints, views, export) |
| `fusion shot OUT.png [W H]`, `fusion undo`, `fusion fetch REMOTE LOCAL` | screenshot, undo one step, copy exports from the Fusion host |
| `printcheck CONFIG.py [--tag T] [--no-sweep]` | read-only print-readiness check (overhangs, knife edges, crevices, thin walls, probes, joint sweep, assembly insertion-path sweep) |
| `slicecheck STL_DIR [--only a,b] [--spec F]` | Bambu Studio CLI slices on the slicer host: grams, support grams and where |
| `sync-to-slicer FILES` | copy parts to the slicer host |
| `tunnel start/stop/status/keepawake` | tunnel to Fusion; hold the Fusion host awake |

If the Fusion MCP tools (`mcp__fusion__*`) are loaded in the session, use them; otherwise `bin/fusion`. Both reach the same server.

## The loop (details: [reference/workflow.md](reference/workflow.md))
**Read state first, edit by name, drive dimensions from user parameters, one script = one undo, save every step, suppress heavy features while editing, review, report.** Never rebuild from scratch over a hand-edited model; after a failed rebuild undo instead of "setting it back"; never open or terminate dialogs from scripts; never touch a document that is not the one in hand (guard it). Check `activeCommand` before writing; if a dialog is open, ask Charlie to close it.

## Review after every build or edit step ([reference/review.md](reference/review.md))
1. **Looks right**: whole-assembly screenshots from fixed cameras, then a close-up and a section of EVERY interface between parts.
1b. **Can it be assembled?** `printcheck` also sweeps every insertion path (`MOVES` in the project config, `printcheck/sweep.py`: slide each part to its place in steps and measure the overlap; `SWEEP FAIL` = it cannot be put together) and check that every fastener is reachable with a tool in assembly order.
2. **Strength**: follow the load path; sharp inside corners, thin sections, short engagements; do the arithmetic for the critical section.
3. **Printability in print orientation**: section through every hollow part, `printcheck`, `slicecheck`.
**Joints rule:** when a feature merges into a wall or another feature, sink it in at least about half its radius or fillet the joint (a cylinder that only grazes a surface leaves knife-edge slivers and narrow crevices); fillet inside corners on anything in the load path. `printcheck` lists knife edges and crevices (void wedge < 60 deg, severe < 30); read the ACCEPTED lines, accept only per item (`ACCEPT_ITEMS` with reason and evidence, after a close-up render and a load-path check), never by region.
Numbers (interference, volumes, printcheck) **do not replace looking**; humans found problems by eye that all numeric checks passed. Pass this checklist into every subagent that builds CAD.

## Support policy (Charlie's rule; [reference/printing.md](reference/printing.md))
Minimal supports; supports are OK. **Only the slicer's auto-generated supports**; per-object settings (on/off, type, threshold, build-plate-only, interface) are fine. **Never** painted, enforced, blocked, modifier-volume or modelled supports, and do not use the Bambu MCP's support-painting or region-editing tools on real parts. Fix flagged areas in the Fusion design: faces >= 45 degrees from horizontal and, because Studio flags exactly 45.0, **46+ (aim 50-55)**; chamfers; teardrop holes. If the only support a part needs is inside small bridgeable holes, set supports OFF for that object.

## Pitfalls ([reference/fusion-api-pitfalls.md](reference/fusion-api-pitfalls.md))
Units are cm; `pi` is 0 in expressions; XZ sketch y = -Z; symmetric extrude is the half length; circular patterns need Identical, rectangular Optimized (a wrong one drops holes silently, verify volumes); joints from edges not points; `Path.create` fails outside the root component; slow features last and suppressible; `show_only` visibility is saved (restore before export); the server returns at most 1 MiB of output in total (the client falls back to a file), so keep prints small.

## Keeping the remote host awake
A laptop Fusion/slicer host sleeps when the lid closes and everything stops. `bin/tunnel keepawake start [hours]` holds it awake (caffeinate over ssh); keep it plugged in. `doctor` reports sleep and tunnel state.

## When Fusion crashes (it has)
1. **Pause every agent** that talks to Fusion. Do not retry in a loop; do **not** relaunch Fusion yourself.
2. Symptom: connection reset, nothing on port 27182 on the Fusion host, only `ADPClientService` still running. Tunnel and host are fine.
3. **Tell Charlie**; he reopens Fusion and signs in.
4. Reopen the document, then compare it with the last snapshot (`fusion state --diff snap.json`) and your notes to see what the last save contains. Build steps end with a save, so usually only time is lost.
Details: [reference/machines.md](reference/machines.md).

## Delegating to subagents
Delegate heavy or repetitive work (build scripts, slicing runs, batches of screenshots) to subagents when it helps, and **put these rules in their brief**, because they do not see this skill: the repo path and `bin/doctor` first; the loop (read state, edit by name, parameters, one script = one undo, save); never rebuild over hand edits; never open dialogs; never touch other documents; never relaunch Fusion and stop and report if it crashes; the three-part review incl. looking at every interface; the support policy above (auto supports only, no painting/enforcers, no `open_in_studio`, no region editing); all Bambu paths are slicer-host paths; keep script output small. Run at most ONE agent that writes to a Fusion document at a time.

## Reference files
[reference/machines.md](reference/machines.md) | [workflow.md](reference/workflow.md) | [review.md](reference/review.md) | [printing.md](reference/printing.md) | [fusion-api-pitfalls.md](reference/fusion-api-pitfalls.md) | [bambu-mcp.md](reference/bambu-mcp.md). A worked project (a tablet stand, 31 scripts, a printcheck config) is described in `examples/tablet-stand/`.
