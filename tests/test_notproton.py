import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "source"))
import manage_fix as fix


class Installer(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.steam = Path(temp.name).resolve()
        apps = self.steam / "steamapps"
        self.exe = apps / "common" / fix.NP_FOLDER / fix.GAME_SUBPATH
        self.exe.parent.mkdir(parents=True)
        self.exe.write_bytes(b"original")
        self.manifest = apps / "appmanifest_4150720.acf"
        self.manifest.write_text('"appid" "4150720"\n"installdir" "PUKEY_GODDESS_SHOT_TRICK"')
        data = apps / "compatdata/4150720"
        dll = data / "pfx/drive_c/windows/system32/version.dll"
        dll.parent.mkdir(parents=True)
        dll.write_bytes(fix.PATCH_DLL_PATH.read_bytes())
        (data / "notproton-build").touch()
        self.reg = data / "pfx/user.reg"
        self.original = b"WINE REGISTRY Version 2\n\n[Other]\n\"test\"=\"abc\"\n"
        self.reg.write_bytes(self.original)
        self.proxy = self.exe.parent / "version.dll"

    def invoke(self, action, code=1):
        with patch.object(fix.subprocess, "run", return_value=Mock(returncode=code, stdout="")):
            fix.manage_notproton(action, self.steam)

    def test_roundtrip(self):
        self.invoke("install")
        self.invoke("install")
        self.assertEqual(self.reg.read_bytes().count(fix.NP_KEY), 1)
        self.assertEqual(self.proxy.read_bytes(), fix.PATCH_DLL_PATH.read_bytes())
        self.invoke("uninstall")
        self.assertEqual(self.reg.read_bytes(), self.original)
        self.assertEqual(list(self.exe.parent.iterdir()), [self.exe])
        self.assertEqual(self.exe.read_bytes(), b"original")

    def test_other_game(self):
        self.manifest.write_text(self.manifest.read_text().replace("4150720", "1971650"))
        with self.assertRaises(fix.FixError):
            self.invoke("install")
        self.assertFalse(self.proxy.exists())

    def test_modified(self):
        self.invoke("install")
        self.proxy.write_bytes(b"mod")
        with self.assertRaises(fix.FixError):
            self.invoke("uninstall")
        self.assertEqual(self.proxy.read_bytes(), b"mod")

    def test_conflict(self):
        self.proxy.write_bytes(b"other")
        with self.assertRaises(fix.FixError):
            self.invoke("install")
        self.assertEqual(self.reg.read_bytes(), self.original)

    def test_busy(self):
        with self.assertRaises(fix.FixError):
            self.invoke("install", 0)
        self.assertFalse(self.proxy.exists())

    def test_wine_rewrite(self):
        self.invoke("install")
        self.reg.write_bytes(self.reg.read_bytes().replace(fix.NP_KEY, fix.NP_KEY + b" 1234\n#time=123")
                             .replace(fix.NP_VALUE, fix.NP_VALUE + b'\n"other"="native"'))
        self.invoke("uninstall")
        self.assertIn(b'"other"="native"', self.reg.read_bytes())
        self.assertNotIn(fix.NP_VALUE, self.reg.read_bytes())

    def test_changed_runtime_is_not_reported_as_installed(self):
        self.invoke("install")
        system = fix.np_target(self.steam).system32_version_dll
        system.write_bytes(system.read_bytes() + b"test runtime update")
        for action in ("install", "status"):
            with self.subTest(action=action), self.assertRaisesRegex(fix.FixError, "reinstall"):
                self.invoke(action)
        self.invoke("uninstall")
        self.assertEqual(self.original, self.reg.read_bytes())

    def test_incompatible_runtime_is_rechecked(self):
        self.invoke("install")
        system = fix.np_target(self.steam).system32_version_dll
        system.write_bytes(b"invalid DLL")
        for action in ("install", "status"):
            with self.subTest(action=action), self.assertRaises(fix.FixError):
                self.invoke(action)
        self.invoke("uninstall")

    def test_preserve_last_unrelated_value(self):
        for newline in (b"", b"\n"):
            with self.subTest(newline=newline):
                text = self.original + fix.NP_KEY + b" 99\n#time=123\n"
                value = b'"d3d11"="native"' + newline
                self.assertEqual(fix.np_registry(text + fix.NP_VALUE + b"\n" + value, True),
                                 text + value)

    def test_respect_later_edit_on_removal(self):
        self.invoke("install")
        edited = self.reg.read_bytes().replace(fix.NP_VALUE, b'"version"="builtin"')
        self.reg.write_bytes(edited)
        self.invoke("uninstall")
        self.assertEqual(edited, self.reg.read_bytes())
        self.assertFalse(self.proxy.exists())

    def test_prefix_lock_blocks_writes(self):
        import fcntl
        lock = self.reg.parent.parent / ".notproton-prefix.lock"
        with lock.open("wb") as f:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaisesRegex(fix.FixError, "busy"):
                self.invoke("install")
        self.assertEqual(self.original, self.reg.read_bytes())
        self.assertFalse(self.proxy.exists())
        self.invoke("install")
        installed_reg = self.reg.read_bytes()
        with lock.open("rb") as f:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaisesRegex(fix.FixError, "busy"):
                self.invoke("uninstall")
        self.assertEqual(installed_reg, self.reg.read_bytes())
        self.assertTrue(self.proxy.exists())

    def test_shared_library_notproton_first(self):
        from argparse import Namespace
        self.invoke("install")
        reg = self.reg.read_bytes()
        for backend in ("crossover", "whisky"):
            bottle = self.steam / backend
            target = fix.GameTarget(backend, bottle, self.exe, backend)
            target.system32_version_dll.parent.mkdir(parents=True)
            target.system32_version_dll.write_bytes(self.proxy.read_bytes())
            for action in ("install", "uninstall"):
                args = Namespace(action=action, yes=True, platform=backend, bottle=None)
                with self.subTest(backend=backend, action=action), \
                     patch.object(fix, "find_game_targets", return_value=[target]), \
                     patch.object(fix, "runtime") as get_wine, \
                     self.assertRaisesRegex(fix.FixError, "Another installer"):
                    fix.manage_bottle(args)
                get_wine.assert_not_called()
                self.assertFalse(target.backup_path.exists())
        self.assertEqual(reg, self.reg.read_bytes())
        self.invoke("status")
        self.invoke("uninstall")

    def test_shared_library_bottle_first(self):
        target = fix.np_target(self.steam)
        target.backup_path.write_bytes(b"prior installer record")
        for action in ("install", "uninstall"):
            with self.subTest(action=action), self.assertRaisesRegex(fix.FixError, "Another installer"):
                self.invoke(action)
        self.assertEqual(self.original, self.reg.read_bytes())
        self.assertEqual(target.backup_path.read_bytes(), b"prior installer record")
        self.assertFalse(self.proxy.exists())

    def test_external_library(self):
        client = self.steam / "local Steam"
        apps = client / "steamapps"
        apps.mkdir(parents=True)
        (apps / "libraryfolders.vdf").write_text(f'"path" "{self.steam}"\n')
        self.steam = client
        self.invoke("install")
        self.invoke("uninstall")
        self.assertEqual(self.original, self.reg.read_bytes())

    def test_change_while_uninstalling(self):
        self.invoke("install")
        before = self.reg.read_bytes()
        with patch.object(fix, "ensure_game_not_running",
                          side_effect=lambda: self.proxy.write_bytes(b"another mod")):
            with self.assertRaises(fix.FixError):
                self.invoke("uninstall")
        self.assertEqual(self.proxy.read_bytes(), b"another mod")
        self.assertEqual(before, self.reg.read_bytes())


if __name__ == "__main__":
    unittest.main()
