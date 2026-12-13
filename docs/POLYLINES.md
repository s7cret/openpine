# Ломаные и полигоны Pine v5–v6

Индикатор или стратегия строит `polyline` из `array<chart.point>`. В этом профиле
поддерживаются прямые сегменты, замыкание контура, цвет линии и
заливка. В v1–v4 тип и вызовы `polyline` выдают `POLYLINE_VERSION`.
[Справка Pine](https://www.tradingview.com/pine-script-docs/v5/concepts/lines-and-boxes/#polylines)

```pine
//@version=6
indicator("Point path", overlay=true)
var array<chart.point> vertices = array.new<chart.point>()
var polyline path = na
if bar_index < 3
    array.push(vertices, chart.point.now())
if bar_index == 2
    path := polyline.new(vertices, closed=true, xloc=xloc.bar_time,
                         line_color=#336699, fill_color=#33669940)
```

Массив сохраняет ссылки. `array.get` возвращает ту же точку, поэтому
запись в `price` видна через алиас. Доступны `array.new<chart.point>`,
`array.from`, `array.push`, `array.get`, `array.set`, `array.clear`,
`array.size` и `na`.

`polyline.new` копирует координаты по порядку массива. `xloc` выбирает
`index` или `time`, по умолчанию `index`. Режим можно вычислять на каждом баре. Значение `closed=true`
соединяет последнюю вершину с первой. `line_color=na` скрывает обводку.
Заливка применяется к замкнутому контуру. Для смены формы скрипт
вызывает `polyline.delete` и создаёт новый рисунок.

Параметры `line_style` и `line_width` идут после `fill_color`.
Доступны solid, dotted, dashed, arrow_left, arrow_right и arrow_both
из пространства `line.style_*`. Ширина от 1 до 64, по умолчанию 1.
На открытом контуре стрелки ставятся у первой или последней вершины.
На замкнутом контуре стрелочные стили дают сплошную обводку.

Последний параметр `force_overlay=true` переносит обводку и заливку
на ценовую панель. Пропущенный флаг и `false` наследуют `overlay` скрипта.
[Размещение рисунков](DRAWING_OVERLAY.md)

В OpenPine открытый контур принимает от 2 до 10 000 вершин, замкнутый
от 3 до 10 000. `curved` допускает `series bool`. Для каждой точки нужны выбранный X и конечная цена.
По умолчанию допускается 50 рисунков. Одновременно допустимы 20 000 вершин. Суммарное
число вершин созданных контуров ограничено 20 000 за бар.
При заполнении счётчика рисунков вытесняется самый старый.
[Лимиты](DRAWING_LIMITS.md) · [Перебор через `polyline.all`](DRAWING_OBJECTS.md)

Результат и журнал содержат исходные вершины. Для времени
API окна добавляет `chart_vertices` на общей оси свечей. График
обрезает обводку и заливку по видимой области и использует
видимые цены при вычислении масштаба.
[Проекция времени](DRAWING_XLOC.md)

Checkpoint хранит исходный массив в общем heap и снимки контуров
в состоянии рисунков. Журналы jobs и replay доступны через
`polyline_events` с размером страницы до 100 событий.

Стратегия v5–v6 может хранить контуры вместе с зонами, линиями, заливками,
метками, таблицей и торговым журналом. При `calc_on_every_tick` вытеснение
объекта по `max_polylines_count` сначала отражается в предпросмотре, а в
подтверждённом снимке и журнале появляется после закрытия бара.
[Пример стратегии](../conformance/polylines/v6-strategy-region.pine)
Предпросмотр открытого бара публикует отдельную геометрию.
Сверка исполнения с TradingView проводится отдельно.
[Профиль](../spec/polylines-profile.json) · [Conformance](../conformance/polylines/cases.json)
