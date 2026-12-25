#!/usr/bin/env python3
"""Beginner-friendly installer, status checker, and uninstaller for the
PUKEY GODDESS SHOT TRICK CrossOver / Whisky video fix.
"""

from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
SOURCE_DIR = Path(__file__).resolve().parent
PATCH_DLL_PATH = ROOT_DIR / "version.dll"
SHA256SUMS_PATH = ROOT_DIR / "SHA256SUMS"
BACKUP_FILENAME = ".pukey-fix-backup.json"

USE_WHISKY = os.environ.get("PUKEY_FIX_WHISKY") == "1"

GAME_NAME = "PUKEY GODDESS SHOT TRICK"
GAME_EXE_NAME = "PUKEY_GODDESS_SHOT_TRICK-Win64-Shipping.exe"
GAME_SUBPATH = Path("PUKEY_GODDESS_SHOT_TRICK/Binaries/Win64") / GAME_EXE_NAME

TESTED_GAME_SHA256 = "498b3bd52c0a5b8131d474858ada084de1a419ed41862414fde3948dd8784297"
PREVIOUS_PATCH_SHA256 = "04b23fd0e7404c48c720eb2c3211f7ac4b5568a0f38983d4966f81f839ff555a"

RELEASE_ZIP_URL = (
    "https://github.com/Litehubs/pukey-crossover-video-fix/"
    "releases/download/v0.3.0/PUKEY-CrossOver-video-fix-v0.3.0.zip"
)

REG_KEY = rf"HKCU\Software\Wine\AppDefaults\{GAME_EXE_NAME}\DllOverrides"
FIX_VERSION_OVERRIDE = "native,builtin"

LOG_REL_PATH = Path("drive_c/ue5-media-fix.log")

sys.path.insert(0, str(SOURCE_DIR))
import pe  # noqa: E402


class FixError(RuntimeError):
    """Raised for expected, user-actionable errors."""


@dataclass
class GameTarget:
    bottle_name: str
    bottle_dir: Path
    exe_path: Path

    @property
    def win64_dir(self) -> Path:
        return self.exe_path.parent

    @property
    def system32_version_dll(self) -> Path:
        return self.bottle_dir / "drive_c/windows/system32/version.dll"

    @property
    def backup_path(self) -> Path:
        return self.win64_dir / BACKUP_FILENAME


# ---------------------------------------------------------------------------
# Common helpers
# ---------------------------------------------------------------------------

def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def expected_patch_sha256() -> str:
    if not SHA256SUMS_PATH.is_file():
        raise FixError(f"Missing SHA256SUMS file at {SHA256SUMS_PATH}")

    for line in SHA256SUMS_PATH.read_text(encoding="utf-8").splitlines():
        parts = line.strip().split()
        if len(parts) == 2 and parts[1].lstrip("*") == "version.dll":
            return parts[0].lower()

    raise FixError("Could not find version.dll hash in SHA256SUMS")


def ensure_patch_dll() -> str:
    """Return the verified SHA-256 of version.dll, downloading if needed."""
    expected = expected_patch_sha256()

    if PATCH_DLL_PATH.is_file():
        actual = sha256_file(PATCH_DLL_PATH)
        if actual == expected:
            print("   OK: version.dll found and verified.")
            return expected

        print(
            "   Existing version.dll hash did not match SHA256SUMS; "
            "re-downloading..."
        )
    else:
        print(
            "   version.dll is not in this folder yet. "
            "Downloading official release..."
        )

    try:
        with tempfile.TemporaryDirectory() as tmp:
            zip_path = Path(tmp) / "release.zip"

            res = subprocess.run(
                ["curl", "-fsSL", "-o", str(zip_path), RELEASE_ZIP_URL],
                capture_output=True,
                text=True,
                check=False,
            )

            if res.returncode != 0:
                raise FixError(
                    f"Download failed: {(res.stderr or res.stdout).strip()}"
                )

            with zipfile.ZipFile(zip_path, "r") as zf:
                members = [
                    m for m in zf.namelist()
                    if m.endswith("/version.dll") or m == "version.dll"
                ]

                if not members:
                    raise FixError(
                        "Downloaded archive did not contain version.dll."
                    )

                extracted = Path(tmp) / "version.dll"

                with zf.open(members[0]) as src, extracted.open("wb") as dst:
                    shutil.copyfileobj(src, dst)

            actual = sha256_file(extracted)

            if actual != expected:
                raise FixError(
                    "Downloaded version.dll failed checksum check "
                    f"(got {actual}, expected {expected})."
                )

            shutil.copy2(extracted, PATCH_DLL_PATH)

    except FixError:
        raise

    except Exception as exc:
        raise FixError(
            "Could not obtain version.dll automatically.\n"
            f"   Reason: {exc}\n"
            "   Download PUKEY-CrossOver-video-fix.zip from GitHub Releases "
            "and place\n"
            f"   version.dll next to Install Fix.command ({PATCH_DLL_PATH})."
        ) from exc

    print("   OK: Downloaded and verified version.dll.")
    return expected


