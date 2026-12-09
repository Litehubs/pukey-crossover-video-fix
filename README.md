# PUKEY GODDESS SHOT TRICK video fix for CrossOver

[Download the experimental release](https://github.com/Litehubs/pukey-crossover-video-fix/releases/tag/v0.1.0) · [Инструкция на русском](README.ru.md)

This community patch lets the Windows version of PUKEY GODDESS SHOT TRICK use the MacGameFix Unreal Engine video fix from a regular CrossOver bottle on Apple Silicon. It targets missing videos, including the scene where Femme Soule disappears and progress stops after the first drink. The patch loads only for the game's Windows executable. It uses the Windows Steam client in the bottle and leaves the macOS Steam client untouched.

## What has been tested

**The game continued past the first drink** on an M4 Mac using CrossOver Preview **20261015 (27.0.0.41073)**, **D3DMetal**, and Steam game build **27229662** (App ID **4150720**). The game ran from Windows Steam in a regular CrossOver bottle, and the fix log showed decoded H.264 frames. Results may differ on other builds.

## Install

1. In Windows Steam, select **Properties → Installed Files → Browse**. Open `PUKEY_GODDESS_SHOT_TRICK/Binaries/Win64/` inside the game folder. It contains `PUKEY_GODDESS_SHOT_TRICK-Win64-Shipping.exe`. Quit the game before proceeding.
2. Check that the folder contains neither `version.dll` nor `version_real.dll`. If either is present, stop so you can keep the existing mod.
3. Extract the release ZIP and copy its `version.dll` beside the shipping EXE. From **your own CrossOver bottle**, copy `drive_c/windows/system32/version.dll` beside the same EXE as **`version_real.dll`**. Keep the original in `system32`. CrossOver's default bottle location is `~/Library/Application Support/CrossOver/Bottles/<bottle-name>/`.
4. Open **Wine Configuration** in that bottle. On **Applications**, add and select the shipping EXE. In **Libraries**, add an override for `version` and choose **Native then Builtin**. Record the previous value if one exists. Apply the override to the selected EXE only.
5. Launch the game from Windows Steam as usual. Check whether Femme Soule renders and play continues after the first drink. In the bottle's `drive_c/ue5-media-fix.log`, lines reporting frames with pixels confirm video decoding.

From the extracted folder, run `shasum -a 256 -c SHA256SUMS` to verify the patch DLL. The tested shipping EXE has SHA-256 `498b3bd52c0a5b8131d474858ada084de1a419ed41862414fde3948dd8784297`.

## Uninstall

Quit the game. In Wine Configuration, select the same EXE and remove the `version` override or restore its previous value. Remove the two DLLs that you added beside the EXE. Steam may remove the patch files when verifying or updating the game. Check the game build before reinstalling them.

## Source and credits

The video fix and build helpers come from [MacGameFix at `8a90b0e`](https://github.com/MathiasKowoll/MacGameFix/tree/8a90b0ef5e948f052f007e965fadaaf69e415dc0/fixes) under GPL-3.0-or-later. The `version.dll` forwarding method is based on [ue5-media-wine-fix at `cb42d46`](https://github.com/makabaka1880/ue5-media-wine-fix/tree/cb42d465475f2bed4ba7b63762f8c3a0c450f32e). This repository packages that method for CrossOver. See [LICENSE](LICENSE).

To rebuild, use Python 3 and [llvm-mingw 20261202 UCRT for macOS](https://github.com/mstorsjo/llvm-mingw/releases/tag/20261202):

```bash
MINGW_BIN="/path/to/llvm-mingw/bin" bash source/build-proxy.sh \
  "/path/to/bottle/drive_c/windows/system32/version.dll" \
  ue5-media-fix.c ./build
```

The script generates `build/version.dll` and its export-forwarding table, `build/version.def`. The table from the tested build is included in `source/version.def`. The release ZIP contains the patch, corresponding source, checksums, and Russian installation instructions.
