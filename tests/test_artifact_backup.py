import base64
import contextlib
import hashlib
import io
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "claude-artifacts-backup" / "scripts"))

import artifact_backup  # noqa: E402

PAGE = "11111111-aaaa-4000-8000-000000000001"
DOC = "22222222-aaaa-4000-8000-000000000002"


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


class ArtifactBackupTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name)
        self.backups = self.temp / "backups"
        self.backups.mkdir()
        self.root = self.backups / "claude-artifacts"
        self.transcript = self.temp / "config" / "projects" / "p" / "s1.jsonl"
        self.transcript.parent.mkdir(parents=True)
        self.transcript.touch()
        env = mock.patch.dict(os.environ, {
            "CLAUDE_ARTIFACTS_BACKUP_DIR": str(self.backups),
            "CLAUDE_CONFIG_DIR": str(self.temp / "config"),
            "CLAUDE_CODE_SESSION_ID": "s1"})
        env.start()
        self.addCleanup(env.stop)
        # What the pretend account holds
        self.page = {"version": "v1", "text": "<p>one</p>"}
        self.doc = {"rev": 1, "bytes": b"word one"}
        self.listed = [PAGE, DOC]
        self.broken = set()
        self.clock = datetime.now(timezone.utc) - timedelta(minutes=5)
        self.count = 0
        self.made = []

    # --- a pretend server and client ---

    def record(self, server, tool, args, texts, error=False):
        self.count += 1
        use = f"use{self.count}"
        entries = [
            {"message": {"content": [{"type": "tool_use", "id": use,
                                      "name": f"mcp__{server}__{tool}", "input": args}]}},
            {"timestamp": self.clock.isoformat().replace("+00:00", "Z"),
             "message": {"content": [{"type": "tool_result", "tool_use_id": use, "is_error": error,
                                      "content": [{"type": "text", "text": t} for t in texts]}]}}]
        with open(self.transcript, "a") as out:
            out.writelines(json.dumps(e) + "\n" for e in entries)

    def list_artifacts(self):
        everything = {
            PAGE: {"slug": PAGE, "title": "My page, one", "version": self.page["version"], "rel": "mine",
                   "updated_at": "2026-01-01T00:00:00Z", "url": "https://claude.ai/artifact/page"},
            DOC: {"slug": DOC, "title": "My doc", "version": "d1", "rel": "mine", "type_title": "Docs",
                  "updated_at": "2026-01-01T00:00:00Z", "url": "https://claude.ai/artifact/DocId"}}
        self.record("claude-artifacts", "list_artifacts", {"limit": 500},
                    [json.dumps({"artifacts": [everything[s] for s in self.listed]})])

    def answer(self, server, tool, args):
        text = self.page["text"]
        if tool in self.broken:
            return ["server error"], True
        if tool == "list_files":
            return [json.dumps({"files": [{"path": "index.html", "size": len(text), "sha256": digest(text)},
                                          {"path": "type.js", "size": 1, "of_type": True}]})], False
        if tool == "read_file":
            saved = self.temp / f"saved{self.count}.html"
            saved.write_text(text)
            uri = f"artifact://{PAGE}/index.html"
            return [json.dumps({"files": [{"uri": uri, "path": "index.html", "sha256": digest(text)}]}),
                    f"[Resource from claude-artifacts at {uri}] Binary content saved to {saved}"], False
        if tool == "read":
            return [json.dumps({"files": [{"id": "tab1", "name": "Tab 1"}]}) + "\n\nguidance"], False
        data = {"noFile": "x"} if args.get("maxBytes") == 1 else {
            "bytes": len(self.doc["bytes"]), "bytes_b64": base64.b64encode(self.doc["bytes"]).decode()}
        return [json.dumps({"rev": self.doc["rev"], "data": data})], False

    def sync(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = artifact_backup.sync()
        return code, out.getvalue()

    def back_up(self):
        """List, then sync and make the calls it asks for until it is done."""
        self.made = []
        self.list_artifacts()
        for _ in range(6):
            code, out = self.sync()
            if out.startswith("DONE"):
                self.age_backup()
                return code, out
            for line in out.splitlines()[1:]:
                server, _, rest = line[2:].partition(": ")
                tool, _, args = rest.partition(" ")
                args = json.loads(args)
                self.made.append((tool, args.get("maxBytes")))
                self.record(server.replace(" ", "_"), tool, args, *self.answer(server, tool, args))
        self.fail("sync never finished")

    def age_backup(self):
        """Move the saved times back an hour, so that the next run is a later one."""
        path = self.root / "manifest.json"
        manifest = json.loads(path.read_text())
        for entry in manifest["artifacts"].values():
            for field in ("first_backed_up_at", "backed_up_at"):
                entry[field] = (datetime.fromisoformat(entry[field]) - timedelta(hours=1)).isoformat()
        path.write_text(json.dumps(manifest))

    def content(self):
        return {str(p.relative_to(self.root)): p.read_bytes()
                for p in self.root.rglob("*") if p.is_file() and p.name != "manifest.json"}

    # --- tests ---

    def test_first_run_saves_everything(self):
        # GIVEN an empty backup folder
        # WHEN a backup runs
        code, out = self.back_up()

        # THEN each artifact's own files are saved, without the type's code
        self.assertEqual(0, code)
        self.assertIn("New: 2", out)
        self.assertEqual({"my-page-one-11111111/index.html": b"<p>one</p>",
                          "my-doc-22222222/My doc.docx": b"word one"}, self.content())

    def test_second_run_downloads_nothing_when_nothing_changed(self):
        # GIVEN a finished backup
        self.back_up()
        before = self.content()

        # WHEN it runs again
        _, out = self.back_up()

        # THEN only the Doc's revision is checked, in one round, and no file is fetched
        self.assertIn("Unchanged: 2", out)
        self.assertEqual([("read", None), ("export", 1)], self.made)
        self.assertEqual(before, self.content())

    def test_only_the_changed_page_is_fetched_and_its_old_copy_kept(self):
        # GIVEN a finished backup and a new version of the page
        self.back_up()
        self.page = {"version": "v2", "text": "<p>two</p>"}

        # WHEN it runs again
        _, out = self.back_up()

        # THEN the page is updated, the old copy moves to _older, and the Doc isn't downloaded
        self.assertIn("Updated: 1\n  - My page, one", out)
        self.assertNotIn(("export", None), self.made)
        saved = self.content()
        self.assertEqual(b"<p>two</p>", saved["my-page-one-11111111/index.html"])
        older = [data for name, data in saved.items() if name.startswith("_older/my-page-one-11111111/")]
        self.assertEqual([b"<p>one</p>"], older)

    def test_edited_doc_is_found_although_its_listing_is_the_same(self):
        # GIVEN a finished backup and a Doc edited without a change in the listing
        self.back_up()
        self.doc = {"rev": 2, "bytes": b"word two"}

        # WHEN it runs again
        _, out = self.back_up()

        # THEN the Doc is updated and the page isn't touched
        self.assertIn("Updated: 1\n  - My doc", out)
        self.assertNotIn("list_files", [tool for tool, _ in self.made])
        self.assertEqual(b"word two", self.content()["my-doc-22222222/My doc.docx"])

    def test_deleted_artifact_keeps_its_backup(self):
        # GIVEN a finished backup and a page deleted from the account
        self.back_up()
        self.listed = [DOC]

        # WHEN it runs again
        _, out = self.back_up()

        # THEN the backup is kept and reported
        self.assertIn("No longer in the account, backup kept: My page, one", out)
        self.assertIn("my-page-one-11111111/index.html", self.content())

    def test_failure_is_reported_and_tried_again_next_time(self):
        # GIVEN a server that can't list the page's files
        self.broken = {"list_files"}

        # WHEN a backup runs, and runs again once the server works
        failed_code, failed_out = self.back_up()
        self.broken = set()
        code, out = self.back_up()

        # THEN the first run reports the failure and still saves the Doc, and the second saves the page
        self.assertEqual(1, failed_code)
        self.assertIn("Failed: 1", failed_out)
        self.assertEqual(0, code)
        self.assertIn("New: 1\n  - My page, one", out)
        self.assertEqual(2, len(self.content()))

    def test_damaged_download_is_not_saved(self):
        # GIVEN a file whose content doesn't match the server's checksum
        real = self.answer

        def damaged(server, tool, args):
            texts, error = real(server, tool, args)
            if tool == "read_file":
                Path(texts[1].rsplit("saved to ", 1)[1]).write_text("damaged")
            return texts, error

        # WHEN a backup runs
        with mock.patch.object(self, "answer", damaged):
            code, out = self.back_up()

        # THEN it fails for that artifact and saves nothing for it
        self.assertEqual(1, code)
        self.assertIn("doesn't match the server's checksum", out)
        self.assertNotIn("my-page-one-11111111/index.html", self.content())

    def test_unset_or_missing_folder_stops_with_a_clear_message(self):
        # GIVEN no setting, or one that names a folder that isn't there
        for value, message in ((None, "is not set"), (str(self.temp / "gone"), "doesn't exist")):
            with self.subTest(value), mock.patch.dict(os.environ):
                os.environ.pop("CLAUDE_ARTIFACTS_BACKUP_DIR")
                if value:
                    os.environ["CLAUDE_ARTIFACTS_BACKUP_DIR"] = value

                # WHEN sync runs THEN it stops and says why
                with self.assertRaises(SystemExit) as stopped:
                    self.sync()
                self.assertIn(message, str(stopped.exception))


if __name__ == "__main__":
    unittest.main()