# ---------------------------------------------------------------------------
# CrossOver-specific functions
#
# These functions are intentionally kept unchanged.
# ---------------------------------------------------------------------------

def find_crossover_wine() -> Path:
    """Locate CrossOver's wine CLI binary."""
    candidates: list[str] = []

    for pattern in (
        "/Applications/CrossOver*.app",
        str(Path.home() / "Applications/CrossOver*.app"),
    ):
        candidates.extend(sorted(glob.glob(pattern)))

    # Prefer CrossOver.app over CrossOver Preview.app if both exist.
    candidates.sort(
        key=lambda p: (
            0 if Path(p).name == "CrossOver.app" else 1,
            p,
        )
    )

    for app in candidates:
        wine = (
            Path(app)
            / "Contents/SharedSupport/CrossOver/bin/wine"
        )

        if wine.is_file() and os.access(wine, os.X_OK):
            return wine

    # Spotlight fallback if installed outside /Applications.
    try:
        res = subprocess.run(
            [
                "mdfind",
                "kMDItemCFBundleIdentifier == 'com.codeweavers.CrossOver'",
            ],
            capture_output=True,
            text=True,
            check=False,
        )

        for app in res.stdout.splitlines():
            wine = (
                Path(app.strip())
                / "Contents/SharedSupport/CrossOver/bin/wine"
            )

            if wine.is_file() and os.access(wine, os.X_OK):
                return wine

    except OSError:
        pass

    raise FixError(
        "CrossOver was not found in /Applications or ~/Applications.\n"
        "   Make sure CrossOver is installed before running this fix."
    )


def discover_bottle_roots() -> list[Path]:
    """Find directories that store CrossOver bottles."""
    roots: list[Path] = []

    env_path = os.environ.get("CX_BOTTLE_PATH", "")

    for item in env_path.split(":"):
        if item.strip():
            roots.append(Path(item).expanduser())

    try:
        res = subprocess.run(
            [
                "defaults",
                "read",
                "com.codeweavers.CrossOver",
                "BottleDir",
            ],
            capture_output=True,
            text=True,
            check=False,
        )

        if res.returncode == 0 and res.stdout.strip():
            roots.append(Path(res.stdout.strip()).expanduser())

    except OSError:
        pass

    roots.append(
        Path.home()
        / "Library/Application Support/CrossOver/Bottles"
    )

    unique: list[Path] = []
    seen: set[Path] = set()

    for root in roots:
        resolved = root.resolve() if root.exists() else root

        if resolved not in seen and root.is_dir():
            seen.add(resolved)
            unique.append(root)

    return unique


def list_bottles() -> list[Path]:
    bottles: list[Path] = []

    for root in discover_bottle_roots():
        for entry in sorted(root.iterdir()):
            if entry.is_dir() and (entry / "drive_c").is_dir():
                bottles.append(entry)

    return bottles


def resolve_windows_path(
    bottle_dir: Path,
    win_path: str,
) -> Path | None:
    """Translate a Windows path into a macOS Path."""
    cleaned = win_path.replace("\\\\", "\\").strip()

    m = re.match(r"^([A-Za-z]):[\\/](.*)$", cleaned)

    if not m:
        return None

    drive, rest = m.group(1).lower(), m.group(2)
    drive_link = bottle_dir / "dosdevices" / f"{drive}:"

    if not drive_link.exists():
        if drive == "c":
            base = bottle_dir / "drive_c"
        else:
            return None
    else:
        base = Path(os.path.realpath(drive_link))

    cur = base

    for part in [p for p in re.split(r"[\\/]+", rest) if p]:
        nxt = cur / part

        if nxt.exists():
            cur = nxt
            continue

        # Case-insensitive fallback.
        if cur.is_dir():
            match = next(
                (
                    c for c in cur.iterdir()
                    if c.name.lower() == part.lower()
                ),
                None,
            )

            if match is not None:
                cur = match
                continue

        return None

    return cur


def steam_library_dirs(bottle_dir: Path) -> list[Path]:
    """Find Steam library directories inside a bottle."""
    steam_candidates = [
        bottle_dir / "drive_c/Program Files (x86)/Steam",
        bottle_dir / "drive_c/Program Files/Steam",
    ]

    libs: list[Path] = []
    seen: set[Path] = set()

    def add_lib(path: Path) -> None:
        if path.is_dir():
            resolved = path.resolve()

            if resolved not in seen:
                seen.add(resolved)
                libs.append(path)

    for steam_dir in steam_candidates:
        if not steam_dir.is_dir():
            continue

        add_lib(steam_dir)

        vdf = steam_dir / "steamapps/libraryfolders.vdf"

        if vdf.is_file():
            text = vdf.read_text(
                encoding="utf-8",
                errors="replace",
            )

            for match in re.finditer(r'"path"\s+"([^"]+)"', text):
                resolved = resolve_windows_path(
                    bottle_dir,
                    match.group(1),
                )

                if resolved is not None:
                    add_lib(resolved)

    return libs


