"""Install/rollback on dummy Windows Steam libraries. Never invoke real Wine."""
import argparse
import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "source"))
import manage_fix as fix


class Bottles(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.start(patch.object(Path, "home", return_value=self.home))
        self.start(patch.dict(os.environ, {"PUKEY_FIX_WHISKY": "0"}))
        self.start(patch.object(fix, "list_bottles", return_value=[]))
        self.start(patch.object(fix, "find_crossover_wine", return_value=self.home / "cx/wine"))
        self.start(patch.object(fix, "ensure_game_not_running"))
        self.start(patch.object(fix.subprocess, "run", side_effect=self.reg))
        self.args = argparse.Namespace(yes=True, pause=False, bottle=None, platform="whisky")
        self.calls = []
        self.overrides = {}

    def start(self, mock):
        result = mock.start()
        self.addCleanup(mock.stop)
        return result

    def reg(self, cmd, env, **kwargs):
        if "--bottle" in cmd:
            prefix = Path(env["CX_BOTTLE_PATH"]) / cmd[2]
        else:
            prefix = Path(env["WINEPREFIX"])
        self.calls.append((Path(cmd[0]), prefix))
        action = cmd[cmd.index("reg") + 1]
        if action == "query":
            if "/v" not in cmd:
                return Mock(returncode=0, stdout=cmd[-1] + "\n", stderr="")
            value = self.overrides.get(prefix)
            if value is None:
                return Mock(returncode=1, stdout="", stderr="missing")
            return Mock(returncode=0, stdout=f" version REG_SZ {value}\n", stderr="")
        if action == "add":
            self.overrides[prefix] = cmd[cmd.index("/d") + 1]
        elif action == "delete":
            del self.overrides[prefix]
        else:
            raise AssertionError(cmd)
        return Mock(returncode=0, stdout="", stderr="")

    def make_bottle(self, bundle=None, manual=False):
        if bundle:
            bottle = self.home / "Library/Containers" / bundle / "Bottles/Test"
            wine = self.home / "Library/Application Support" / bundle / "Libraries/Wine/bin/wine64"
            wine.parent.mkdir(parents=True)
            wine.touch(mode=0o755)
            platform = "whisky"
        else:
            bottle = self.home / "CrossOver/Test"
            fix.list_bottles.return_value = [bottle]
            platform = "crossover"
        root = bottle / "drive_c"
        game = root / ("Other/Games/PUKEY" if manual else
                       "Program Files (x86)/Steam/steamapps/common/PUKEY_GODDESS_SHOT_TRICK")
        target = fix.GameTarget(bottle.name, bottle, game / fix.GAME_SUBPATH, platform)
        target.system32_version_dll.parent.mkdir(parents=True)
        target.system32_version_dll.write_bytes(fix.PATCH_DLL_PATH.read_bytes())
        target.win64_dir.mkdir(parents=True)
        target.exe_path.write_bytes(b"original game")
        return target

    def run_action(self, action):
        self.args.action = action
        with redirect_stdout(io.StringIO()) as out:
            fix.manage_bottle(self.args)
        return out.getvalue()

    def test_cross_and_both_whisky_variants(self):
        for bundle in (None, *fix.WHISKY_IDS):
            with self.subTest(bundle=bundle):
                t = self.make_bottle(bundle)
                self.args.platform = t.platform
                self.overrides[t.bottle_dir] = "builtin"
                with patch.object(fix, "find_game_targets", return_value=[t]):
                    result = self.run_action("install")
                    launcher = "Uninstall Fix Whisky.command" if bundle else "Uninstall Fix.command"
                    self.assertIn(launcher, result)
                    self.assertEqual(self.overrides[t.bottle_dir], fix.FIX_VERSION_OVERRIDE)
                    self.run_action("install")
                    self.assertIn("version.dll:      OK", self.run_action("status"))
                    self.run_action("uninstall")
                self.assertEqual(self.overrides[t.bottle_dir], "builtin")
                self.assertEqual([t.exe_path], list(t.win64_dir.iterdir()))

    def test_matching_engine_is_chosen_after_detection(self):
        first = self.make_bottle(fix.WHISKY_IDS[0])
        first.exe_path.unlink()
        second = self.make_bottle(fix.WHISKY_IDS[1])
        self.run_action("install")
        self.run_action("uninstall")
        self.assertTrue(self.calls)
        for wine, prefix in self.calls:
            self.assertIn(fix.WHISKY_IDS[1], wine.parts)
            self.assertEqual(prefix, second.bottle_dir)
        self.assertNotIn(second.bottle_dir, self.overrides)

    def test_manual_whisky_rollback(self):
        t = self.make_bottle(fix.WHISKY_IDS[0], manual=True)
        self.args.yes = False
        with patch("builtins.input", return_value=str(t.exe_path)):
            self.run_action("install")
            self.run_action("uninstall")
        self.assertEqual([t.exe_path], list(t.win64_dir.iterdir()))

    def test_wrong_bottle_is_not_selected_for_unknown_prefix(self):
        self.make_bottle(fix.WHISKY_IDS[0], manual=True)
        exe = self.home / "SomewhereElse/drive_c/Games" / fix.GAME_SUBPATH
        exe.parent.mkdir(parents=True)
        exe.touch()
        self.args.yes = False
        with patch("builtins.input", return_value=str(exe)), self.assertRaises(fix.FixError):
            self.run_action("install")
        self.assertFalse(self.calls)

    def test_preserve_override_edited_after_install(self):
        t = self.make_bottle(fix.WHISKY_IDS[0])
        self.run_action("install")
        self.overrides[t.bottle_dir] = "builtin,native"
        self.run_action("uninstall")
        self.assertEqual(self.overrides[t.bottle_dir], "builtin,native")

    def test_failed_query_keeps_backup(self):
        t = self.make_bottle(fix.WHISKY_IDS[0])
        self.run_action("install")
        before = t.backup_path.read_bytes()
        with patch.object(fix, "run_wine_reg", return_value=Mock(returncode=1, stdout="")):
            with self.assertRaises(fix.FixError):
                self.run_action("uninstall")
        self.assertEqual(before, t.backup_path.read_bytes())
        self.assertTrue((t.win64_dir / "version.dll").exists())

    def test_launcher_and_legacy_cli(self):
        self.args.platform = None
        self.assertEqual(fix.select_platform(self.args), "crossover")
        self.args.yes, self.args.pause = False, True
        with patch("builtins.input", return_value="2"):
            self.assertEqual(fix.select_platform(self.args), "notproton")
        with patch.dict(os.environ, {"PUKEY_FIX_WHISKY": "1"}):
            self.assertEqual(fix.select_platform(self.args), "whisky")
        for name in ("Install Fix Whisky.command", "Uninstall Fix Whisky.command"):
            self.assertTrue(os.access(fix.ROOT_DIR / name, os.X_OK))

    def test_bottle_does_not_replace_an_unrelated_mod(self):
        t = self.make_bottle(fix.WHISKY_IDS[0])
        proxy = t.win64_dir / "version.dll"
        proxy.write_bytes(b"keep")
        with self.assertRaises(fix.FixError):
            self.run_action("install")
        self.assertFalse(t.backup_path.exists())
        self.assertEqual(proxy.read_bytes(), b"keep")


if __name__ == "__main__":
    unittest.main()
