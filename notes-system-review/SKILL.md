---
name: notes-system-review
description: Audit the notes vault health (structure, links, orphans, MOC coverage, staleness, templates, duplicates, secrets) and propose improvements as a plan for the user to review before any changes are made. Use when the user invokes /notes-system-review or asks to review, audit, or improve their notes system.
---

# Notes System Review

Audit the notes vault and propose actions. **Read-only until the user approves a plan** - never modify, move, or delete anything during the audit.

## Vault root resolution

First match wins:

1. An explicit folder named by the user.
2. The vault flag: `personal` -> `$NOTES_VAULT_PERSONAL`, `work` -> `$NOTES_VAULT_WORK`. If the flag is given and its variable is unset or the folder does not exist, stop and say which variable to set. Never fall through to another vault.
3. The vault the session is running in: the nearest folder at or above the current working directory that contains `.zk/`.
4. `$ZK_NOTEBOOK_DIR`.

Otherwise stop and ask the user for the vault path. Do not guess or create a layout.

Steps 3 and 4 in one command:

```bash
d="$PWD"; while [ "$d" != / ] && [ ! -d "$d/.zk" ]; do d="$(dirname "$d")"; done
if [ -d "$d/.zk" ]; then echo "$d"; else echo "$ZK_NOTEBOOK_DIR"; fi
```

The vault flag is `personal` or `work` as the first word of the arguments, or `--vault personal` / `--vault work` anywhere. A plain-words request ("save it to my personal notes") counts too. Strip the flag before reading the rest of the arguments.

When the resolved vault is not the folder the session started in, read `<vault>/CLAUDE.md` or `<vault>/AGENTS.md` first and follow it for everything written there.

Validate the folder exists before proceeding.

## Step 1 - Audit

Delegate broad scanning to an Explore agent where useful. Cover:

1. **Structure**: folders, note counts per folder, stray root files, empty folders, single-file folders. Flag overlap (same topic living in multiple folders) against the intended layout: `zettelkasten/` (atomic notes + `moc-*`), `daily-notes/` (daily captures, monthly-merged), `work/` (dated work logs), `reviews/` (weekly/monthly reviews), `design/`, `personal/`, `resources/`, `files/`.
2. **Graph health**: share of zettel notes with outgoing `[[wikilinks]]`; true orphans (no inbound links); MOCs with zero outgoing links; whether `moc-home.md` lists all MOCs. Use `zk list --format ...`, or Grep.
3. **Dead links**: unresolved `[[targets]]`. IMPORTANT vault convention: dangling links are often intentional placeholders for unwritten notes. Only flag spelling-drift near-misses (a very similar filename exists) and false positives (code in unfenced blocks - verify fencing with an awk fence-state check before flagging; links inside fenced blocks or backticks are fine).
4. **Frontmatter and conventions**: notes missing frontmatter/tags; off-vocabulary `status:` values (valid: seedling, budding, evergreen); non-kebab-case filenames; empty `tags:` lines.
   - **Layout consistency**: read the frontmatter layout the vault's `AGENTS.md` or `CLAUDE.md` defines (keys and order). Count the distinct key sequences in use (`awk` over the first frontmatter block of each note) and report how many notes deviate, with the top variants. Flag fields the layout does not allow.
   - **Type coverage**: share of notes with no `type`, with a `type` outside the allowed list, and with the last-resort type (`default`). A last-resort share above about 10% means the type list is not being used.
   - **Tag vocabulary**: if the vault has a tag vocabulary note (e.g. `zettelkasten/tag-vocabulary.md`), list tags in use that are not in it, tags used on a single note, near-duplicates (singular/plural, hyphen variants) and banned tags the rules name. Without a vocabulary note, report the count of distinct and single-use tags and suggest creating one.
   - **Templates vs rules**: every template in `.zk/templates/` produces the defined layout, and `type` values in templates are in the allowed list.
   - **Filters that cannot match**: for each named filter in `.zk/config.toml`, run `zk list <filter> --quiet --format path | wc -l`. A filter that returns nothing, or that searches for a tag where the value lives in a frontmatter field, is broken. Also flag keymaps or groups pointing at folders that do not exist.
5. **Pipeline health**: status distribution (is promotion seedling->budding->evergreen happening?); how many promotion candidates from the last weekly reviews were acted on (unchecked `- [ ]` lines in their promotion sections); daily notes with empty `## Extracted` sections (suggest `/distill-daily`); unchecked `- [ ]` accumulation and its age.
6. **Staleness**: mtime distribution per folder (git history is squashed, use mtime); dead folders.
7. **Hygiene**: near-empty stubs (<200 bytes); duplicate-topic pairs; large binaries committed; templates in `.zk/templates/` that no note actually uses; uncommitted changes and backup cadence (`git log --format=%ad --date=short | uniq -c`).
8. **Secrets**: Grep for tokens/passwords/api keys in notes (`token|secret|password|api[_-]?key|BEGIN.*PRIVATE`). Treat any hit as a top-priority finding; recommend revocation plus in-place redaction to an obvious example placeholder, and note that git history retains the original.

## Step 2 - Report findings

Present a concise findings summary: what's healthy first, then issues grouped by theme, each with concrete file paths and counts. No file dumps.

## Step 3 - Propose a plan and wait for approval

Produce a numbered action plan, ordered by value/effort. For each item: what will change, which files, and whether it's mechanical (safe) or judgment/destructive (moves, deletes, merges). Ask the user which items to execute (AskUserQuestion or plain text) and **do nothing until they approve**.

## Step 4 - Execute approved items only

Apply exactly the approved items. Rules:
- Verify a suspected problem before "fixing" it (e.g. confirm code blocks really are unfenced before adding fences).
- Preserve the intentional-placeholder link convention.
- When migrating notes into `zettelkasten/`: kebab-case slug, frontmatter with `created` (from mtime), `status: seedling`, a source tag; merge tags into existing frontmatter rather than duplicating it.
- Use `git mv`/`git rm` so history follows; stage but do not commit unless asked.
- Audit the result (e.g. every migrated file has its tag) and report what was done, what was skipped, and remind the user to run `zk index`.
