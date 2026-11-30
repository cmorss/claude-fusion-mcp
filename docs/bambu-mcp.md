# The Bambu Studio MCP server (our fork)

**Repo:** https://github.com/cmorss/bambustudio-mcp (public fork of [subhashdasyam/bambustudio-mcp](https://github.com/subhashdasyam/bambustudio-mcp), AGPL-3.0-or-later, licence and notices unchanged). Default branch **`macos-experiment`**; local clone `~/code/bambustudio-mcp` on the slicer host (remotes: `origin` = fork, `upstream` = original). Upstream is Linux-only and pinned to Studio 02.08.04.57; the fork adds the macOS patches described in the repo's `MACOS.md`.

## Patches in the fork
| Change | Why |
|---|---|
| `BAMBUSTUDIO_ALLOWED_VERSIONS` (comma list) | accept other Studio builds (we run 02.08.02.61). `get_environment` shows `compatible` and `rules_match` (`false` = the warning rules were built for another build) |
| `ps(1)` fallback for job liveness | without `/proc` every job on macOS was reported "interrupted" |
| `_rels/.rels` written with the default namespace | ElementTree wrote `ns0:` prefixes; Studio 2.8.2 answered "Loading of a model file failed" to every edited project |
| `BAMBUSTUDIO_SKIP_LAYER_RANGE_TESTS=1` | skips the live round-trip test that crashes Studio 02.08.02.61 |
| app-bundle `Contents/Resources/profiles`, real platform name | macOS |

## Running it
On the slicer host (`bin/setup` registers this for you):
```
cd ~/code/bambustudio-mcp && BAMBUSTUDIO_EXECUTABLE=/Applications/BambuStudio.app/Contents/MacOS/BambuStudio \
  BAMBUSTUDIO_PROFILES=/Applications/BambuStudio.app/Contents/Resources/profiles BAMBUSTUDIO_ALLOWED_VERSIONS=02.08.02.61 \
  BAMBUSTUDIO_WORKSPACE=$HOME/bambu-mcp-work/workspace uv run --frozen bambustudio-mcp
```
From another machine, register it as stdio **over ssh** (`ssh host 'cd ~/code/bambustudio-mcp && ENV... $HOME/.local/bin/uv run --frozen bambustudio-mcp'`). Claude Code starts the ssh process itself; there is no daemon. Restart = restart the session or `/mcp` reconnect; if the far side is stuck, `pkill -f bambustudio-mcp` there (does not touch the Studio GUI). The slicer host must be awake and reachable.

**All paths in Bambu MCP tool calls are slicer-host paths.** Put the part files there first: `bin/sync-to-slicer parts/*.stl` (default destination `<bambu_workspace>/parts/`, printed). STLs need explicit profiles: `machine_profile "Bambu Lab X1 Carbon 0.4 nozzle"`, `process_profile "0.20mm Standard @BBL X1C"`, `filament_profiles ["Bambu PLA Basic @BBL X1C"]` (or `Bambu PETG HF @BBL X1C`). The server never touches `~/Library/Application Support/BambuStudio` (Charlie's presets and login): each job has a private `--datadir`.

## Do not
- **Do not call `open_in_studio`**: it launches the Studio GUI on the slicer host.
- **Do not use the support-painting or region-editing tools on real parts** (support policy, docs/printing.md). The tools that paint supports, enforce/block, or edit regions are for the server's own tests.
- **Do not use `edit_regions` with `layer_heights` or `height_range` on Studio 02.08.02.61**: it segfaults in `layer_height_profile_from_ranges` (null `memcmp`), each crash opens a dialog on the slicer host. Cause seen: a layer-height profile longer than the object plus a range without `layer_height`. A newer Studio probably fixes it (untested).
- When running the fork's tests: `BAMBUSTUDIO_SKIP_LAYER_RANGE_TESTS=1 uv run --frozen pytest` (181 passed, 5 skipped without Studio).
- `analyze_geometry` on a part with thousands of small holes returns a huge result; read the summary.

## Two ways to ask Studio about a part
1. **`bin/slicecheck`** (this repo, plain CLI, no MCP): isolated CLI slices, support grams and where. Use it for routine checks.
2. **The `bambu` MCP server** (30 tools): inspect, configure, compare slices, export a configured 3MF. Use it when you need to try settings.

Keeping up with upstream: `git fetch upstream && git rebase upstream/main` in the clone, rerun its tests, push to `origin`.
