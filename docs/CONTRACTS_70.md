# Сверка 37 контрактов и аудит 33 внешних вопросов

Исходный набор — [результат e8946a5e](../qualification/historical-88-e8946a5e.md). В [матрице](PINE_FUNCTION_COVERAGE.md) ссылкой «Контракт» отмечены все 70 исходных строк.
[Проверка состава](../tools/contract_review.py) учитывает версию, имя, перегрузку и прежнюю причину. [Решение по источникам](adr/0102-contract-boundaries.md).

| Область | Проверено | Добавлено FULL | PARTIAL |
|---|---:|---:|---:|
| [Стратегии v1–v2](CONTRACTS_STRATEGY.md) | 10 | 2 | 8 |
| [Типизация и матрицы v5–v6](CONTRACTS_MATH.md) | 12 | 2 | 10 |
| [Графики и индикаторы v1–v2](CONTRACTS_HISTORY.md) | 8 | 2 | 6 |
| [Конструкторы v2](CONTRACTS_CHARTS.md) | 3 | 0 | 3 |
| [Зависимость от ленты](CONTRACTS_CHARTS.md) | 4 | 0 | 4 |
| Внешняя проверка из предыдущего выпуска | 33 | 0 | 33 |
| **Всего** | **70** | **6** | **64** |

## Аудит всех 33 исходных строк TV_VERIFICATION

| Вопрос | Версии и перегрузки | Строк | Проверка и предел вывода |
|---|---|---:|---|
| strategy.entry, strategy.order | v1, v3–v6 | 10 | [v1](../tests/test_historical_strategies.py) и [v3–v6](../tests/test_remainder_strategy.py) различают активацию на открытии и внутри бара. [Руководство](https://www.tradingview.com/pine-script-docs/concepts/strategies/#stop-and-stop-limit-orders) задаёт порядок stop перед limit. Пример не устанавливает момент, с которого после срабатывания stop лимит доступен внутри одной и той же OHLC-свечи во всех этих версиях. |
| kagi | v1, v3–v5, v6 №0–3 | 8 | [Контроль](../tests/test_contracts_charts.py) разделяет проекцию и готовый сегмент при точном пороге. Описание разворота не задаёт время появления старого сегмента в security. |
| pointfigure | v1, v3–v5, v6 №0–1 | 6 | [Тесты](../tests/test_remainder_data.py) проверяют приоритет продолжения HL и разрыв через границу. [Классическая модель](REMAINDER_DATA.md) не определяет приоритет конкретного движка при достижении обоих порогов за бар. |
| renko | v1, v3–v4 | 3 | [Начальная сетка](../tests/test_remainder_data.py) и [разрыв при прогреве ATR](../tests/test_contracts_charts.py) проверены раздельно. Округление старого движка на половине шага остаётся неизвестным. |
| matrix.is_stochastic | v5–v6 №0 | 2 | [Несимметричная матрица и транспонированная](../tests/test_historical_boundaries.py) выявляют выбор оси, добавка порядка 10⁻¹⁴ проверяет точность суммы. Описание не задаёт допуск. |
| matrix.eigenvalues, matrix.eigenvectors | v5–v6 №0 | 4 | [Комплексная пара](../tests/test_remainder_matrix.py) и [проверка базиса](../tests/test_historical_boundaries.py) не устанавливают диагностику внешней реализации для комплексного спектра или дефектного базиса. |

Все 33 остаются PARTIAL. Ещё три конструктора v2 перешли из SPEC_GAP в TV_VERIFICATION после восстановления аргументов.
Итог по причинам — SPEC_GAP 20, SPEC_CONFLICT 4, DATA_DEPENDENCY 4, TV_VERIFICATION 36.
Всего 1 982 FULL и 64 PARTIAL из 2 046. Отдельные переменные после таблиц функций в знаменатель не входят.

Изменились ожидания только для v1-plot-offset-version и v2-plot-offset-version в [visual-bands](../conformance/visual-bands/cases.json).
Исходники и ID прежние, ожидаемый отказ SIGNAL_WINDOW_VERSION заменён исполнением с offset=1. Значения ряда сохраняются, сдвиг задаётся в представлении.
