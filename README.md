# claude-fusion-mcp

Design 3D-printable parts with **Claude Code + Autodesk Fusion + Bambu Studio**, from whichever computer you are on. Project-independent: a client for Fusion's built-in MCP server, a Fusion API helper library, a read-only print-readiness check, a Bambu Studio slice checker, host config/doctor/setup/tunnel tooling, the working rules, and a user-level Claude Code skill (`fusion-cad`).

- Fusion's MCP server is local-only (`127.0.0.1:27182/mcp`), so a machine without Fusion reaches it through an SSH tunnel.
- Bambu Studio's CLI is driven either directly or by the [macOS-patched fork of bambustudio-mcp](https://github.com/cmorss/bambustudio-mcp).
- Everything knows three **roles** (Claude host, Fusion host, slicer host) that can live on one machine or three.

## Architecture

```
                     ┌──────────────── Claude host (Claude Code + this repo) ─────────────────┐
                     │ bin/fusion  bin/printcheck  bin/slicecheck  bin/doctor  bin/setup       │
                     └───────┬───────────────────────────────┬──────────────────────┬──────────┘
        HTTP 127.0.0.1:27182 │                               │ stdio (local)        │ ssh + rsync (remote)
        (tunnel if remote)   │                               │ or stdio over ssh    │
                     ┌───────▼────────────┐        ┌─────────▼───────────────────────▼──┐
                     │ FUSION HOST        │        │ SLICER HOST                         │
                     │ Autodesk Fusion    │        │ Bambu Studio (CLI)                  │
                     │  MCP server :27182 │        │ ~/code/bambustudio-mcp (fork, uv)   │
                     │  (local only)      │        │ ~/bambu-mcp-work (workspace)        │
                     └────────────────────┘        └─────────────────────────────────────┘
   One machine can be any combination: e.g. an M4 laptop is all three; an M5 desktop is only the Claude host.
```

## Quick start

### Claude on the Fusion host (Fusion and Bambu Studio on this machine)
```bash
git clone <this repo> ~/code/claude-fusion-mcp && cd ~/code/claude-fusion-mcp
cp hosts.example.toml ~/.config/claude-fusion/hosts.toml   # set fusion_host = "local", slicer_host = "local", delete [hosts.m4]
bin/doctor                      # which machine is this, what works, exact fixes
bin/setup --dry-run && bin/setup   # claude mcp add -s user fusion / bambu
bin/install-skill               # the fusion-cad skill into ~/.claude/skills
```
In Fusion: Preferences > General > API > switch on **Fusion MCP Server**.

### Claude on another machine
```bash
# ~/.config/claude-fusion/hosts.toml names the Fusion/slicer host and its ssh target + key (see hosts.example.toml)
bin/doctor
bin/tunnel start                # 127.0.0.1:27182 -> Fusion host (optionally: bin/tunnel install-launchd)
bin/setup --dry-run && bin/setup
bin/install-skill
bin/sync-to-slicer parts/*.stl  # Bambu MCP tool paths are slicer-host paths
```
Start a new Claude Code session afterwards so it loads the MCP servers.

## Commands

| | |
|---|---|
| `bin/doctor [--json] [--no-mcp]` | this machine's name and roles; config, tunnel, Fusion, Studio, clone, MCP registrations; fix commands |
| `bin/setup [--dry-run] [--force]` | `claude mcp add -s user` for `fusion` and `bambu` for this machine's topology; fetches the fork onto the slicer host if missing |
| `bin/tunnel start|stop|status|keepawake|launchd-plist|install-launchd` | the SSH tunnel; keep the Fusion host awake; optional launchd agent (never installed by setup) |
| `bin/fusion script|shot|read|undo|state|params|timeline|documents|fetch` | Fusion MCP client, read-back, and `fetch` (copy exports from the Fusion host) (`fusion/client.py`) |
| `bin/printcheck CONFIG.py` | read-only print-readiness check of the live document, incl. the assembly insertion-path sweep (`printcheck/`; exit 3 on a SWEEP FAIL) |
| `bin/slicecheck STL_DIR` | Bambu Studio slices with auto supports, report in md + json (`slicecheck/`) |
| `bin/sync-to-slicer FILES` | copy parts to the slicer host |
| `bin/install-skill` | symlink `skills/fusion-cad` into `~/.claude/skills` |
| `make check` | tests (no Fusion needed) |

## Layout

```
core/         host config (hosts.toml), command running over ssh, doctor, setup
fusion/       client.py (MCP client + CLI), lib/ (Fusion API helpers, prepended to scripts), scripts/ (read-back)
printcheck/   engine.py + edges.py + sweep.py (run inside Fusion, read-only), run.py, orient_stl.py, stl_overhangs.py
slicecheck/   slicecheck.py (CLI), _remote.py (runs on the slicer host)
tunnel/       tunnel.py: ssh tunnel, keep-awake, launchd plist
bin/          wrappers
docs/         machines, workflow, review, printing, fusion-api-pitfalls, bambu-mcp
skills/       fusion-cad (SKILL.md + reference/)
examples/     tablet-stand/ (a pointer and the printcheck config of the first project)
tests/
```

## Docs

[machines](docs/machines.md) (roles, config, tunnel, keep awake, crash recovery) · [workflow](docs/workflow.md) (the turn-based loop) · [review](docs/review.md) (looks / strength / printability) · [printing](docs/printing.md) (support policy, angles, orientation) · [Fusion API pitfalls](docs/fusion-api-pitfalls.md) · [Bambu MCP fork](docs/bambu-mcp.md) · agents: [AGENTS.md](AGENTS.md).

## Library use

Fusion scripts cannot import local files, so the helper library is **prepended**:

```bash
bin/fusion script my_edit.py --lib --autosave "widen the arm" --guard myproj:mark
```
`my_edit.py` defines `run(context)` and may use `pv`, `Sk`, `extrude`, `circ_pattern`, `revolute_joint`, `section`, `export_stl`, `autosave`, ... (mm everywhere). Stamp your document once with `mark_document('myproj', 'mark')` and pass `--guard` so scripts refuse other documents.

Nothing here has been verified by a test print; slicer numbers are estimates.

## Licence / provenance

Extracted from a tablet-stand project (2026-11-30; see `examples/tablet-stand`). The Bambu MCP server is a separate AGPL project (fork linked above); this repo does not copy its code.

## Install on a machine

```bash
git clone git@github.com:cmorss/claude-fusion-mcp.git ~/code/claude-fusion-mcp
~/code/claude-fusion-mcp/bin/install-skill
~/code/claude-fusion-mcp/bin/doctor
```

Update with `git -C ~/code/claude-fusion-mcp pull --ff-only`. The repo is private (`cmorss/claude-fusion-mcp`); `hosts.toml` (per-machine config) is git-ignored. The Bambu Studio MCP server is the public fork [cmorss/bambustudio-mcp](https://github.com/cmorss/bambustudio-mcp) (branch `macos-experiment`), cloned at `~/code/bambustudio-mcp` on the slicer host.
