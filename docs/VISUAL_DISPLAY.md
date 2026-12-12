# Видимость визуальных рядов

`display.all` показывает слой, `display.none` скрывает его на графике.
Оба значения доступны через именованный аргумент `display`.

### Редактирование

В v3–v6 параметр `editable` доступен для всех перечисленных ниже семейств.
В v1 он восстановлен для `plot`, `barcolor`, `bgcolor`, `fill` и `hline`.
В v2 архив не содержит этого параметра. Поддержаны логический литерал и
его отрицание, в v6 также прямой булев input и его отрицание. При
`editable=false` кнопка ряда в легенде исторического графика заблокирована.
Исходная видимость, значения и ссылки между слоями сохраняются.

В сохранённой программе явный аргумент хранит `EditableCallIR`.
Значение вычисляется по закреплённым настройкам. Оно попадает в выходной
ряд, выгрузку CLI, сводку и окно графика HTTP. Без явного `editable`
используются прежние типы вызовов и выходных данных.
[Позиционные формы и перенос IR](../tests/test_trading_interface.py)

### Места вывода

Для `plot*` в v5–v6 доступны независимые места вывода и их комбинации.
Они описаны в профилях [числового plot](PLOT_DESTINATIONS.md) и
[меток, стрелок и OHLC](PLOT_FAMILY_DISPLAY.md). В таблице показаны
общие двоичные режимы каждого слоя.

| Вызовы | Pine v1–v3 | Pine v4 | Pine v5–v6 |
| --- | --- | --- | --- |
| `plot`, `plotshape`, `plotchar`, `plotarrow`, `plotbar`, `plotcandle` | — | `all` / `none` | `all` / `none` |
| `hline`, `bgcolor`, `barcolor` | — | — | `all` / `none` |
| Обычный `fill` и градиентный `fill` между `plot` | — | — | `all` / `none` |

Профиль принимает константу или условный выбор режима через `bool`-литерал
либо объявленный глобально булев input. Выбор фиксируется на запуске.
`display.none` скрывает рисунок, подпись и подсказку. Скрытый ряд
самостоятельно не расширяет шкалу панели. Значения ряда доступны
через API диапазона и в полном экспорте.

```pine
//@version=6
indicator("Канал")
show = input.bool(false, "Показывать границы")
hi = plot(high, display=show ? display.all : display.none)
lo = plot(low, display=show ? display.all : display.none)
fill(hi, lo, high, low, color.new(color.teal, 25), na)
```

Обычный и градиентный `fill` используют значения скрытых опор.
Видимость заливки определяется её собственными параметрами.
Если панель состоит из видимой заливки со скрытыми опорами,
для шкалы используются её видимые сегменты. При наличии видимых
рядов диапазон задают они. [ADR 0033](adr/0033-visual-display.md)
Окна `show_last`, смещения `offset` и размещение `force_overlay` задают
геометрию, которую используют исторический график и replay.

Сценарии с фиксированными ожиданиями находятся в
[`visual-bands`](../conformance/visual-bands/cases.json),
[`visual-signals`](../conformance/visual-signals/cases.json) и
[`visual-ohlc`](../conformance/visual-ohlc/cases.json).
Восстановление видимости, экспорт и replay проверяет
[`test_visual_display.py`](../tests/test_visual_display.py).

[Визуальные режимы TradingView](https://www.tradingview.com/pine-script-docs/visuals/overview/#display-in-other-locations) · [История изменений Pine](https://www.tradingview.com/pine-script-docs/release-notes/)
