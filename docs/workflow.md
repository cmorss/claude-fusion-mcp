# The turn-based design loop

Designing a part with Claude in Fusion is **turn-based**: Charlie asks, Claude edits the live document, Charlie looks and may edit by hand, Claude reads back what changed, and so on. The model stays editable by hand throughout. That round trip is the strongest thing about this setup; protect it.

## One turn

1. **Read state first.** `bin/fusion state` (0.3 s): user parameters, all sketch-dimension parameters, the timeline (name, type, suppressed, health), body volumes, open documents, the active command. Compare with the last snapshot: `bin/fusion state --diff snap.json`. Anything that differs is a hand edit; keep it.
   - If the active command is not `SelectCommand`, a dialog is open. Modifying scripts are refused; ask Charlie to close it. Never terminate it from a script.
2. **Edit by name, not by index.** Find components, sketches, features and parameters by their names. Names of timeline items move; indices do not survive a hand edit. Give every feature a unique name (a sketch and a feature with the same name get " (1)").
3. **Drive everything from user parameters.** Dimensions are expressions of named user parameters (`set_params`), so a change is one parameter and mates (a hole and the pin that goes in it, a tunnel and the tenon) cannot drift apart. Anchor sketches to projected geometry, not raw coordinates; raw coordinates go stale when what they relate to moves.
4. **One script = one undo step.** A request is one script (or one `bin/fusion script`), so "no, undo that" is one `bin/fusion undo`. Say how many undos you did.
5. **Save every step.** `autosave('what changed')` at the end of every script (`--autosave`). A crash then costs minutes, not work.
6. **Suppress heavy features while editing** (e.g. a 3,000-hole perforation group: `set_suppressed('Perforations', True)`): a rebuild that reaches it drops from ~45 s to 0.5 s. Unsuppress before inspecting, running printcheck, or exporting.
7. **Review** (docs/review.md): looks, strength, printability. Then `state --save snap.json` so the next turn can diff.
8. **Report** what changed, what the review found, what is not verified.

## Rules that keep hand edits safe

- **Never rebuild from scratch over a hand-edited model.** Numbered build scripts (`new_comp(name)` deletes and recreates components) are for an empty document only. On a live model, write a small edit script that finds things by name and changes parameters or adds features.
- **A failed rebuild does not heal.** If a parameter change breaks features (health != 0, stray `Body2...`), **undo**; do not set the value back. Test big parameter changes on a copy of the document.
- **Test the robust range**: small changes to parameters that sketches are anchored to rebuild cleanly; large ones can break dependent features (a base diameter change broke an arm once).
- **Slow features last** in a component's timeline and make them suppressible (named group).
- **Never open dialogs from scripts** (Fusion crashed once after a script opened an Extrude dialog). Never touch documents that are not the one in hand: guard with `--guard group:name` (`mark_document` stamps yours).
- **Never close or save over a document of Charlie's without asking.** New work goes in a new document (`app.documents.add`) unless told otherwise.
- **Numbers do not replace looking** (docs/review.md).

## Speed to expect
Trivial script or full read-back 0.3 s; screenshot 0.2 s; one component 3-10 s; a parameter change that reaches a 3,000-hole pattern 45-70 s (0.5 s suppressed). Client timeout is 5 minutes per script: split long jobs.

## Output channel caveat
The Fusion MCP server caps the output it returns at 1 MiB, apparently cumulatively for the Fusion process; once exceeded, later scripts return **empty** output (they still run). `fusion/client.py` mirrors every `print()` to `~/.cache/claude-fusion/last_output.txt` on the Fusion host and reads it back when the reply is empty or truncated. Keep prints small (counts and summaries, not dumps).