def find_game_targets(
    bottle_filter: str | None = None,
) -> list[GameTarget]:
    """Locate the game across CrossOver bottles."""
    targets: list[GameTarget] = []

    for bottle in list_bottles():
        if (
            bottle_filter
            and bottle.name.lower() != bottle_filter.lower()
        ):
            continue

        for lib in steam_library_dirs(bottle):
            exe = (
                lib
                / "steamapps/common/PUKEY_GODDESS_SHOT_TRICK"
                / GAME_SUBPATH
            )

            if exe.is_file():
                targets.append(
                    GameTarget(bottle.name, bottle, exe)
                )
                break

    return targets


# ---------------------------------------------------------------------------
# Whisky-specific functions
# ---------------------------------------------------------------------------

WHISKY_BUNDLE_IDS = (
    "com.isaacmarovitz.Whisky",
    "com.franke.Whisky",
)


def whisky_application_support_dirs() -> list[Path]:
    """Return Whisky Application Support directories.

    Wine runtimes are normally installed here rather than inside Whisky.app.
    Supports the original Whisky and the community fork.
    """
    base = (
        Path.home()
        / "Library/Application Support"
    )

    return [
        base / bundle_id
        for bundle_id in WHISKY_BUNDLE_IDS
    ]


def find_whisky_wine() -> Path:
    """Locate Whisky's Wine executable.

    Whisky stores its Wine runtime in Application Support.
    Also check the application bundle as a fallback.
    """
    candidates: list[Path] = []

    # Primary location: Application Support.
    for support_dir in whisky_application_support_dirs():
        wine_bin = support_dir / "Libraries/Wine/bin"

        candidates.extend([
            wine_bin / "wine64",
            wine_bin / "wine",
        ])

    # Fallback: Whisky application bundles.
    app_patterns = [
        "/Applications/Whisky*.app",
        str(Path.home() / "Applications/Whisky*.app"),
    ]

    for pattern in app_patterns:
        for app in glob.glob(pattern):
            resources = Path(app) / "Contents/Resources"

            candidates.extend([
                resources / "wine64",
                resources / "wine",
                resources / "Libraries/Wine/bin/wine64",
                resources / "Libraries/Wine/bin/wine",
            ])

    for candidate in candidates:
        if candidate.is_file() and os.access(candidate, os.X_OK):
            print(f"   Whisky Wine: {candidate}")
            return candidate

    searched = "\n".join(
        f"   - {directory / 'Libraries/Wine/bin'}"
        for directory in whisky_application_support_dirs()
    )

    raise FixError(
        "Could not find Whisky's Wine executable.\n"
        "   Searched the following Application Support locations:\n"
        f"{searched}\n"
        "   Open Whisky at least once to install its Wine runtime."
    )


def discover_whisky_bottle_roots() -> list[Path]:
    """Find Whisky bottle directories.

    Original Whisky:
        ~/Library/Containers/com.isaacmarovitz.Whisky/Bottles

    Community fork:
        ~/Library/Containers/com.franke.Whisky/Bottles
    """
    roots: list[Path] = []

    containers_dir = (
        Path.home()
        / "Library/Containers"
    )

    for bundle_id in WHISKY_BUNDLE_IDS:
        container = containers_dir / bundle_id

        roots.extend([
            container / "Bottles",
            container / "Data/Bottles",
        ])

    unique: list[Path] = []
    seen: set[Path] = set()

    for root in roots:
        if not root.is_dir():
            continue

        resolved = root.resolve()

        if resolved not in seen:
            seen.add(resolved)
            unique.append(root)

    return unique


def list_whisky_bottles() -> list[Path]:
    """List Whisky bottles."""
    bottles: list[Path] = []

    for root in discover_whisky_bottle_roots():
        for entry in sorted(root.iterdir()):
            if entry.is_dir() and (entry / "drive_c").is_dir():
                bottles.append(entry)

    return bottles


def find_whisky_game_targets(
    bottle_filter: str | None = None,
) -> list[GameTarget]:
    """Locate the game across Whisky bottles."""
    targets: list[GameTarget] = []

    for bottle in list_whisky_bottles():
        if (
            bottle_filter
            and bottle.name.lower() != bottle_filter.lower()
        ):
            continue

        for lib in steam_library_dirs(bottle):
            exe = (
                lib
                / "steamapps/common/PUKEY_GODDESS_SHOT_TRICK"
                / GAME_SUBPATH
            )

            if exe.is_file():
                targets.append(
                    GameTarget(bottle.name, bottle, exe)
                )
                break

    return targets


