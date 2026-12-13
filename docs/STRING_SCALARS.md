# Скалярные строки Pine v5 и v6

Профиль исторических баров связывает 85 строк закреплённого справочника с вызовами `str.contains`, `str.startswith`, `str.endswith`, `str.pos`, `str.length`, `str.lower`, `str.upper`, `str.substring`, `str.replace`, `str.replace_all`, `str.repeat`, `str.trim` и `str.tonumber`. Для позиционной и именованной формы проверяется выбор перегрузки и квалификатор результата, включая аргументы `input`. [Закреплённый справочник](../spec/lock.json) · [Матрица](PINE_FUNCTION_COVERAGE.md)

Обычные скалярные операции и входы `input.string` и `input.text_area` принимают до 40 960 кодовых точек Unicode. Индексы начинаются с нуля. Сочетания символов сравниваются без нормализации. Регистр преобразуется средствами Python 3.14.8. Общий бюджет 262 144 единиц сбрасывается на каждом баре и разделяется вложенными вызовами. Размер расширяющих операций проверяется перед выделением памяти под результат. [Строки в Pine](https://www.tradingview.com/pine-script-docs/concepts/strings/#introduction) · [Замороженный профиль целей запросов](SCALAR_TARGETS.md)

| Операция | OpenPine v5 | OpenPine v6 |
| --- | --- | --- |
| `str.pos` с искомым значением `na` | `na` | 0 |
| `str.substring` с началом `na` | `na` | Начало строки |
| `str.substring` с правой границей `na` | `na` | Конец строки |
| `str.substring` с правой границей больше длины | Диагностика `SCALAR_LIMIT` | Конец строки |
| `str.trim` | Крайние пробельные символы Unicode и управляющие коды C0/C1 | Крайние ASCII-пробелы и ASCII-символы табуляции и переноса |
| `str.tonumber` | Десятичный формат ASCII со знаком, точкой и необязательной экспонентой | Десятичные цифры ASCII, необязательный знак и одна точка |

`str.pos` возвращает `na`, когда совпадений нет. Правая граница `str.substring` исключается, её можно опустить. Отрицательные и инвертированные диапазоны диагностируются. [Поиск и извлечение](https://www.tradingview.com/pine-script-docs/concepts/strings/#locating-and-retrieving-substrings) · [Удаление пробелов](https://www.tradingview.com/pine-script-docs/concepts/strings/#trimming-whitespaces) · [Преобразование числа](https://www.tradingview.com/pine-script-docs/concepts/strings/#string-conversion)

17 перегрузок v5 проверены в [общей пачке](ALL_COLL.md). [Повторная проверка](../tests/test_batch_inputs.py) охватывает все 17 форм после чтения IR и фиксирует выбранные правила v5 на границах. В архиве для них отсутствуют сведения о поиске `na`, граничных индексах, точном наборе пробельных символов или экспоненциальной записи. Эталонные случаи основаны на закреплённом справочнике и вручную вычисленных ожиданиях. Сравнение с выполнением скриптов в TradingView входит в отдельный этап. [Корпус](../conformance/string-scalars/cases.json)
