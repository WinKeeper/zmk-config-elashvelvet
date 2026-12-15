# tools — дополнительный рендер раскладки Velvet

Скрипт `render_velvet.py` — альтернативный рендер в стиле Charybdis/MiniMax.
Основная картинка `keymap-drawer/velvet.svg` остаётся как была; этот рендер
дополнительный и рисует реальную геометрию Velvet из
`boards/shields/velvet/velvet-layouts.dtsi`:

- 4 основных ряда;
- нижние/thumb-клавиши (включая повёрнутые);
- три центральные кнопки мыши: `18` — правая (RMB), `31` — колесо (Wheel),
  `44` — левая (LMB);
- все 7 слоёв (Base, Mouse, Symbols, Navigation, Functions, Reset, Game) и 34 комбо;
- легенда внизу: расшифровка сервисных комбо и клавиш (BT CLR, BT0…BT4,
  USB/BLE, BT CLR ALL, BOOT, TO Game/TO Base, LWin и т.д.).

## Что генерируется

| Файл | Что это |
|---|---|
| `docs/keymap.svg` / `docs/keymap.png` | Полная картинка: нумерация клавиш, комбо, все слои |
| `docs/keymap-index.svg` / `docs/keymap-index.png` | Отдельная схема только с номерами клавиш 0–60 |

Номера на схеме — это позиции ZMK (те же числа, что в `key-positions` у комбо).
Центральные кнопки мыши подсвечены и подписаны: `18 RMB`, `31 Wheel`, `44 LMB`.

## Запуск

```bash
python3 tools/render_velvet.py \
  -o docs/keymap.svg --png docs/keymap.png \
  --index-output docs/keymap-index.svg --index-png docs/keymap-index.png \
  --width 1900
```

Для PNG нужны `cairosvg` и `pillow`; SVG генерируется без зависимостей.

В GitHub Actions это ручной workflow `Render keymap images` (`workflow_dispatch`),
чтобы не конфликтовать с автообновлением `keymap-drawer`.
