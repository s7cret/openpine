# Приёмка 495 перегрузок стратегий, коллекций, графики, настроек, строк, чисел и календаря Pine v1–v6

[Первая попытка](https://github.com/s7cret/openpine/actions/runs/49047815137)
обнаружила прежнее ожидание отказа для очистки таблицы в UDF.
В обеих формах вызова проверяется очистка одной ячейки с сохранением соседней.

Коммит `30d96e004739ddc8d0ec457e0d239a7a48facd76` прошёл 57 заданий CI.
В прежнем wheel проверены 3682 контрактов вызова.
Все идентификаторы сохранились с прежним содержанием. В новой сборке
4509 контрактов. Проверены и отдельные эталоны ABI.

На обеих платформах использован Python 3.14.8 и один wheel с SHA-256
`2f0fedef8ffc5a85c6a923607e45b761a1d399ca07425e172fd0154ccc3464f1`. Аудит подтвердил происхождение и контрольные суммы
артефактов, состав тестов, установленные проверки и сценарии восстановления.
[GitHub Actions](https://github.com/s7cret/openpine/actions/runs/49061729475)

| Проверка | Windows | Ubuntu |
| --- | ---: | ---: |
| Пройденные модульные тесты | 2516 | 2515 |
| Пропуски | 0 | 1 |
| Сценарии conformance | 5742 | 5742 |

На Ubuntu пропущена проверка коротких путей Windows 8.3.
Сохранены идентификаторы всех 5742 прежних сценариев.
У 47 программ прежний отказ сменился успешным исполнением.
Из них 19 относятся к графике, 17 к календарю и численным операциям,
две к матрицам, четыре к риску, пять к шаблонам и форматированию времени.
Исходные тексты сохранены. Для остальных сценариев наблюдения совпадают
с предыдущей приёмкой без учёта идентичности скомпилированного IR.
Идентификаторы прежних отрицательных проверок оставлены для сопоставления.
Добавлено 0, изменено 47.
`box-borders.json/v4-bad-width`, `box-borders.json/v5-bad-width`, `box-borders.json/v6-bad-width`, `calendar-zones.json/v6-fold`, `calendar-zones.json/v6-gap`, `calendar-zones.json/v6-invalid-date`, `environment.json/v5-invalid-date`, `environment.json/v6-invalid-date`, `higher-timeframes.json/v6-day-not-divisible`, `higher-timeframes.json/v6-htf-session`, `higher-timeframes.json/v6-htf-zone`, `higher-timeframes.json/v6-lower`, `higher-timeframes.json/v6-multiday`, `higher-timeframes.json/v6-not-divisible`, `line-styles.json/v4-bad-width`, `line-styles.json/v5-bad-width`, `line-styles.json/v6-bad-width`, `matrices.json/v5-reject-drawing-function`, `matrices.json/v6-reject-drawing-function`, `pivot-levels.json/v5-invalid-period`, `pivot-levels.json/v6-invalid-period`, `pivots.json/v5-fractional-leg`, `pivots.json/v6-fractional-leg`, `polylines.json/v5-curved`, `polylines.json/v5-styled-width-range`, `polylines.json/v6-curved`, `polylines.json/v6-styled-width-range`, `risk.json/v3-reject-input`, `risk.json/v4-reject-input`, `risk.json/v5-reject-input`, `risk.json/v6-reject-input`, `string-format.json/v4-date-modifier`, `string-format.json/v5-date-modifier`, `string-format.json/v6-date-modifier`, `tables.json/v6-cell-layout-width`, `tables.json/v6-style-width`, `time-format.json/v5-unsupported-token`, `time-format.json/v6-unsupported-token`, `time-offsets.json/v6-forecast-session`, `time-offsets.json/v6-forecast-zone`, `visual-bands.json/v5-plot-offset-series`, `visual-bands.json/v6-offset-limit`, `visual-signals.json/v3-bad-offset`, `visual-signals.json/v4-bad-offset`, `visual-signals.json/v5-bad-offset`, `visual-signals.json/v5-dynamic-offset`, `visual-signals.json/v6-bad-offset`

Для v5 и v6 проверены установка и загрузка сохранённой программы,
пауза и восстановление после двух баров, предварительные значения
и подтверждённый график при повторном проигрывании. Отдельная стратегия v6
читает footprint, хранит поток объёма в коллекциях и совершает сделку.
В стратегии с вычисляемым ограничением проверены две единицы в CLI
и три в HTTP после изменения настройки. В сценарии footprint результаты
HTTP после паузы и прямого запуска CLI из того же IR совпадают.

## Нагрузка на локальной машине

В [нагрузочном сценарии](../tools/depth_batch_soak.py) обработано
1000000 событий. После перезапуска координатора с новым воркером
сверены 800000 выходных точек с независимой формулой.
Пиковая резидентная память воркера по выборочным замерам составила
156.6 МиБ. Общее время 409.006 с.

## Покрытие

Из 495 строк 199 получили FULL, у 296 указаны причины PARTIAL.
Сравнение с исполнением TradingView в этот этап не входит.
[Матрица](../docs/PINE_FUNCTION_COVERAGE.md) · [Проверки](../docs/DEPTH_BATCH.md)
