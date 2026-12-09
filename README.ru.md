# Видеофикс для PUKEY GODDESS SHOT TRICK в CrossOver

Локальная сборка исправления воспроизведения видео Unreal Engine для Windows-версии игры в бутылке CrossOver на Apple Silicon. Для установки достаточно имеющейся копии игры и CrossOver. Steam для macOS, NotProton и права администратора не нужны.

**Игра продолжилась после первого бокала** на Mac с M4, **CrossOver Preview 20261015 (27.0.0.41073)**, **D3DMetal**, со сборкой игры **27229662** (Steam App ID **4150720**). Игра запускалась из Windows Steam в обычной бутылке CrossOver. Журнал фикса показал декодирование кадров H.264. На других версиях игры или CrossOver результат может отличаться.

## Установка

1. В Windows Steam этой бутылки откройте **Свойства игры → Установленные файлы → Обзор**. Внутри папки игры найдите `PUKEY_GODDESS_SHOT_TRICK/Binaries/Win64/`, где находится `PUKEY_GODDESS_SHOT_TRICK-Win64-Shipping.exe`. Закройте игру.
2. Убедитесь, что рядом с этим EXE ещё нет `version.dll` и `version_real.dll`. Если уже есть один из файлов, остановитесь, чтобы сохранить существующий мод.
3. Скопируйте `version.dll` из архива рядом с этим EXE. Из **своей бутылки** скопируйте `drive_c/windows/system32/version.dll` в ту же папку под именем **`version_real.dll`**. Исходную DLL в бутылке оставьте на месте. Для стандартного расположения начните с `~/Library/Application Support/CrossOver/Bottles/ИМЯ_БУТЫЛКИ/`.
4. В CrossOver откройте **Wine Configuration** для той же бутылки. На вкладке **Applications** добавьте именно `PUKEY_GODDESS_SHOT_TRICK-Win64-Shipping.exe` и выберите его в списке. На вкладке **Libraries** добавьте `version` и установите порядок **Native then Builtin**. Если для этого EXE уже задано правило `version`, сначала сохраните его значение. Примените настройку к EXE, не к **Default Settings**.
5. Запустите игру из Windows Steam в этой бутылке. По окончании загрузки проверьте, появляется ли Femme Soule и продолжается ли раунд после первого напитка. Журнал `ue5-media-fix.log` появится в папке `drive_c` бутылки. Строки `frame … there are pixels in it` подтверждают декодирование видео. Прохождение первого бокала проверяется в игре.

Содержимое `version.dll` можно сверить командой `shasum -a 256 -c SHA256SUMS` из папки архива. Проверенный SHA-256 файла игры `PUKEY_GODDESS_SHOT_TRICK-Win64-Shipping.exe` — `498b3bd52c0a5b8131d474858ada084de1a419ed41862414fde3948dd8784297`.

## Откат

Закройте игру. В Wine Configuration выберите тот же EXE и удалите добавленное правило `version` либо верните прежнее значение. Уберите только `version.dll` и `version_real.dll`, добавленные рядом с EXE по этой инструкции. Обновление игры или проверка целостности могут убрать файлы фикса. После обновления сначала сверьте сборку игры перед повторной установкой.

## Исходники и сборка

- Код обработки видео и скрипт сборки взяты из [MacGameFix, коммит `8a90b0e`](https://github.com/MathiasKowoll/MacGameFix/tree/8a90b0ef5e948f052f007e965fadaaf69e415dc0/fixes). Исходники и полный текст GPL-3.0 входят в архив.
- Схема с `version.dll` основана на [ue5-media-wine-fix, коммит `cb42d46`](https://github.com/makabaka1880/ue5-media-wine-fix/tree/cb42d465475f2bed4ba7b63762f8c3a0c450f32e). В этом архиве она применена к обычной бутылке CrossOver.
- Для сборки нужны Python 3 и [llvm-mingw 20261202 UCRT для macOS](https://github.com/mstorsjo/llvm-mingw/releases/tag/20261202). Из папки архива выполните команду, подставив свои пути.

```bash
MINGW_BIN="/путь/к/llvm-mingw/bin" bash source/build-proxy.sh \
  "/путь/к/бутылке/drive_c/windows/system32/version.dll" \
  ue5-media-fix.c ./build
```

Скрипт сохранит `build/version.dll` и таблицу перенаправления экспортов `build/version.def`. Таблица из проверенной сборки уже лежит в `source/version.def`. В архиве отсутствуют DLL из чужой установки CrossOver и файлы самой игры.
