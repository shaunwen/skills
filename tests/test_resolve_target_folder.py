import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = (
    Path(__file__).resolve().parent.parent
    / "agent-note-capture"
    / "scripts"
    / "resolve_target_folder.py"
)


class ResolveTargetFolderTest(unittest.TestCase):
    def setUp(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.root = Path(temp_dir.name).resolve()
        self.personal_vault = self.make_vault("personal-vault")
        self.work_vault = self.make_vault("work-vault")
        self.outside = self.root / "repos" / "foo"
        self.outside.mkdir(parents=True)

    def make_vault(self, name):
        vault = self.root / name
        (vault / ".zk").mkdir(parents=True)
        (vault / "zettelkasten").mkdir()
        return vault

    def run_resolver(self, *args, cwd, env=None):
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            cwd=str(cwd),
            env={"PATH": os.environ.get("PATH", ""), **(env or {})},
            capture_output=True,
            text=True,
        )

    def test_uses_default_vault_when_outside_any_vault(self):
        # GIVEN a session outside every vault with a default vault configured
        env = {"ZK_NOTEBOOK_DIR": str(self.work_vault)}

        # WHEN the vault is resolved without a flag
        result = self.run_resolver(cwd=self.outside, env=env)

        # THEN the default vault is chosen
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), str(self.work_vault))
        self.assertIn("ZK_NOTEBOOK_DIR", result.stderr)

    def test_vault_containing_the_session_wins_over_default_vault(self):
        # GIVEN a session inside a subfolder of the personal vault
        # AND a default vault pointing at the work vault
        env = {"ZK_NOTEBOOK_DIR": str(self.work_vault)}

        # WHEN the vault is resolved without a flag
        result = self.run_resolver(cwd=self.personal_vault / "zettelkasten", env=env)

        # THEN the vault containing the session is chosen
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), str(self.personal_vault))
        self.assertIn("vault containing the current folder", result.stderr)

    def test_personal_flag_reaches_personal_vault_from_outside_any_vault(self):
        # GIVEN a session outside every vault whose default is the work vault
        env = {
            "ZK_NOTEBOOK_DIR": str(self.work_vault),
            "NOTES_VAULT_PERSONAL": str(self.personal_vault),
            "NOTES_VAULT_WORK": str(self.work_vault),
        }

        # WHEN the vault is resolved with the personal flag
        result = self.run_resolver("--vault", "personal", cwd=self.outside, env=env)

        # THEN the personal vault is chosen
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), str(self.personal_vault))
        self.assertIn("NOTES_VAULT_PERSONAL", result.stderr)

    def test_flag_wins_over_vault_containing_the_session(self):
        # GIVEN a session inside the personal vault
        env = {"NOTES_VAULT_WORK": str(self.work_vault)}

        # WHEN the vault is resolved with the work flag
        result = self.run_resolver("--vault", "work", cwd=self.personal_vault, env=env)

        # THEN the work vault is chosen
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), str(self.work_vault))

    def test_unconfigured_flag_fails_instead_of_falling_back(self):
        # GIVEN a session inside the work vault with a default vault configured
        # AND no personal vault variable
        env = {"ZK_NOTEBOOK_DIR": str(self.work_vault)}

        # WHEN the vault is resolved with the personal flag
        result = self.run_resolver("--vault", "personal", cwd=self.work_vault, env=env)

        # THEN it fails and names the variable to set
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertIn("NOTES_VAULT_PERSONAL", result.stderr)

    def test_flag_pointing_at_missing_folder_fails_instead_of_falling_back(self):
        # GIVEN a personal vault variable pointing at a folder that does not exist
        env = {
            "ZK_NOTEBOOK_DIR": str(self.work_vault),
            "NOTES_VAULT_PERSONAL": str(self.root / "missing"),
        }

        # WHEN the vault is resolved with the personal flag
        result = self.run_resolver("--vault", "personal", cwd=self.outside, env=env)

        # THEN it fails without choosing another vault
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertIn("does not exist", result.stderr)

    def test_explicit_folder_wins_over_flag_and_session_vault(self):
        # GIVEN a session inside the personal vault and a configured work vault
        env = {"NOTES_VAULT_WORK": str(self.work_vault)}
        explicit_folder = self.outside

        # WHEN the vault is resolved with both an explicit folder and a flag
        result = self.run_resolver(
            "--target-folder",
            str(explicit_folder),
            "--vault",
            "work",
            cwd=self.personal_vault,
            env=env,
        )

        # THEN the explicit folder is chosen
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), str(explicit_folder))
        self.assertIn("explicit folder", result.stderr)

    def test_fails_when_nothing_resolves(self):
        # GIVEN a session outside every vault and no vault variables

        # WHEN the vault is resolved without a flag
        result = self.run_resolver(cwd=self.outside)

        # THEN it fails and says how to choose a vault
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertIn("ZK_NOTEBOOK_DIR", result.stderr)

    def test_retired_notes_dir_variable_is_ignored(self):
        # GIVEN a session outside every vault with only the retired NOTES_DIR set
        env = {"NOTES_DIR": str(self.personal_vault)}

        # WHEN the vault is resolved without a flag
        result = self.run_resolver(cwd=self.outside, env=env)

        # THEN nothing resolves
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")


if __name__ == "__main__":
    unittest.main()
