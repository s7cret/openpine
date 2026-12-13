# Проверка 630 оставшихся PARTIAL в Pine v1–v6

Исходный срез взят из [матрицы на 9a63efca](https://github.com/s7cret/openpine/blob/9a63efca/docs/PINE_FUNCTION_COVERAGE.md).
[Инвентарь](../tools/all_batch.py) привязывает каждую строку к версии, имени и номеру перегрузки.
[Тест состава](../tests/test_all_batch.py) сравнивает хеш отсортированного списка с исходной выборкой.
Отдельно проверяются принадлежность к ранее покрытым исполнительным наборам, сериализация IR и результат программы.

| Область | Проверено | Переведено в FULL | Осталось PARTIAL |
| --- | ---: | ---: | ---: |
| [Математика и TA](ALL_NUM.md) | 216 | 151 | 65 |
| [Массивы и матрицы](ALL_COLL.md) | 100 | 82 | 18 |
| [Строки и оповещения](ALL_COLL.md) | 37 | 23 | 14 |
| [Визуальные операции и настройки](ALL_UI.md) | 87 | 55 | 32 |
| [Время и календарь](ALL_UI.md) | 57 | 36 | 21 |
| [Рынки и запросы](ALL_TRADING.md) | 80 | 27 | 53 |
| [Стратегии](ALL_TRADING.md) | 53 | 2 | 51 |
| **Итого** | **630** | **376** | **254** |

Итог для 2 046 строк закреплённой спецификации — 1 791 FULL, 254 PARTIAL, 1 MISSING.
Для tickerid v1 по-прежнему отсутствует подтверждённая форма. Список прежних FULL сохранён.
[Текущая матрица](PINE_FUNCTION_COVERAGE.md) содержит причину для каждой незавершённой строки.
Результаты относятся к закреплённой спецификации и проверенным программам OpenPine.
Прямое сравнение с TradingView в этот этап не входит.

## Как повторить

В Python 3.14.8 из корня проекта доступны следующие команды.

```powershell
python -m tools.semantic_matrix --check
python -m unittest tests.test_all_batch tests.test_all_num tests.test_all_coll tests.test_all_ui tests.test_all_data tests.test_all_trading
python -m unittest tests.test_trading_strategy tests.test_trading_data tests.test_batch_calendar tests.test_semantic_matrix
python -m tools.all_batch_soak --directory ../all-batch-growth
```

[Нагрузочный сценарий](../tools/all_batch_soak.py) сопоставляет четыре ряда с независимыми формулами на 200 000 старших и 800 000 младших свечей. Он включает нормализацию тикера, поиск в массиве, матрицу, перенос позиции через перезапуск и закрытие на следующем открытии.
