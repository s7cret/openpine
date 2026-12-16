# Архитектурные решения OpenPine

| ADR | Решение | Статус | Дата записи |
| --- | --- | --- | --- |
| [0001](0001-project-scoped-codex-skills.md) | Четыре локальных навыка Codex вместо полной установки фреймворков | accepted | 2026-11-01 |
| [0002](0002-maps-on-shared-reference-heap.md) | Maps v5/v6 в общем reference heap | accepted | 2026-11-01 |
| [0003](0003-matrices-on-shared-reference-heap.md) | Матрицы v5/v6, форма, обход и общий heap | accepted | 2026-11-02 |
| [0004](0004-reference-fields-and-cyclic-heap.md) | Ссылочные поля UDT, циклы, GC и intrabar baseline | accepted | 2026-11-02 |
| [0005](0005-ephemeral-product-results.md) | Смешанные результаты, временные tuple и прежние codecs состояния | accepted | 2026-11-02 |
| [0006](0006-color-values-and-plot-presentation.md) | Типизированные цвета, представление plot и совместимость числовых рядов | accepted | 2026-11-03 |
| [0007](0007-declarative-visual-reference-graph.md) | Декларативный граф plot/hline/fill и цветовые настройки | accepted | 2026-11-03 |
| [0008](0008-source-aligned-visual-signals.md) | Сигнальные слои, два цвета и смещения через range halo | accepted | 2026-11-03 |
| [0009](0009-durable-labels.md) | Идентичность меток, rollback, снимок и журнал событий | accepted | 2026-11-03 |
| [0010](0010-shared-drawing-lifecycle.md) | Общий жизненный цикл линий и меток с отдельными форматами | accepted | 2026-11-03 |
| [0011](0011-line-projection.md) | Видимый диапазон линии и независимое вычисление цены | accepted | 2026-11-04 |
| [0012](0012-box-rendering.md) | Хранение углов и обрезка рамки ценовой зоны | accepted | 2026-11-04 |
| [0013](0013-current-pane-table-state.md) | Текущее состояние таблиц в панели и отдельный предпросмотр | accepted | 2026-11-04 |
| [0014](0014-linefill-boundary-ownership.md) | Заливка принадлежит паре линий | accepted | 2026-11-04 |
| [0015](0015-drawing-time-projection.md) | Хранение времени и единая ось рисунков | accepted | 2026-11-04 |
| [0016](0016-chart-point-reference.md) | Ссылки точек и снимки координат рисунков | accepted | 2026-11-05 |
| [0017](0017-polyline-vertex-snapshots.md) | Снимки вершин ломаных и лимиты | accepted | 2026-11-05 |
| [0018](0018-drawing-coordinate-mode-changes.md) | Атомарная смена режима X существующего рисунка | accepted | 2026-11-05 |
| [0019](0019-line-stroke-record.md) | Оформление и геометрия в общей записи линии | accepted | 2026-11-05 |
| [0020](0020-box-border-extension.md) | Геометрия бокса и продление рамки в окне | accepted | 2026-11-05 |
| [0021](0021-label-appearance-record.md) | Оформление и совместимость записей ценовых меток | accepted | 2026-11-06 |
| [0022](0022-label-bar-anchors.md) | Привязка меток к свечам окна | accepted | 2026-11-06 |
| [0023](0023-label-text-and-hover.md) | Настройки текста и область наведения метки | accepted | 2026-11-06 |
| [0024](0024-box-text-layout.md) | Текст, геометрия и окно бокса | accepted | 2026-11-06 |
| [0025](0025-drawing-pane-override.md) | Панель объекта и сохранение флага | accepted | 2026-11-07 |
| [0026](0026-linefill-pane-routing.md) | Панель заливки между двумя линиями | accepted | 2026-11-07 |
| [0027](0027-visual-output-panes.md) | Панели рядов и заливок между ними | accepted | 2026-11-07 |
| [0028](0028-visual-ohlc-layers.md) | Контракт и хранение вычисленных OHLC-слоёв | accepted | 2026-11-07 |
| [0029](0029-signal-arrow-window.md) | Высота стрелок и окно сигнальных меток | accepted | 2026-11-07 |
| [0030](0030-visual-output-windows.md) | Окно отображения и координаты заливки | accepted | 2026-11-08 |
| [0031](0031-plot-appearance.md) | Архивные сигнатуры plot и опорная линия | accepted | 2026-11-08 |
| [0032](0032-gradient-fill.md) | Градиентная заливка и её маска | accepted | 2026-11-08 |
| [0033](0033-visual-display.md) | Видимость ряда и доступность его значений | accepted | 2026-11-08 |
| [0034](0034-plot-destinations.md) | Места вывода числового plot и привязка числа к свече | accepted | 2026-11-09 |
| [0035](0035-plot-family-display.md) | Места вывода меток и OHLC | accepted | 2026-11-09 |
| [0036](0036-number-format.md) | Формат графика как метаданные результата | accepted | 2026-11-09 |
| [0037](0037-chart-scale.md) | Панель и шкала как отдельные свойства вывода | accepted | 2026-11-09 |
| [0038](0038-visual-order.md) | Порядок рисования и положение относительно рынка | accepted | 2026-11-09 |
| [0039](0039-drawing-limits.md) | Ёмкость графических объектов из декларации | accepted | 2026-11-09 |
| [0040](0040-drawing-inventory.md) | Снимки живых графических объектов | accepted | 2026-11-10 |
| [0041](0041-drawing-property-access.md) | Доступ к полям и отсутствие графического объекта | accepted | 2026-11-10 |
| [0042](0042-table-style-and-relocation.md) | Оформление и перенос таблиц | accepted | 2026-11-10 |
| [0043](0043-table-cell-layout.md) | Размеры и типографика ячеек таблиц | accepted | 2026-11-10 |
| [0044](0044-table-merge.md) | Диапазоны объединённых ячеек | accepted | 2026-11-10 |
| [0045](0045-strategy-drawing-checkpoints.md) | Checkpoint торгового журнала и журнала рисунков | accepted | 2026-11-11 |
| [0046](0046-drawing-array-storage.md) | Хранение массивов ID рисунков | accepted | 2026-11-11 |
| [0047](0047-replay-alert-journal.md) | Журнал оповещений наблюдаемого replay | accepted | 2026-11-11 |
| [0048](0048-strategy-fill-alerts.md) | Оповещения при исполнении заявок стратегии | accepted | 2026-11-11 |
| [0049](0049-protective-fill-alerts.md) | Оповещения защитных заявок и версия профиля replay | accepted | 2026-11-12 |
| [0050](0050-fill-alert-bindings.md) | Значения переменных в сообщении об исполнении | accepted | 2026-11-12 |
| [0051](0051-alertcondition-templates.md) | Подстановка значений в `alertcondition()` при replay | accepted | 2026-11-12 |
| [0052](0052-live-alert-journal.md) | Исторический прогрев и журнал оповещений в live | accepted | 2026-11-12 |
| [0053](0053-window-indicators.md) | Окна SWMA, стохастика и линейной регрессии | accepted | 2026-11-13 |
| [0054](0054-channel-indicators.md) | Сигнатуры и прогрев каналов волатильности | accepted | 2026-11-13 |
| [0055](0055-trend-indicators.md) | Прогрев и состояние трендовых индикаторов | accepted | 2026-11-13 |
| [0056](0056-momentum.md) | Окна отклонения и прогрев осцилляторов | accepted | 2026-11-13 |
| [0057](0057-volume-indicators.md) | Объёмные накопители и якоря VWAP | accepted | 2026-11-13 |
| [0058](0058-window-statistics.md) | Границы рангов и хранение окна | accepted | 2026-11-13 |
| [0059](0059-pivots.md) | Подтверждение экстремумов и границы окна | accepted | 2026-11-14 |
| [0060](0060-pivot-levels.md) | Календарные якоря и владение уровнями | accepted | 2026-11-14 |
| [0061](0061-correlation.md) | Согласованные пары и окна корреляции | accepted | 2026-11-14 |
| [0062](0062-weighted-indicators.md) | Окна ALMA, HMA и COG | accepted | 2026-11-14 |
| [0063](0063-extrema.md) | Окно размаха и накопительные экстремумы | accepted | 2026-11-15 |
| [0064](0064-change-valuewhen.md) | Цвет события и сигнатуры change | accepted | 2026-11-15 |
| [0065](0065-numeric-aggregates.md) | Среднее и совместимость числовых экстремумов | accepted | 2026-11-15 |
| [0066](0066-trigonometry.md) | Именованные аргументы и числовые границы тригонометрии | accepted | 2026-11-15 |
| [0067](0067-tick-price.md) | Контекст и точность шага инструмента | accepted | 2026-11-15 |
| [0068](0068-time-format.md) | Закрепление базы часовых поясов | accepted | 2026-11-16 |
| [0069](0069-trading-sessions.md) | Границы пользовательской торговой сессии | accepted | 2026-11-16 |
| [0070](0070-higher-timeframes.md) | Календарные интервалы и представление периода в Pine v6 | accepted | 2026-11-16 |
| [0071](0071-time-offsets.md) | Наблюдаемая история для смещений времени | accepted | 2026-11-16 |
| [0072](0072-calendar-zones.md) | Нумерация недель и преобразование локального времени | accepted | 2026-11-17 |
| [0073](0073-chart-clock.md) | Закрепление границы графика | accepted | 2026-11-17 |
| [0074](0074-session-flags.md) | Границы торговой сессии в UTC 24×7 | accepted | 2026-11-17 |
| [0075](0075-execution-time.md) | Время исполнения в Pine-программе | accepted | 2026-11-17 |
| [0076](0076-visible-range.md) | Закрепление видимого диапазона графика | accepted | 2026-11-17 |
| [0077](0077-heikin-ashi.md) | Heikin Ashi в историческом запросе | accepted | 2026-11-18 |
| [0078](0078-market-tickers.md) | Идентификаторы рынка и состояние HA | accepted | 2026-11-18 |
| [0079](0079-corporate-actions.md) | Корпоративные события и граница доступности | accepted | 2026-11-18 |
| [0080](0080-earnings.md) | Время публикации EPS | accepted | 2026-11-18 |
| [0081](0081-daily-fx.md) | Дневной курс при публикации отчёта | accepted | 2026-11-19 |