def prompt_manual_target_whisky() -> GameTarget:
    """Interactive fallback for Whisky when automatic detection fails."""
    print(
        "\nCould not find PUKEY GODDESS SHOT TRICK "
        "automatically in your Whisky bottles."
    )

    print(
        "Tip: In Windows Steam, right-click the game "
        "-> Manage -> Browse local files."
    )

    while True:
        raw = input(
            f"\nDrag & drop the game folder (or {GAME_EXE_NAME}) here "
            "and press Return\n"
            "(or press Return to cancel): "
        )

        if not raw.strip():
            raise FixError(
                "Cancelled — game folder was not provided."
            )

        p = parse_user_path(raw)

        candidates = [
            p,
            p / GAME_SUBPATH,
            p / "Binaries/Win64" / GAME_EXE_NAME,
            p / GAME_EXE_NAME,
        ]

        exe = next(
            (
                c for c in candidates
                if c.is_file() and c.name == GAME_EXE_NAME
            ),
            None,
        )

        if exe is not None:
            break

        print(f"   Could not find {GAME_EXE_NAME} inside: {p}")

    for bottle in list_whisky_bottles():
        try:
            exe.resolve().relative_to(bottle.resolve())
            return GameTarget(bottle.name, bottle, exe)
        except ValueError:
            pass

    bottles = list_whisky_bottles()

    if not bottles:
        raise FixError(
            "No Whisky bottles were found."
        )

    if len(bottles) == 1:
        chosen = bottles[0]
    else:
        print("\nWhich Whisky bottle do you use to run this game?")

        for idx, bottle in enumerate(bottles, 1):
            print(f"  {idx}. {bottle.name}")

        while True:
            ans = input("Enter number: ").strip()

            if ans.isdigit() and 1 <= int(ans) <= len(bottles):
                chosen = bottles[int(ans) - 1]
                break

            print("Please enter a valid number.")

    return GameTarget(chosen.name, chosen, exe)


# ---------------------------------------------------------------------------
# Platform selection
# ---------------------------------------------------------------------------

def get_wine_binary() -> Path:
    """Return the Wine executable for the selected platform."""
    if USE_WHISKY:
        return find_whisky_wine()

    return find_crossover_wine()


def get_game_targets(
    bottle_filter: str | None = None,
) -> list[GameTarget]:
    """Find game targets for the selected platform."""
    if USE_WHISKY:
        return find_whisky_game_targets(bottle_filter)

    return find_game_targets(bottle_filter)


# ---------------------------------------------------------------------------
# Wine registry operations
# ---------------------------------------------------------------------------

def run_wine_reg(
    wine_bin: Path,
    bottle_dir: Path,
    reg_args: list[str],
) -> subprocess.CompletedProcess[str]:
    """Execute Wine registry commands.

    CrossOver uses its own --bottle interface.
    Whisky uses WINEPREFIX pointing directly to the bottle directory.
    """
    env = os.environ.copy()

    if USE_WHISKY:
        prefix = bottle_dir.resolve()

        env["WINEPREFIX"] = str(prefix)
        env["PATH"] = (
            str(wine_bin.parent)
            + os.pathsep
            + env.get("PATH", "")
        )
        env["WINEDEBUG"] = "all"

        cmd = [str(wine_bin), "reg", *reg_args]

        res = subprocess.run(
            cmd,
            env=env,
            capture_output=True,
            text=True,
            errors="replace",
            check=False,
        )

        return res

    # Original CrossOver implementation.
    env["CX_BOTTLE_PATH"] = str(bottle_dir.parent)

    return subprocess.run(
        [
            str(wine_bin),
            "--bottle",
            bottle_dir.name,
            "reg",
            *reg_args,
        ],
        env=env,
        capture_output=True,
        text=True,
        errors="replace",
        check=False,
    )


def query_version_override(
    wine_bin: Path,
    bottle_dir: Path,
) -> str | None:
    res = run_wine_reg(
        wine_bin,
        bottle_dir,
        ["query", REG_KEY, "/v", "version"],
    )

    if res.returncode != 0:
        return None

    for line in res.stdout.splitlines():
        m = re.match(
            r"^\s*version\s+REG_SZ\s+(.+?)\s*$",
            line,
            re.IGNORECASE,
        )

        if m:
            return m.group(1)

    return None


