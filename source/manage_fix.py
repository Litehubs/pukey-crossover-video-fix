#!/usr/bin/env python3
"""Manage the PUKEY video fix on CrossOver, Whisky and NotProton."""

from __future__ import annotations

import argparse
import fcntl
import glob
import hashlib
import json
import os
import plistlib
import re
import stat
import shlex
import shutil
import subprocess
import sys
import tempfile
import zipfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
SOURCE_DIR = Path(__file__).resolve().parent
PATCH_DLL_PATH = ROOT_DIR / "version.dll"
SHA256SUMS_PATH = ROOT_DIR / "SHA256SUMS"
BACKUP_FILENAME = ".pukey-fix-backup.json"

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
    platform: str = "crossover"

    @property
    def win64_dir(self) -> Path:
        return self.exe_path.parent

    @property
    def system32_version_dll(self) -> Path:
        return self.bottle_dir / "drive_c/windows/system32/version.dll"

    @property
    def backup_path(self) -> Path:
        return self.win64_dir / BACKUP_FILENAME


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
        print("   Existing version.dll hash did not match SHA256SUMS; re-downloading...")
    else:
        print("   version.dll is not in this folder yet. Downloading official release...")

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
                raise FixError(f"Download failed: {(res.stderr or res.stdout).strip()}")
            with zipfile.ZipFile(zip_path, "r") as zf:
                members = [m for m in zf.namelist() if m.endswith("/version.dll") or m == "version.dll"]
                if not members:
                    raise FixError("Downloaded archive did not contain version.dll.")
                extracted = Path(tmp) / "version.dll"
                with zf.open(members[0]) as src, extracted.open("wb") as dst:
                    shutil.copyfileobj(src, dst)
            actual = sha256_file(extracted)
            if actual != expected:
                raise FixError(
                    f"Downloaded version.dll failed checksum check (got {actual}, expected {expected})."
                )
            shutil.copy2(extracted, PATCH_DLL_PATH)
    except FixError:
        raise
    except Exception as exc:
        raise FixError(
            "Could not obtain version.dll automatically.\n"
            f"   Reason: {exc}\n"
            "   Download PUKEY-CrossOver-video-fix.zip from GitHub Releases and place\n"
            f"   version.dll next to Install Fix.command ({PATCH_DLL_PATH})."
        ) from exc

    print("   OK: Downloaded and verified version.dll.")
    return expected


def find_crossover_wine() -> Path:
    """Locate CrossOver's wine CLI binary."""
    candidates: list[str] = []
    for pattern in (
        "/Applications/CrossOver*.app",
        str(Path.home() / "Applications/CrossOver*.app"),
    ):
        candidates.extend(sorted(glob.glob(pattern)))

    # Prefer CrossOver.app over CrossOver Preview.app if both exist, or first match.
    candidates.sort(key=lambda p: (0 if Path(p).name == "CrossOver.app" else 1, p))

    for app in candidates:
        wine = Path(app) / "Contents/SharedSupport/CrossOver/bin/wine"
        if wine.is_file() and os.access(wine, os.X_OK):
            return wine

    # Spotlight fallback if installed outside /Applications.
    try:
        res = subprocess.run(
            ["mdfind", "kMDItemCFBundleIdentifier == 'com.codeweavers.CrossOver'"],
            capture_output=True,
            text=True,
            check=False,
        )
        for app in res.stdout.splitlines():
            wine = Path(app.strip()) / "Contents/SharedSupport/CrossOver/bin/wine"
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
            ["defaults", "read", "com.codeweavers.CrossOver", "BottleDir"],
            capture_output=True,
            text=True,
            check=False,
        )
        if res.returncode == 0 and res.stdout.strip():
            roots.append(Path(res.stdout.strip()).expanduser())
    except OSError:
        pass

    roots.append(Path.home() / "Library/Application Support/CrossOver/Bottles")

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


def resolve_windows_path(bottle_dir: Path, win_path: str) -> Path | None:
    """Translate a Windows path like C:\\Games\\SteamLibrary into a macOS Path."""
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
        # Case-insensitive fallback on case-sensitive volumes.
        if cur.is_dir():
            match = next((c for c in cur.iterdir() if c.name.lower() == part.lower()), None)
            if match is not None:
                cur = match
                continue
        return None
    return cur


