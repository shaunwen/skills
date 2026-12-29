#!/usr/bin/env python3
"""File the user's Claude artifacts into a local folder, only what changed.

Usage: artifact_backup.py sync

The claude.ai connectors can only be called by Claude, so the work is shared:
Claude makes read-only connector calls, and this script reads their results
from the current session's transcript, saves them, and prints the calls that
are still missing. Run it again after each round until it says DONE.

Reading results from the transcript means nothing is retyped by the model, so
every file is saved exactly as the server sent it (checked by sha256 where the
server gives one).

Environment:
  CLAUDE_ARTIFACTS_BACKUP_DIR  an existing folder; backups go in
                               claude-artifacts/ inside it (required)
  CLAUDE_CODE_SESSION_ID       set by Claude Code
"""
import base64
import hashlib
import json
import os
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

COLLECTIONS = ("dash", "datasets", "files")  # where a Data artifact keeps its content
MAX_BYTES = 4194304                          # the most one connector read returns
ASSET_TYPES = {"application/json": "json", "text/csv": "csv", "image/png": "png",
               "image/jpeg": "jpg", "image/svg+xml": "svg", "text/plain": "txt",
               "text/tab-separated-values": "tsv", "image/webp": "webp",
               "image/gif": "gif", "font/woff2": "woff2", "application/pdf": "pdf"}


class Problem(Exception):
    """This artifact can't be backed up in this run."""


# --- Reading connector results from the transcript ------------------------

def config_dir():
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")


def find_transcript():
    session = os.environ.get("CLAUDE_CODE_SESSION_ID")
    if not session:
        sys.exit("CLAUDE_CODE_SESSION_ID is not set: run this from Claude Code.")
    found = list(config_dir().glob(f"projects/*/{session}.jsonl"))
    if not found:
        sys.exit("This session's transcript was not found, so results can't be read.")
    return max(found, key=lambda p: p.stat().st_mtime)


def result_texts(block):
    """The text parts of a tool result; a result kept in a file is read back."""
    content = block.get("content")
    parts = [content] if isinstance(content, str) else \
        [p.get("text") or "" for p in content or [] if p.get("type") == "text"]
    if parts and "exceeds maximum allowed tokens" in parts[0][:300]:
        saved = re.search(r"saved to (.+?\.(?:txt|json))\.?\s", parts[0])
        if saved:
            text = Path(saved.group(1)).read_text(encoding="utf-8")
            try:  # some clients keep the parts as a JSON list
                kept = json.loads(text)
                if isinstance(kept, list):
                    return [p.get("text") or "" for p in kept], False
            except ValueError:
                pass
            return [text], False
    return parts, bool(block.get("is_error"))


def first_json(texts):
    for text in texts:
        if text.lstrip().startswith("{"):
            try:
                return json.JSONDecoder().raw_decode(text.lstrip())[0]
            except ValueError:
                pass
    return None


def saved_files(texts):
    """uri -> path for each file the client saved from a result."""
    found = {}
    for text in texts:
        match = re.match(r"\[Resource from \S+ at (.+?)\] .*? saved to (.+)$",
                         text.strip(), re.S)
        if match:
            found[match.group(1)] = Path(match.group(2).strip())
    return found


class Call:
    def __init__(self, tool, args, texts, error, time):
        self.tool, self.args, self.texts, self.error = tool, args, texts, error
        self.time = time
        self.json = first_json(texts)

    def message(self):
        return " ".join(" ".join(self.texts).split())[:200] or "no details"


def load_calls(transcript):
    """Connector calls with a result, oldest first, from the last full listing on."""
    uses, calls, seen = {}, [], set()
    with open(transcript, encoding="utf-8") as lines:
        for line in lines:
            try:
                entry = json.loads(line)
                content = (entry.get("message") or {}).get("content")
            except (ValueError, AttributeError):
                continue
            for block in content if isinstance(content, list) else []:
                if block.get("type") == "tool_use":
                    server, _, tool = block["name"].rpartition("__")
                    if "artifacts" in server:
                        uses[block["id"]] = (tool, block["input"])
                    elif "Claude_Docs" in server and tool in ("read", "export"):
                        uses[block["id"]] = ("doc_" + tool, block["input"])
                elif block.get("type") == "tool_result":
                    use = block.get("tool_use_id")
                    if use in uses and use not in seen:
                        seen.add(use)
                        try:
                            texts, error = result_texts(block)
                        except OSError as problem:
                            texts, error = [str(problem)], True
                        calls.append(Call(*uses[use], texts, error, entry.get("timestamp")))
    start = None
    for index, call in enumerate(calls):
        narrowed = {"query", "type", "shared_only", "by_name", "cursor"} & set(call.args)
        if call.tool == "list_artifacts" and not narrowed and not call.error:
            start = index
    return calls[start:] if start is not None else []


