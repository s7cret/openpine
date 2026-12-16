# Pine v1–v2. Проверка оставшихся исторических контрактов

Это срез проверки 23901124. Последующие решения по tickerid v1 и другим строкам приведены в [сверке 88 контрактов](HISTORICAL_88.md).

В срезе из 56 строк `PARTIAL` с историческим пробелом проверены 23 строки
v1 и 33 строки v2. Дополнительно проверена одна строка `MISSING` в v1.
Три синтетических тикера v1 с отдельными ограничениями данных и исполнения
в это число не входят. Для 14 строк v1 и двух строк v2 есть проверяемый
контракт и результаты исполнения в OpenPine. Остались 40 частичных форм
и один неподтверждённый вызов.

`FULL` здесь означает покрытие закреплённого контракта в исторической
модели OpenPine. Полнота относится к строке конкретной версии.
Исполнение в TradingView не проводилось. Исходные оценки Wiki сохранены в
[срезе проверки](../spec/reviews/pine-review-20261214.1/review.json).
[Тесты](../tests/test_remainder_history.py) исполняют программы после
экспорта и импорта. Границы моделирования описаны в
[правилах риска](RISK.md), [профиле уровней](VISUAL_BANDS.md)
и [профиле экстремумов](PIVOTS.md).

## Сверка архива

