---
name: learn-and-note
description: Learn from a resource (YouTube video, article or web URL, PDF or local file, or the current conversation) and write a concise zettelkasten note in the notes vault, matching its conventions and wiring it into the graph. Add `personal` or `work` (e.g. `/learn-and-note work <url>`) to pick the vault from any session. Add the `visual` flag (e.g. `/learn-and-note visual <url>`) to also build a visual HTML page, store it in the vault's files/ folder and link it from the note. Add the `mindmap` flag (e.g. `/learn-and-note mindmap <url>`) to also draw a Buzan-style mind map of the source and embed it in the note; `visual` always includes the mind map. Use when the user invokes /learn-and-note, or says "learn this", "take notes on", "make a note from this video/article/file", with or without asking for a visual.
---

# Learn and Note

Turn one resource into a durable note in the notes vault. By default create **only the note**. Create a mind map or a visual HTML page **only when the user opts in**. A visual page always comes with a mind map.

## 1. Parse the request

- **Resource**: a URL (YouTube or web page), a local file path (md, pdf, txt, html, code), or "this"/"the above" meaning the current conversation.
- **Visual opt-in**: true when the arguments contain the flag `visual` (also accepted: `v`, `-v`, `--visual`) as a standalone word anywhere, e.g. `/learn-and-note visual <url>` or `/learn-and-note <url> visual`. Also true when the user asks in plain words for a visual, visualisation, diagram or HTML page. Strip the flag before treating the rest as the resource. Otherwise do not create one and do not offer one unprompted beyond a single closing line.
- **Mind map opt-in**: true when the arguments contain the flag `mindmap` (also accepted: `mm`, `-m`, `--mindmap`) as a standalone word anywhere, e.g. `/learn-and-note mindmap <url>`, or when the user asks in plain words for a mind map. Always true when the visual opt-in is true: a visual page is never made without its mind map. Strip the flag before treating the rest as the resource. Otherwise do not create one and do not offer one unprompted beyond a single closing line.
- **Vault flag**: `personal` or `work` as a standalone word anywhere in the arguments (also accepted: `--vault personal`, `--vault work`) picks the vault whatever folder the session runs in. Strip it before treating the rest as the resource. A plain-words request ("save it to my work notes") counts too.
- **Overrides**: an explicit target folder or extra tags from the user win over defaults.

## 2. Resolve the vault

Vault root, first match wins:

1. An explicit folder from the user.
2. The vault flag: `personal` -> `$NOTES_VAULT_PERSONAL`, `work` -> `$NOTES_VAULT_WORK`. If the flag is given and its variable is unset or the folder does not exist, stop and say which variable to set. Never fall through to another vault.
3. The vault the session is running in: the nearest folder at or above the current working directory that contains `.zk/`.
4. `$ZK_NOTEBOOK_DIR`.

Stop and ask if nothing resolves or the folder does not exist.

Steps 3 and 4 in one command:

```bash
d="$PWD"; while [ "$d" != / ] && [ ! -d "$d/.zk" ]; do d="$(dirname "$d")"; done
if [ -d "$d/.zk" ]; then echo "$d"; else echo "$ZK_NOTEBOOK_DIR"; fi
```

**Read the target vault's rules before writing.** If `<vault>/CLAUDE.md` or `<vault>/AGENTS.md` exists, read it and follow it for everything written into that vault, even when the session started in another folder and loaded different rules. A vault may require notes to be generalised (no employer, system, people or ticket details): then write the general lesson and leave those details out, whatever the source contains. If the source cannot yield a useful note under the vault's rules, say so and stop instead of writing.

- Notes go in `<vault>/zettelkasten/`.
- Mind maps go in `<vault>/mindmaps/`.
- Visual pages go in `<vault>/files/`.

If the vault uses different folders, follow what is there rather than creating a new layout.

## 3. Ingest the resource

| Resource | How |
|----------|-----|
| YouTube URL | `python3 <skill_dir>/scripts/youtube_transcript.py "<url>"` prints title, channel, upload date, duration and a deduplicated transcript. Needs `yt-dlp`. If YouTube rate-limits the subtitle download (HTTP 429), it falls back to `youtube-transcript-api` via `uvx`. If both fail, say so and stop. |
| Web article | WebFetch the URL. Capture the title, author, publish date and the full argument. |
| PDF | Read with the `pages` parameter, in chunks for long files. |
| Local file | Read it. |
| Conversation | Use the decisions, findings and commands from the current session. |

Read the whole source before writing. Do not summarise from the title or the first chunk.

## 4. Learn the vault's conventions

Before drafting, read 2-3 recent notes in `zettelkasten/` on a similar topic, preferring other notes made from external resources. Match:
- filename style (kebab-case slug, usually naming the topic and author)
- frontmatter keys and order. If the vault's `AGENTS.md` or `CLAUDE.md` defines a layout, allowed `type` values or tag rules, follow those. Otherwise use `title`, `type`, `created` (`YYYY-MM-DDTHH:MM`), `tags` (inline list), `status: seedling`
- `type`: `reference` for a note made from an external resource. For a note made from the current conversation, pick the closest type the vault allows (e.g. `problem_solution`), else `reference`
- section shape: H1 title, source line, Thesis, topic sections, Takeaways, Related

Find related notes to link: grep `zettelkasten/` for the key concepts and pick the 2-5 closest notes plus the best-fitting MOC (`moc-*.md`).

## 5. Write the note

`<vault>/zettelkasten/<slug>.md`, following this shape unless nearby notes show a different one:

