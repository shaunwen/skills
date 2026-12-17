# learn-and-note

An agent-agnostic skill (for Claude Code, Codex, or any agent that reads markdown skills) that turns one resource into a concise zettelkasten note in the notes vault, matching the vault's existing conventions and linking it into the graph. The vault root is resolved from (in order): an explicit folder in the invocation, a `personal` or `work` vault flag, the vault the session is running in (the nearest folder at or above the working directory that contains `.zk/`), or `$ZK_NOTEBOOK_DIR`; otherwise the skill asks.

## Usage

```
learn-and-note <youtube-url | article-url | file-path | "this">
learn-and-note mindmap <resource>      # also draw a Buzan-style mind map
learn-and-note visual <resource>       # also build a visual HTML page (includes the mind map)
learn-and-note personal <resource>     # write to $NOTES_VAULT_PERSONAL
learn-and-note work <resource>         # write to $NOTES_VAULT_WORK
```

Use `this` (or "the above") to turn the current conversation into a note. The `visual` flag (also `v`, `-v`, `--visual`) and the `mindmap` flag (also `mm`, `-m`, `--mindmap`) can go anywhere in the arguments. Asking in plain words for a mind map or a visual page works too.

### Two vaults

With a personal and a work vault, name each once in your shell environment:

```sh
export NOTES_VAULT_PERSONAL="$HOME/notes/personal"
export NOTES_VAULT_WORK="$HOME/notes/work"
```

Then `personal` or `work` (also `--vault personal`, `--vault work`) sends the note to that vault from any session, whichever vault the session is in and whatever `ZK_NOTEBOOK_DIR` points to. Without the flag the skill uses the vault the session is in, else `$ZK_NOTEBOOK_DIR`. If the flag's variable is unset, the skill stops and never falls back to another vault.

Before writing, the skill reads the target vault's `CLAUDE.md` or `AGENTS.md` and follows it. This is what keeps a note saved to a personal vault from a work session free of company details, if that vault's rules ask for generalised notes.

## What it does

1. Ingests the whole resource: YouTube transcripts via `scripts/youtube_transcript.py`, web articles, PDFs, local files, or the current conversation.
2. Reads 2-3 similar notes to match filename style, frontmatter and section shape, and finds related notes and the best-fitting `moc-*` note.
3. Writes `zettelkasten/<slug>.md`: source line, Thesis, topic sections, Takeaways, Related.
4. Adds a one-line entry to the chosen MOC.
5. With `mindmap` or `visual`: draws a Buzan-style mind map of the source with `scripts/buzan_mindmap.py`, saves it as `mindmaps/<slug>.svg` and embeds it in the note.
6. With `visual`: writes a self-contained `files/<slug>.html` page (light and dark mode, phone-friendly) with the mind map at the top, links it from the note and opens it. Uses the `visual-explainer` skill for design guidance if it's installed.

### The mind map

The map follows Tony Buzan's rules because it is meant for recall, not only for structure: a central image, 3-7 thick curved branches that taper outward, one colour per branch, exactly one key word sitting on each line, main-branch words kept close to upright, a picture on most lines, and dashed arrows that link related branches. The agent writes the map as a small JSON tree and the script does the drawing, so every map has the same look and the agent never places a line by hand.

```sh
python3 scripts/buzan_mindmap.py map.json out.svg
```

The script needs only the Python standard library. Pictures are emoji, and the lettering uses a hand-style font already on the machine (Chalkboard SE on Apple devices, Comic Sans elsewhere), so the SVG has no external files. The JSON is kept in the SVG's `<metadata>`. The script warns when a line has more than one word and fails when a link names a branch that is not on the map.

## Prerequisites

- `python3` 3.7 or newer.
- For YouTube: [`yt-dlp`](https://github.com/yt-dlp/yt-dlp). If YouTube rate-limits subtitle downloads (HTTP 429), the script falls back to `youtube-transcript-api` through [`uvx`](https://docs.astral.sh/uv/) when it's available.

## Guarantees

- Creates only the note unless a mind map or a visual page is asked for. A visual page always comes with a mind map.
- Follows the target vault's own rules file, not only the rules of the folder the session started in.
- Never invents facts that aren't in the source; marks its own interpretation as such.
- Never commits; run your usual notes backup afterwards.

## Files

- `SKILL.md` - the skill instructions the agent follows.
- `scripts/youtube_transcript.py` - prints a video's title, channel, upload date, duration and a deduplicated transcript.
- `scripts/buzan_mindmap.py` - draws a Buzan-style mind map SVG from a JSON tree.
- `README.md` - this file, for humans.
