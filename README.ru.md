# Видеофикс для PUKEY GODDESS SHOT TRICK в CrossOver

[Скачать установщик (ZIP)](https://github.com/Litehubs/pukey-crossover-video-fix/releases/download/v0.2.0/PUKEY-CrossOver-video-fix-v0.2.0.zip) · [English instructions](README.md)

Фикс для Mac с Apple Silicon, на которых Фамм исчезает, а игра зависает после первого бокала. Установите игру в **Steam внутри CrossOver**, затем скачайте и распакуйте ZIP по ссылке выше.

## Быстрая установка

1. Скачайте и распакуйте ZIP по ссылке выше.
2. Закройте игру и дважды нажмите **`Install Fix.command`** в распакованной папке. Для установщика нужен Python 3.
3. Запустите игру через Steam внутри CrossOver.

Чтобы запустить установщик в Терминале, откройте там распакованную папку и выполните `bash "Install Fix.command"`.

## Ручная установка

1. **Откройте папку игры.** Закройте игру. В Steam нажмите на неё правой кнопкой и выберите **Свойства → Установленные файлы → Обзор**. Откройте `PUKEY_GODDESS_SHOT_TRICK/Binaries/Win64`. В этой папке будет `PUKEY_GODDESS_SHOT_TRICK-Win64-Shipping.exe`.
2. **Скопируйте два файла рядом с этим EXE.** Если `version.dll` или `version_real.dll` уже есть в папке, остановитесь и сохраните существующие файлы.

   | Где взять файл | Как назвать рядом с EXE |
   | --- | --- |
   | `version.dll` из скачанного ZIP | `version.dll` |
   | В CrossOver выберите бутылку Steam → **Bottle Actions → Open C: Drive**. Откройте `windows/system32` и сделайте **копию** файла `version.dll`. | `version_real.dll` |

3. **Включите фикс для игры.** В той же бутылке откройте **Control Panels → Wine Configuration**. На вкладке **Applications (Приложения)** нажмите **Add application (Добавить приложение)**, выберите `-Win64-Shipping.exe` из первого шага и нажмите на его имя в списке. На вкладке **Libraries (Библиотеки)** добавьте `version` и выберите **Edit → Native then Builtin**. Если у игры уже есть правило `version`, запишите прежнее значение. Нажмите **OK** и запустите игру через Steam как обычно.

## Если нужна помощь

- **Как найти игру в Finder.** При стандартной установке снова откройте диск C: бутылки и зайдите в `Program Files (x86)/Steam/steamapps/common`. Если библиотека Steam на внешнем диске, откройте её папку `steamapps/common` в Finder.
- **На чём проверено.** Игра прошла момент с первым бокалом на M4, **CrossOver Preview 20261015 (27.0.0.41073)**, **D3DMetal**, сборка игры **27229662** (Steam App ID **4150720**). Если игра по-прежнему зависает, укажите модель Mac и версию CrossOver. Журнал `ue5-media-fix.log` на диске C: бутылки поможет разобраться с воспроизведением видео.

## Откат

Если вы использовали установщик, закройте игру и дважды нажмите **`Uninstall Fix.command`**. Он восстанавливает прежнее значение `version` из записи об установке и сохраняет изменения, сделанные позже вручную.

Если вы ставили фикс вручную, в Wine Configuration выберите EXE игры, откройте **Libraries** и удалите добавленное правило `version` либо верните прежнее значение. Удалите две копии DLL, которые добавили рядом с EXE. После обновления игры или проверки её файлов сверьте сборку перед повторной установкой фикса.

## Исходники и сборка

- Код обработки видео и скрипт сборки взяты из [MacGameFix, коммит `8a90b0e`](https://github.com/MathiasKowoll/MacGameFix/tree/8a90b0ef5e948f052f007e965fadaaf69e415dc0/fixes). Исходники и полный текст GPL-3.0 входят в архив.
- Схема с `version.dll` основана на [ue5-media-wine-fix, коммит `cb42d46`](https://github.com/makabaka1880/ue5-media-wine-fix/tree/cb42d465475f2bed4ba7b63762f8c3a0c450f32e). В этом архиве она применена к обычной бутылке CrossOver.

<details>
<summary>Сборка и проверка DLL</summary>

Для сборки нужны Python 3 и [llvm-mingw 20261202 UCRT для macOS](https://github.com/mstorsjo/llvm-mingw/releases/tag/20261202). Из папки архива выполните команду, подставив свои пути.

```bash
MINGW_BIN="/путь/к/llvm-mingw/bin" bash source/build-proxy.sh \
  "/путь/к/бутылке/drive_c/windows/system32/version.dll" \
  ue5-media-fix.c ./build
```

Скрипт сохранит `build/version.dll` и таблицу перенаправления экспортов `build/version.def`. Таблица из проверенной сборки лежит в `source/version.def`. Из распакованной папки можно проверить DLL командой `shasum -a 256 -c SHA256SUMS`. SHA-256 проверенного EXE игры — `498b3bd52c0a5b8131d474858ada084de1a419ed41862414fde3948dd8784297`.

</details>
