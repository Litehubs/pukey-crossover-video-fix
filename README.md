# PUKEY GODDESS SHOT TRICK video fix for CrossOver

[Download the fix (ZIP)](https://github.com/Litehubs/pukey-crossover-video-fix/releases/download/v0.1.1/PUKEY-CrossOver-video-fix-v0.1.1.zip) · [Инструкция на русском](README.ru.md)

This fix is for Apple Silicon Macs where Femme Soule disappears and the game gets stuck after the first drink. Start with the game installed in **Steam inside CrossOver**, then download and unzip the fix above.

## Quick install

1. **Open the game folder.** Quit the game. In Steam, right-click the game and choose **Properties → Installed Files → Browse**. Open `PUKEY_GODDESS_SHOT_TRICK/Binaries/Win64`. You're in the right folder when you see `PUKEY_GODDESS_SHOT_TRICK-Win64-Shipping.exe`.
2. **Copy two files beside that EXE.** If `version.dll` or `version_real.dll` is already there, keep it and stop before replacing anything.

   | Where to get the file | Name to use beside the EXE |
   | --- | --- |
   | `version.dll` from the ZIP you downloaded above | `version.dll` |
   | In CrossOver, select your Steam bottle → **Bottle Actions → Open C: Drive**. Open `windows/system32` and make a **copy** of its `version.dll`. | `version_real.dll` |

3. **Enable the fix for the game.** In that same bottle, open **Control Panels → Wine Configuration**. Under **Applications → Add application**, select the `-Win64-Shipping.exe` from step 1 and click its entry in the list. Under **Libraries**, add `version`, then select it and choose **Edit → Native then Builtin**. If the game already has a `version` setting, write down its current value first. Click **OK** and launch the game from Steam as usual.

## If you need help

- **Finding the game in Finder.** For Steam's default library, open the bottle's C: drive again and look under `Program Files (x86)/Steam/steamapps/common`. For a Steam library on an external drive, open that library's `steamapps/common` in Finder.
- **Checking compatibility.** The game continued past the first drink on an M4 Mac with CrossOver Preview **20261015 (27.0.0.41073)**, **D3DMetal**, and Steam build **27229662** (App ID **4150720**). If it still gets stuck, share your Mac model and CrossOver version. The `ue5-media-fix.log` file on the bottle's C: drive can help diagnose video playback.

## Uninstall

Quit the game. In Wine Configuration, select the game EXE, then remove `version` under **Libraries** or restore its previous value. Delete the two copies you added beside the EXE. Steam may remove the patch files when verifying or updating the game. Check the game build before reinstalling the patch.

## Source and credits

The video fix and build helpers come from [MacGameFix at `8a90b0e`](https://github.com/MathiasKowoll/MacGameFix/tree/8a90b0ef5e948f052f007e965fadaaf69e415dc0/fixes) under GPL-3.0-or-later. The `version.dll` forwarding method is based on [ue5-media-wine-fix at `cb42d46`](https://github.com/makabaka1880/ue5-media-wine-fix/tree/cb42d465475f2bed4ba7b63762f8c3a0c450f32e). This repository packages that method for CrossOver. See [LICENSE](LICENSE).

<details>
<summary>Build and verify the DLL</summary>

To rebuild, use Python 3 and [llvm-mingw 20261202 UCRT for macOS](https://github.com/mstorsjo/llvm-mingw/releases/tag/20261202).

```bash
MINGW_BIN="/path/to/llvm-mingw/bin" bash source/build-proxy.sh \
  "/path/to/bottle/drive_c/windows/system32/version.dll" \
  ue5-media-fix.c ./build
```

The script generates `build/version.dll` and its export-forwarding table, `build/version.def`. The table from the tested build is in `source/version.def`. From the extracted ZIP folder, run `shasum -a 256 -c SHA256SUMS` to verify the patch DLL. The tested shipping EXE has SHA-256 `498b3bd52c0a5b8131d474858ada084de1a419ed41862414fde3948dd8784297`.

</details>
