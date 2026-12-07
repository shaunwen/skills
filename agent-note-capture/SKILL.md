---
name: agent-note-capture
description: Capture durable markdown notes from active AI-agent work into the notes vault. Add `personal` or `work` (e.g. `/agent-note-capture personal`) to pick the vault from any session. Use when Codex or another agent should turn recent conversation, findings, commands, decisions, or troubleshooting into a concise note that matches local folder conventions, especially when the agent must infer filename, frontmatter, metadata, timestamp, and structure patterns from nearby notes.
---

# Agent Note Capture

## Overview

Create concise markdown notes from recent agent context without inventing a new note style. Resolve the destination vault, inspect nearby notes to infer the local pattern, then write a compact reference note and return the final path when the user only wants file creation.

## Quick Start

1. Resolve the target folder.
   - Follow the order in Folder Resolution below.
   - Run `python scripts/resolve_target_folder.py` (add `--vault personal` or `--vault work` when the flag was given) to get the effective folder and how it was chosen.
   - Read the target vault's `CLAUDE.md` or `AGENTS.md` before writing.
2. Inspect nearby notes before drafting.
   - Run `python scripts/inspect_note_patterns.py "$TARGET_FOLDER"` for a compact summary.
   - If the summary is insufficient, manually inspect 2-4 nearby notes in the same folder.
3. Condense the source material.
   - Keep decisions, commands, examples, and caveats.
   - Remove filler, repetition, and chatty wording.
4. Create the note.
   - Match the folder's existing filename style, frontmatter keys, metadata shape, timestamp format, and section structure.
   - Add required tags from the request, plus a small number of inferred tags if they fit the local pattern.
5. Respond appropriately.
   - If the user asked only for note creation, print only the final file path.
   - Otherwise summarize what was created, say which vault it went to and how it was chosen, and call out any assumptions.

## Folder Resolution

First match wins:

1. An explicit folder named by the user.
2. The vault flag: `personal` -> `$NOTES_VAULT_PERSONAL`, `work` -> `$NOTES_VAULT_WORK`. If the flag is given and its variable is unset or the folder does not exist, stop and say which variable to set. Never fall through to another vault.
3. The vault the session is running in: the nearest folder at or above the current working directory that contains `.zk/`.
4. `$ZK_NOTEBOOK_DIR`.

Otherwise stop and ask for a folder. Validate that the folder exists before writing. Do not create a new note system layout unless the user asked for that.

The vault flag is `personal` or `work` as the first word of the arguments, or `--vault personal` / `--vault work` anywhere. A plain-words request ("save it to my personal notes") counts too. Strip the flag before reading the rest of the arguments. A `personal` or `work` elsewhere in the arguments is part of the note's subject, not a flag.

Use the resolver script. It prints the folder on stdout and how it was chosen on stderr:

```bash
python scripts/resolve_target_folder.py
python scripts/resolve_target_folder.py --vault personal
python scripts/resolve_target_folder.py --target-folder ~/notes/zettelkasten
```

**Read the target vault's rules before writing.** If `<vault>/CLAUDE.md` or `<vault>/AGENTS.md` exists, read it and follow it for everything written into that vault, even when the session started in another folder and loaded different rules. A vault may require notes to be generalised (no employer, system, people or ticket details): then write the general lesson and leave those details out, whatever the conversation contains. If the source cannot yield a useful note under the vault's rules, say so and stop instead of writing.

## Convention Inference

Infer the local note pattern from the destination folder instead of copying a generic template.

Check for:
- filename slug style
- frontmatter presence and key order
- timestamp field names and formats
- common tags shape
- title conventions
- recurring sections such as summary, key points, commands, caveats, or links

Use the inspector first:

```bash
python scripts/inspect_note_patterns.py "$TARGET_FOLDER"
```

If the folder contains mixed note types, bias toward the notes that are closest in topic and location to the requested note.

## Writing Rules

- Keep the note concise, reference-friendly, and non-conversational.
- Prefer durable wording over chat transcript phrasing.
- Preserve important commands exactly.
- Avoid copying long raw conversation blocks unless the user explicitly wants archival notes.
- Do not invent metadata fields that do not exist in the folder pattern.
- Do not broaden the note scope beyond the supplied source material.

## Default Prompt Template

Use the template in `references/note-prompt-template.md` as the base prompt when you need to create or refine a note-generation request for another agent.

## Minimal Workflow

```text
Turn source material into a concise markdown note in the resolved target folder.
Infer local conventions from nearby notes.
Keep only the durable information.
Create the file.
Return the final path.
```
