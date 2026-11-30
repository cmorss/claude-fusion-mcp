# Machines: which computer does what

Three **roles**. One machine can hold more than one, and the setup must not care which.

| Role | What it is | Needs |
|---|---|---|
| **Claude host** | where Claude Code runs | `claude`, this repo, `ssh` + `rsync` if the other roles are elsewhere |
| **Fusion host** | where Autodesk Fusion Desktop runs | Fusion running and signed in; Preferences > General > API > **Fusion MCP Server** on. It serves Streamable HTTP on `127.0.0.1:27182/mcp`, **local connections only, no auth** |
| **Slicer host** | where Bambu Studio is installed | Bambu Studio, `uv`, a clone of the bambustudio-mcp fork |

## Today (Charlie's machines)

| Machine | Roles | Notes |
|---|---|---|
| **M5**, `DeathStar` (the desktop Mac) | Claude host only | no Fusion, no Bambu Studio |
| **M4**, `M4-Max-64G-Macbook.local` | Fusion host, slicer host, **and** Claude host | Fusion, Bambu Studio 02.08.02.61, Claude Code. A laptop: lid shut = asleep = everything stops |

SSH from the M5 to the M4: `ssh -i ~/.ssh/id_ed25519_m4max -o IdentitiesOnly=yes cmorss@M4-Max-64G-Macbook.local`.
The M4 reaches the M5 with its default key: `cmorss@DeathStar.local`.
GitHub: both authenticate to GitHub with git over ssh as `cmorss` (on the M4, `gh`'s token had expired on 2026-11-30: `gh auth login`).

Work out which machine you are on: **`bin/doctor`**. It prints this machine's name and roles, checks the tunnel and registrations, and gives exact fix commands.

## The two setups

### A. Claude on the Fusion host (e.g. Claude Code running on the M4)
```
Claude Code --HTTP--> 127.0.0.1:27182/mcp (Fusion, same machine)
Claude Code --stdio-> uv run bambustudio-mcp (same machine) --> Bambu Studio CLI
```
No tunnel. `hosts.toml`: `fusion_host = "local"`, `slicer_host = "local"`.

### B. Claude elsewhere (e.g. Claude Code on the M5)
```
Claude Code --HTTP--> 127.0.0.1:27182 --ssh -L tunnel--> M4 127.0.0.1:27182 (Fusion)
Claude Code --stdio over ssh--> M4: uv run bambustudio-mcp --> Bambu Studio CLI
part files: rsync (bin/sync-to-slicer) to the M4; Bambu tool paths are M4 paths
```
`hosts.toml`: `fusion_host = "m4"`, `slicer_host = "m4"`, plus `[hosts.m4]`.

Others work the same way: a Windows box or a new Mac is a new `[hosts.NAME]` (the code assumes `ssh`, `rsync` and, for slicecheck on the slicer host, a POSIX shell with `python3`; a Windows slicer host would need WSL or small changes). The Fusion port can change: find it with `lsof -nP -iTCP -sTCP:LISTEN | grep -i autodesk` on the Fusion host and set `fusion_port`.

## Config

A small per-machine file, **`~/.config/claude-fusion/hosts.toml`** (copy `hosts.example.toml`; the file is not in git because every machine's differs). `$CFM_CONFIG` or `<repo>/hosts.toml` also work. Every script reads it; env vars override: `CFM_FUSION_HOST`, `CFM_SLICER_HOST`, `CFM_FUSION_PORT`, `CFM_BAMBU_REPO`, `CFM_BAMBU_WORKSPACE`, `CFM_BAMBU_ALLOWED_VERSIONS`; `FUSION_MCP_URL` overrides the client URL outright. With no file, everything is local.

## The tunnel (`bin/tunnel`)

- `bin/tunnel start|stop|status`: `ssh -N -L 127.0.0.1:27182:127.0.0.1:27182` to the Fusion host, in the background.
- `bin/tunnel install-launchd` (macOS): a LaunchAgent that restarts the tunnel at login and when it drops. `bin/tunnel launchd-plist` prints the plist without installing. `setup` never installs it for you.
- Nothing works while the Fusion host is asleep, Fusion is closed or signed out, or the tunnel is down.

## Keeping the remote host awake

A closed laptop sleeps and the tunnel and the MCP server die. Plug it in, keep the lid open (or use clamshell mode with a display), and: `bin/tunnel keepawake start [hours]` (default 8 h; runs `caffeinate -dims` on the Fusion host over ssh), `status`, `stop`. Slice runs wrap themselves in `caffeinate -i`.

## When Fusion crashes (it has, once)

1. **Pause every agent that talks to Fusion** (subagents too). Do not retry in a loop and do not relaunch Fusion yourself.
2. Symptom: `Connection reset by peer`, nothing listening on 27182 on the Fusion host, the main "Autodesk Fusion" process gone (only `ADPClientService` left). The tunnel and the host are fine.
3. Tell Charlie. He reopens Fusion and signs in (it may ask).
4. Reopen the document (`documents.open` on the saved file), compare it with your notes and the last `state --save` snapshot (`client.py state --diff snap.json`): what was the last save, what was lost. Every build step ends with a save, so normally nothing but time is lost.
5. Probable trigger last time: opening an Extrude dialog from a script and terminating it from another script. Never do that.
