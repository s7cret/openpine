# Таблицы Pine v4–v6

Индикатор или стратегия может создать таблицу вызовом `table.new(position, columns, rows, bgcolor=…)`.
Таблица закрепляется в одной из девяти позиций `position.*` и становится
видимой после заполнения первой ячейки. По умолчанию таблица наследует
панель скрипта. В v5–v6 именованный `force_overlay=true` помещает её
на ценовой график даже при `overlay=false`. Аргумент принимает `const bool`.
Пропуск или `false` сохраняет наследование панели. Прокрутка, масштаб
и положение курсора сохраняют содержимое таблицы.
[Размещение рисунков](DRAWING_OVERLAY.md)

```pine
//@version=6
indicator("Price status", overlay=false)
var table status = table.new(position.top_right, 2, 1, bgcolor=#27364AFF, force_overlay=true)
if barstate.islast
    table.cell(status, 0, 0, "Close", text_color=color.white)
    table.cell(status, 1, 0, str.tostring(close, "#.##"), text_color=color.white,
      bgcolor=close >= open ? #228844FF : #AA2222FF)
```

В Pine v4 используются `study` и `tostring`. Вызов с `force_overlay`
получает `TABLE_OVERLAY_VERSION`. Для типа `table` и операций
в v1–v3 компилятор выдаёт `TABLE_VERSION`.
[Закреплённая спецификация](../spec/tables-profile.json).

- `table.cell(table_id, column, row, text)` заполняет ячейку по индексам
  с нуля. Цвета и оформление можно задавать по имени. Повторный вызов
  целиком заменяет ячейку. По умолчанию текст пустой, его цвет
  `color.black`, фон прозрачный. `na` для цвета даёт прозрачность.
- `table.clear(table_id, start_column, start_row, end_column, end_row)`
  очищает прямоугольник включительно. Пропущенная или равная `na`
  конечная координата берётся из начальной. Очистка сохраняет размер
  таблицы и её ID.
- `table.delete(table_id)` удаляет таблицу. Новый объект в занятой
  позиции заменяет прежний независимо от выбранной панели. Изменения через ссылку на удалённый объект
  или `na` пропускаются.

Границы OpenPine — 10 000 выделенных ячеек на скрипт,
общий бюджет текста и подсказок и 1024 вызова `table.*` на бар. Поддерживаются обычные и
`var`-ссылки, текст и RGBA. [Размеры, выравнивание и шрифты ячеек](TABLE_CELL_LAYOUT.md)

[Оформление и перенос таблиц](TABLE_STYLE.md) описывает рамку, внутреннюю
сетку, смену позиции и обновление отдельных полей ячейки.
[Объединение ячеек](TABLE_MERGE.md) доступно в v5–v6.
В этих версиях таблицы поддерживают [вызов операций через объект](METHODS.md#методы-графических-объектов).

В результате и в окнах графика публикуется состояние на последнем
обработанном баре. Replay отдаёт подтверждённое состояние на текущем
шаге и отдельный предпросмотр открытого бара. Checkpoint сохраняет ID,
позиции, ячейки, оформление и принудительное размещение, в том числе для пустых таблиц.
[Внутренние сценарии](../conformance/tables/cases.json).

## Таблицы в стратегиях

В Pine v4–v6 итоговое состояние таблицы публикуется вместе с торговым
результатом. В replay стратегия с обычным режимом расчёта обновляет таблицу
на закрытии бара. При `calc_on_every_tick=true` предпросмотр содержит таблицу
текущего расчёта на открытом баре. Закрытие публикует подтверждённое состояние.
После восстановления отдельно сохраняются подтверждённые ячейки и предпросмотр.

```pine
//@version=6
strategy("Equity table", default_qty_type=strategy.fixed, initial_capital=1000)
if barstate.isconfirmed and bar_index == 0
    strategy.entry("L", strategy.long)
if barstate.isconfirmed and bar_index == 2
    strategy.close("L")
var table t = table.new(position.top_right, 1, 1)
if barstate.islast
    t.cell(0, 0, str.tostring(strategy.equity))
```

Для v4 используйте `table.cell(t, 0, 0, tostring(strategy.equity))`.