```markdown
---
title: <Title> (<Author>)
type: reference
created: <YYYY-MM-DDTHH:MM>
tags: [<2-5 tags>]
status: seedling
---

# <Title> (<Author>)

<Kind>: [<Original title>](<url>) (<author/channel>, <YYYY-MM-DD>, <length if video>).

## Thesis
<2-3 sentences: the core argument.>

## <Topic sections>
<Bullets. Keep frameworks, numbers, examples, commands and caveats. Cut filler, self-promotion and repetition.>

## Takeaways
<3-5 bullets the reader can act on.>

## Related
- [[<related-note>]]
- [[<moc>]]
```

Writing rules:
- Concise and reference-friendly. Write it as a reference, not a transcript retelling, and leave out phrases like "in this video he says".
- Keep the source's own terms and frameworks, and quote short memorable lines when they carry meaning.
- Use a markdown table for comparisons and timelines.
- Do not invent facts that are not in the source. Mark any of your own interpretation as such.
- Use a plain dash "-", never an em dash.

Then add one line to the chosen MOC, next to related entries:
`- [[<slug>]] - <one-line hook>`

## 6. Mind map (opt-in, and always with a visual page)

Skip this step unless the mind map opt-in or the visual opt-in is true. The map is drawn in the style Tony Buzan set out (the iMindMap look). It is a memory aid, so it follows his rules, not a generic tree diagram:

- **Central image**: the topic in 1-3 words with one emoji picture, in the middle of a landscape page.
- **Main branches**: 3-7 thick, curved, tapering branches, each in its own colour, each carrying one KEY word in capitals that sits along the branch.
- **Sub-branches**: thinner lines in the branch's colour that flow out from the end of the line before, in lower case. At most three levels out from the centre.
- **One key word per line, always.** Never two words, a phrase or a sentence. Split a two-word idea into a line and a child line ("spaced" then "learning"), or pick the single word that triggers the rest ("cold plunge" becomes "cold" with an ice picture). A hyphenated word ("to-do") or a number with its unit ("7-8.5h") counts as one.
- **Links**: where an idea on one branch acts on another branch, add a dashed arrow with `"links": [{"from": "stress/reversible", "to": "exercise"}]`. Use one to three per map, only for links the source makes. Put the linked line first or last among its siblings so the arrow does not cross other words.
- **Pictures throughout**: an emoji on every main branch and on most sub-branches. Pick the picture that helps recall the word, e.g. a lion for "protective" if the source told a lion story.
- **Order**: branches run clockwise from the top right, in the order the ideas should be recalled.
- Use only words and numbers the source supports. Keep the numbers that matter ("80-90%", "7-8.5h") as their own lines.

Steps:

1. Write the map as JSON in the scratch folder: `{"center": {"title": ..., "icon": ...}, "branches": [{"word": ..., "icon": ..., "children": [...]}], "links": [...]}`. The header of `scripts/buzan_mindmap.py` shows the full shape.
2. Draw it: `python3 <skill_dir>/scripts/buzan_mindmap.py <map.json> <vault>/mindmaps/<slug>.svg`. Fix every warning it prints (a line with more than one word, too few or too many main branches) and run it again. A link whose end does not exist is an error and nothing is written.
3. Look at the result once before linking it. On macOS: `qlmanage -t -s 2000 -o <scratch> <svg>` and read the PNG. Rebalance the JSON if one side is much taller than the other or a branch is crowded, and reorder sibling lines if an arrow crosses a word.
4. Embed it in the note on its own line under the source line (and under the visual-page line, if there is one): `![](../mindmaps/<slug>.svg)`.

Do not hand-draw the map, and do not use Mermaid, PlantUML or markmap for it: those give boxed trees, not Buzan maps. The JSON is stored inside the SVG's `<metadata>`, so a map can be changed later without the scratch file.

## 7. Visual page (opt-in only)

1. For the core-model diagram, load the `diagram-design` skill if it is available and use it to draw the inline SVG. Otherwise follow the rules below directly.
2. Write a single self-contained HTML file to `<vault>/files/<slug>.html` (same slug as the note). If a tool generates the page elsewhere, copy it into `files/` and use that copy.
3. Page requirements:
   - A `<title>` of 2-4 words, plus a favicon as an inline SVG data URI.
   - Colour tokens on `:root`, a dark-mode override under `@media (prefers-color-scheme: dark)`, and an explicit `body` background.
   - Google Fonts only for external CSS, and no external JS unless a chart truly needs it (use cdnjs).
   - Works at phone width with a 16px side gutter and no horizontal scroll.
   - Put the mind map from step 6 first, directly under the header: inline the SVG file (without its `<metadata>`) on a white panel that scrolls sideways on a phone.
   - Show the source's structure visually: the core model as an inline SVG diagram, frameworks as cards or steps, comparisons as split bars or tables, then a bottom-line card. Don't just paste the note's text into a page.
   - A header with the source link and the note's path.
4. Link the visual from the note directly under the source line:
   `- Visual page: [files/<slug>.html](../files/<slug>.html)`
5. Mention the visual in the MOC hook ("..., with a visual page").
6. Open it: `open <vault>/files/<slug>.html`.

## 8. Respond

- Which vault the note went to and how it was chosen (explicit folder, flag, the vault the session is in, or `$ZK_NOTEBOOK_DIR`), then the paths to the note (and the mind map and the visual, if made) and the MOC that was updated.
- 4-6 bullets with the key ideas.
- Any assumptions or gaps (e.g. auto-generated captions, a paywalled article).
- Do not commit. The vault has its own backup flow.
