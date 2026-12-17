---
name: distill-daily
description: Distill captured daily notes from the notes vault into atomic zettelkasten notes, fill each daily note's Extracted section, merge a week's daily notes into the latest one, produce a weekly or monthly summary review note, and make a backup commit. Use when the user invokes /distill-daily, or asks to distill/extract daily notes, run a weekly or monthly review, or turn a date range of daily notes into proper notes.
---

# Distill Daily Notes

Turn raw captures in `daily-notes/` into atomic zettelkasten notes wired into the graph, then write a period summary.

## Vault root resolution

All paths below are relative to the vault root. First match wins:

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

Validate the resolved folder exists and contains `daily-notes/` and `zettelkasten/` before proceeding.

## Arguments

Parse the invocation argument, after stripping any vault flag:

- `weekly` (default when no argument): period = the past 7 days ending today.
- `monthly`: period = the past calendar month-ish window (past 31 days ending today). Also include any weekly review notes in `reviews/` inside the period as source material.
- A date range: accept `YYYY-MM-DD..YYYY-MM-DD`, `from YYYY-MM-DD to YYYY-MM-DD`, or a single `YYYY-MM-DD` (that day only). Range mode produces a period summary too, typed by span: <=10 days -> weekly-style, otherwise monthly-style.

## Step 1 - Gather source notes

A daily note belongs to the period if either its filename date (`daily-notes/YYYY-MM-DD.md`) or its frontmatter `created` date falls in range. Caveat: some files are monthly merges (title like `# 2026-08` with entries spanning the month) - include a monthly-merge file if its month overlaps the period, and only distill the entries that fall inside the period when entries are dated.

```bash
ls daily-notes/           # filename dates
```

For `monthly`, also gather `reviews/*-weekly-review.md` in range.

Skip material already extracted: if an item is already linked from the note's `## Extracted` section, do not re-extract it (this makes reruns idempotent).

## Step 2 - Extract candidates

Read the gathered notes and identify distillable items:

- decisions made (and why)
- problem -> solution pairs (bugs fixed, root causes)
- reusable commands, queries, configuration
- insights, patterns, gotchas worth keeping
- open questions worth a `question_note`

Classify each candidate into a note type. Use the allowed `type` list in the vault's `AGENTS.md` or `CLAUDE.md` when it has one; otherwise the types in `.zk/templates/`: `problem_solution`, `investigation`, `question`, `how_to`, `reference`, `evergreen` (rare - only mature ideas), with `default` as a last resort. Ignore ephemeral chatter, completed-task noise with no durable lesson, and pure status updates.

## Step 3 - Dedupe against the vault

For every candidate, search before creating:

```bash
zk list --quiet --match "<keywords>"   # or Grep the zettelkasten/ folder
```

If a note on the topic exists, plan an **update** (append/merge into it) instead of a new note.

## Step 4 - Propose, then get approval

Present the extraction plan as a compact list: `[new|update] <slug> (<type>) - one-line summary - source: <daily note>`. Ask the user to approve/trim it (AskUserQuestion or plain text). Only proceed on approval. If the user asked to run non-interactively, proceed directly but say so.

## Step 5 - Write the zettels

For each approved item create `zettelkasten/<kebab-slug>.md` following the matching `.zk/templates/` template's structure, with frontmatter:

```yaml
---
title: <Title>
type: <the type the candidate was classified as in Step 2, as the template writes it>
created: <now, YYYY-MM-DDTHH:MM>
tags: [<2-5 topic tags, e.g. payments, devtools>]
status: <the template's starting status, usually seedling>
---
```

If the vault's `AGENTS.md` or `CLAUDE.md` defines a frontmatter layout, allowed `type` values or tag rules, those win over this block. Never change `status` on an existing note; list promotion candidates in the period summary instead.

Rules:
- kebab-case slug filenames, matching existing vault style.
- Concise, reference-friendly, non-conversational wording; preserve commands/SQL exactly.
- End each note with `## Related` linking relevant notes and the most relevant `moc-*` note (list MOCs with `ls zettelkasten/moc-*.md`).
- Add each new note to the relevant MOC's section as `- [[slug]] - one-liner`.
- Never include credentials/tokens - replace with placeholder values.

