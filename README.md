# PUKEY GODDESS SHOT TRICK · Mac video fix

This fix addresses missing videos, Femme Soule disappearing and the game stopping after the first drink.

[Русская инструкция](README.ru.md) · [CrossOver v0.3.0 pre-release ZIP](https://github.com/Litehubs/pukey-crossover-video-fix/releases/download/v0.3.0/PUKEY-CrossOver-video-fix-v0.3.0.zip)

## Setup

The v0.3.0 ZIP only includes the CrossOver installer. For **Whisky** or **NotProton**, open the branch containing these changes, choose **Code → Download ZIP** and extract the folder. You need Python 3 and an existing Steam installation of the game.

1. Quit PUKEY. If you use NotProton, start the game once through Steam for Mac first, then quit the game and close all Wine sessions.
2. Double-click **`Install Fix.command`** and choose the platform you use to play. If the game folder is shared between platforms, install the fix for only one at a time.
3. Start the game through the same Steam client and check the first drink.

| Platform | Steam client | How to remove the fix |
| --- | --- | --- |
| CrossOver | Windows Steam inside the bottle | Open `Uninstall Fix.command` and choose CrossOver. |
| Whisky | Windows Steam inside the bottle | Open `Uninstall Fix Whisky.command` or choose Whisky in the regular uninstaller. |
| NotProton | Steam for Mac | Quit all Wine sessions, open `Uninstall Fix.command` and choose NotProton. |

Whisky users can also open `Install Fix Whisky.command` directly. If you select a game folder manually, choose the same folder and bottle when uninstalling. To run the installer from Terminal, open the extracted folder and run `bash "Install Fix.command"`.

## Updates and removal

Quit the game before changing the fix. Uninstall with the original platform before switching platforms. If NotProton reports an incomplete installation or an outdated Wine DLL, uninstall and install again. The installer stops if it detects modified DLLs. Back up any other mods before resolving a conflict.

If you installed manually in CrossOver, select the game's shipping EXE in **Wine Configuration → Applications**, then restore the previous `version` setting in **Libraries**. Remove only the two DLLs you copied beside that EXE.

## Contributors

Whisky support by [wonderwuffle](https://github.com/wonderwuffle) ([#5](https://github.com/Litehubs/pukey-crossover-video-fix/pull/5)). NotProton support by [Bejukoro](https://github.com/Bejukoro) ([#6](https://github.com/Litehubs/pukey-crossover-video-fix/pull/6)). The v0.3.0 pre-release includes [beiwater](https://github.com/beiwater)’s fix for resolution changes and checks for missing frame dimensions. The combined installer still needs in-game testing.

*Based on [MacGameFix](https://github.com/MathiasKowoll/MacGameFix) and [ue5-media-wine-fix](https://github.com/makabaka1880/ue5-media-wine-fix) · [GPL-3.0](LICENSE)*