class Results:
    """Looks up results; what is missing is collected in `needed`."""

    def __init__(self, calls):
        self.calls, self.needed = calls, []

    def find(self, tool, matches):
        """The newest good result. If there are only errors, that is a Problem."""
        failed = None
        for call in reversed(self.calls):
            if call.tool == tool and matches(call.args):
                if not call.error and call.json is not None:
                    return call
                failed = failed or call
        if failed:
            raise Problem(f"{tool.replace('doc_', '')} failed: {failed.message()}")
        return None

    def get(self, tool, args, matches=None):
        call = self.find(tool, matches or (lambda a: all(a.get(k) == v for k, v in args.items())))
        if call is None:
            self.needed.append((tool, args))
        return call


# --- What each kind of artifact holds --------------------------------------

def sha256(data):
    return hashlib.sha256(data).hexdigest()


def safe_path(name):
    parts = Path(name).parts
    if not parts or Path(name).is_absolute() or ".." in parts:
        raise Problem(f"unsafe file path: {name}")
    return str(Path(*parts))


def safe_name(name, fallback):
    return re.sub(r"[^\w .,'()-]+", "-", name)[:80].strip(" .-") or fallback


def folder_name(item):
    words = re.sub(r"[^\w]+", "-", item["title"].lower().replace("'", ""))
    return f"{words[:60].strip('-') or 'untitled'}-{item['slug'][:8]}"


def fetch_files(item, results, old):
    """Web pages, Designs and other artifacts made of files."""
    listing = results.get("list_files", {"slug": item["slug"]})
    if listing is None:
        return None
    if (listing.json.get("content") or {}).get("kept_in") == "database":
        raise Problem(f"a {item.get('type_title') or 'new'} artifact keeps its content "
                      "in a database this skill doesn't know")
    files, notes, wanted = {}, [], []
    for entry in listing.json["files"]:
        path = entry["path"]
        if entry.get("of_type"):
            continue  # the type's own code, the same for everyone
        if entry.get("ref"):
            notes.append(f"{path} belongs to another artifact, not copied")
        elif entry.get("size", 0) > MAX_BYTES:
            notes.append(f"{path} is too large to read, not copied")
        else:
            data = old_file(old, safe_path(path), entry.get("sha256")) \
                or downloaded(results, item["slug"], path, entry.get("sha256"))
            if data is None:
                wanted.append(entry)
            else:
                files[safe_path(path)] = data
    batch, size = [], 0
    for entry in wanted:
        if batch and (len(batch) == 32 or size + entry.get("size", 0) > MAX_BYTES):
            results.needed.append(("read_file", {"slug": item["slug"], "paths": batch}))
            batch, size = [], 0
        batch.append(entry["path"])
        size += entry.get("size", 0)
    if batch:
        results.needed.append(("read_file", {"slug": item["slug"], "paths": batch}))
        return None
    return files, notes, {}


def old_file(old, path, digest):
    """A file from the last backup, if the server says it is still the same."""
    if old and digest and (old / path).is_file():
        data = (old / path).read_bytes()
        if sha256(data) == digest:
            return data
    return None


def downloaded(results, slug, path, digest):
    call = results.find("read_file",
                        lambda a: a.get("slug") == slug and path in (a.get("paths") or []))
    if call is None:
        return None
    where = saved_files(call.texts)
    for entry in call.json.get("files", []):
        if entry["path"] == path and entry["uri"] in where:
            data = where[entry["uri"]].read_bytes()
            if sha256(data) != (digest or entry.get("sha256")):
                raise Problem(f"{path} doesn't match the server's checksum")
            return data
    raise Problem(f"{path} was read but not saved by this client")