def steam_library_dirs(bottle_dir: Path) -> list[Path]:
    """Find Steam library directories inside a Windows Steam bottle."""
    steam_candidates = [
        bottle_dir / "drive_c/Program Files (x86)/Steam",
        bottle_dir / "drive_c/Program Files/Steam",
    ]
    libs: list[Path] = []
    seen: set[Path] = set()

    def add_lib(path: Path) -> None:
        if path.is_dir():
            r = path.resolve()
            if r not in seen:
                seen.add(r)
                libs.append(path)

    for steam_dir in steam_candidates:
        if not steam_dir.is_dir():
            continue
        add_lib(steam_dir)
        vdf = steam_dir / "steamapps/libraryfolders.vdf"
        if vdf.is_file():
            text = vdf.read_text(encoding="utf-8", errors="replace")
            for match in re.finditer(r'"path"\s+"([^"]+)"', text):
                resolved = resolve_windows_path(bottle_dir, match.group(1))
                if resolved is not None:
                    add_lib(resolved)
    return libs


WHISKY_IDS = ("com.isaacmarovitz.Whisky", "com.franke.Whisky")
NP_STATE = ".pukey-notproton.json"


def whisky_roots():
    for bundle in WHISKY_IDS:
        container = Path.home() / "Library/Containers" / bundle
        for root in (container / "Bottles", container / "Data/Bottles"):
            if root.is_dir():
                yield bundle, root


def whisky_bottles() -> list[Path]:
    return sorted({p.resolve() for _, root in whisky_roots()
                   for p in root.iterdir() if (p / "drive_c").is_dir()})


def whisky_wine(bottle: Path) -> Path:
    # A symlinked bottle can live on an external drive. Compare actual roots.
    owners = {bundle for bundle, root in whisky_roots()
              if any(p.resolve() == bottle.resolve() for p in root.iterdir())}
    if len(owners) > 1:
        raise FixError("Both Whisky variants reference this bottle. Select a unique bottle.")
    runtimes = {}
    for bundle in owners or WHISKY_IDS:
        folder = Path.home() / "Library/Application Support" / bundle / "Libraries/Wine/bin"
        for name in ("wine64", "wine"):
            binary = folder / name
            if binary.is_file() and os.access(binary, os.X_OK):
                runtimes[bundle] = binary
                break
    if owners and runtimes:
        return next(iter(runtimes.values()))
    # Some distributions put Wine inside the matching application.
    for parent in (Path("/Applications"), Path.home() / "Applications"):
        for app in sorted(parent.glob("Whisky*.app")):
            try:
                with (app / "Contents/Info.plist").open("rb") as f:
                    bundle = plistlib.load(f).get("CFBundleIdentifier")
            except (OSError, ValueError, plistlib.InvalidFileException):
                continue
            if bundle not in (owners or WHISKY_IDS) or bundle in runtimes:
                continue
            resources = app / "Contents/Resources"
            for folder in (resources, resources / "Libraries/Wine/bin"):
                for name in ("wine64", "wine"):
                    binary = folder / name
                    if binary.is_file() and os.access(binary, os.X_OK):
                        runtimes.setdefault(bundle, binary)
    if len(runtimes) != 1:
        raise FixError("No unique matching Whisky Wine. Check this bottle in Whisky.")
    return next(iter(runtimes.values()))


@dataclass(frozen=True)
class WineRuntime:
    binary: Path
    platform: str


def runtime(target: GameTarget) -> WineRuntime:
    if target.platform == "whisky":
        return WineRuntime(whisky_wine(target.bottle_dir), "whisky")
    return WineRuntime(find_crossover_wine(), "crossover")


@contextmanager
def exclusive(fd, title):
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError as exc:
        raise FixError(f"{title} is busy. Close it and retry.") from exc
    try:
        yield
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)


@contextmanager
def game_access(target: GameTarget):
    # Also serialize different install backends sharing the same physical EXE.
    with target.exe_path.open("rb") as exe, exclusive(exe, "The game folder"):
        own = target.backup_path
        other = target.win64_dir / NP_STATE
        if target.platform == "notproton":
            own, other = other, own
        if other.exists() or other.is_symlink():
            raise FixError(f"Another installer already manages this folder ({other.name}). "
                           "Uninstall with the original platform first.")
        if own.is_symlink() or (own.exists() and not own.is_file()):
            raise FixError(f"Invalid installation record: {own}")
        yield


def select_platform(args: argparse.Namespace) -> str:
    if args.platform:
        return args.platform
    if os.environ.get("PUKEY_FIX_WHISKY") == "1":
        return "whisky"
    if args.bottle or args.yes or not args.pause:
        return "crossover"
    choices = {"1": "crossover", "2": "notproton", "3": "whisky"}
    choice = input("1) CrossOver   2) NotProton   3) Whisky   [Enter to cancel]: ").strip()
    if choice not in choices:
        raise FixError("Cancelled without changes.")
    return choices[choice]