def set_version_override(
    wine_bin: Path,
    bottle_dir: Path,
    value: str,
) -> None:
    res = run_wine_reg(
        wine_bin,
        bottle_dir,
        [
            "add",
            REG_KEY,
            "/v",
            "version",
            "/t",
            "REG_SZ",
            "/d",
            value,
            "/f",
        ],
    )

    if res.returncode != 0:
        raise FixError(
            "Failed to configure Wine DLL override.\nPlease, ensure that your bottle is shut down and try again.\n"
            f"   Details: {(res.stderr or res.stdout).strip()}"
        )


def delete_version_override(
    wine_bin: Path,
    bottle_dir: Path,
) -> bool:
    if (
        query_version_override(wine_bin, bottle_dir)
        != FIX_VERSION_OVERRIDE
    ):
        return False

    res = run_wine_reg(
        wine_bin,
        bottle_dir,
        [
            "delete",
            REG_KEY,
            "/v",
            "version",
            "/f",
        ],
    )

    if res.returncode != 0:
        raise FixError(
            "Failed to remove Wine DLL override.\n"
            f"   Details: {(res.stderr or res.stdout).strip()}"
        )

    return True


# ---------------------------------------------------------------------------
# Target selection
# ---------------------------------------------------------------------------

def parse_user_path(raw: str) -> Path:
    text = raw.strip()

    try:
        tokens = shlex.split(text)

        if len(tokens) == 1:
            text = tokens[0]

    except ValueError:
        text = text.strip("'\"")

    return Path(text).expanduser()


def prompt_manual_target() -> GameTarget:
    """Interactive fallback for CrossOver."""
    print(
        "\nCould not find PUKEY GODDESS SHOT TRICK "
        "automatically in your CrossOver bottles."
    )

    print(
        "Tip: In Windows Steam, right-click the game "
        "-> Manage -> Browse local files."
    )

    while True:
        raw = input(
            f"\nDrag & drop the game folder (or {GAME_EXE_NAME}) here "
            "and press Return\n"
            "(or press Return to cancel): "
        )

        if not raw.strip():
            raise FixError(
                "Cancelled — game folder was not provided."
            )

        p = parse_user_path(raw)

        candidates = [
            p,
            p / GAME_SUBPATH,
            p / "Binaries/Win64" / GAME_EXE_NAME,
            p / GAME_EXE_NAME,
        ]

        exe = next(
            (
                c for c in candidates
                if c.is_file() and c.name == GAME_EXE_NAME
            ),
            None,
        )

        if exe is not None:
            break

        print(f"   Could not find {GAME_EXE_NAME} inside: {p}")

    for bottle in list_bottles():
        try:
            exe.resolve().relative_to(bottle.resolve())
            return GameTarget(bottle.name, bottle, exe)
        except ValueError:
            pass

    bottles = list_bottles()

    if not bottles:
        raise FixError("No CrossOver bottles were found.")

    if len(bottles) == 1:
        chosen = bottles[0]
    else:
        print("\nWhich CrossOver bottle do you use to run this game?")

        for idx, bottle in enumerate(bottles, 1):
            print(f"  {idx}. {bottle.name}")

        while True:
            ans = input("Enter number: ").strip()

            if ans.isdigit() and 1 <= int(ans) <= len(bottles):
                chosen = bottles[int(ans) - 1]
                break

            print("Please enter a valid number.")

    return GameTarget(chosen.name, chosen, exe)


def choose_target(
    targets: list[GameTarget],
    non_interactive: bool,
) -> GameTarget:
    if len(targets) == 1:
        return targets[0]

    if not targets:
        if non_interactive:
            raise FixError(
                f"Could not find {GAME_EXE_NAME} in any bottle."
            )

        if USE_WHISKY:
            return prompt_manual_target_whisky()

        return prompt_manual_target()

    if non_interactive:
        names = ", ".join(t.bottle_name for t in targets)

        raise FixError(
            f"Found the game in multiple bottles ({names}). "
            "Pass --bottle <name>."
        )

    platform = "Whisky" if USE_WHISKY else "CrossOver"

    print(
        f"\nFound the game in multiple {platform} bottles:"
    )

    for idx, target in enumerate(targets, 1):
        print(
            f"  {idx}. {target.bottle_name} "
            f"({target.win64_dir})"
        )

    while True:
        ans = input("Choose a bottle number [1]: ").strip() or "1"

        if ans.isdigit() and 1 <= int(ans) <= len(targets):
            return targets[int(ans) - 1]

        print("Please enter a valid number.")


# ---------------------------------------------------------------------------
# Installation safety and compatibility
# ---------------------------------------------------------------------------