def fetch_doc(item, results, old, revisions):
    """Claude Docs: one Word file per tab, fetched again only if its revision moved."""
    doc = item["url"].rstrip("/").rsplit("/", 1)[-1].rsplit("-", 1)[-1]
    container = {"kind": "project", "id": doc}
    ref = {"object": "project", "id": doc}
    outline = results.get("doc_read", {"ref": ref})
    if outline is None:
        # Ask for the saved tabs' revisions in the same round, to need one round less.
        for tab in revisions:
            results.needed.append(("doc_export", {"container": container, "file": tab,
                                   "format": "docx", "language": "en", "maxBytes": 1}))
        return None
    files, new_revisions, notes, complete = {}, {}, [], True
    for tab in outline.json["files"]:
        args = {"container": container, "file": tab["id"], "format": "docx", "language": "en"}

        def for_tab(size_only):
            return lambda a: (a.get("container") or {}).get("id") == doc \
                and a.get("file") == tab["id"] and a.get("format") == "docx" \
                and (a.get("maxBytes") == 1) == size_only

        known = revisions.get(tab["id"]) or {}
        try:
            full = results.find("doc_export", for_tab(False))
            # maxBytes 1 returns the revision without the file, so an unchanged
            # Doc costs almost nothing. A Doc never saved before needs the file anyway.
            probe = full or results.get("doc_export", {**args, "maxBytes": 1} if known else args,
                                        for_tab(bool(known)))
        except Problem as problem:
            notes.append(f"tab {tab['name']!r}: {problem}")
            continue
        if probe is None:
            complete = False
            continue
        revision = probe.json.get("rev")
        kept = old / known["file"] if old and known.get("file") else None
        if full is None and revision is not None and known.get("rev") == revision \
                and kept and kept.is_file():
            name, data = known["file"], kept.read_bytes()
        elif full is None:
            results.needed.append(("doc_export", args))
            complete = False
            continue
        else:
            body = full.json.get("data") or {}
            if "bytes_b64" not in body:
                notes.append(f"tab {tab['name']!r}: exported without a file")
                continue
            data = base64.b64decode(body["bytes_b64"])
            if len(data) != body.get("bytes", len(data)):
                raise Problem(f"tab {tab['name']!r} arrived incomplete")
            title = item["title"] if len(outline.json["files"]) == 1 else tab["name"]
            name = safe_name(title, tab["id"]) + ".docx"
            if name in files:
                name = f"{name[:-5]} ({tab['id']}).docx"
            if any(n.get("code") == "dropped" for n in body.get("notes", [])):
                notes.append(f"tab {tab['name']!r}: something can't be shown in Word")
        files[name] = data
        new_revisions[tab["id"]] = {"rev": revision, "file": name}
    if not complete:
        return None
    if not files:
        raise Problem("; ".join(notes) or "the Doc has no tabs")
    return files, notes, new_revisions


