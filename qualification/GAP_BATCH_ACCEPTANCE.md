# Приёмка 36 пробелов реализации Pine v1–v6

Локально проверены 2648 тестов в 303 модулях, включая все 2618 прежних тестов.
В установленном wheel дополнительно проверены сообщение закрытия с историей, max_bars_back стратегии, маржа и модификаторы тикера.

Коммит `37fb308305b2a07015e51e569590d122af701c2a` прошёл 57 заданий CI.
В прежнем wheel проверены 7230 контрактов вызова.
Все идентификаторы сохранились с прежним содержанием. В новой сборке
9616 контрактов. Проверены и отдельные эталоны ABI.

На обеих платформах использован Python 3.14.8 и один wheel с SHA-256
`3334e4678442246b3b4f1e8a6f1ce5660a32e6d62b09c4305d01025952f8a81d`. Аудит подтвердил происхождение и контрольные суммы
артефактов, состав тестов, установленные проверки и сценарии восстановления.
[GitHub Actions](https://github.com/s7cret/openpine/actions/runs/49276288091)

| Проверка | Windows | Ubuntu |
| --- | ---: | ---: |
| Пройденные модульные тесты | 2648 | 2647 |
| Пропуски | 0 | 1 |
| Сценарии conformance | 5742 | 5742 |

На Ubuntu пропущена проверка коротких путей Windows 8.3.
Сохранены идентификаторы всех 5742 прежних сценариев.
Четыре отклонённых программы теперь исполняются (две с историей в сообщении закрытия и две с пустой матрицей). В 24 сценариях сохранён целый тип результата запроса. Ещё в десяти программах отложенная заявка не исполняется при недостатке залога. Для 24 выходов проверено подтягивание стопа внутри свечи.
Исходные тексты сохранены. Для остальных сценариев наблюдения совпадают
с предыдущей приёмкой без учёта идентичности скомпилированного IR.
Сверены исходные тексты и ожидаемые значения каждого изменённого сценария.
Добавлено 0, изменено 62.
`alerts.json/v5-fill-aliased-history`, `alerts.json/v6-fill-message-history`, `contexts.1.json/v3-unsupported-expression`, `contexts.1.json/v4-unsupported-expression`, `contexts.1.json/v5-unsupported-expression`, `contexts.1.json/v6-unsupported-expression`, `matrices.json/v5-reject-dimension`, `matrices.json/v6-reject-dimension`, `pending-entries.json/v4-limit-short`, `pending-entries.json/v4-stop-gap`, `pending-entries.json/v4-stop-limit-long`, `pending-entries.json/v4-stop-limit-open`, `pending-entries.json/v4-stop-long`, `pending-entries.json/v6-limit-short`, `pending-entries.json/v6-stop-gap`, `pending-entries.json/v6-stop-limit-long`, `pending-entries.json/v6-stop-limit-open`, `pending-entries.json/v6-stop-long`, `request-environment.json/v3-capture`, `request-environment.json/v3-counter`, `request-environment.json/v3-history`, `request-environment.json/v3-time`, `request-environment.json/v4-capture`, `request-environment.json/v4-close-time`, `request-environment.json/v4-counter`, `request-environment.json/v4-history`, `request-environment.json/v4-time`, `request-environment.json/v5-capture`, `request-environment.json/v5-close-time`, `request-environment.json/v5-counter`, `request-environment.json/v5-history`, `request-environment.json/v5-time`, `request-environment.json/v6-capture`, `request-environment.json/v6-close-time`, `request-environment.json/v6-counter`, `request-environment.json/v6-history`, `request-environment.json/v6-time`, `synthetic-tickers.json/v6-lower-clock`, `trailing.json/v3-points-2-long`, `trailing.json/v3-points-2-short`, `trailing.json/v3-price-2-long`, `trailing.json/v3-price-2-short`, `trailing.json/v3-price-3-long`, `trailing.json/v3-price-3-short`, `trailing.json/v4-points-2-long`, `trailing.json/v4-points-2-short`, `trailing.json/v4-price-2-long`, `trailing.json/v4-price-2-short`, `trailing.json/v4-price-3-long`, `trailing.json/v4-price-3-short`, `trailing.json/v5-points-2-long`, `trailing.json/v5-points-2-short`, `trailing.json/v5-price-2-long`, `trailing.json/v5-price-2-short`, `trailing.json/v5-price-3-long`, `trailing.json/v5-price-3-short`, `trailing.json/v6-points-2-long`, `trailing.json/v6-points-2-short`, `trailing.json/v6-price-2-long`, `trailing.json/v6-price-2-short`, `trailing.json/v6-price-3-long`, `trailing.json/v6-price-3-short`

Для v5 и v6 проверены установка и загрузка сохранённой программы,
пауза и восстановление после двух баров, предварительные значения
и подтверждённый график при повторном проигрывании. Отдельная стратегия v6
читает footprint, хранит поток объёма в коллекциях и совершает сделку.
В стратегии с вычисляемым ограничением проверены две единицы в CLI
и три в HTTP после изменения настройки. В сценарии footprint результаты
HTTP после паузы и прямого запуска CLI из того же IR совпадают.

## Нагрузка на локальной машине

В [нагрузочном сценарии](../tools/gap_batch_soak.py) обработано
1000000 событий. После перезапуска координатора с новым воркером
сверены 800000 выходных точек с независимой формулой.
Пиковая резидентная память воркера по выборочным замерам составила
156.8 МиБ. Общее время 454.067 с.

## Покрытие

Из 36 строк 34 получили FULL, у 2 указаны причины PARTIAL.
В отдельном корпусе установленных примеров сохранены исходники и изменён только тип ожидаемого номера свечи для unsupported-v3…v6. Для numeric время ожидания корпуса увеличено с 1200 до 1800 секунд после запуска 49251084991.
Сравнение с исполнением TradingView в этот этап не входит.
[Матрица](../docs/PINE_FUNCTION_COVERAGE.md) · [Проверки](../docs/GAP_BATCH.md)
