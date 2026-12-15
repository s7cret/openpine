# Локальные библиотеки, Pine Seeds и Quandl

## Библиотеки Pine v5 и v6

Потребитель объявляет `import owner/name/version as alias` и вызывает `alias.function(...)`. Без `as` используется имя библиотеки. Модуль объявляет `library("name")` и экспортирует функции с явными типами параметров. Доступны приватные функции, вложенные импорты, диагностика циклов и отдельное состояние каждого вызова. Весь граф использует одну версию Pine. Доступны `export type`, `alias.Type.new(...)` и экспорт методов для собственного публичного типа. Вызов возможен как `value.method()` или `alias.method(value)`. См. [проверки импорта](FINISH_UI.md). [Расширение профиля](GAP_RANDOM.md) поддерживает экспорт enum, методов встроенных типов, констант v6 и запросы в функциях библиотеки при включённом `dynamic_requests`. [Документация Pine Libraries](https://www.tradingview.com/pine-script-docs/concepts/libraries/)

Пакет `openpine.library-bundle.1` содержит записи `path`, `source` и `sha256`. Хеш вычисляется по исходным байтам UTF-8. Профиль поддерживает до 16 библиотек, до восьми уровней и до 64 КиБ исходников вместе с потребителем. Сохранённый IR содержит связанные тела и хеши использованных библиотек.

```powershell
openpine compile --source conformance/library-archives/archive-v6.pine --libraries conformance/library-archives/libraries-v6.json --output archive.ir.json
openpine job --artifact archive.ir.json --bars conformance/library-archives/chart.json --contexts conformance/library-archives/contexts.json --state-dir archive-job
```

Для HTTP передайте тот же пакет в поле `libraries` запроса `POST /api/compile`. Возвращённый `input_ref` используется при запуске воркера. Список нужных снимков выводит `openpine requirements --artifact archive.ir.json` или `POST /api/launches/requirements`.

## Pine Seeds v5 и v6

`request.seed(source, symbol, expression, ignore_invalid_symbol, calc_bars_count)` принимает буквальные имена репозитория и ряда. Вход `openpine.pine-seeds-input.1` содержит `source`, `symbol`, `revision` (SHA-1 или SHA-256 коммита) и `rows`. Каждая строка содержит `time` (полночь UTC, мс), `open`, `high`, `low`, `close`, `volume`. Ключ контекста имеет форму `OPENPINE-SEED:source/symbol`. [Пример снимка](../conformance/library-archives/seed.json)

Выражение вычисляется на подтверждённых дневных свечах с ограничениями обычного исторического запроса. `calc_bars_count` оставляет последние N доступных наблюдений. Если новой свечи нет, возвращается `na`. Профиль обслуживает дневной график и совместимые внутридневные интервалы UTC. [Документация Pine Seeds](https://www.tradingview.com/pine-script-docs/concepts/other-timeframes-and-data/#requestseed)

## Quandl v4, v5 и v6

В v4 используется `quandl(ticker, gaps, index, ignore_invalid_symbol)` с булевым `gaps`. В v5/v6 используется `request.quandl` с `barmerge.gaps_on/off`. Литеральный `ticker` задаёт таблицу, а `index` выбирает числовую колонку с нуля.

`openpine.quandl-input.1` хранит `ticker`, упорядоченные `columns`, выбранный `index` и `rows`. Строка содержит `available_at_ms` (полночь UTC) и массив `values` с числами или `null`. Публикация видна на первой свече графика с закрытием в этот момент или позже. `gaps_off` переносит последнее опубликованное значение, включая `null`, до следующей записи. Контекст называется `OPENPINE-QUANDL:DATABASE/CODE/index`. Исторический запуск использует локальные таблицы. [Пример таблицы](../conformance/library-archives/quandl.json) · [Архивная документация Pine v5](https://www.tradingview.com/pine-script-docs/v5/concepts/other-timeframes-and-data/#requestquandl)

У обоих источников `ignore_invalid_symbol=true` возвращает `na`, когда идентификатор явно отмечен как неизвестный в закреплённом каталоге. Для известного ряда требуется снимок. CLI принимает файлы через `--contexts`, HTTP загружает их через `POST /api/snapshots` с `provider: upload`. План и состояние восстанавливаются из закреплённых снимков и checkpoint.

## tickerid v1

Запись `wiki:v1:variables:tickerid` в закреплённом справочнике ссылается на архив TradingView от 14 июня 2015 года. Отдельная запись `wiki:v1:functions:tickerid` имеет статус `unverified`, без сигнатуры и примера вызова. Словарь подсветки от 21 сентября 2015 года помещает имя в оба списка и не указывает версию вызова. Локальный каталог относит пример с аргументами к v2. Этот срез оставлял вызов v1 в `MISSING`. Позднее [архив от 4 августа](HISTORICAL_SYMBOLS.md) подтвердил обе формы в клиенте периода v1. [Справочник v1](../spec/bundles/pine-spec-20261020.1/reference/v1.json) · [Архив TradingView](https://web.archive.org/web/20150614062410/https://www.tradingview.com/study-script-reference/#var_tickerid) · [Словарь 2015 года](https://github.com/jbmorgado/vim-pine-script/blob/565c9bde7af47dfc503808f634f1976df16d4f86/syntax/psl.vim)