def fetch_data(item, results, old):
    """Data artifacts: the database records, the page's own files and attachments."""
    slug = item["slug"]
    files, notes, records, complete = {}, [], 0, True
    for collection in COLLECTIONS:
        rows, cursor = [], ""
        while True:
            args = {"slug": slug, "collection": collection, "limit": 1000, "as_file": True}
            if cursor:
                args["cursor"] = cursor
            page = results.get("db_list", args, lambda a, c=cursor: a.get("slug") == slug
                               and a.get("collection") == collection and a.get("as_file")
                               and (a.get("cursor") or "") == c)
            if page is None:
                complete = False
                break
            if page.json.get("count"):
                where = list(saved_files(page.texts).values())
                if not where:
                    raise Problem(f"records in {collection} were not saved by this client")
                rows += [json.loads(line) for line in
                         where[0].read_text(encoding="utf-8").splitlines() if line.strip()]
            cursor = page.json.get("nextCursor") or ""
            if not cursor:
                break
        records += len(rows)
        for row in rows:
            row.pop("notice", None)
            row.pop("authorship_notice", None)
            text = (row.get("data") or {}).get("text")
            if collection == "files" and isinstance(text, str):
                files[safe_path(f"page/{row['id']}")] = text.encode()
        if rows:
            files[f"database/{collection}.jsonl"] = "".join(
                json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows).encode()

    usage = results.get("db_usage", {"slug": slug})
    if usage is None:
        complete = False
    elif usage.json["usage"]["documents"] > records:
        notes.append(f"{usage.json['usage']['documents'] - records} database records are "
                     "outside the page's documented content and were not copied")

    assets, after = [], None
    while True:
        args = {"slug": slug, **({"after": after} if after else {})}
        listing = results.get("list_assets", args, lambda a, n=after: a.get("slug") == slug
                              and a.get("after") == n)
        if listing is None:
            return None
        assets += listing.json.get("assets", [])
        after = listing.json.get("next")
        if not after:
            break
    for asset in assets:
        name = f"attachments/{asset['opaque_id']}." \
               f"{ASSET_TYPES.get(asset['content_type'].split(';')[0], 'bin')}"
        if asset.get("readable") is False or asset["size_bytes"] > MAX_BYTES:
            notes.append(f"attachment {asset['opaque_id']} can't be read, not copied")
            continue
        data = old_file(old, name, asset["sha256"])
        if data is None:
            args = {"slug": slug, "id": asset["opaque_id"]}
            if asset["size_bytes"] > 1048576:
                args["max_bytes"] = MAX_BYTES
            call = results.get("read_asset", args)
            if call is None:
                complete = False
                continue
            data = asset_bytes(call)
            if data is None or sha256(data) != asset["sha256"]:
                notes.append(f"attachment {asset['opaque_id']} didn't match its checksum, "
                             "not copied")
                continue
        files[name] = data
    return (files, notes, {}) if complete else None


def asset_bytes(call):
    for path in saved_files(call.texts).values():
        return path.read_bytes()
    for text in call.texts:
        match = re.fullmatch(r"<(untrusted-document-\w+)>(.*)</\1>", text.strip(), re.S)
        if match:
            return match.group(2).encode()
    return None


# --- The backup folder -----------------------------------------------------

def kind_of(item):
    return {"Docs": "doc", "Data": "data"}.get(item.get("type_title"), "files")


def read_folder(folder):
    return {str(p.relative_to(folder)): p.read_bytes()
            for p in folder.rglob("*") if p.is_file() and p.name != ".DS_Store"}


def store(root, folder, files, stamp):
    """Put the new content in place. The copy it replaces moves to _older/."""
    target = root / folder
    if target.is_dir() and read_folder(target) == files:
        return False
    fresh = root / f".incoming-{folder}"
    shutil.rmtree(fresh, ignore_errors=True)
    for name, data in files.items():
        path = fresh / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    if target.exists():
        older = root / "_older" / folder / stamp
        older.parent.mkdir(parents=True, exist_ok=True)
        os.rename(target, older)
    os.rename(fresh, target)
    return True


def save_manifest(root, manifest):
    temp = root / ".manifest.tmp"
    temp.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(temp, root / "manifest.json")


def backup_root():
    setting = os.environ.get("CLAUDE_ARTIFACTS_BACKUP_DIR")
    if not setting:
        sys.exit("CLAUDE_ARTIFACTS_BACKUP_DIR is not set. Add this to ~/.zshrc, then open "
                 'a new terminal:\n  export CLAUDE_ARTIFACTS_BACKUP_DIR="$HOME/backups"')
    base = Path(setting).expanduser()
    if not base.is_dir():
        sys.exit(f"The backup folder {base} doesn't exist. Is its drive connected?")
    root = base / "claude-artifacts"
    root.mkdir(mode=0o700, exist_ok=True)
    return root


def listed_items(calls):
    """The user's own artifacts, and whether the listing may have been cut short."""
    listing = calls[0]
    entries = listing.json.get("artifacts", [])
    limit = listing.args.get("limit") or 200
    return [a for a in entries if a.get("rel") == "mine" and not a.get("soft_deleted")], \
        len(entries) >= limit


# --- One round --------------------------------------------------------------

def fetch(item, entry, root, results):
    """(files, notes, revisions), or None while calls are still missing."""
    old = root / entry["folder"] if entry and (root / entry["folder"]).is_dir() else None
    kind = kind_of(item)
    if kind == "doc":
        got = fetch_doc(item, results, old, entry.get("revisions", {}) if old else {})
    elif kind == "data":
        got = fetch_data(item, results, old)
    else:
        got = fetch_files(item, results, old)
    if results.needed or got is None:
        return None
    if not got[0]:
        raise Problem("nothing in it could be read")
    return got


