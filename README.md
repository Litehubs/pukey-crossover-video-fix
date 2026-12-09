# PUKEY GODDESS SHOT TRICK — CrossOver Video Fix

Fixes missing videos (Femme Soule disappearing and the game stopping after the first drink) in **PUKEY GODDESS SHOT TRICK** on Mac via CrossOver.

**All you need:** A CrossOver bottle with the game installed in Windows Steam.

## Quick Setup

1. Download this repo (**Code → Download ZIP**) and unzip it.
2. Quit the game if it is open, then double-click **`Install Fix.command`**.
   *(If macOS blocks it: **Right-click → Open → Open**, or run `bash "Install Fix.command"` in Terminal.)*
3. Launch the game from Windows Steam in CrossOver.

## Uninstall

Quit the game and double-click **`Uninstall Fix.command`** if you used the installer. If you installed the fix manually, select the game's shipping EXE in **Wine Configuration → Applications** and remove the `version` override you added under **Libraries**, or restore its previous value. Remove the two DLLs you copied beside that EXE.

---

*If Steam updates or verifies the game files later, just run `Install Fix.command` again.*  
*Based on [MacGameFix](https://github.com/MathiasKowoll/MacGameFix) and [ue5-media-wine-fix](https://github.com/makabaka1880/ue5-media-wine-fix) · [GPL-3.0](LICENSE)*