## Step 6 - Close the loop in the daily notes

In each source daily note, fill (or create) the `## Extracted` section with links to the notes created/updated from it:

```markdown
## Extracted
- [[slug-one]] - what was extracted
```

## Step 6b - Merge the period's daily notes

For `weekly` (or a short range), merge every daily note in the period into the latest-dated one, then delete the merged files. Skip files that are already merges. If any file about to be deleted is untracked or has uncommitted changes in git, first make a backup commit (see Step 8) so the originals stay recoverable. Before deleting, check for backlinks to the files being removed (`[[YYYY-MM-DD]]`) and repoint them to the merged note. Use this shape (if the vault already has merged daily notes, match their style):

```markdown
---
created: <latest note's created>
tags: [daily-notes]
---

# <latest date>

Merged daily notes for <first date>..<latest date>.

## Log

### <date>
<that day's log, or "(no entries)">

## Extracted
- [[slug]] - what was extracted (MM-DD)
```

## Step 7 - Write the period summary

**Weekly** (`weekly` or short range): create `reviews/YYYY-MM-DD-weekly-review.md` (date = period end) using `.zk/templates/weekly_review.md` structure and frontmatter (`title`, `type: weekly_review`, `status: seedling`, `tags: [review]`). Fill the sections from what the period actually contained: problems solved (link the zettels), question triage, notes deserving distillation/evergreen promotion, repeated patterns, system improvements. Prepend a short `## Week in summary` paragraph: 3-6 sentences on what the week was about.

**Promotion proposals (weekly and monthly).** Notes are only promoted by the owner, so the summary proposes and never edits `status`. Fill the template's promotion section ("Which notes should become evergreen?" in the weekly template) with 3-5 candidates chosen on evidence, not on topic:

- inbound links: `zk list --link-to <note> --format path --quiet | wc -l`. Three or more links from other zettels is a strong signal.
- reuse: the note was linked from a daily note, review or new zettel in this period.
- growth: the file was edited on a later day than its `created` date (`git log --format=%ad --date=short -- <file> | sort -u | wc -l`, or mtime when history is squashed).
- shape: a `seedling` that already has a summary, worked detail and links is ready for `budding`; a `budding` note that states a general principle and is linked from several contexts is ready for `evergreen`.

Write each candidate as `- [ ] [[note]] - seedling -> budding: <evidence in a few words>`. Skip `moc`, review and daily notes. If nothing qualifies, say so in one line and do not pad the list.

**Monthly** (`monthly` or long range): create `reviews/YYYY-MM-monthly-review.md` with the same frontmatter shape but `type: monthly_review` and `tags: [review, monthly]`. Sections:

```markdown
# Monthly review - YYYY-MM

## Month in summary
<one paragraph: main themes, biggest wins, biggest problems>

## Highlights
- ...

## Problems solved
- [[...]]

## Notes created/updated this month
- [[...]]

## Promotion candidates (seedling -> budding -> evergreen)
- [ ] [[...]]

## Carry-over / open threads
- ...
```

## Step 8 - Backup commit

Commit the run in the vault on every run, unasked:

1. `git status --porcelain` to see what changed.
2. If system or config files changed (`.zk/` templates or config, Obsidian or nvim config, scripts, in-repo skills), commit them separately first as a scoped Conventional Commit (e.g. `fix(zk): ...`).
3. Stage everything else with `git add -A`, including the deleted daily notes, and commit it as one backup commit: `git commit -m "notes backup: $(date +%Y-%m-%d-%H:%M)"`. Unrelated pending note content goes in too, because backup commits snapshot the vault. Do not split content into scoped commits.
4. Do not push unless the user asks.

## Step 9 - Report

Remind the user to run `zk index` (or `:ZkIndex` in Neovim). Report: notes created (with paths), notes updated, MOCs touched, daily notes whose Extracted sections were filled, daily notes merged and deleted, the summary note path, and the backup commit hash. End with the period summary paragraph inline so the user reads it without opening the file.