[Справочник 14 июня 2015 года](https://web.archive.org/web/20150614062410id_/https://www.tradingview.com/study-script-reference/)
подключал [клиент TradingView от 3 июня](https://web.archive.org/web/20150603013013id_/https://www.tradingview.com/static/js/tvscript.d1b97db1636a.js).
Проверен исходный ответ длиной 491716 байт с SHA-256
`0af755bdb1db4ff2c9c62486b0c860ec5ee54e22309f6c56935dbb65e82b7c0c`.
Регистрации прочитаны как текст. Внешний файл не входит в поставку.
[Хронология](https://www.tradingview.com/pine-script-docs/v4/release-notes/#september-2015)
датирует публичный выпуск стратегий сентябрём, а переход на v2 октябрём.
Регистрации стратегий ниже описывают июньскую форму. Они не устанавливают
тождество значений по умолчанию и логики брокера в сентябре.

Ссылки из [апрельского справочника 2016](https://web.archive.org/web/20160419080932id_/https://www.tradingview.com/study-script-reference/),
[второго апрельского снимка](https://web.archive.org/web/20160428153841id_/https://www.tradingview.com/study-script-reference/)
и [декабрьского снимка](https://web.archive.org/web/20161212101315id_/https://www.tradingview.com/study-script-reference/)
на файлы `study_script_reference` в этой проверке вернули HTTP 404.
Ни один из этих HTML-снимков не служит доказательством сигнатур v2.

## Что покрыто

| Pine | Функции | Проверенный контракт и граница вывода |
| --- | --- | --- |
| v1 | `bgcolor`, `fill` | В июньских регистрациях цвет по умолчанию равен `#000080`, прозрачность 90. У `fill` для двух графиков заголовок `Plots Background`, для двух горизонталей `Hlines Background`. Проверены пропуск цвета, передача именованных аргументов и обе пары ссылок. |
| v1 | `crossover`, `crossunder` | В `builtinFunsData` общая с `cross` сигнатура двух рядов. Проверены оба направления на данных с равенством. Строгость сравнения на текущем отсчёте и нестрогость на предыдущем относятся к вычислительному профилю OpenPine. Архив доказывает наличие формы и число аргументов. |
| v1 | `strategy.cancel`, `strategy.close`, `strategy.cancel_all`, `strategy.close_all` | Первые две команды принимают ID, последние две действуют на все заявки или позиции. Последний параметр `condition` по умолчанию 1. Проверены числовая и логическая формы, пропуск, позиционная передача и вызов по имени. Совместимое написание `when` занимает тот же параметр, повтор запрещён. |
| v1 | `strategy.risk.allow_entry_in`, `strategy.risk.max_position_size` | Архивные аргументы `value` типа String и `contracts` типа Integer. Проверены ограничение количества и закрытие без разворота. |
| v1 | `strategy.risk.max_drawdown`, `strategy.risk.max_intraday_loss`, `strategy.risk.max_cons_loss_days`, `strategy.risk.max_intraday_filled_orders` | Для первых двух правил архив указывает число и тип порога, для остальных целочисленный счётчик. Проверена причина остановки в журнале. Опции профиля сверх архива, включая сообщение, не считаются свидетельством их исторической доступности. |
| v2 | `strategy.risk.allow_entry_in`, `strategy.risk.max_intraday_filled_orders` | В [разделе Risk management](https://www.tradingview.com/pine-script-docs/v3/essential/strategies/#risk-management) есть два примера с директивой v2. Проверены закрытие при противоположном входе и остановка после двух исполнений при лимитах 5 и 2 в обоих порядках. |

В v2 несколько допустимых целочисленных литералов
`max_intraday_filled_orders` без сообщений компилируются в одно правило с
наименьшим порогом. Сохраняется место вызова выбранного правила.
Недопустимый лимит не исчезает при объединении. Остальные повторы и
дубли в импортированном IR по-прежнему проверяет исходный профиль.

## Что остаётся PARTIAL

| Pine | Функции | Пробел |
| --- | --- | --- |
| v1–v2 | `plot` | В июне `offset` и `dataoffset` зарегистрированы раздельно. Влияние второго на вывод не установлено. |
| v1–v2 | `plotbar`, `plotcandle` | [Дата появления](https://www.tradingview.com/pine-script-docs/v4/release-notes/#june-2015) и [пример OHLC](https://www.tradingview.com/pine-script-docs/v3/annotations/custom-ohlc-bars-and-candles/) не устанавливают все ранние параметры оформления. |
| v1–v2 | `pivothigh`, `pivotlow` | Короткая форма v1 теперь допускает целочисленные ряды и значения по умолчанию 2 слева и 1 справа. Июньский тип Series не описывает обработку дробных плеч. Явный источник есть в [более позднем справочнике](https://www.tradingview.com/pine-script-reference/v3/#fun_pivothigh). Для v2 нет прямой регистрации. |
| v1–v2 | `strategy` | В июньском заголовке `pyramiding=1`, `initial_capital=100000`. Применимость к выпуску и сочетания разных настроек не подтверждены. [Примеры v2](https://www.tradingview.com/pine-script-docs/v3/essential/strategies/) показывают только часть настроек. |
| v1–v2 | `strategy.entry`, `strategy.order`, `strategy.exit` | В v1 добавлены архивные позиции, `condition` и `comment`. Остаются ограничения порядка исполнения stop-limit, пустого `from_entry` и пересчёта трейлинга. В v2 добавлено позиционное количество для [частичного выхода](https://www.tradingview.com/pine-script-docs/v3/essential/strategies/). Примеры не устанавливают все значения по умолчанию. |
| v2 | `bgcolor`, `fill`, `crossover`, `crossunder` | Перенос июньских регистраций на v2 остаётся гипотезой. Значение цвета в v2 сохранено. |
| v2 | `strategy.cancel`, `strategy.close`, `strategy.cancel_all`, `strategy.close_all` | В [примерах v2](https://www.tradingview.com/pine-script-docs/v3/essential/strategies/) имя `when` у входа и заявки не подтверждает сигнатуры этих четырёх команд. |
| v2 | `strategy.risk.max_position_size`, `strategy.risk.max_drawdown`, `strategy.risk.max_cons_loss_days`, `strategy.risk.max_intraday_loss` | Между июньским клиентом и [справочником v3](https://www.tradingview.com/pine-script-reference/v3/#fun_strategy.risk.max_drawdown) нет подтверждённого описания этих форм v2. |
| v2 | `alertcondition`, `color`, `timestamp`, `tickerid` | [Условие и сообщение](https://www.tradingview.com/pine-script-docs/v3/annotations/alert-conditions/), [прозрачность](https://www.tradingview.com/pine-script-docs/v3/language/literals/), [пять чисел времени](https://www.tradingview.com/pine-script-docs/v3/appendix/pine-compilation-errors/) и [два аргумента тикера](https://www.tradingview.com/pine-script-docs/v3/appendix/howtos/) подтверждены примерами. Полные типы, значения по умолчанию и дополнительные формы из них не следуют. |
| v2 | `kagi`, `linebreak`, `pointfigure`, `renko` | [Вторичный список v2](https://raw.githubusercontent.com/be-thomas/OpenPineScript/d87c38bf10873dabc39c2df8a1023f1b9c65c2cc/spec/v2/v2.md) и соседние версии не устанавливают все параметры и их порядок в v2. |
| v2 | `mfi`, `wpr` | Включение в этот список противоречит [датировке TradingView мартом 2020 года](https://www.tradingview.com/pine-script-docs/v4/release-notes/#march-2020). |

## Почему вызов tickerid в v1 остаётся MISSING

В июньском клиенте `registerVariable` регистрирует строку `tickerid`.
Регистрации функции не найдено. [Real OHLC](https://www.tradingview.com/pine-script-docs/v3/appendix/howtos/)
содержит директиву v2. Допуск вызова в v1 не добавлен.

## Совместимость

Новые формы v1 используют отдельные идентификаторы `.optional-color.june-2015`
и `.june-2015.implicit`. Сохранены предыдущие идентификаторы и их
проверки. Старый IR с цветом `#2196F3` сохраняет старый результат.
Для заголовков двух видов заливки обновлены ожидания
[visual-bands](../conformance/visual-bands/cases.json) и
[legacy-core](../conformance/legacy-core/cases.json).
Комментарии заявок используют существующее расширение `+trade-comments`
и адаптер истории сделок. Изменений формата checkpoint нет.
