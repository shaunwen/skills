#!/usr/bin/env python3

import argparse
import os
import sys
from pathlib import Path
from typing import Mapping, Optional, Tuple

VAULT_ENV_VARS = {"personal": "NOTES_VAULT_PERSONAL", "work": "NOTES_VAULT_WORK"}
DEFAULT_ENV_VAR = "ZK_NOTEBOOK_DIR"
VAULT_MARKER = ".zk"


class ResolutionError(Exception):
    pass


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Resolve the notes vault. First match wins: --target-folder, --vault, "
            f"the vault containing the current folder, then ${DEFAULT_ENV_VAR}."
        )
    )
    parser.add_argument(
        "--target-folder",
        help="Explicit notes folder. Wins over everything else.",
    )
    parser.add_argument(
        "--vault",
        choices=sorted(VAULT_ENV_VARS),
        help="Named vault, read from $NOTES_VAULT_PERSONAL or $NOTES_VAULT_WORK.",
    )
    return parser.parse_args()


def find_enclosing_vault(start: Path) -> Optional[Path]:
    for folder in (start, *start.parents):
        if (folder / VAULT_MARKER).is_dir():
            return folder
    return None


def resolve(
    target_folder: Optional[str],
    vault: Optional[str],
    cwd: Path,
    env: Mapping[str, str],
) -> Tuple[Path, str]:
    if target_folder:
        return Path(target_folder), "explicit folder"

    if vault:
        env_var = VAULT_ENV_VARS[vault]
        value = env.get(env_var)
        if not value:
            raise ResolutionError(
                f"The `{vault}` vault is not configured. Export {env_var}."
            )
        return Path(value), f"`{vault}` flag (${env_var})"

    enclosing_vault = find_enclosing_vault(cwd)
    if enclosing_vault:
        return enclosing_vault, "vault containing the current folder"

    value = env.get(DEFAULT_ENV_VAR)
    if value:
        return Path(value), f"${DEFAULT_ENV_VAR}"

    raise ResolutionError(
        "No notes vault found. Pass --target-folder or --vault, run from inside "
        f"a vault, or export {DEFAULT_ENV_VAR}."
    )


def main() -> int:
    args = parse_args()

    try:
        folder, chosen_by = resolve(
            args.target_folder, args.vault, Path.cwd(), os.environ
        )
    except ResolutionError as error:
        print(error, file=sys.stderr)
        return 1

    target = folder.expanduser().resolve()
    if not target.exists():
        print(f"Target folder does not exist: {target}", file=sys.stderr)
        return 1
    if not target.is_dir():
        print(f"Target path is not a directory: {target}", file=sys.stderr)
        return 1

    print(f"Chosen by: {chosen_by}", file=sys.stderr)
    print(str(target))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
