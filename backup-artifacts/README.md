# backup-artifacts

A Claude Code skill that saves your Claude artifacts (web pages, Docs, Data dashboards and Designs) from claude.ai to a folder on your computer. The first run saves everything. Later runs fetch only what is new or changed.

It works only in Claude Code, because it reads your artifacts through Claude's own connectors.

## Setup

1. Install the skill:

   ```sh
   npx skills add https://github.com/shaunwen/skills --skill backup-artifacts
   ```

2. Create a folder for your backups:

   ```sh
   mkdir -p ~/backups
   ```

3. Tell the skill where it is. Add this line to `~/.zshrc` (or `~/.bashrc`):

   ```sh
   export CLAUDE_ARTIFACTS_BACKUP_DIR="$HOME/backups"
   ```

4. Open a new terminal and start Claude Code.

### Which folder do I set?

Set the **parent** folder. The skill creates its own `claude-artifacts` folder inside it on the first run:

| | Example | Created by |
|---|---|---|
| `CLAUDE_ARTIFACTS_BACKUP_DIR` | `~/backups` | you, before the first run |
| Where artifacts are saved | `~/backups/claude-artifacts` | the skill |

Don't add `claude-artifacts` to the setting, or you get `claude-artifacts/claude-artifacts`.

The skill never creates the parent folder. If it is missing, for example because an external drive isn't connected, the skill stops and says so.

## Usage

```
/backup-artifacts
```

Or ask in your own words:

```
Back up my Claude artifacts
Save my Claude Docs to disk
Are all my artifacts backed up?
```

Each of these runs the same backup. The skill always checks the whole account; it can't back up a single artifact.

### Example: first run

Everything is new, so everything is saved.

```
DONE: 3 artifacts checked. Backup folder: /Users/you/backups/claude-artifacts
New: 3
  - Trip planner (Web page)
  - Project proposal (Docs)
  - Monthly sales (Data)
Updated: 0
Unchanged: 0
```

### Example: a week later

You edited the proposal and made one new page. Only those two are fetched.

```
DONE: 4 artifacts checked. Backup folder: /Users/you/backups/claude-artifacts
New: 1
  - Reading list (Web page)
Updated: 1
  - Project proposal (Docs)
Unchanged: 2
```

### Example: back up to an external drive

```sh
export CLAUDE_ARTIFACTS_BACKUP_DIR="/Volumes/MyDrive/backups"
```

A new location starts with a full backup. To carry on from the old one instead, first copy the whole `claude-artifacts` folder there, including `manifest.json`.

## What you get

```
~/backups/                                <- CLAUDE_ARTIFACTS_BACKUP_DIR
└── claude-artifacts/                     <- created by the skill
    ├── manifest.json                     what was saved, and when
    ├── trip-planner-1a2b3c4d/
    │   └── index.html
    ├── project-proposal-5e6f7a8b/
    │   └── Project proposal.docx
    ├── monthly-sales-9c0d1e2f/
    │   ├── page/                         the dashboard's page
    │   ├── database/                     its records
    │   └── attachments/                  its data files
    └── _older/                           copies replaced by a newer version
        └── project-proposal-5e6f7a8b/
            └── 2026-01-08-093000/
```

Keep `manifest.json`: the skill uses it to tell what is already saved.

## Guarantees

- Only reads from your account. It never edits, shares or deletes an artifact.
- Never overwrites a saved copy: the old one moves to `_older/`.
- Keeps the backup of an artifact you later delete from your account.
- Reports anything it couldn't save, and tries again on the next run.

## Not saved

- Comments, and the edit history of Docs.
- Data that people enter in a web page that has its own database.
- Artifacts other people shared with you.
- Chats and Claude Code sessions.

The backup isn't encrypted, so keep the folder private and out of public repos.

## Prerequisites

- Claude Code, signed in to the claude.ai account that owns the artifacts, with the `claude-artifacts` and `Claude Docs` connectors available.
- `python3` 3.9 or newer. No packages to install.

## Files

- `SKILL.md` - the skill instructions the agent follows.
- `README.md` - this file, for humans.
- `scripts/artifact_backup.py` - files the results and works out what is still missing.