def sync():
    os.umask(0o077)
    root = backup_root()
    calls = load_calls(find_transcript())
    if not calls or not calls[0].json:
        print('NEXT: call list_artifacts with {"limit": 500}, then run sync again.')
        return 0
    items, cut_short = listed_items(calls)
    started = datetime.fromisoformat(calls[0].time.replace("Z", "+00:00")).replace(microsecond=0)
    now = datetime.now().astimezone()
    manifest_file = root / "manifest.json"
    manifest = json.loads(manifest_file.read_text(encoding="utf-8")) \
        if manifest_file.exists() else {"artifacts": {}}
    known = manifest["artifacts"]
    todo, failed = [], []

    for item in items:
        entry = known.get(item["slug"])
        stamp = [item["version"], item.get("updated_at")]
        # A page's files can't change without a new version. The text of Docs and
        # Data can, so those are looked at every time.
        if kind_of(item) == "files" and entry and entry["stamp"] == stamp \
                and (root / entry["folder"]).is_dir():
            continue
        results = Results(calls)
        try:
            got = fetch(item, entry, root, results)
            if got is None:
                todo += results.needed
                continue
            files, notes, revisions = got
            folder = entry["folder"] if entry else folder_name(item)
            changed = store(root, folder, files, now.strftime("%Y-%m-%d-%H%M%S"))
        except (Problem, OSError, KeyError, ValueError, TypeError) as problem:
            failed.append((item["title"], str(problem) if isinstance(problem, Problem) else
                           f"unexpected result ({type(problem).__name__}: {problem})"))
            continue
        time = now.isoformat(timespec="seconds")
        known[item["slug"]] = {
            "title": item["title"], "url": item["url"],
            "type": item.get("type_title") or "Web page",
            "folder": folder, "stamp": stamp, "revisions": revisions, "notes": notes,
            "first_backed_up_at": entry["first_backed_up_at"] if entry else time,
            "backed_up_at": time if changed or not entry else entry["backed_up_at"],
        }
        save_manifest(root, manifest)  # after each one, so a stopped run keeps its work

    if todo:
        print(f"NEXT: make these {len(todo)} calls (in parallel), then run sync again.")
        for tool, args in todo:
            server = "Claude Docs" if tool.startswith("doc_") else "claude-artifacts"
            print(f"- {server}: {tool.replace('doc_', '')} {json.dumps(args, ensure_ascii=False)}")
        return 0

    manifest["last_checked_at"] = now.isoformat(timespec="seconds")
    save_manifest(root, manifest)
    report(root, known, items, started, failed, cut_short)
    return 1 if failed or cut_short else 0


def report(root, known, items, started, failed, cut_short):
    since = lambda entry, field: datetime.fromisoformat(entry[field]) >= started
    listed = {i["slug"] for i in items}
    entries = [known[i["slug"]] for i in items if i["slug"] in known]
    broken = {title for title, _ in failed}
    groups = {"New": [], "Updated": [], "Unchanged": []}
    for entry in entries:
        group = "New" if since(entry, "first_backed_up_at") else \
            "Updated" if since(entry, "backed_up_at") else "Unchanged"
        if entry["title"] not in broken:
            groups[group].append(entry)
    print(f"DONE: {len(items)} artifacts checked. Backup folder: {root}")
    for group, members in groups.items():
        print(f"{group}: {len(members)}")
        for entry in members:
            if group != "Unchanged":
                print(f"  - {entry['title']} ({entry['type']})")
            for note in entry["notes"]:
                print(f"    note, {entry['title']}: {note}")
    if failed:
        print(f"Failed: {len(failed)}, tried again next time")
        for title, why in failed:
            print(f"  - {title}: {why}")
    gone = [e["title"] for slug, e in known.items() if slug not in listed]
    if gone and not cut_short:
        print(f"No longer in the account, backup kept: {', '.join(gone)}")
    if cut_short:
        print("WARNING: the listing was full, so older artifacts may be missing from it. "
              "Repeat it with a higher limit.")


if __name__ == "__main__":
    if sys.argv[1:] != ["sync"]:
        print(__doc__)
        sys.exit(2)
    sys.exit(sync())
