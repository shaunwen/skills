# Skills

AI agent skills, packaged for compatibility with the `skills` CLI and `skills.sh` ecosystem.

## Installation

### Option 1: Install from local repository

```bash
npx skills add . --list
npx skills add . --skill sonarqube-new-code-warning-fixer -y
```

### Option 2: Install from GitHub (after publishing)

```bash
npx skills add https://github.com/shaunwen/skills --skill sonarqube-new-code-warning-fixer
```

## Available Skills

| Skill | Description |
|-------|-------------|
| [agent-note-capture](agent-note-capture/SKILL.md) | Capture durable markdown notes from active agent work into a configured notes folder, matching local conventions. |
| [book-file-naming](book-file-naming/SKILL.md) | Clean up ebook and document file names into short lowercase-hyphenated titles, as a text-only rename or a reviewed bulk rename of a library folder. |
| [claude-artifacts-backup](claude-artifacts-backup/SKILL.md) | Back up your Claude artifacts (web pages, Docs, Data, Designs) to a local folder set by an environment variable, fetching only what is new or changed since the last backup. |
| [distill-daily](distill-daily/SKILL.md) | Distill captured daily notes into atomic zettelkasten notes, merge a week's daily notes, produce weekly/monthly review summaries, and make a backup commit. |
| [learn-and-note](learn-and-note/SKILL.md) | Turn a YouTube video, article, PDF, local file or the current conversation into a zettelkasten note matching the vault's conventions, with an optional Buzan-style mind map of the source and an optional visual HTML page. |
| [mnemonic-story-image](mnemonic-story-image/SKILL.md) | Turn a word list into a vivid mnemonic story and an image-model prompt that renders each word as legible text in the scene, validated by a checker script. |
| [notes-system-review](notes-system-review/SKILL.md) | Audit a notes vault (structure, links, staleness, secrets) and propose a plan-first set of improvements. |
| [sonarqube-new-code-warning-fixer](sonarqube-new-code-warning-fixer/SKILL.md) | Analyze newly updated code with SonarQube MCP, list warnings, fix all warnings, and fix broken tests. |

The notes skills assume a zk/Obsidian-style markdown vault and all pick it the same way. First match wins:

1. An explicit folder named in the request.
2. A `personal` or `work` flag, read from `$NOTES_VAULT_PERSONAL` or `$NOTES_VAULT_WORK`.
3. The vault the session is running in: the nearest folder at or above the working directory that contains `.zk/`. This is the rule `zk` itself uses.
4. `$ZK_NOTEBOOK_DIR`.

With one vault, set only `ZK_NOTEBOOK_DIR`. With a personal and a work vault, also export the two `NOTES_VAULT_*` variables so either vault can be reached from any folder.

## Tests

```bash
python3 -m unittest discover -s tests
```

## Skill Prerequisites

For `sonarqube-new-code-warning-fixer`, ensure:

1. SonarQube MCP server for SonarQube Server is configured for your AI agent environment.
2. A relatively recent `python3` is installed and available on `PATH`.

Reference setup example:
- SonarQube MCP quickstart (Codex CLI example): https://docs.sonarsource.com/sonarqube-mcp-server/quickstart-guide#setup-with-codex-cli