def ensure_game_not_running() -> None:
    res = subprocess.run(
        [
            "pgrep",
            "-if",
            "PUKEY_GODDESS_SHOT_TRICK-Win64-Shipping",
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    if res.returncode == 0 and res.stdout.strip():
        raise FixError(
            f"{GAME_NAME} appears to be running right now.\n"
            "   Please quit the game completely first, then run this again."
        )


def verify_exports_compatible(
    patch_dll: Path,
    system32_dll: Path,
) -> int:
    try:
        patch_exports = {
            name for _, name in pe.exports(str(patch_dll))
        }

        sys_exports = pe.exports(str(system32_dll))

    except (pe.PEError, OSError) as err:
        raise FixError(
            f"Could not read DLL exports: {err}"
        ) from err

    missing = [
        name for _, name in sys_exports
        if name not in patch_exports
    ]

    if missing:
        raise FixError(
            "This bottle's system32/version.dll has exports "
            "that the prebuilt patch does not forward:\n"
            f"   Missing: {', '.join(missing)}\n"
            "   Rebuild version.dll from source using source/build-proxy.sh."
        )

    return len(sys_exports)


def inspect_fix_log(bottle_dir: Path) -> None:
    log_path = bottle_dir / LOG_REL_PATH

    if not log_path.is_file():
        print(
            "   Video log: Not created yet "
            "(launch the game once to generate it)."
        )
        return

    lines = log_path.read_text(
        encoding="utf-8",
        errors="replace",
    ).splitlines()

    pixel_lines = [
        ln for ln in lines
        if "there are pixels in it" in ln
    ]

    frame_lines = [
        ln for ln in lines
        if "frames decoded so far" in ln
    ]

    if pixel_lines:
        print(
            "   Video log: SUCCESS — decoded H.264 frames with pixels "
            f"({frame_lines[-1].strip() if frame_lines else pixel_lines[0].strip()})."
        )
    else:
        print(
            f"   Video log: Found {log_path} ({len(lines)} lines), "
            "no decoded frame pixels logged yet."
        )


# ---------------------------------------------------------------------------
# Backup handling
# ---------------------------------------------------------------------------

def read_backup(target: GameTarget) -> dict | None:
    try:
        backup = json.loads(
            target.backup_path.read_text(encoding="utf-8")
        )

    except FileNotFoundError:
        return None

    except (OSError, ValueError) as err:
        raise FixError(
            f"Could not read the installer backup at {target.backup_path}."
        ) from err

    if (
        not isinstance(backup, dict)
        or "previous_version_override" not in backup
    ):
        raise FixError(
            f"Invalid installer backup at {target.backup_path}."
        )

    previous_override = backup["previous_version_override"]

    if (
        previous_override is not None
        and not isinstance(previous_override, str)
    ):
        raise FixError(
            f"Invalid Wine override in the installer backup at {target.backup_path}."
        )

    if (
        backup.get("bottle_name") != target.bottle_name
        or backup.get(
            "bottle_dir",
            str(target.bottle_dir.resolve()),
        ) != str(target.bottle_dir.resolve())
    ):
        raise FixError(
            f"The installer backup at {target.backup_path} belongs to another bottle."
        )

    return backup


def print_banner(title: str) -> None:
    bar = "=" * 54
    print(f"\n{bar}\n  {title}\n{bar}")


# ---------------------------------------------------------------------------
# Install
# ---------------------------------------------------------------------------

def cmd_install(args: argparse.Namespace) -> None:
    platform = "Whisky" if USE_WHISKY else "CrossOver"

    print_banner(f"{GAME_NAME} - {platform} Video Fix Installer")

    ensure_game_not_running()

    print("\n1. Checking patch file (version.dll)...")
    patch_sha = ensure_patch_dll()

    print(f"\n2. Finding your game in {platform}...")

    wine_bin = get_wine_binary()
    targets = get_game_targets(args.bottle)
    target = choose_target(targets, args.yes)

    print(f"   Bottle:      {target.bottle_name}")
    print(f"   Game folder: {target.win64_dir}")

    exe_sha = sha256_file(target.exe_path)

    if exe_sha == TESTED_GAME_SHA256:
        print("   Game build:  Verified tested build.")
    else:
        print(
            "   Game build:  Differs from the tested build "
            "(game may have updated).\n"
            "                The patch adapts dynamically and should still work."
        )

    print("\n3. Checking safety & compatibility...")

    if not target.system32_version_dll.is_file():
        raise FixError(
            "Missing bottle system32/version.dll at "
            f"{target.system32_version_dll}"
        )

    sys_sha = sha256_file(target.system32_version_dll)

    export_count = verify_exports_compatible(
        PATCH_DLL_PATH,
        target.system32_version_dll,
    )

    print(
        f"   OK: system32/version.dll exports match "
        f"({export_count}/{export_count})."
    )

    dst_proxy = target.win64_dir / "version.dll"
    dst_real = target.win64_dir / "version_real.dll"

    existing_backup = read_backup(target)

    if dst_proxy.is_symlink() or dst_real.is_symlink():
        raise FixError(
            "Refusing to overwrite a DLL symlink."
        )

    if (
        dst_proxy.exists()
        and sha256_file(dst_proxy)
        not in (patch_sha, PREVIOUS_PATCH_SHA256)
    ):
        raise FixError(
            f"Found an existing version.dll in {target.win64_dir} "
            "that is NOT from this fix.\n"
            "   Stopping so your existing mod is preserved."
        )

    if (
        dst_real.exists()
        and sha256_file(dst_real)
        not in (
            sys_sha,
            (existing_backup or {}).get("real_sha256"),
        )
    ):
        raise FixError(
            f"Found an existing version_real.dll in {target.win64_dir} "
            "that does not match this bottle.\n"
            "   Stopping so your existing files are preserved."
        )

    already_dlls = (
        dst_proxy.is_file()
        and sha256_file(dst_proxy) == patch_sha
        and dst_real.is_file()
        and sha256_file(dst_real) == sys_sha
    )

    print(
        "\n4. Checking Wine configuration (this takes a few seconds)...",
        flush=True,
    )

    current_override = query_version_override(
        wine_bin,
        target.bottle_dir,
    )

    if (
        already_dlls
        and current_override == FIX_VERSION_OVERRIDE
    ):
        print("   OK: The video fix is already installed and active!")

        inspect_fix_log(target.bottle_dir)

        print_banner("Already Installed - Ready to Play")
        return

    print("\n5. Installing fix...")

    if existing_backup is None:
        backup_data = {
            "bottle_name": target.bottle_name,
            "bottle_dir": str(target.bottle_dir.resolve()),
            "patch_sha256": patch_sha,
            "real_sha256": sys_sha,
            "previous_version_override": current_override,
        }

        target.backup_path.write_text(
            json.dumps(backup_data, indent=2) + "\n",
            encoding="utf-8",
        )

    if (
        not dst_proxy.is_file()
        or sha256_file(dst_proxy) != patch_sha
    ):
        shutil.copy2(PATCH_DLL_PATH, dst_proxy)

        if sha256_file(dst_proxy) != patch_sha:
            raise FixError(
                "Copied version.dll failed verification."
            )

        print(
            "   - Copied version.dll next to the game executable."
        )
    else:
        print("   - version.dll already up to date.")

    if (
        not dst_real.is_file()
        or sha256_file(dst_real) != sys_sha
    ):
        shutil.copy2(
            target.system32_version_dll,
            dst_real,
        )

        if sha256_file(dst_real) != sys_sha:
            raise FixError(
                "Copied version_real.dll failed verification."
            )

        print(
            "   - Copied bottle's system32/version.dll -> version_real.dll."
        )
    else:
        print("   - version_real.dll already up to date.")

    if existing_backup is not None and (
        existing_backup.get("patch_sha256") != patch_sha
        or existing_backup.get("real_sha256") != sys_sha
    ):
        existing_backup.update(
            patch_sha256=patch_sha,
            real_sha256=sys_sha,
        )

        target.backup_path.write_text(
            json.dumps(existing_backup, indent=2) + "\n",
            encoding="utf-8",
        )

    if current_override != FIX_VERSION_OVERRIDE:
        set_version_override(
            wine_bin,
            target.bottle_dir,
            FIX_VERSION_OVERRIDE,
        )

        print(
            "   - Configured Wine DLL override: "
            "version = native,builtin (for this game only)."
        )
    else:
        print(
            "   - Wine DLL override already set to native,builtin."
        )

    print_banner("DONE! Fix Installed Successfully")

    print(
        f"\nNext steps:\n"
        f"  1. Open {platform} and launch "
        "PUKEY GODDESS SHOT TRICK from Windows Steam.\n"
        "  2. Check that Femme Soule appears and the game "
        "continues after the first drink.\n"
        "  3. To undo anytime, double-click 'Uninstall Fix.command'.\n"
    )


# ---------------------------------------------------------------------------
# Uninstall
# ---------------------------------------------------------------------------

def cmd_uninstall(args: argparse.Namespace) -> None:
    platform = "Whisky" if USE_WHISKY else "CrossOver"

    print_banner(f"{GAME_NAME} - Uninstall Video Fix")

    ensure_game_not_running()

    wine_bin = get_wine_binary()
    targets = get_game_targets(args.bottle)

    if not targets:
        raise FixError(
            f"Could not find the game in your {platform} bottles."
        )

    target = choose_target(targets, args.yes)

    print(f"\nBottle:      {target.bottle_name}")
    print(f"Game folder: {target.win64_dir}\n")

    backup = read_backup(target)

    if backup is None:
        print(
            "No installation from this script was recorded. "
            "Use the manual uninstall instructions if needed."
        )
        return

    print(
        "   - Checking the Wine override "
        "(this takes a few seconds)...",
        flush=True,
    )

    current_override = query_version_override(
        wine_bin,
        target.bottle_dir,
    )

    previous_override = backup["previous_version_override"]

    if (
        current_override == FIX_VERSION_OVERRIDE
        and previous_override != current_override
    ):
        if previous_override is not None:
            set_version_override(
                wine_bin,
                target.bottle_dir,
                previous_override,
            )

            print(
                "   - Restored previous Wine 'version' override: "
                f"{previous_override}."
            )

        elif delete_version_override(
            wine_bin,
            target.bottle_dir,
        ):
            print(
                "   - Removed the installer's Wine 'version' override."
            )

    expected_patch = (
        expected_patch_sha256()
        if SHA256SUMS_PATH.is_file()
        else None
    )

    sys_sha = (
        sha256_file(target.system32_version_dll)
        if target.system32_version_dll.is_file()
        else None
    )

    dst_proxy = target.win64_dir / "version.dll"
    dst_real = target.win64_dir / "version_real.dll"

    if dst_proxy.is_file():
        proxy_sha = sha256_file(dst_proxy)

        allowed = {
            h for h in (
                expected_patch,
                backup.get("patch_sha256"),
            )
            if h
        }

        if proxy_sha in allowed:
            dst_proxy.unlink()
            print("   - Removed version.dll.")
        else:
            print(
                "   - Kept version.dll "
                "(does not match this fix — appears to be another mod)."
            )

    if dst_real.is_file():
        real_sha = sha256_file(dst_real)

        allowed_real = {
            h for h in (
                sys_sha,
                backup.get("real_sha256"),
            )
            if h
        }

        if real_sha in allowed_real:
            dst_real.unlink()
            print("   - Removed version_real.dll.")
        else:
            print(
                "   - Kept version_real.dll "
                "(does not match this bottle's system32/version.dll)."
            )

    target.backup_path.unlink()

    print_banner("DONE! Fix Cleanly Removed")


# ---------------------------------------------------------------------------
# Status
# ---------------------------------------------------------------------------

def cmd_status(args: argparse.Namespace) -> None:
    platform = "Whisky" if USE_WHISKY else "CrossOver"

    print_banner(f"{GAME_NAME} - {platform} Fix Status")

    wine_bin = get_wine_binary()
    targets = get_game_targets(args.bottle)

    if not targets:
        raise FixError(
            f"Could not find the game in any {platform} bottle."
        )

    patch_sha = expected_patch_sha256()

    for target in targets:
        print(f"\nBottle:      {target.bottle_name}")
        print(f"Game folder: {target.win64_dir}")

        dst_proxy = target.win64_dir / "version.dll"
        dst_real = target.win64_dir / "version_real.dll"

        sys_sha = (
            sha256_file(target.system32_version_dll)
            if target.system32_version_dll.is_file()
            else None
        )

        proxy_ok = (
            dst_proxy.is_file()
            and sha256_file(dst_proxy) == patch_sha
        )

        real_ok = (
            dst_real.is_file()
            and sys_sha is not None
            and sha256_file(dst_real) == sys_sha
        )

        override = query_version_override(
            wine_bin,
            target.bottle_dir,
        )

        print(
            f"   version.dll:      "
            f"{'OK' if proxy_ok else 'MISSING or DIFFERENT'}"
        )

        print(
            f"   version_real.dll: "
            f"{'OK' if real_ok else 'MISSING or MISMATCHED'}"
        )

        print(
            f"   Wine override:    "
            f"{override or '(not set)'}"
        )

        inspect_fix_log(target.bottle_dir)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> int:
    platform = "Whisky" if USE_WHISKY else "CrossOver"

    parser = argparse.ArgumentParser(
        description=f"{GAME_NAME} {platform} fix manager"
    )

    parser.add_argument(
        "action",
        choices=["install", "uninstall", "status"],
    )

    parser.add_argument(
        "--bottle",
        help="Bottle name",
    )

    parser.add_argument(
        "--yes",
        action="store_true",
        help="Non-interactive mode",
    )

    parser.add_argument(
        "--pause",
        action="store_true",
        help="Wait for Return before exiting",
    )

    args = parser.parse_args()

    exit_code = 0

    try:
        if args.action == "install":
            cmd_install(args)

        elif args.action == "uninstall":
            cmd_uninstall(args)

        else:
            cmd_status(args)

    except FixError as err:
        print(
            f"\nERROR: {err}\n",
            file=sys.stderr,
        )
        exit_code = 1

    except KeyboardInterrupt:
        print("\nCancelled.")
        exit_code = 1

    if args.pause:
        try:
            input("\nPress Return to close this window...")
        except EOFError:
            pass

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