Новые записи ведутся по [навыку openpine-adr](../../.agents/skills/openpine-adr/SKILL.md).
Старые обоснования сохраняются; заменяющая запись связывается с предыдущей.

[0082. Две даты видимости финансового отчёта](0082-financial-periods.md)

[0083. Отсутствующие ссылки на массивы security_lower_tf](0083-lower-missing-arrays.md)

[0084. Момент пересчёта запросов в другую валюту](0084-security-currency.md)

[0085. Наследование рынка во вложенном запросе](0085-nested-request-clock.md)

[0086. Исходные и скорректированные исторические цены](0086-candle-price-profiles.md)
[0087. Публикация подтверждённых синтетических наблюдений](0087-confirmed-synthetic-candles.md)
[0088. Volume Footprint по закреплённым младшим свечам](0088-confirmed-volume-footprint.md)
[0089. Закреплённые зависимости Pine](0089-frozen-pine-dependencies.md)
[0090. Перегрузки скалярной математики v5 и v6](0090-modern-scalar-math.md)
[0091. Длина и границы скалярных строк v5 и v6](0091-modern-scalar-strings.md)
[0092. Результаты агрегатов массивов v5 и v6](0092-reviewed-array-statistics.md)

[0093. Независимые окна VWMA в Pine v5 и v6](0093-ta-vwma-sample-windows.md)

[0094. Границы RGB и прозрачности в Pine v6](0094-color-saturation.md)

[0095. Ссылочные элементы матриц и архивные перегрузки](0095-matrix-reference-slots-and-archived-overloads.md)

[0096. Арность, ссылки и срезы в ядре массивов](0096-array-core-contracts.md)

[0097. Правила координат и границы графических контрактов](0097-drawing-core-contracts.md)

[0098. Границы периода, локальное время и дробные плечи](0098-pine-calendar-and-legs.md)

Уточняет решения 0059, 0060, 0069, 0070, 0071 и 0072.

[0099. Независимая проверка источников Pine Wiki](0099-independent-wiki-review.md)

[0100. Допуск аргументов и точность рыночных данных](0100-optional-arguments-and-market-evidence.md)

- [0101. Управление историей и качеством данных](0101-market-operations.md)

[0102. Архивные контракты и совместимость Pine v1–v2](0102-historical-admission.md)

[0103. Публичный контракт и внутренние параметры](0103-contract-boundaries.md)

[0104. Дробные результаты для целых матриц](0104-matrix-results.md)

[0105. Область применения наблюдений Desktop](0105-desktop-scope.md)
