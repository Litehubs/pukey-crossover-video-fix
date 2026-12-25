# PUKEY GODDESS SHOT TRICK — CrossOver Video Fix

Fixes missing videos (Femme Soule disappearing and the game stopping after the first drink) in **PUKEY GODDESS SHOT TRICK** on Mac via CrossOver.

[Download the installer ZIP](https://github.com/Litehubs/pukey-crossover-video-fix/releases/download/v0.3.0/PUKEY-CrossOver-video-fix-v0.3.0.zip) · [Инструкция на русском](README.ru.md)

**v0.3.0 pre-release** includes beiwater’s fix for resolution changes and adds checks for missing frame dimensions. In-game verification of this build is pending. To upgrade from v0.2.0, close the game and run the new installer once. Use the new uninstaller for rollback.

You need the game installed in Windows Steam inside a CrossOver bottle and Python 3 on your Mac.

## Quick Setup

1. Download and unzip the installer ZIP above.
2. Quit the game (and it's recommended to shut down the bottle) and double-click **`Install Fix.command`** in the extracted folder.
3. Launch the game from Windows Steam in CrossOver.

To run the installer in Terminal, open the extracted folder in Terminal and run `bash "Install Fix.command"`.

Use the corresponding file if you use Whisky.

## Uninstall

Quit the game and double-click **`Uninstall Fix.command`** if you used the installer. If you installed the fix manually, select the game's shipping EXE in **Wine Configuration → Applications** and remove the `version` override you added under **Libraries**, or restore its previous value. Remove the two DLLs you copied beside that EXE.

The installer saves the game's previous `version` setting so the uninstaller can restore it. Uninstall uses the record from the original installation and respects later edits to the setting.

Use the corresponding file if you use Whisky.

---

*If Steam updates or verifies the game files later, just run `Install Fix.command` again.*  
*Based on [MacGameFix](https://github.com/MathiasKowoll/MacGameFix) and [ue5-media-wine-fix](https://github.com/makabaka1880/ue5-media-wine-fix) · [GPL-3.0](LICENSE)*