def find_game_targets(bottle_filter: str | None = None, platform: str = "crossover") -> list[GameTarget]:
    """Look in the selected platform’s Windows Steam libraries."""
    targets: list[GameTarget] = []
    for bottle in (whisky_bottles() if platform == "whisky" else list_bottles()):
        if bottle_filter and bottle.name.lower() != bottle_filter.lower():
            continue
        for lib in steam_library_dirs(bottle):
            exe = lib / "steamapps/common/PUKEY_GODDESS_SHOT_TRICK" / GAME_SUBPATH
            if exe.is_file():
                targets.append(GameTarget(bottle.name, bottle, exe, platform))
                break
    return targets


def parse_user_path(raw: str) -> Path:
    text = raw.strip()
    try:
        tokens = shlex.split(text)
        if len(tokens) == 1:
            text = tokens[0]
    except ValueError:
        text = text.strip("'\"")
    return Path(text).expanduser()


def prompt_manual_target(platform: str) -> GameTarget:
    """Interactive fallback if auto-detection cannot find the game."""
    print("\nCould not find PUKEY GODDESS SHOT TRICK automatically in your bottles.")
    print("Tip: In Windows Steam, right-click the game -> Manage -> Browse local files.")

    while True:
        raw = input(
            f"\nDrag & drop the game folder (or {GAME_EXE_NAME}) here and press Return\n"
            "(or press Return to cancel): "
        )
        if not raw.strip():
            raise FixError("Cancelled — game folder was not provided.")
        p = parse_user_path(raw)
        candidates = [
            p,
            p / GAME_SUBPATH,
            p / "Binaries/Win64" / GAME_EXE_NAME,
            p / GAME_EXE_NAME,
        ]
        exe = next((c for c in candidates if c.is_file() and c.name == GAME_EXE_NAME), None)
        if exe is not None:
            break
        print(f"   Could not find {GAME_EXE_NAME} inside: {p}")

    bottles = whisky_bottles() if platform == "whisky" else list_bottles()
    for bottle in bottles:
        if (bottle.resolve() / "drive_c") in exe.resolve().parents:
            return GameTarget(bottle.name, bottle, exe, platform)
    if not bottles:
        raise FixError(f"No bottles found for {platform}.")
    if platform == "whisky" and any(p.name == "drive_c" for p in exe.resolve().parents):
        raise FixError("The game's bottle is outside the known Whisky roots. Check the bottle in Whisky.")
    if len(bottles) == 1 and platform == "crossover":
        return GameTarget(bottles[0].name, bottles[0], exe, platform)
    print("Select the bottle that uses this external library.")
    for idx, bottle in enumerate(bottles, 1):
        print(f"  {idx}. {bottle}")
    ans = input("Bottle number [Enter to cancel]: ").strip()
    if not ans.isdigit() or not 1 <= int(ans) <= len(bottles):
        raise FixError("No bottle selected.")
    chosen = bottles[int(ans) - 1]
    return GameTarget(chosen.name, chosen, exe, platform)


def choose_target(targets: list[GameTarget], non_interactive: bool, platform: str) -> GameTarget:
    if len(targets) == 1:
        return targets[0]
    if not targets:
        if non_interactive:
            raise FixError(
                f"Could not find {GAME_EXE_NAME} in any {platform} bottle."
            )
        return prompt_manual_target(platform)
    if non_interactive:
        names = ", ".join(t.bottle_name for t in targets)
        raise FixError(
            f"Found the game in multiple bottles ({names}). Pass --bottle <name>."
        )
    print("\nFound the game in multiple bottles:")
    for idx, t in enumerate(targets, 1):
        print(f"  {idx}. {t.bottle_name} ({t.win64_dir})")
    while True:
        ans = input("Choose a bottle number [1]: ").strip() or "1"
        if ans.isdigit() and 1 <= int(ans) <= len(targets):
            return targets[int(ans) - 1]
        print("Please enter a valid number.")


def ensure_game_not_running() -> None:
    res = subprocess.run(
        ["pgrep", "-if", "PUKEY_GODDESS_SHOT_TRICK-Win64-Shipping"],
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode == 0 and res.stdout.strip():
        raise FixError(
            f"{GAME_NAME} appears to be running right now.\n"
            "   Please quit the game completely first, then run this again."
        )


def run_wine_reg(wine_bin: WineRuntime, bottle_dir: Path, reg_args: list[str]) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    cmd = [str(wine_bin.binary)]
    if wine_bin.platform == "whisky":
        env["WINEPREFIX"] = str(bottle_dir.resolve())
        env["PATH"] = str(wine_bin.binary.parent) + os.pathsep + env.get("PATH", "")
    else:
        env["CX_BOTTLE_PATH"] = str(bottle_dir.parent)
        cmd.extend(["--bottle", bottle_dir.name])
    return subprocess.run(cmd + ["reg", *reg_args], env=env, capture_output=True,
                          text=True, errors="replace", check=False)


def query_version_override(wine_bin: WineRuntime, bottle_dir: Path) -> str | None:
    res = run_wine_reg(wine_bin, bottle_dir, ["query", REG_KEY, "/v", "version"])
    if res.returncode == 1:
        # Distinguish an absent value from a failed Wine invocation without
        # matching localized error strings. Verify using the nearest readable key.
        key = REG_KEY
        child = None
        while "\\" in key:
            listing = run_wine_reg(wine_bin, bottle_dir, ["query", key])
            if listing.returncode == 0:
                lines = [s.strip().casefold().replace("hkey_current_user\\", "hkcu\\", 1)
                         for s in listing.stdout.splitlines() if s.strip()]
                if key.casefold() not in lines:
                    break
                if child is not None:
                    if child.casefold() not in lines:
                        return None
                elif not any(re.match(r"^version\s+reg_", s) for s in lines):
                    return None
                break
            if listing.returncode != 1:
                break
            child, key = key, key.rsplit("\\", 1)[0]
    if res.returncode != 0:
        raise FixError("Could not read the Wine setting. Check the bottle before retrying.")
    for line in res.stdout.splitlines():
        m = re.match(r"^\s*version\s+REG_SZ\s+(.+?)\s*$", line, re.IGNORECASE)
        if m:
            return m.group(1)
    raise FixError("Could not parse the Wine setting. No changes made.")


def set_version_override(wine_bin: WineRuntime, bottle_dir: Path, value: str) -> None:
    res = run_wine_reg(
        wine_bin,
        bottle_dir,
        ["add", REG_KEY, "/v", "version", "/t", "REG_SZ", "/d", value, "/f"],
    )
    if res.returncode != 0:
        raise FixError(
            "Failed to configure Wine DLL override.\n"
            f"   Details: {(res.stderr or res.stdout).strip()}"
        )


def delete_version_override(wine_bin: WineRuntime, bottle_dir: Path) -> bool:
    if query_version_override(wine_bin, bottle_dir) != FIX_VERSION_OVERRIDE:
        return False
    res = run_wine_reg(wine_bin, bottle_dir, ["delete", REG_KEY, "/v", "version", "/f"])
    if res.returncode != 0:
        raise FixError(
            "Failed to remove Wine DLL override.\n"
            f"   Details: {(res.stderr or res.stdout).strip()}"
        )
    return True


def verify_exports_compatible(patch_dll: Path, system32_dll: Path) -> int:
    try:
        patch_exports = {name for _, name in pe.exports(str(patch_dll))}
        sys_exports = pe.exports(str(system32_dll))
    except (pe.PEError, OSError) as err:
        raise FixError(f"Could not read DLL exports: {err}") from err
    missing = [name for _, name in sys_exports if name not in patch_exports]
    if missing:
        raise FixError(
            "This bottle's system32/version.dll has exports that the prebuilt patch does not forward:\n"
            f"   Missing: {', '.join(missing)}\n"
            "   Rebuild version.dll from source using source/build-proxy.sh."
        )
    return len(sys_exports)


def inspect_fix_log(bottle_dir: Path) -> None:
    log_path = bottle_dir / LOG_REL_PATH
    if not log_path.is_file():
        print("   Video log: Not created yet (launch the game once from this bottle to generate it).")
        return
    lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
    pixel_lines = [ln for ln in lines if "there are pixels in it" in ln]
    frame_lines = [ln for ln in lines if "frames decoded so far" in ln]
    if pixel_lines:
        print(f"   Video log: SUCCESS — decoded H.264 frames with pixels ({frame_lines[-1].strip() if frame_lines else pixel_lines[0].strip()}).")
    else:
        print(f"   Video log: Found {log_path} ({len(lines)} lines), no decoded frame pixels logged yet.")


def read_backup(target: GameTarget) -> dict | None:
    try:
        backup = json.loads(target.backup_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as err:
        raise FixError(f"Could not read the installer backup at {target.backup_path}.") from err
    if not isinstance(backup, dict) or "previous_version_override" not in backup:
        raise FixError(f"Invalid installer backup at {target.backup_path}.")
    previous_override = backup["previous_version_override"]
    if previous_override is not None and not isinstance(previous_override, str):
        raise FixError(f"Invalid Wine override in the installer backup at {target.backup_path}.")
    if backup.get("platform", target.platform) != target.platform:
        raise FixError("This folder is managed by another platform. Use the original uninstaller.")
    if backup.get("bottle_name") != target.bottle_name or backup.get(
        "bottle_dir", str(target.bottle_dir.resolve())
    ) != str(target.bottle_dir.resolve()):
        raise FixError(f"The installer backup at {target.backup_path} belongs to another bottle.")
    return backup


def print_banner(title: str) -> None:
    bar = "=" * 54
    print(f"\n{bar}\n  {title}\n{bar}")


def cmd_install(target: GameTarget, wine_bin: WineRuntime) -> None:
    platform = "Whisky" if target.platform == "whisky" else "CrossOver"
    print_banner(f"{GAME_NAME} - {platform} Video Fix Installer")
    ensure_game_not_running()
    print("\n1. Checking patch file (version.dll)...")
    patch_sha = ensure_patch_dll()
    print(f"\n2. Using {platform}...")
    print(f"   Bottle:      {target.bottle_name}")
    print(f"   Game folder: {target.win64_dir}")

    exe_sha = sha256_file(target.exe_path)
    if exe_sha == TESTED_GAME_SHA256:
        print("   Game build:  Verified tested build.")
    else:
        print(
            "   Game build:  Differs from the tested build (game may have updated).\n"
            "                The patch adapts dynamically and should still work."
        )

    print("\n3. Checking safety & compatibility...")
    if not target.system32_version_dll.is_file():
        raise FixError(f"Missing bottle system32/version.dll at {target.system32_version_dll}")
    sys_sha = sha256_file(target.system32_version_dll)
    export_count = verify_exports_compatible(PATCH_DLL_PATH, target.system32_version_dll)
    print(f"   OK: system32/version.dll exports match ({export_count}/{export_count}).")

    dst_proxy = target.win64_dir / "version.dll"
    dst_real = target.win64_dir / "version_real.dll"
    existing_backup = read_backup(target)

    if dst_proxy.is_symlink() or dst_real.is_symlink():
        raise FixError("Refusing to overwrite a DLL symlink.")
    if dst_proxy.exists() and sha256_file(dst_proxy) not in (patch_sha, PREVIOUS_PATCH_SHA256):
        raise FixError(
            f"Found an existing version.dll in {target.win64_dir} that is NOT from this fix.\n"
            "   Stopping so your existing mod is preserved."
        )
    if dst_real.exists() and sha256_file(dst_real) not in (
        sys_sha, (existing_backup or {}).get("real_sha256")
    ):
        raise FixError(
            f"Found an existing version_real.dll in {target.win64_dir} that does not match this bottle.\n"
            "   Stopping so your existing files are preserved."
        )

    already_dlls = (
        dst_proxy.is_file()
        and sha256_file(dst_proxy) == patch_sha
        and dst_real.is_file()
        and sha256_file(dst_real) == sys_sha
    )
    print("\n4. Checking Wine configuration (this takes a few seconds)...", flush=True)
    current_override = query_version_override(wine_bin, target.bottle_dir)

    if already_dlls and current_override == FIX_VERSION_OVERRIDE:
        print("   OK: The video fix is already installed and active!")
        inspect_fix_log(target.bottle_dir)
        print_banner("Already Installed - Ready to Play")
        return

    print("\n5. Installing fix...")
    if existing_backup is None:
        backup_data = {
            "platform": target.platform,
            "bottle_name": target.bottle_name,
            "bottle_dir": str(target.bottle_dir.resolve()),
            "patch_sha256": patch_sha,
            "real_sha256": sys_sha,
            "previous_version_override": current_override,
        }
        target.backup_path.write_text(json.dumps(backup_data, indent=2) + "\n", encoding="utf-8")

    if not dst_proxy.is_file() or sha256_file(dst_proxy) != patch_sha:
        shutil.copyfile(PATCH_DLL_PATH, dst_proxy)
        if sha256_file(dst_proxy) != patch_sha:
            raise FixError("Copied version.dll failed verification.")
        print("   - Copied version.dll next to the game executable.")
    else:
        print("   - version.dll already up to date.")

    if not dst_real.is_file() or sha256_file(dst_real) != sys_sha:
        shutil.copyfile(target.system32_version_dll, dst_real)
        if sha256_file(dst_real) != sys_sha:
            raise FixError("Copied version_real.dll failed verification.")
        print("   - Copied bottle's system32/version.dll -> version_real.dll.")
    else:
        print("   - version_real.dll already up to date.")

    if existing_backup is not None and (
        existing_backup.get("patch_sha256") != patch_sha or existing_backup.get("real_sha256") != sys_sha
    ):
        existing_backup.update(patch_sha256=patch_sha, real_sha256=sys_sha)
        target.backup_path.write_text(json.dumps(existing_backup, indent=2) + "\n", encoding="utf-8")

    if current_override != FIX_VERSION_OVERRIDE:
        set_version_override(wine_bin, target.bottle_dir, FIX_VERSION_OVERRIDE)
        print("   - Configured Wine DLL override: version = native,builtin (for this game only).")
    else:
        print("   - Wine DLL override already set to native,builtin.")

    uninstall = "Uninstall Fix Whisky.command" if target.platform == "whisky" else "Uninstall Fix.command"
    print_banner("DONE! Fix Installed Successfully")
    print(
        "\nNext steps:\n"
        f"  1. Open {platform} and launch PUKEY GODDESS SHOT TRICK from Windows Steam.\n"
        "  2. Check that Femme Soule appears and the game continues after the first drink.\n"
        f"  3. To undo anytime, double-click '{uninstall}'.\n"
    )


def cmd_uninstall(target: GameTarget, wine_bin: WineRuntime) -> None:
    print_banner(f"{GAME_NAME} - Uninstall Video Fix")
    ensure_game_not_running()
    print(f"\nBottle:      {target.bottle_name}")
    print(f"Game folder: {target.win64_dir}\n")

    backup = read_backup(target)
    if backup is None:
        print("No installation from this script was recorded. Use the manual uninstall instructions if needed.")
        return

    print("   - Checking the Wine override (this takes a few seconds)...", flush=True)
    current_override = query_version_override(wine_bin, target.bottle_dir)
    previous_override = backup["previous_version_override"]
    if current_override == FIX_VERSION_OVERRIDE and previous_override != current_override:
        if previous_override is not None:
            set_version_override(wine_bin, target.bottle_dir, previous_override)
            print(f"   - Restored previous Wine 'version' override: {previous_override}.")
        elif delete_version_override(wine_bin, target.bottle_dir):
            print("   - Removed the installer's Wine 'version' override.")

    expected_patch = expected_patch_sha256() if SHA256SUMS_PATH.is_file() else None
    sys_sha = sha256_file(target.system32_version_dll) if target.system32_version_dll.is_file() else None

    dst_proxy = target.win64_dir / "version.dll"
    dst_real = target.win64_dir / "version_real.dll"

    if dst_proxy.is_file():
        proxy_sha = sha256_file(dst_proxy)
        allowed = {h for h in (expected_patch, backup.get("patch_sha256")) if h}
        if proxy_sha in allowed:
            dst_proxy.unlink()
            print("   - Removed version.dll.")
        else:
            print("   - Kept version.dll (does not match this fix — appears to be another mod).")

    if dst_real.is_file():
        real_sha = sha256_file(dst_real)
        allowed_real = {h for h in (sys_sha, backup.get("real_sha256")) if h}
        if real_sha in allowed_real:
            dst_real.unlink()
            print("   - Removed version_real.dll.")
        else:
            print("   - Kept version_real.dll (does not match this bottle's system32/version.dll).")

    target.backup_path.unlink()
    print_banner("DONE! Fix Cleanly Removed")


def cmd_status(target: GameTarget, wine_bin: WineRuntime) -> None:
    print_banner(f"{GAME_NAME} - Fix Status")
    patch_sha = expected_patch_sha256()
    print(f"\nBottle:      {target.bottle_name}")
    print(f"Game folder: {target.win64_dir}")
    dst_proxy = target.win64_dir / "version.dll"
    dst_real = target.win64_dir / "version_real.dll"
    sys_sha = sha256_file(target.system32_version_dll) if target.system32_version_dll.is_file() else None
    proxy_ok = dst_proxy.is_file() and sha256_file(dst_proxy) == patch_sha
    real_ok = dst_real.is_file() and sys_sha is not None and sha256_file(dst_real) == sys_sha
    override = query_version_override(wine_bin, target.bottle_dir)
    print(f"   version.dll:      {'OK' if proxy_ok else 'MISSING or DIFFERENT'}")
    print(f"   version_real.dll: {'OK' if real_ok else 'MISSING or MISMATCHED'}")
    print(f"   Wine override:    {override or '(not set)'}")
    inspect_fix_log(target.bottle_dir)


def manage_bottle(args: argparse.Namespace) -> None:
    targets = find_game_targets(args.bottle, args.platform)
    if not targets and args.bottle:
        raise FixError("Game not found in the requested bottle.")
    if args.action != "status" or not targets:
        targets = [choose_target(targets, args.yes, args.platform)]
    command = {"install": cmd_install, "uninstall": cmd_uninstall, "status": cmd_status}[args.action]
    for target in targets:
        with game_access(target):
            command(target, runtime(target))


NP_ID = "4150720"
NP_FOLDER = "PUKEY_GODDESS_SHOT_TRICK"
NP_KEY = ("[" + REG_KEY[5:].replace("\\", "\\\\") + "]").encode()
NP_VALUE = b'"version"="native,builtin"'


def np_target(steam: Path) -> GameTarget:
    libraries = {steam.resolve()}
    vdf = steam / "steamapps/libraryfolders.vdf"
    if vdf.is_file():
        for name in re.findall(r'"path"\s+"([^"]+)"', vdf.read_text()):
            if Path(name).is_absolute():
                libraries.add(Path(name).resolve())
    games = []
    for library in libraries:
        apps = library / "steamapps"
        manifest = apps / f"appmanifest_{NP_ID}.acf"
        if not manifest.is_file():
            continue
        text = manifest.read_text()
        if (re.findall(r'(?i)"appid"\s+"([^"]+)"', text) != [NP_ID] or
                re.findall(r'(?i)"installdir"\s+"([^"]+)"', text) != [NP_FOLDER]):
            raise FixError("Unexpected PUKEY Steam manifest.")
        data = apps / "compatdata" / NP_ID
        exe = apps / "common" / NP_FOLDER / GAME_SUBPATH
        if not exe.is_file() or not (data / "notproton-build").is_file():
            raise FixError("Launch PUKEY with NotProton once, then quit the game.")
        for path in (exe, data / "pfx/user.reg"):
            if path.resolve() != path or not path.is_file():
                raise FixError(f"Missing or linked path: {path}")
        games.append(GameTarget(NP_ID, data / "pfx", exe, "notproton"))
    if len(games) != 1:
        raise FixError("Expected exactly one Steam installation of PUKEY (4150720).")
    return games[0]


def np_registry(raw: bytes, remove: bool) -> bytes:
    if not raw.startswith(b"WINE REGISTRY Version 2\n"):
        raise FixError("Unknown Wine registry format.")
    # Match section headers only. Wine may append timestamps or #time lines.
    # The final value can legally end at EOF without a line terminator.
    sections = list(re.finditer(rb"(?im)^" + re.escape(NP_KEY) + rb"[^\n]*(?:\n|\Z)", raw))
    if raw.lower().count(NP_KEY.lower()) != len(sections) or len(sections) > 1:
        raise FixError("Ambiguous Wine settings.")
    if not sections:
        if remove:
            return raw
        pos = raw.find(b"\n[")
        if pos < 0:
            raise FixError("Missing Wine registry sections.")
        return raw[:pos+1] + NP_KEY + b"\n" + NP_VALUE + b"\n\n" + raw[pos+1:]
    section = sections[0]
    following = re.compile(rb"(?m)^\[").search(raw, section.end())
    end = following.start() if following else len(raw)
    lines = raw[section.end():end].splitlines(keepends=True)
    values = [line for line in lines if line.lower().startswith(b'"version"')]
    if len(values) > 1:
        raise FixError("Ambiguous Wine settings.")
    if not values or values[0].rstrip(b"\r\n") != NP_VALUE:
        if remove:
            return raw  # The user edited or removed the override after installing.
        raise FixError("Existing per-game overrides differ. No settings changed.")
    if not remove:
        return raw
    keep = [line for line in lines if line != values[0]]
    replacement = section.group() + b"".join(keep) if any(
        line.strip() and not line.startswith(b"#time=") for line in keep) else b""
    return raw[:section.start()] + replacement + raw[end:]


@contextmanager
def notproton_lock(target: GameTarget):
    # Use the same persistent lock file as NotProton, including during prefix rebuilds.
    path = target.bottle_dir.parent / ".notproton-prefix.lock"
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise FixError("Invalid NotProton lock file.")
        with exclusive(fd, "This NotProton prefix"):
            yield
    finally:
        os.close(fd)


def manage_notproton(action: str, steam: Path) -> None:
    target = np_target(steam)
    with game_access(target):
        if action == "status":
            update_notproton(action, target)
            return
        with notproton_lock(target):
            update_notproton(action, target)


def update_notproton(action: str, target: GameTarget) -> None:
    folder = target.win64_dir
    reg = target.bottle_dir / "user.reg"
    state = folder / NP_STATE
    files = {folder / "version_real.dll": target.system32_version_dll,
             folder / "version.dll": PATCH_DLL_PATH}

    def verify_owned(path: Path, hashes: dict) -> None:
        if path.is_symlink() or (path.exists() and sha256_file(path) != hashes[path.name]):
            raise FixError(f"Modified file preserved: {path}")

    def verify_package() -> None:
        if not PATCH_DLL_PATH.is_file() or sha256_file(PATCH_DLL_PATH) != expected_patch_sha256():
            raise FixError("Missing or invalid version.dll.")
        verify_exports_compatible(PATCH_DLL_PATH, target.system32_version_dll)

    print(f"PUKEY ({NP_ID}): {folder}")
    for path in [state, *files]:
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise FixError(f"Unsafe destination: {path}")
    raw = reg.read_bytes()
    installed = state.exists()
    if installed:
        try:
            hashes = json.loads(state.read_text())
        except ValueError as err:
            raise FixError("Invalid patch record.") from err
        if not isinstance(hashes, dict) or set(hashes) != {p.name for p in files}:
            raise FixError("Unexpected patch record.")
        for path in files:
            verify_owned(path, hashes)
    elif any(path.exists() for path in files) or NP_KEY.lower() in raw.lower():
        raise FixError("Existing DLL or Wine settings found. Refusing to overwrite.")
    if action == "status" or (action == "install" and installed):
        if installed:
            if not all(p.is_file() for p in files) or np_registry(raw, False) != raw:
                raise FixError("Incomplete patch. Uninstall before reinstalling.")
            verify_package()
            if any(sha256_file(src) != hashes[dst.name] for dst, src in files.items()):
                raise FixError("Wine or the fix changed. Uninstall and reinstall for NotProton.")
        print("Installed." if installed else "Not installed.")
        return
    if action == "uninstall" and not installed:
        print("Already uninstalled.")
        return
    ensure_game_not_running()
    if subprocess.run(["pgrep", "-ix", "wineserver.*"], capture_output=True).returncode != 1:
        raise FixError("Quit Wine and NotProton games and wait for wineserver to exit.")
    removing = action == "uninstall"
    updated = np_registry(raw, removing)
    if removing:
        for path in files:
            verify_owned(path, hashes)
    else:
        verify_package()
        hashes = {dst.name: sha256_file(src) for dst, src in files.items()}
    with tempfile.TemporaryDirectory(dir=reg.parent) as tmp:
        new = Path(tmp) / "user.reg"
        new.write_bytes(updated)
        new.chmod(reg.stat().st_mode & 0o777)
        created = []
        try:
            if not removing:
                for dst, src in files.items():
                    with src.open("rb") as reader, dst.open("xb") as writer:
                        created.append(dst)
                        shutil.copyfileobj(reader, writer)
                    if sha256_file(dst) != hashes[dst.name]:
                        raise FixError("DLL copy verification failed.")
                with state.open("x") as record:
                    created.append(state)
                    json.dump(hashes, record)
            if reg.read_bytes() != raw:
                raise FixError("Wine registry changed. Please retry.")
            if updated != raw:
                new.replace(reg)
        except BaseException:
            for path in reversed(created):
                path.unlink(missing_ok=True)
            raise
    if removing:
        for path in reversed(files):
            verify_owned(path, hashes)
            path.unlink(missing_ok=True)
        state.unlink()
    print("Uninstalled." if removing else "Installed. Launch PUKEY from Steam.")


def main() -> int:
    parser = argparse.ArgumentParser(description=f"{GAME_NAME} CrossOver / Whisky / NotProton fix manager")
    parser.add_argument("action", choices=["install", "uninstall", "status"])
    parser.add_argument("--platform", choices=["crossover", "whisky", "notproton"], help="Select installer backend")
    parser.add_argument("--bottle", help="CrossOver or Whisky bottle name")
    parser.add_argument("--yes", action="store_true", help="Non-interactive mode")
    parser.add_argument("--pause", action="store_true", help="Wait for Return before exiting")
    args = parser.parse_args()

    exit_code = 0
    try:
        args.platform = select_platform(args)
        if args.platform == "notproton":
            if args.bottle:
                raise FixError("--bottle only applies to CrossOver or Whisky.")
            manage_notproton(args.action, Path.home() / "Library/Application Support/Steam")
        else:
            manage_bottle(args)
    except (FixError, OSError, EOFError) as err:
        print(f"\nERROR: {err}\n", file=sys.stderr)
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
