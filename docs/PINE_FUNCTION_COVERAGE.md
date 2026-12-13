# Покрытие функций Pine в OpenPine

Статическая матрица исторического профиля. Источник строк — [закреплённый bundle](../spec/lock.json).
Номер перегрузки берётся из её ID внутри версии, `—` обозначает запись без отдельного номера.
`FULL` означает проверенный полный контракт по закреплённому описанию, `PARTIAL` — реализованный срез,
`MISSING` — отсутствие совпадающего допуска, `N/A` — отсутствие функции в закреплённой версии.
Актуальная приёмка и её SHA указаны в [матрице семантики](SEMANTIC_COVERAGE.md).
Сверка с исполнением TradingView учитывается отдельно.
Пометка «вызов через объект» указывает на [методную форму графической операции](METHODS.md#методы-графических-объектов).

| Pine | FULL | PARTIAL | MISSING |
| --- | ---: | ---: | ---: |
| v1 | 17 | 92 | 1 |
| v2 | 17 | 99 | 0 |
| v3 | 23 | 90 | 0 |
| v4 | 203 | 66 | 0 |
| v5 | 566 | 153 | 0 |
| v6 | 589 | 130 | 0 |

## Pine v1

| Функция | Перегрузка | Статус | Граница |
| --- | ---: | --- | --- |
| `abs` | — | FULL | `numeric.abs` · [Профиль](NUMERIC_BATCH.md) |
| `acos` | — | FULL | `numeric.acos` · [Профиль](NUMERIC_BATCH.md) |
| `alma` | — | PARTIAL | `alma` · базовый тип в архиве указан неполно (аргументы series, результат) · [Профиль](NUMERIC_BATCH.md) |
| `asin` | — | FULL | `numeric.asin` · [Профиль](NUMERIC_BATCH.md) |
| `atan` | — | FULL | `numeric.atan` · [Профиль](NUMERIC_BATCH.md) |
| `atr` | — | PARTIAL | `atr` · базовый тип в архиве указан неполно (результат) · [Профиль](NUMERIC_BATCH.md) |
| `avg` | — | FULL | `numeric.avg` · [Профиль](NUMERIC_BATCH.md) |
| `barcolor` | — | PARTIAL | `markers.barcolor` · [Проверка](ENVIRONMENT_BATCH.md) · архив не задаёт тип editable, принят постоянный bool · [Проверка](TRADING_BATCH.md) |
| `barssince` | — | PARTIAL | `barssince` · базовый тип в архиве указан неполно (аргументы condition, результат) · [Профиль](NUMERIC_BATCH.md) |
| `bgcolor` | — | PARTIAL | `markers.bgcolor` · [Проверка](ENVIRONMENT_BATCH.md) · архив допускает пропуск цвета, профиль требует явный аргумент · [Проверка](TRADING_BATCH.md) |
| `cci` | — | PARTIAL | `cci` · базовый тип в архиве указан неполно (аргументы x, y, результат) · [Профиль](NUMERIC_BATCH.md) |
| `ceil` | — | FULL | `numeric.ceil` · [Профиль](NUMERIC_BATCH.md) |
| `change` | — | PARTIAL | `change` · базовый тип в архиве указан неполно (аргументы x, y, результат) · [Профиль](NUMERIC_BATCH.md) |
| `cog` | — | PARTIAL | `cog` · базовый тип в архиве указан неполно (аргументы x, y, результат) · [Профиль](NUMERIC_BATCH.md) |
| `correlation` | — | PARTIAL | `correlation` · базовый тип в архиве указан неполно (аргументы x, y, результат) · [Профиль](NUMERIC_BATCH.md) |
| `cos` | — | FULL | `numeric.cos` · [Профиль](NUMERIC_BATCH.md) |
| `cross` | — | PARTIAL | `cross` · базовый тип в архиве указан неполно (аргументы x, y, результат) · [Профиль](NUMERIC_BATCH.md) |
| `crossover` | — | PARTIAL | `crossover` · архив содержит только имя, позиционная форма восстановлена по более поздней версии · [Профиль](NUMERIC_BATCH.md) |
| `crossunder` | — | PARTIAL | `crossunder` · архив содержит только имя, позиционная форма восстановлена по более поздней версии · [Профиль](NUMERIC_BATCH.md) |
| `cum` | — | PARTIAL | `cum` · базовый тип в архиве указан неполно (аргументы x, результат) · [Профиль](NUMERIC_BATCH.md) |
| `dayofmonth` | — | PARTIAL | `environment.dayofmonth` · в архиве тип series без базового типа, приняты целые Unix-миллисекунды · [Проверка](ENVIRONMENT_BATCH.md) |
| `dayofweek` | — | PARTIAL | `environment.dayofweek` · в архиве тип series без базового типа, приняты целые Unix-миллисекунды · [Проверка](ENVIRONMENT_BATCH.md) |
| `dev` | — | PARTIAL | `dev` · базовый тип в архиве указан неполно (аргументы x, y, результат) · [Профиль](NUMERIC_BATCH.md) |
| `ema` | — | PARTIAL | `ema` · базовый тип в архиве указан неполно (аргументы x, y, результат) · [Профиль](NUMERIC_BATCH.md) |
| `exp` | — | FULL | `numeric.exp` · [Профиль](NUMERIC_BATCH.md) |
| `falling` | — | PARTIAL | `falling` · базовый тип в архиве указан неполно (аргументы x, y, результат) · [Профиль](NUMERIC_BATCH.md) |
| `fill` | — | PARTIAL | `bands.fill_hline` / `bands.fill_plot` · [Проверка](ENVIRONMENT_BATCH.md) · нужен явный цвет, прозрачность принимает только целые значения · [Проверка](TRADING_BATCH.md) |
| `fixnan` | — | PARTIAL | `series.fixnan` · [Версии, типы и пропуски](SCALAR_CASTS.md) · архив не задаёт точный тип аргументов x · [Проверка](ENVIRONMENT_BATCH.md) |
| `floor` | — | FULL | `numeric.floor` · [Профиль](NUMERIC_BATCH.md) |
| `heikenashi` | — | PARTIAL | [Профиль](HEIKIN_ASHI.md) · только одно преобразование обычного рынка, без вложенного синтетического источника · [Проверка](ENVIRONMENT_BATCH.md) |
| `highest` | — | PARTIAL | `highest` · базовый тип в архиве указан неполно (аргументы x, результат) · [Профиль](NUMERIC_BATCH.md) |
| `highestbars` | — | PARTIAL | `highestbars` · базовый тип в архиве указан неполно (аргументы x, результат) · [Профиль](NUMERIC_BATCH.md) |
| `hline` | — | PARTIAL | `bands.hline` · [Профиль](LEGACY_CORE.md) · [Проверка](ENVIRONMENT_BATCH.md) · стили заданы токенами, архивная числовая кодировка не реализована · [Проверка](TRADING_BATCH.md) |
| `hour` | — | PARTIAL | `environment.hour` · в архиве тип series без базового типа, приняты целые Unix-миллисекунды · [Проверка](ENVIRONMENT_BATCH.md) |
| `iff` | — | PARTIAL | `legacy.iff` · архив не задаёт точный тип аргументов x, y, z · [Проверка](ENVIRONMENT_BATCH.md) |
| `input` | — | PARTIAL | [Настройки](INPUTS.md) · [Проверка](ENVIRONMENT_BATCH.md) · только глобальное объявление, тип source выбирает одно из полей OHLCV · [Проверка](TRADING_BATCH.md) |
| `kagi` | — | PARTIAL | [Профиль](SYNTHETIC_TICKERS.md) · сегменты Kagi публикуются по подтверждённым разворотам без проекции открытой линии · [Проверка](ENVIRONMENT_BATCH.md) |
| `linebreak` | — | PARTIAL | [Профиль](SYNTHETIC_TICKERS.md) · не более 1000 линий, только подтверждённые свечи источника · [Проверка](ENVIRONMENT_BATCH.md) |
| `linreg` | — | PARTIAL | `linreg` · базовый тип в архиве указан неполно (аргументы x, результат) · [Профиль](NUMERIC_BATCH.md) |
| `log` | — | FULL | `numeric.log` · [Профиль](NUMERIC_BATCH.md) |
| `log10` | — | FULL | `numeric.log10` · [Профиль](NUMERIC_BATCH.md) |
| `lowest` | — | PARTIAL | `lowest` · базовый тип в архиве указан неполно (аргументы x, результат) · [Профиль](NUMERIC_BATCH.md) |
| `lowestbars` | — | PARTIAL | `lowestbars` · базовый тип в архиве указан неполно (аргументы x, результат) · [Профиль](NUMERIC_BATCH.md) |
| `macd` | — | PARTIAL | `macd` · в раннем архиве результат назван array, OpenPine возвращает три ряда · [Профиль](NUMERIC_BATCH.md) |
| `max` | — | PARTIAL | `numeric.max` · архив задаёт два аргумента, OpenPine дополнительно допускает от 3 до 32 · [Профиль](NUMERIC_BATCH.md) |
| `min` | — | PARTIAL | `numeric.min` · архив задаёт два аргумента, OpenPine дополнительно допускает от 3 до 32 · [Профиль](NUMERIC_BATCH.md) |
| `minute` | — | PARTIAL | `environment.minute` · в архиве тип series без базового типа, приняты целые Unix-миллисекунды · [Проверка](ENVIRONMENT_BATCH.md) |
| `mom` | — | PARTIAL | `mom` · базовый тип в архиве указан неполно (аргументы x, y, результат) · [Профиль](NUMERIC_BATCH.md) |
| `month` | — | PARTIAL | `environment.month` · в архиве тип series без базового типа, приняты целые Unix-миллисекунды · [Проверка](ENVIRONMENT_BATCH.md) |
| `na` | — | PARTIAL | `numeric.na` · результат bool, в архиве указан числовой результат · [Проверка](ENVIRONMENT_BATCH.md) |
| `nz` | — | PARTIAL | `numeric.nz` · [Версии, типы и пропуски](SCALAR_CASTS.md) · архив не задаёт точный тип аргументов x, y · [Проверка](ENVIRONMENT_BATCH.md) |
| `offset` | — | PARTIAL | [индекс прошлого бара через буфер истории](SCRIPT_OPERATIONS.md) · не восстановлены типы трёх форм в архиве v1/v2 · [Проверка](ENVIRONMENT_BATCH.md) |
| `percentile_linear_interpolation` | — | PARTIAL | `percentile_linear_interpolation` · базовый тип в архиве указан неполно (аргументы x, результат) · [Профиль](NUMERIC_BATCH.md) |
| `percentile_nearest_rank` | — | PARTIAL | `percentile_nearest_rank` · базовый тип в архиве указан неполно (аргументы x, результат) · [Профиль](NUMERIC_BATCH.md) |
| `percentrank` | — | PARTIAL | `percentrank` · базовый тип в архиве указан неполно (аргументы x, y, результат) · [Профиль](NUMERIC_BATCH.md) |
| `pivothigh` | — | PARTIAL | `pivothigh` · архив содержит только имя, позиционная форма восстановлена по более поздней версии · [Профиль](NUMERIC_BATCH.md) |
| `pivotlow` | — | PARTIAL | `pivotlow` · архив содержит только имя, позиционная форма восстановлена по более поздней версии · [Профиль](NUMERIC_BATCH.md) |
| `plot` | — | PARTIAL | `colors.plot` · [Проверка](ENVIRONMENT_BATCH.md) · архивный параметр dataoffset не реализован · [Проверка](TRADING_BATCH.md) |
| `plotarrow` | — | PARTIAL | `markers.plotarrow` · [Проверка](ENVIRONMENT_BATCH.md) · архив указывает результат plot, профиль выводит сигнал без ссылки для fill · [Проверка](TRADING_BATCH.md) |
| `plotbar` | — | PARTIAL | `ohlc.plotbar` · базовая сигнатура реконструирована по историческим источникам · [Проверка](ENVIRONMENT_BATCH.md) · архив не содержит сигнатуры, восстановлены четыре цены, заголовок и цвет · [Проверка](TRADING_BATCH.md) |
| `plotcandle` | — | PARTIAL | `ohlc.plotcandle` · базовая сигнатура реконструирована по историческим источникам · [Проверка](ENVIRONMENT_BATCH.md) · архив не содержит сигнатуры, восстановлены четыре цены, заголовок и цвет · [Проверка](TRADING_BATCH.md) |
| `plotchar` | — | PARTIAL | `markers.plotchar` · [Проверка](ENVIRONMENT_BATCH.md) · архив указывает результат plot, профиль выводит сигнал без ссылки для fill · [Проверка](TRADING_BATCH.md) |
| `plotshape` | — | PARTIAL | `markers.plotshape` · [Проверка](ENVIRONMENT_BATCH.md) · архив указывает результат plot, профиль выводит сигнал без ссылки для fill · [Проверка](TRADING_BATCH.md) |
| `pointfigure` | — | PARTIAL | [Профиль](SYNTHETIC_TICKERS.md) · разворот ограничен 1000 клетками, без внутрисвечной последовательности тиков · [Проверка](ENVIRONMENT_BATCH.md) |
| `pow` | — | FULL | `numeric.pow` · [Профиль](NUMERIC_BATCH.md) |
| `renko` | — | PARTIAL | [Профиль](SYNTHETIC_TICKERS.md) · до 4096 кирпичей на свечу, фитили реконструируются без истории тиков · [Проверка](ENVIRONMENT_BATCH.md) |
| `rising` | — | PARTIAL | `rising` · базовый тип в архиве указан неполно (аргументы x, y, результат) · [Профиль](NUMERIC_BATCH.md) |
| `rma` | — | PARTIAL | `rma` · базовый тип в архиве указан неполно (аргументы x, y, результат) · [Профиль](NUMERIC_BATCH.md) |
| `roc` | — | PARTIAL | `roc` · базовый тип в архиве указан неполно (аргументы x, y, результат) · [Профиль](NUMERIC_BATCH.md) |
| `round` | — | PARTIAL | `numeric.round` · архив задаёт один аргумент, дополнительная форма OpenPine принимает точность от −15 до 15 · [Профиль](NUMERIC_BATCH.md) |
| `rsi` | — | PARTIAL | `rsi` · ранний архив не разделяет длину и ряд в y, при нулевых средних результат принят равным na · [Профиль](NUMERIC_BATCH.md) |
| `sar` | — | PARTIAL | `sar` · базовый тип в архиве указан неполно (результат) · [Профиль](NUMERIC_BATCH.md) |
| `second` | — | PARTIAL | `environment.second` · в архиве тип series без базового типа, приняты целые Unix-миллисекунды · [Проверка](ENVIRONMENT_BATCH.md) |
| `security` | — | PARTIAL | `context.request` · выражение ограничено подтверждёнными числовыми и логическими рядами и их кортежами · [Проверка](TRADING_BATCH.md) |
| `sign` | — | FULL | `numeric.sign` · [Профиль](NUMERIC_BATCH.md) |
| `sin` | — | FULL | `numeric.sin` · [Профиль](NUMERIC_BATCH.md) |
| `sma` | — | PARTIAL | `sma` · базовый тип в архиве указан неполно (аргументы x, y, результат) · [Профиль](NUMERIC_BATCH.md) |
| `sqrt` | — | FULL | `numeric.sqrt` · [Профиль](NUMERIC_BATCH.md) |
| `stdev` | — | PARTIAL | `stdev` · базовый тип в архиве указан неполно (аргументы x, y, результат) · [Профиль](NUMERIC_BATCH.md) |
| `stoch` | — | PARTIAL | `stoch` · базовый тип в архиве указан неполно (аргументы x, y, z, результат) · [Профиль](NUMERIC_BATCH.md) |
| `strategy` | — | PARTIAL | `simulation.strategy_magnifier` · архив v1/v2 не задаёт полную сигнатуру, ранние параметры восстановлены в локальной модели · [Проверка](TRADING_BATCH.md) |
| `strategy.cancel` | — | PARTIAL | `simulation.cancel` · архив v1/v2 не задаёт полную сигнатуру, ранние параметры восстановлены в локальной модели · [Проверка](TRADING_BATCH.md) |
| `strategy.cancel_all` | — | PARTIAL | `simulation.cancel_all` · архив v1/v2 не задаёт полную сигнатуру, ранние параметры восстановлены в локальной модели · [Проверка](TRADING_BATCH.md) |
| `strategy.close` | — | PARTIAL | `simulation.close_partial` · архив v1/v2 не задаёт полную сигнатуру, ранние параметры восстановлены в локальной модели · [Проверка](TRADING_BATCH.md) |
| `strategy.close_all` | — | PARTIAL | `simulation.close_all` · архив v1/v2 не задаёт полную сигнатуру, ранние параметры восстановлены в локальной модели · [Проверка](TRADING_BATCH.md) |
| `strategy.entry` | — | PARTIAL | `simulation.entry_group` · архив v1/v2 не задаёт полную сигнатуру, ранние параметры восстановлены в локальной модели · [Проверка](TRADING_BATCH.md) |
| `strategy.exit` | — | PARTIAL | `simulation.exit_extended` · архив v1/v2 не задаёт полную сигнатуру, ранние параметры восстановлены в локальной модели · [Проверка](TRADING_BATCH.md) |
| `strategy.order` | — | PARTIAL | `simulation.order` · архив v1/v2 не задаёт полную сигнатуру, ранние параметры восстановлены в локальной модели · [Проверка](TRADING_BATCH.md) |
| `strategy.risk.allow_entry_in` | — | PARTIAL | `simulation.risk_allow_entry_in` · архив v1/v2 не задаёт полную сигнатуру, ранние параметры восстановлены в локальной модели · [Проверка](TRADING_BATCH.md) |
| `strategy.risk.max_cons_loss_days` | — | PARTIAL | `simulation.risk_max_cons_loss_days` · архив v1/v2 не задаёт полную сигнатуру, ранние параметры восстановлены в локальной модели · [Проверка](TRADING_BATCH.md) |
| `strategy.risk.max_drawdown` | — | PARTIAL | `simulation.risk_max_drawdown` · архив v1/v2 не задаёт полную сигнатуру, ранние параметры восстановлены в локальной модели · [Проверка](TRADING_BATCH.md) |
| `strategy.risk.max_intraday_filled_orders` | — | PARTIAL | `simulation.risk_max_intraday_filled_orders` · архив v1/v2 не задаёт полную сигнатуру, ранние параметры восстановлены в локальной модели · [Проверка](TRADING_BATCH.md) |
| `strategy.risk.max_intraday_loss` | — | PARTIAL | `simulation.risk_max_intraday_loss` · архив v1/v2 не задаёт полную сигнатуру, ранние параметры восстановлены в локальной модели · [Проверка](TRADING_BATCH.md) |
| `strategy.risk.max_position_size` | — | PARTIAL | `simulation.risk_max_position_size` · архив v1/v2 не задаёт полную сигнатуру, ранние параметры восстановлены в локальной модели · [Проверка](TRADING_BATCH.md) |
| `study` | — | PARTIAL | `harness.indicator` · [Проверка](ENVIRONMENT_BATCH.md) · только автоматическая глубина истории (max_bars_back=0) · [Проверка](TRADING_BATCH.md) |
| `sum` | — | PARTIAL | `signals.sum` · в архиве часть типов не восстановлена · [Профиль](NUMERIC_BATCH.md) |
| `swma` | — | PARTIAL | `swma` · базовый тип в архиве указан неполно (аргументы x, результат) · [Профиль](NUMERIC_BATCH.md) |
| `tan` | — | FULL | `numeric.tan` · [Профиль](NUMERIC_BATCH.md) |
| `tickerid` | — | MISSING | вызов в первичном архиве v1 не подтверждён · [Источники](LIBRARY_ARCHIVES.md#tickerid-v1) |
| `time` | — | PARTIAL | текущий бар и [старшие периоды UTC](HIGHER_TIMEFRAMES.md) · [Торговые сессии](TRADING_SESSIONS.md) · явные сессии ограничены текущим минутным интервалом и выровненным началом окна · [Проверка](ENVIRONMENT_BATCH.md) |
| `tostring` | — | FULL | `scalar.tostring.format` · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `tr` | — | PARTIAL | `tr` · базовый тип в архиве указан неполно (результат) · [Профиль](NUMERIC_BATCH.md) |
| `tsi` | — | PARTIAL | `tsi` · базовый тип в архиве указан неполно (аргументы x, результат) · [Профиль](NUMERIC_BATCH.md) |
| `valuewhen` | — | PARTIAL | `valuewhen` · базовый тип в архиве указан неполно (аргументы condition, source, результат) · [Профиль](NUMERIC_BATCH.md) |
| `variance` | — | PARTIAL | `variance` · базовый тип в архиве указан неполно (аргументы x, y, результат) · [Профиль](NUMERIC_BATCH.md) |
| `vwap` | — | PARTIAL | `vwap` · базовый тип в архиве указан неполно (аргументы x, результат) · [Профиль](NUMERIC_BATCH.md) |
| `vwma` | — | PARTIAL | `vwma` · базовый тип в архиве указан неполно (аргументы x, y, результат) · [Профиль](NUMERIC_BATCH.md) |
| `weekofyear` | — | PARTIAL | [Профиль](CALENDAR_ZONES.md) · только нумерация ISO 8601, правило недель на стыке лет в архиве не уточнено · [Проверка](ENVIRONMENT_BATCH.md) |
| `wma` | — | PARTIAL | `wma` · базовый тип в архиве указан неполно (аргументы x, y, результат) · [Профиль](NUMERIC_BATCH.md) |
| `year` | — | PARTIAL | `environment.year` · в архиве тип series без базового типа, приняты целые Unix-миллисекунды · [Проверка](ENVIRONMENT_BATCH.md) |

## Pine v2

| Функция | Перегрузка | Статус | Граница |
| --- | ---: | --- | --- |
| `abs` | — | FULL | `numeric.abs` · [Профиль](NUMERIC_BATCH.md) |
| `acos` | — | FULL | `numeric.acos` · [Профиль](NUMERIC_BATCH.md) |
| `alertcondition` | — | PARTIAL | `alerts.condition` · [Профиль](ALERTS.md) · первый аргумент восстановлен из примера, сообщения без подстановок · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `alma` | — | PARTIAL | `alma` · базовый тип в архиве указан неполно (аргументы series, результат) · [Профиль](NUMERIC_BATCH.md) |
| `asin` | — | FULL | `numeric.asin` · [Профиль](NUMERIC_BATCH.md) |
| `atan` | — | FULL | `numeric.atan` · [Профиль](NUMERIC_BATCH.md) |
| `atr` | — | PARTIAL | `atr` · базовый тип в архиве указан неполно (результат) · [Профиль](NUMERIC_BATCH.md) |
| `avg` | — | FULL | `numeric.avg` · [Профиль](NUMERIC_BATCH.md) |
| `barcolor` | — | PARTIAL | `markers.barcolor` · [Проверка](ENVIRONMENT_BATCH.md) · поддержан позиционный вызов по реконструкции v2, нет первичной сигнатуры · [Проверка](TRADING_BATCH.md) |
| `barssince` | — | PARTIAL | `barssince` · базовый тип в архиве указан неполно (аргументы condition, результат) · [Профиль](NUMERIC_BATCH.md) |
| `bgcolor` | — | PARTIAL | `markers.bgcolor` · [Проверка](ENVIRONMENT_BATCH.md) · архив допускает пропуск цвета, профиль требует явный аргумент · [Проверка](TRADING_BATCH.md) |
| `cci` | — | PARTIAL | `cci` · базовый тип в архиве указан неполно (аргументы x, y, результат) · [Профиль](NUMERIC_BATCH.md) |
| `ceil` | — | FULL | `numeric.ceil` · [Профиль](NUMERIC_BATCH.md) |
| `change` | — | PARTIAL | `change` · базовый тип в архиве указан неполно (аргументы x, y, результат) · [Профиль](NUMERIC_BATCH.md) |
| `cog` | — | PARTIAL | `cog` · базовый тип в архиве указан неполно (аргументы x, y, результат) · [Профиль](NUMERIC_BATCH.md) |
| `color` | — | PARTIAL | `colors.new` · [Проверка](ENVIRONMENT_BATCH.md) · версия восстановлена по примерам, сигнатура и квалификаторы не указаны · [Проверка](TRADING_BATCH.md) |
| `correlation` | — | PARTIAL | `correlation` · базовый тип в архиве указан неполно (аргументы x, y, результат) · [Профиль](NUMERIC_BATCH.md) |
| `cos` | — | FULL | `numeric.cos` · [Профиль](NUMERIC_BATCH.md) |
| `cross` | — | PARTIAL | `cross` · базовый тип в архиве указан неполно (аргументы x, y, результат) · [Профиль](NUMERIC_BATCH.md) |
| `crossover` | — | PARTIAL | `crossover` · архив содержит только имя, позиционная форма восстановлена по более поздней версии · [Профиль](NUMERIC_BATCH.md) |
| `crossunder` | — | PARTIAL | `crossunder` · архив содержит только имя, позиционная форма восстановлена по более поздней версии · [Профиль](NUMERIC_BATCH.md) |
| `cum` | — | PARTIAL | `cum` · базовый тип в архиве указан неполно (аргументы x, результат) · [Профиль](NUMERIC_BATCH.md) |
| `dayofmonth` | — | PARTIAL | `environment.dayofmonth` · в архиве тип series без базового типа, приняты целые Unix-миллисекунды · [Проверка](ENVIRONMENT_BATCH.md) |
| `dayofweek` | — | PARTIAL | `environment.dayofweek` · в архиве тип series без базового типа, приняты целые Unix-миллисекунды · [Проверка](ENVIRONMENT_BATCH.md) |
| `dev` | — | PARTIAL | `dev` · базовый тип в архиве указан неполно (аргументы x, y, результат) · [Профиль](NUMERIC_BATCH.md) |
| `ema` | — | PARTIAL | `ema` · базовый тип в архиве указан неполно (аргументы x, y, результат) · [Профиль](NUMERIC_BATCH.md) |
| `exp` | — | FULL | `numeric.exp` · [Профиль](NUMERIC_BATCH.md) |
| `falling` | — | PARTIAL | `falling` · базовый тип в архиве указан неполно (аргументы x, y, результат) · [Профиль](NUMERIC_BATCH.md) |
| `fill` | — | PARTIAL | `bands.fill_hline` / `bands.fill_plot` · [Проверка](ENVIRONMENT_BATCH.md) · нужен явный цвет, прозрачность принимает только целые значения · [Проверка](TRADING_BATCH.md) |
| `fixnan` | — | PARTIAL | `series.fixnan` · [Версии, типы и пропуски](SCALAR_CASTS.md) · архив не задаёт точный тип аргументов x · [Проверка](ENVIRONMENT_BATCH.md) |
| `floor` | — | FULL | `numeric.floor` · [Профиль](NUMERIC_BATCH.md) |
| `heikenashi` | — | PARTIAL | [Профиль](HEIKIN_ASHI.md) · только одно преобразование обычного рынка, без вложенного синтетического источника · [Проверка](ENVIRONMENT_BATCH.md) |
| `heikinashi` | — | PARTIAL | [Профиль](HEIKIN_ASHI.md) · только одно преобразование обычного рынка, без вложенного синтетического источника · [Проверка](ENVIRONMENT_BATCH.md) |
| `highest` | — | PARTIAL | `highest` · базовый тип в архиве указан неполно (аргументы x, результат) · [Профиль](NUMERIC_BATCH.md) |
| `highestbars` | — | PARTIAL | `highestbars` · базовый тип в архиве указан неполно (аргументы x, результат) · [Профиль](NUMERIC_BATCH.md) |
| `hline` | — | PARTIAL | `bands.hline` · [Профиль](LEGACY_CORE.md) · [Проверка](ENVIRONMENT_BATCH.md) · стили заданы токенами, архивная числовая кодировка не реализована · [Проверка](TRADING_BATCH.md) |
| `hour` | — | PARTIAL | `environment.hour` · в архиве тип series без базового типа, приняты целые Unix-миллисекунды · [Проверка](ENVIRONMENT_BATCH.md) |
| `iff` | — | PARTIAL | `legacy.iff` · архив не задаёт точный тип аргументов x, y, z · [Проверка](ENVIRONMENT_BATCH.md) |
| `input` | — | PARTIAL | [Настройки](INPUTS.md) · [Проверка](ENVIRONMENT_BATCH.md) · только глобальное объявление, тип source выбирает одно из полей OHLCV · [Проверка](TRADING_BATCH.md) |
| `kagi` | — | PARTIAL | [Профиль](SYNTHETIC_TICKERS.md) · сегменты Kagi публикуются по подтверждённым разворотам без проекции открытой линии · [Проверка](ENVIRONMENT_BATCH.md) |
| `linebreak` | — | PARTIAL | [Профиль](SYNTHETIC_TICKERS.md) · не более 1000 линий, только подтверждённые свечи источника · [Проверка](ENVIRONMENT_BATCH.md) |
| `linreg` | — | PARTIAL | `linreg` · базовый тип в архиве указан неполно (аргументы x, результат) · [Профиль](NUMERIC_BATCH.md) |
| `log` | — | FULL | `numeric.log` · [Профиль](NUMERIC_BATCH.md) |
| `log10` | — | FULL | `numeric.log10` · [Профиль](NUMERIC_BATCH.md) |
| `lowest` | — | PARTIAL | `lowest` · базовый тип в архиве указан неполно (аргументы x, результат) · [Профиль](NUMERIC_BATCH.md) |
| `lowestbars` | — | PARTIAL | `lowestbars` · базовый тип в архиве указан неполно (аргументы x, результат) · [Профиль](NUMERIC_BATCH.md) |
| `macd` | — | PARTIAL | `macd` · в раннем архиве результат назван array, OpenPine возвращает три ряда · [Профиль](NUMERIC_BATCH.md) |
| `max` | — | PARTIAL | `numeric.max` · архив задаёт два аргумента, OpenPine дополнительно допускает от 3 до 32 · [Профиль](NUMERIC_BATCH.md) |
| `mfi` | — | PARTIAL | `mfi` · архив содержит только имя, позиционная форма восстановлена по более поздней версии · [Профиль](NUMERIC_BATCH.md) |
| `min` | — | PARTIAL | `numeric.min` · архив задаёт два аргумента, OpenPine дополнительно допускает от 3 до 32 · [Профиль](NUMERIC_BATCH.md) |
| `minute` | — | PARTIAL | `environment.minute` · в архиве тип series без базового типа, приняты целые Unix-миллисекунды · [Проверка](ENVIRONMENT_BATCH.md) |
| `mom` | — | PARTIAL | `mom` · базовый тип в архиве указан неполно (аргументы x, y, результат) · [Профиль](NUMERIC_BATCH.md) |
| `month` | — | PARTIAL | `environment.month` · в архиве тип series без базового типа, приняты целые Unix-миллисекунды · [Проверка](ENVIRONMENT_BATCH.md) |
| `na` | — | PARTIAL | `numeric.na` · результат bool, в архиве указан числовой результат · [Проверка](ENVIRONMENT_BATCH.md) |
| `nz` | — | PARTIAL | `numeric.nz` · [Версии, типы и пропуски](SCALAR_CASTS.md) · архив не задаёт точный тип аргументов x, y · [Проверка](ENVIRONMENT_BATCH.md) |
| `offset` | — | PARTIAL | [индекс прошлого бара через буфер истории](SCRIPT_OPERATIONS.md) · не восстановлены типы трёх форм в архиве v1/v2 · [Проверка](ENVIRONMENT_BATCH.md) |
| `percentile_linear_interpolation` | — | PARTIAL | `percentile_linear_interpolation` · базовый тип в архиве указан неполно (аргументы x, результат) · [Профиль](NUMERIC_BATCH.md) |
| `percentile_nearest_rank` | — | PARTIAL | `percentile_nearest_rank` · базовый тип в архиве указан неполно (аргументы x, результат) · [Профиль](NUMERIC_BATCH.md) |
| `percentrank` | — | PARTIAL | `percentrank` · базовый тип в архиве указан неполно (аргументы x, y, результат) · [Профиль](NUMERIC_BATCH.md) |
| `pivothigh` | — | PARTIAL | `pivothigh` · архив содержит только имя, позиционная форма восстановлена по более поздней версии · [Профиль](NUMERIC_BATCH.md) |
| `pivotlow` | — | PARTIAL | `pivotlow` · архив содержит только имя, позиционная форма восстановлена по более поздней версии · [Профиль](NUMERIC_BATCH.md) |
| `plot` | — | PARTIAL | `colors.plot` · [Проверка](ENVIRONMENT_BATCH.md) · архивный параметр dataoffset не реализован · [Проверка](TRADING_BATCH.md) |
| `plotarrow` | — | PARTIAL | `markers.plotarrow` · [Проверка](ENVIRONMENT_BATCH.md) · архив указывает результат plot, профиль выводит сигнал без ссылки для fill · [Проверка](TRADING_BATCH.md) |
| `plotbar` | — | PARTIAL | `ohlc.plotbar` · базовая сигнатура реконструирована по историческим источникам · [Проверка](ENVIRONMENT_BATCH.md) · архив не содержит сигнатуры, восстановлены четыре цены, заголовок и цвет · [Проверка](TRADING_BATCH.md) |
| `plotcandle` | — | PARTIAL | `ohlc.plotcandle` · базовая сигнатура реконструирована по историческим источникам · [Проверка](ENVIRONMENT_BATCH.md) · архив не содержит сигнатуры, восстановлены четыре цены, заголовок и цвет · [Проверка](TRADING_BATCH.md) |
| `plotchar` | — | PARTIAL | `markers.plotchar` · [Проверка](ENVIRONMENT_BATCH.md) · архив указывает результат plot, профиль выводит сигнал без ссылки для fill · [Проверка](TRADING_BATCH.md) |
| `plotshape` | — | PARTIAL | `markers.plotshape` · [Проверка](ENVIRONMENT_BATCH.md) · архив указывает результат plot, профиль выводит сигнал без ссылки для fill · [Проверка](TRADING_BATCH.md) |
| `pointfigure` | — | PARTIAL | [Профиль](SYNTHETIC_TICKERS.md) · разворот ограничен 1000 клетками, без внутрисвечной последовательности тиков · [Проверка](ENVIRONMENT_BATCH.md) |
| `pow` | — | FULL | `numeric.pow` · [Профиль](NUMERIC_BATCH.md) |
| `renko` | — | PARTIAL | [Профиль](SYNTHETIC_TICKERS.md) · до 4096 кирпичей на свечу, фитили реконструируются без истории тиков · [Проверка](ENVIRONMENT_BATCH.md) |
| `rising` | — | PARTIAL | `rising` · базовый тип в архиве указан неполно (аргументы x, y, результат) · [Профиль](NUMERIC_BATCH.md) |
| `rma` | — | PARTIAL | `rma` · базовый тип в архиве указан неполно (аргументы x, y, результат) · [Профиль](NUMERIC_BATCH.md) |
| `roc` | — | PARTIAL | `roc` · базовый тип в архиве указан неполно (аргументы x, y, результат) · [Профиль](NUMERIC_BATCH.md) |
| `round` | — | PARTIAL | `numeric.round` · архив задаёт один аргумент, дополнительная форма OpenPine принимает точность от −15 до 15 · [Профиль](NUMERIC_BATCH.md) |
| `rsi` | — | PARTIAL | `rsi` · ранний архив не разделяет длину и ряд в y, при нулевых средних результат принят равным na · [Профиль](NUMERIC_BATCH.md) |
| `sar` | — | PARTIAL | `sar` · базовый тип в архиве указан неполно (результат) · [Профиль](NUMERIC_BATCH.md) |
| `second` | — | PARTIAL | `environment.second` · в архиве тип series без базового типа, приняты целые Unix-миллисекунды · [Проверка](ENVIRONMENT_BATCH.md) |
| `security` | — | PARTIAL | `context.request` · выражение ограничено подтверждёнными числовыми и логическими рядами и их кортежами · [Проверка](TRADING_BATCH.md) |
| `sign` | — | FULL | `numeric.sign` · [Профиль](NUMERIC_BATCH.md) |
| `sin` | — | FULL | `numeric.sin` · [Профиль](NUMERIC_BATCH.md) |
| `sma` | — | PARTIAL | `sma` · базовый тип в архиве указан неполно (аргументы x, y, результат) · [Профиль](NUMERIC_BATCH.md) |
| `sqrt` | — | FULL | `numeric.sqrt` · [Профиль](NUMERIC_BATCH.md) |
| `stdev` | — | PARTIAL | `stdev` · базовый тип в архиве указан неполно (аргументы x, y, результат) · [Профиль](NUMERIC_BATCH.md) |
| `stoch` | — | PARTIAL | `stoch` · базовый тип в архиве указан неполно (аргументы x, y, z, результат) · [Профиль](NUMERIC_BATCH.md) |
| `strategy` | — | PARTIAL | `simulation.strategy` · архив v1/v2 не задаёт полную сигнатуру, ранние параметры восстановлены в локальной модели · [Проверка](TRADING_BATCH.md) |
| `strategy.cancel` | — | PARTIAL | `simulation.cancel` · архив v1/v2 не задаёт полную сигнатуру, ранние параметры восстановлены в локальной модели · [Проверка](TRADING_BATCH.md) |
| `strategy.cancel_all` | — | PARTIAL | `simulation.cancel_all` · архив v1/v2 не задаёт полную сигнатуру, ранние параметры восстановлены в локальной модели · [Проверка](TRADING_BATCH.md) |
| `strategy.close` | — | PARTIAL | `simulation.close_partial` · архив v1/v2 не задаёт полную сигнатуру, ранние параметры восстановлены в локальной модели · [Проверка](TRADING_BATCH.md) |
| `strategy.close_all` | — | PARTIAL | `simulation.close_all` · архив v1/v2 не задаёт полную сигнатуру, ранние параметры восстановлены в локальной модели · [Проверка](TRADING_BATCH.md) |
| `strategy.entry` | — | PARTIAL | `simulation.entry_group` · архив v1/v2 не задаёт полную сигнатуру, ранние параметры восстановлены в локальной модели · [Проверка](TRADING_BATCH.md) |
| `strategy.exit` | — | PARTIAL | `simulation.exit_extended` · архив v1/v2 не задаёт полную сигнатуру, ранние параметры восстановлены в локальной модели · [Проверка](TRADING_BATCH.md) |
| `strategy.order` | — | PARTIAL | `simulation.order` · архив v1/v2 не задаёт полную сигнатуру, ранние параметры восстановлены в локальной модели · [Проверка](TRADING_BATCH.md) |
| `strategy.risk.allow_entry_in` | — | PARTIAL | `simulation.risk_allow_entry_in` · архив v1/v2 не задаёт полную сигнатуру, ранние параметры восстановлены в локальной модели · [Проверка](TRADING_BATCH.md) |
| `strategy.risk.max_cons_loss_days` | — | PARTIAL | `simulation.risk_max_cons_loss_days` · архив v1/v2 не задаёт полную сигнатуру, ранние параметры восстановлены в локальной модели · [Проверка](TRADING_BATCH.md) |
| `strategy.risk.max_drawdown` | — | PARTIAL | `simulation.risk_max_drawdown` · архив v1/v2 не задаёт полную сигнатуру, ранние параметры восстановлены в локальной модели · [Проверка](TRADING_BATCH.md) |
| `strategy.risk.max_intraday_filled_orders` | — | PARTIAL | `simulation.risk_max_intraday_filled_orders` · архив v1/v2 не задаёт полную сигнатуру, ранние параметры восстановлены в локальной модели · [Проверка](TRADING_BATCH.md) |
| `strategy.risk.max_intraday_loss` | — | PARTIAL | `simulation.risk_max_intraday_loss` · архив v1/v2 не задаёт полную сигнатуру, ранние параметры восстановлены в локальной модели · [Проверка](TRADING_BATCH.md) |
| `strategy.risk.max_position_size` | — | PARTIAL | `simulation.risk_max_position_size` · архив v1/v2 не задаёт полную сигнатуру, ранние параметры восстановлены в локальной модели · [Проверка](TRADING_BATCH.md) |
| `study` | — | PARTIAL | `harness.indicator` · [Проверка](ENVIRONMENT_BATCH.md) · только автоматическая глубина истории (max_bars_back=0) · [Проверка](TRADING_BATCH.md) |
| `sum` | — | PARTIAL | `signals.sum` · в архиве часть типов не восстановлена · [Профиль](NUMERIC_BATCH.md) |
| `swma` | — | PARTIAL | `swma` · базовый тип в архиве указан неполно (аргументы x, результат) · [Профиль](NUMERIC_BATCH.md) |
| `tan` | — | FULL | `numeric.tan` · [Профиль](NUMERIC_BATCH.md) |
| `tickerid` | — | PARTIAL | [профиль](MARKET_TICKERS.md) · только архивная позиционная пара префикса и тикера без типов параметров · [Проверка](ENVIRONMENT_BATCH.md) |
| `time` | — | PARTIAL | текущий бар и [старшие периоды UTC](HIGHER_TIMEFRAMES.md) · [Торговые сессии](TRADING_SESSIONS.md) · явные сессии ограничены текущим минутным интервалом и выровненным началом окна · [Проверка](ENVIRONMENT_BATCH.md) |
| `timestamp` | — | PARTIAL | `environment.timestamp6` · в архиве только два примера без типов, поддержаны даты с 1970 года · [Проверка](ENVIRONMENT_BATCH.md) |
| `tostring` | — | FULL | `scalar.tostring.format` · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `tr` | — | PARTIAL | `tr` · базовый тип в архиве указан неполно (результат) · [Профиль](NUMERIC_BATCH.md) |
| `tsi` | — | PARTIAL | `tsi` · базовый тип в архиве указан неполно (аргументы x, результат) · [Профиль](NUMERIC_BATCH.md) |
| `valuewhen` | — | PARTIAL | `valuewhen` · базовый тип в архиве указан неполно (аргументы condition, source, результат) · [Профиль](NUMERIC_BATCH.md) |
| `variance` | — | PARTIAL | `variance` · базовый тип в архиве указан неполно (аргументы x, y, результат) · [Профиль](NUMERIC_BATCH.md) |
| `vwap` | — | PARTIAL | `vwap` · базовый тип в архиве указан неполно (аргументы x, результат) · [Профиль](NUMERIC_BATCH.md) |
| `vwma` | — | PARTIAL | `vwma` · базовый тип в архиве указан неполно (аргументы x, y, результат) · [Профиль](NUMERIC_BATCH.md) |
| `weekofyear` | — | PARTIAL | [Профиль](CALENDAR_ZONES.md) · только нумерация ISO 8601, правило недель на стыке лет в архиве не уточнено · [Проверка](ENVIRONMENT_BATCH.md) |
| `wma` | — | PARTIAL | `wma` · базовый тип в архиве указан неполно (аргументы x, y, результат) · [Профиль](NUMERIC_BATCH.md) |
| `wpr` | — | PARTIAL | `wpr` · архив содержит только имя, позиционная форма восстановлена по более поздней версии · [Профиль](NUMERIC_BATCH.md) |
| `year` | — | PARTIAL | `environment.year` · в архиве тип series без базового типа, приняты целые Unix-миллисекунды · [Проверка](ENVIRONMENT_BATCH.md) |

## Pine v3

| Функция | Перегрузка | Статус | Граница |
| --- | ---: | --- | --- |
| `abs` | 0 | PARTIAL | `numeric.abs` · в архиве нет типов параметров x · [Профиль](NUMERIC_BATCH.md) |
| `acos` | 0 | PARTIAL | `numeric.acos` · в архиве нет типов параметров x · [Профиль](NUMERIC_BATCH.md) |
| `alertcondition` | 0 | PARTIAL | `alerts.condition` · [Профиль](ALERTS.md) · события локального replay, только ограниченные константные выражения title и message · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `alma` | 0 | PARTIAL | `alma` · базовый тип в архиве указан неполно (аргументы series, результат) · [Профиль](NUMERIC_BATCH.md) |
| `asin` | 0 | PARTIAL | `numeric.asin` · в архиве нет типов параметров x · [Профиль](NUMERIC_BATCH.md) |
| `atan` | 0 | PARTIAL | `numeric.atan` · в архиве нет типов параметров x · [Профиль](NUMERIC_BATCH.md) |
| `atr` | 0 | PARTIAL | `atr` · базовый тип в архиве указан неполно (результат) · [Профиль](NUMERIC_BATCH.md) |
| `avg` | 0 | PARTIAL | `numeric.avg` · в архиве нет типов параметров x, y, z, a, b, c · [Профиль](NUMERIC_BATCH.md) |
| `barcolor` | 0 | FULL | `markers.barcolor` · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `barssince` | 0 | PARTIAL | `barssince` · базовый тип в архиве указан неполно (аргументы condition) · [Профиль](NUMERIC_BATCH.md) |
| `bgcolor` | 0 | FULL | `markers.bgcolor` · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `cci` | 0 | PARTIAL | `cci` · базовый тип в архиве указан неполно (аргументы source, результат) · [Профиль](NUMERIC_BATCH.md) |
| `ceil` | 0 | PARTIAL | `numeric.ceil` · в архиве нет типов параметров x · [Профиль](NUMERIC_BATCH.md) |
| `change` | 0 | PARTIAL | `change` · базовый тип в архиве указан неполно (аргументы source, результат) · [Профиль](NUMERIC_BATCH.md) |
| `cog` | 0 | PARTIAL | `cog` · базовый тип в архиве указан неполно (аргументы source, результат) · [Профиль](NUMERIC_BATCH.md) |
| `color` | 0 | FULL | `colors.new` · [Проверка](ENVIRONMENT_BATCH.md) |
| `correlation` | 0 | PARTIAL | `correlation` · базовый тип в архиве указан неполно (аргументы source_a, source_b, результат) · [Профиль](NUMERIC_BATCH.md) |
| `cos` | 0 | FULL | `numeric.cos` · [Профиль](NUMERIC_BATCH.md) |
| `cross` | 0 | PARTIAL | `cross` · базовый тип в архиве указан неполно (аргументы x, y) · [Профиль](NUMERIC_BATCH.md) |
| `crossover` | 0 | FULL | `crossover` · [Профиль](NUMERIC_BATCH.md) |
| `crossunder` | 0 | FULL | `crossunder` · [Профиль](NUMERIC_BATCH.md) |
| `cum` | 0 | PARTIAL | `cum` · базовый тип в архиве указан неполно (аргументы x, результат) · [Профиль](NUMERIC_BATCH.md) |
| `dayofmonth` | 0 | PARTIAL | `environment.dayofmonth` · в архиве тип series без базового типа, приняты целые Unix-миллисекунды · [Проверка](ENVIRONMENT_BATCH.md) |
| `dayofweek` | 0 | PARTIAL | `environment.dayofweek` · в архиве тип series без базового типа, приняты целые Unix-миллисекунды · [Проверка](ENVIRONMENT_BATCH.md) |
| `dev` | 0 | PARTIAL | `dev` · базовый тип в архиве указан неполно (аргументы source, результат) · [Профиль](NUMERIC_BATCH.md) |
| `ema` | 0 | PARTIAL | `ema` · базовый тип в архиве указан неполно (аргументы source, результат) · [Профиль](NUMERIC_BATCH.md) |
| `exp` | 0 | PARTIAL | `numeric.exp` · в архиве нет типов параметров x · [Профиль](NUMERIC_BATCH.md) |
| `falling` | 0 | PARTIAL | `falling` · базовый тип в архиве указан неполно (аргументы source) · [Профиль](NUMERIC_BATCH.md) |
| `fill` | 0 | FULL | `bands.fill_hline` / `bands.fill_plot` · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `fixnan` | 0 | PARTIAL | `series.fixnan` · [Версии, типы и пропуски](SCALAR_CASTS.md) · архив не задаёт точный тип аргументов x · [Проверка](ENVIRONMENT_BATCH.md) |
| `floor` | 0 | PARTIAL | `numeric.floor` · в архиве нет типов параметров x · [Профиль](NUMERIC_BATCH.md) |
| `heikinashi` | 0 | PARTIAL | [Профиль](HEIKIN_ASHI.md) · только одно преобразование обычного рынка, без вложенного синтетического источника · [Проверка](ENVIRONMENT_BATCH.md) |
| `highest` | 0 | PARTIAL | `highest` · базовый тип в архиве указан неполно (аргументы source, результат) · [Профиль](NUMERIC_BATCH.md) |
| `highestbars` | 0 | PARTIAL | `highestbars` · базовый тип в архиве указан неполно (аргументы source) · [Профиль](NUMERIC_BATCH.md) |
| `hline` | 0 | PARTIAL | `bands.hline` · [Профиль](LEGACY_CORE.md) · [Проверка](ENVIRONMENT_BATCH.md) · вместо числового значения linestyle принимаются только токены стиля · [Проверка](TRADING_BATCH.md) |
| `hour` | 0 | PARTIAL | `environment.hour` · в архиве тип series без базового типа, приняты целые Unix-миллисекунды · [Проверка](ENVIRONMENT_BATCH.md) |
| `iff` | 0 | PARTIAL | `legacy.iff` · архив не задаёт точный тип аргументов condition, then, _else · [Проверка](ENVIRONMENT_BATCH.md) |
| `input` | 0 | PARTIAL | [глобальное объявление, в том числе type=session](TRADING_SESSIONS.md) · [Проверка](ENVIRONMENT_BATCH.md) · только глобальное объявление, тип source выбирает одно из полей OHLCV · [Проверка](TRADING_BATCH.md) |
| `kagi` | 0 | PARTIAL | [Профиль](SYNTHETIC_TICKERS.md) · сегменты Kagi публикуются по подтверждённым разворотам без проекции открытой линии · [Проверка](ENVIRONMENT_BATCH.md) |
| `linebreak` | 0 | PARTIAL | [Профиль](SYNTHETIC_TICKERS.md) · не более 1000 линий, только подтверждённые свечи источника · [Проверка](ENVIRONMENT_BATCH.md) |
| `linreg` | 0 | PARTIAL | `linreg` · базовый тип в архиве указан неполно (аргументы source, результат) · [Профиль](NUMERIC_BATCH.md) |
| `log` | 0 | PARTIAL | `numeric.log` · в архиве нет типов параметров x · [Профиль](NUMERIC_BATCH.md) |
| `log10` | 0 | PARTIAL | `numeric.log10` · в архиве нет типов параметров x · [Профиль](NUMERIC_BATCH.md) |
| `lowest` | 0 | PARTIAL | `lowest` · базовый тип в архиве указан неполно (аргументы source, результат) · [Профиль](NUMERIC_BATCH.md) |
| `lowestbars` | 0 | PARTIAL | `lowestbars` · базовый тип в архиве указан неполно (аргументы source) · [Профиль](NUMERIC_BATCH.md) |
| `macd` | 0 | PARTIAL | `macd` · базовый тип в архиве указан неполно (аргументы source, результат) · [Профиль](NUMERIC_BATCH.md) |
| `max` | 0 | PARTIAL | `numeric.max` · архив задаёт два аргумента, OpenPine дополнительно допускает от 3 до 32 · [Профиль](NUMERIC_BATCH.md) |
| `min` | 0 | PARTIAL | `numeric.min` · архив задаёт два аргумента, OpenPine дополнительно допускает от 3 до 32 · [Профиль](NUMERIC_BATCH.md) |
| `minute` | 0 | PARTIAL | `environment.minute` · в архиве тип series без базового типа, приняты целые Unix-миллисекунды · [Проверка](ENVIRONMENT_BATCH.md) |
| `mom` | 0 | PARTIAL | `mom` · базовый тип в архиве указан неполно (аргументы source, результат) · [Профиль](NUMERIC_BATCH.md) |
| `month` | 0 | PARTIAL | `environment.month` · в архиве тип series без базового типа, приняты целые Unix-миллисекунды · [Проверка](ENVIRONMENT_BATCH.md) |
| `na` | 0 | PARTIAL | `numeric.na` · архив не задаёт точный тип аргументов x · [Проверка](ENVIRONMENT_BATCH.md) |
| `nz` | 0 | PARTIAL | `numeric.nz` · [Версии, типы и пропуски](SCALAR_CASTS.md) · архив не задаёт точный тип аргументов x · [Проверка](ENVIRONMENT_BATCH.md) |
| `offset` | 0 | FULL | [индекс прошлого бара через буфер истории](SCRIPT_OPERATIONS.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `percentile_linear_interpolation` | 0 | PARTIAL | `percentile_linear_interpolation` · базовый тип в архиве указан неполно (аргументы source, результат) · [Профиль](NUMERIC_BATCH.md) |
| `percentile_nearest_rank` | 0 | PARTIAL | `percentile_nearest_rank` · базовый тип в архиве указан неполно (аргументы source, результат) · [Профиль](NUMERIC_BATCH.md) |
| `percentrank` | 0 | PARTIAL | `percentrank` · базовый тип в архиве указан неполно (аргументы source, результат) · [Профиль](NUMERIC_BATCH.md) |
| `pivothigh` | 0 | PARTIAL | `pivothigh` · [Профиль](NUMERIC_BATCH.md) · базовый тип в архиве указан неполно (аргументы source, leftbars, rightbars, результат) · [Проверка](DEPTH_BATCH.md) |
| `pivotlow` | 0 | PARTIAL | `pivotlow` · [Профиль](NUMERIC_BATCH.md) · базовый тип в архиве указан неполно (аргументы source, leftbars, rightbars, результат) · [Проверка](DEPTH_BATCH.md) |
| `plot` | 0 | PARTIAL | `colors.plot` · [Проверка](ENVIRONMENT_BATCH.md) · ширина линии ограничена диапазоном 0–64 · [Проверка](TRADING_BATCH.md) |
| `plotarrow` | 0 | PARTIAL | `markers.plotarrow` · [Проверка](ENVIRONMENT_BATCH.md) · высота стрелок ограничена диапазоном 1–1000 пикселей · [Проверка](TRADING_BATCH.md) |
| `plotbar` | 0 | FULL | `ohlc.plotbar` · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `plotcandle` | 0 | FULL | `ohlc.plotcandle` · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `plotchar` | 0 | PARTIAL | `markers.plotchar` · [Проверка](ENVIRONMENT_BATCH.md) · текст ограничен 4096 символами, смещение от −10000 до 10000 · [Проверка](TRADING_BATCH.md) |
| `plotshape` | 0 | PARTIAL | `markers.plotshape` · [Проверка](ENVIRONMENT_BATCH.md) · текст ограничен 4096 символами, смещение от −10000 до 10000 · [Проверка](TRADING_BATCH.md) |
| `pointfigure` | 0 | PARTIAL | [Профиль](SYNTHETIC_TICKERS.md) · разворот ограничен 1000 клетками, без внутрисвечной последовательности тиков · [Проверка](ENVIRONMENT_BATCH.md) |
| `pow` | 0 | PARTIAL | `numeric.pow` · архив не уточняет доступность меняющейся степени, OpenPine принимает series · [Профиль](NUMERIC_BATCH.md) |
| `renko` | 0 | PARTIAL | [Профиль](SYNTHETIC_TICKERS.md) · до 4096 кирпичей на свечу, фитили реконструируются без истории тиков · [Проверка](ENVIRONMENT_BATCH.md) |
| `rising` | 0 | PARTIAL | `rising` · базовый тип в архиве указан неполно (аргументы source) · [Профиль](NUMERIC_BATCH.md) |
| `rma` | 0 | PARTIAL | `rma` · базовый тип в архиве указан неполно (аргументы source, результат) · [Профиль](NUMERIC_BATCH.md) |
| `roc` | 0 | PARTIAL | `roc` · базовый тип в архиве указан неполно (аргументы source, результат) · [Профиль](NUMERIC_BATCH.md) |
| `round` | 0 | PARTIAL | `numeric.round` · архив задаёт один аргумент, дополнительная форма OpenPine принимает точность от −15 до 15 · [Профиль](NUMERIC_BATCH.md) |
| `rsi` | 0 | PARTIAL | `rsi` · ранний архив не разделяет длину и ряд в y, при нулевых средних результат принят равным na · [Профиль](NUMERIC_BATCH.md) |
| `sar` | 0 | PARTIAL | `sar` · базовый тип в архиве указан неполно (результат) · [Профиль](NUMERIC_BATCH.md) |
| `second` | 0 | PARTIAL | `environment.second` · в архиве тип series без базового типа, приняты целые Unix-миллисекунды · [Проверка](ENVIRONMENT_BATCH.md) |
| `security` | 0 | PARTIAL | `context.request` · выражение ограничено подтверждёнными числовыми и логическими рядами и их кортежами · [Проверка](TRADING_BATCH.md) |
| `sign` | 0 | PARTIAL | `numeric.sign` · в архиве нет типов параметров x · [Профиль](NUMERIC_BATCH.md) |
| `sin` | 0 | FULL | `numeric.sin` · [Профиль](NUMERIC_BATCH.md) |
| `sma` | 0 | PARTIAL | `sma` · базовый тип в архиве указан неполно (аргументы source, результат) · [Профиль](NUMERIC_BATCH.md) |
| `sqrt` | 0 | PARTIAL | `numeric.sqrt` · в архиве нет типов параметров x · [Профиль](NUMERIC_BATCH.md) |
| `stdev` | 0 | PARTIAL | `stdev` · базовый тип в архиве указан неполно (аргументы source, результат) · [Профиль](NUMERIC_BATCH.md) |
| `stoch` | 0 | PARTIAL | `stoch` · базовый тип в архиве указан неполно (аргументы source, high, low, результат) · [Профиль](NUMERIC_BATCH.md) |
| `strategy` | 0 | PARTIAL | `simulation.strategy` · нет max_bars_back · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `strategy.cancel` | 0 | FULL | `simulation.cancel` · [Проверка](TRADING_BATCH.md) |
| `strategy.cancel_all` | 0 | FULL | `simulation.cancel_all` · [Проверка](TRADING_BATCH.md) |
| `strategy.close` | 0 | FULL | `simulation.close` · [Проверка](TRADING_BATCH.md) |
| `strategy.close_all` | 0 | FULL | `simulation.close_all` · [Проверка](TRADING_BATCH.md) |
| `strategy.entry` | 0 | PARTIAL | `simulation.entry_group` · несколько уровней OHLC у лотов требуют ненулевой очереди, иначе после открытия исполняется один вход · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `strategy.exit` | 0 | PARTIAL | `simulation.exit_extended` · выход без from_entry сопровождает позицию до закрытия, не моделируется конкуренция разнонаправленных отложенных входов · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `strategy.order` | 0 | PARTIAL | `simulation.order` · несколько уровней OHLC у лотов требуют ненулевой очереди, иначе после открытия исполняется один вход · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `strategy.risk.allow_entry_in` | 0 | FULL | `simulation.risk_allow_entry_in` · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `strategy.risk.max_cons_loss_days` | 0 | FULL | `simulation.risk_max_cons_loss_days` · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `strategy.risk.max_drawdown` | 0 | FULL | `simulation.risk_max_drawdown` · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `strategy.risk.max_intraday_filled_orders` | 0 | FULL | `simulation.risk_max_intraday_filled_orders` · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `strategy.risk.max_intraday_loss` | 0 | FULL | `simulation.risk_max_intraday_loss` · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `strategy.risk.max_position_size` | 0 | FULL | `simulation.risk_max_position_size` · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `study` | 0 | PARTIAL | `harness.indicator` · [Проверка](ENVIRONMENT_BATCH.md) · только автоматическая глубина истории (max_bars_back=0) · нет linktoseries · [Проверка](TRADING_BATCH.md) |
| `sum` | 0 | PARTIAL | `signals.sum` · тип integer не уточняет доступность меняющейся длины · [Профиль](NUMERIC_BATCH.md) |
| `swma` | 0 | PARTIAL | `swma` · базовый тип в архиве указан неполно (аргументы x, результат) · [Профиль](NUMERIC_BATCH.md) |
| `tan` | 0 | FULL | `numeric.tan` · [Профиль](NUMERIC_BATCH.md) |
| `tickerid` | 0 | PARTIAL | [профиль](MARKET_TICKERS.md) · явные session и adjustment требуют отсутствующих метаданных рынка · [Проверка](ENVIRONMENT_BATCH.md) |
| `time` | 0 | PARTIAL | текущий бар и [старшие периоды UTC](HIGHER_TIMEFRAMES.md) · [Торговые сессии](TRADING_SESSIONS.md) · явные сессии ограничены текущим минутным интервалом и выровненным началом окна · [Проверка](ENVIRONMENT_BATCH.md) |
| `timestamp` | 0 | PARTIAL | [Профиль](CALENDAR_ZONES.md) · повторяющийся или пропущенный час DST отклоняется, перенос переполненных полей отсутствует · [Проверка](ENVIRONMENT_BATCH.md) |
| `tostring` | 0 | FULL | `scalar.tostring.format` · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `tr` | 0 | PARTIAL | `tr` · базовый тип в архиве указан неполно (результат) · [Профиль](NUMERIC_BATCH.md) |
| `tsi` | 0 | PARTIAL | `tsi` · базовый тип в архиве указан неполно (аргументы source, результат) · [Профиль](NUMERIC_BATCH.md) |
| `valuewhen` | 0 | PARTIAL | `valuewhen` · базовый тип в архиве указан неполно (аргументы condition, source, occurrence, результат) · [Профиль](NUMERIC_BATCH.md) |
| `variance` | 0 | PARTIAL | `variance` · базовый тип в архиве указан неполно (аргументы source, результат) · [Профиль](NUMERIC_BATCH.md) |
| `vwap` | 0 | PARTIAL | `vwap` · базовый тип в архиве указан неполно (аргументы x, результат) · [Профиль](NUMERIC_BATCH.md) |
| `vwma` | 0 | PARTIAL | `vwma` · базовый тип в архиве указан неполно (аргументы source, результат) · [Профиль](NUMERIC_BATCH.md) |
| `weekofyear` | 0 | PARTIAL | [Профиль](CALENDAR_ZONES.md) · только нумерация ISO 8601, правило недель на стыке лет в архиве не уточнено · [Проверка](ENVIRONMENT_BATCH.md) |
| `wma` | 0 | PARTIAL | `wma` · базовый тип в архиве указан неполно (аргументы source, результат) · [Профиль](NUMERIC_BATCH.md) |
| `year` | 0 | PARTIAL | `environment.year` · в архиве тип series без базового типа, приняты целые Unix-миллисекунды · [Проверка](ENVIRONMENT_BATCH.md) |

## Pine v4

| Функция | Перегрузка | Статус | Граница |
| --- | ---: | --- | --- |
| `abs` | 0 | FULL | `numeric.abs` · [Профиль](NUMERIC_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `acos` | 0 | FULL | `numeric.acos` · [Профиль](NUMERIC_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `alert` | 0 | PARTIAL | `alerts.call` · [Профиль](ALERTS.md) · локальный replay с тремя режимами частоты, сообщение до 4096 байт UTF-8 · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `alertcondition` | 0 | PARTIAL | `alerts.condition` · [Профиль](ALERTS.md) · события локального replay, только ограниченные константные выражения title и message · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `alma` | 0 | FULL | `alma` · [Профиль](NUMERIC_BATCH.md) |
| `array.avg` | 0 | PARTIAL | `array.avg` · [Профиль](NUMERIC_BATCH.md) · в v4 архив перечисляет два результата, OpenPine возвращает float и для массива int · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.clear` | 0 | FULL | `array.clear` · [Профиль](NUMERIC_BATCH.md) |
| `array.concat` | 0 | FULL | `array.concat` · [Профиль](NUMERIC_BATCH.md) |
| `array.copy` | 0 | FULL | `array.copy` · [Профиль](NUMERIC_BATCH.md) |
| `array.covariance` | 0 | PARTIAL | `array.covariance` · [Профиль](NUMERIC_BATCH.md) · источники не определяют обработку пар с na и разной длины · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.fill` | 0 | FULL | `array.fill` · [Профиль](NUMERIC_BATCH.md) |
| `array.from` | 0 | FULL | `array.from` · [Профиль](NUMERIC_BATCH.md) |
| `array.get` | 0 | FULL | `array.get` · [Профиль](NUMERIC_BATCH.md) |
| `array.includes` | 0 | PARTIAL | `array.includes` · [Профиль](NUMERIC_BATCH.md) · архив не определяет совпадение пропусков и равенство ссылочных элементов · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.indexof` | 0 | PARTIAL | `array.indexof` · [Профиль](NUMERIC_BATCH.md) · архив не определяет совпадение пропусков и равенство ссылочных элементов · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.insert` | 0 | FULL | `array.insert` · [Профиль](NUMERIC_BATCH.md) |
| `array.join` | 0 | PARTIAL | `array.join` · [Профиль](NUMERIC_BATCH.md) · архив не уточняет строковое представление дробных чисел и пропусков · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.lastindexof` | 0 | PARTIAL | `array.lastindexof` · [Профиль](NUMERIC_BATCH.md) · архив не определяет совпадение пропусков и равенство ссылочных элементов · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.max` | 0 | FULL | `array.max` · [Профиль](NUMERIC_BATCH.md) |
| `array.median` | 0 | PARTIAL | `array.median` · [Профиль](NUMERIC_BATCH.md) · не определено округление дробной медианы для массива int · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.min` | 0 | FULL | `array.min` · [Профиль](NUMERIC_BATCH.md) |
| `array.mode` | 0 | FULL | `array.mode` · [Профиль](NUMERIC_BATCH.md) |
| `array.new_bool` | 0 | FULL | `array.new_bool` · [Профиль](NUMERIC_BATCH.md) |
| `array.new_box` | 0 | FULL | `array.new_box` · [Профиль](NUMERIC_BATCH.md) |
| `array.new_color` | 0 | FULL | `array.new_color` · [Профиль](NUMERIC_BATCH.md) |
| `array.new_float` | 0 | FULL | `array.new_float` · [Профиль](NUMERIC_BATCH.md) |
| `array.new_int` | 0 | FULL | `array.new_int` · [Профиль](NUMERIC_BATCH.md) |
| `array.new_label` | 0 | FULL | `array.new_label` · [Профиль](NUMERIC_BATCH.md) |
| `array.new_line` | 0 | FULL | `array.new_line` · [Профиль](NUMERIC_BATCH.md) |
| `array.new_string` | 0 | FULL | `array.new_string` · [Профиль](NUMERIC_BATCH.md) |
| `array.new_table` | 0 | FULL | `array.new_table` · [Профиль](NUMERIC_BATCH.md) |
| `array.pop` | 0 | FULL | `array.pop` · [Профиль](NUMERIC_BATCH.md) |
| `array.push` | 0 | FULL | `array.push` · [Профиль](NUMERIC_BATCH.md) |
| `array.range` | 0 | FULL | `array.range` · [Профиль](NUMERIC_BATCH.md) |
| `array.remove` | 0 | FULL | `array.remove` · [Профиль](NUMERIC_BATCH.md) |
| `array.reverse` | 0 | FULL | `array.reverse` · [Профиль](NUMERIC_BATCH.md) |
| `array.set` | 0 | FULL | `array.set` · [Профиль](NUMERIC_BATCH.md) |
| `array.shift` | 0 | FULL | `array.shift` · [Профиль](NUMERIC_BATCH.md) |
| `array.size` | 0 | FULL | `array.size` · [Профиль](NUMERIC_BATCH.md) |
| `array.slice` | 0 | PARTIAL | `array.slice` · [Профиль](NUMERIC_BATCH.md) · архив v4 не определяет границы вложенного окна при сокращении родителя · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.sort` | 0 | PARTIAL | `array.sort` · [Профиль](NUMERIC_BATCH.md) · v4 допускает также строки, но порядок na и пустых строк не задан · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.standardize` | 0 | PARTIAL | `array.standardize` · [Профиль](NUMERIC_BATCH.md) · источники не определяют результат при нулевом разбросе и округление int · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.stdev` | 0 | PARTIAL | `array.stdev` · [Профиль](NUMERIC_BATCH.md) · не определено округление дробного отклонения для массива int · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.sum` | 0 | FULL | `array.sum` · [Профиль](NUMERIC_BATCH.md) |
| `array.unshift` | 0 | FULL | `array.unshift` · [Профиль](NUMERIC_BATCH.md) |
| `array.variance` | 0 | PARTIAL | `array.variance` · [Профиль](NUMERIC_BATCH.md) · не определено округление дробной дисперсии для массива int · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `asin` | 0 | FULL | `numeric.asin` · [Профиль](NUMERIC_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `atan` | 0 | FULL | `numeric.atan` · [Профиль](NUMERIC_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `atr` | 0 | FULL | `atr` · [Профиль](NUMERIC_BATCH.md) |
| `avg` | 0 | FULL | `numeric.avg` · [Профиль](NUMERIC_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `barcolor` | 0 | FULL | `markers.barcolor` · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `barssince` | 0 | FULL | `barssince` · [Профиль](NUMERIC_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `bb` | 0 | FULL | `bb` · [Профиль](NUMERIC_BATCH.md) |
| `bbw` | 0 | FULL | `bbw` · [Профиль](NUMERIC_BATCH.md) |
| `bgcolor` | 0 | FULL | `markers.bgcolor` · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `bool` | 0 | FULL | `cast.bool` · [Версии, типы и пропуски](SCALAR_CASTS.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `box` | 0 | FULL | [приведение na или ссылки того же вида](SCRIPT_OPERATIONS.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `box.delete` | 0 | FULL | `box.delete` · [Проверка](ENVIRONMENT_BATCH.md) |
| `box.get_bottom` | 0 | FULL | `box.get_bottom` · [Проверка](ENVIRONMENT_BATCH.md) |
| `box.get_left` | 0 | FULL | `box.get_left` · [Проверка](ENVIRONMENT_BATCH.md) |
| `box.get_right` | 0 | FULL | `box.get_right` · [Проверка](ENVIRONMENT_BATCH.md) |
| `box.get_top` | 0 | FULL | `box.get_top` · [Проверка](ENVIRONMENT_BATCH.md) |
| `box.new` | 0 | FULL | `box.new_styled` · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `box.set_bgcolor` | 0 | FULL | `box.set_bgcolor` · [Проверка](ENVIRONMENT_BATCH.md) |
| `box.set_border_color` | 0 | FULL | `box.set_border_color` · [Проверка](ENVIRONMENT_BATCH.md) |
| `box.set_border_style` | 0 | FULL | `box.set_border_style` · [Проверка](ENVIRONMENT_BATCH.md) |
| `box.set_border_width` | 0 | FULL | `box.set_border_width` · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `box.set_bottom` | 0 | FULL | `box.set_bottom` · [Проверка](ENVIRONMENT_BATCH.md) |
| `box.set_extend` | 0 | FULL | `box.set_extend` · [Проверка](ENVIRONMENT_BATCH.md) |
| `box.set_left` | 0 | FULL | `box.set_left` · [Проверка](ENVIRONMENT_BATCH.md) |
| `box.set_lefttop` | 0 | FULL | `box.set_lefttop` · [Проверка](ENVIRONMENT_BATCH.md) |
| `box.set_right` | 0 | FULL | `box.set_right` · [Проверка](ENVIRONMENT_BATCH.md) |
| `box.set_rightbottom` | 0 | FULL | `box.set_rightbottom` · [Проверка](ENVIRONMENT_BATCH.md) |
| `box.set_top` | 0 | FULL | `box.set_top` · [Проверка](ENVIRONMENT_BATCH.md) |
| `cci` | 0 | FULL | `cci` · [Профиль](NUMERIC_BATCH.md) |
| `ceil` | 0 | FULL | `numeric.ceil` · [Профиль](NUMERIC_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `change` | 0 | FULL | `change` · [Профиль](NUMERIC_BATCH.md) |
| `cmo` | 0 | FULL | `cmo` · [Профиль](NUMERIC_BATCH.md) |
| `cog` | 0 | FULL | `cog` · [Профиль](NUMERIC_BATCH.md) |
| `color` | 0 | FULL | `colors.cast` · [Проверка](ENVIRONMENT_BATCH.md) |
| `color.b` | 0 | FULL | `colors.b` · [Проверка](ENVIRONMENT_BATCH.md) |
| `color.from_gradient` | 0 | PARTIAL | `colors.gradient` · требуются возрастающие границы, равные и обратные границы отклоняются · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `color.g` | 0 | FULL | `colors.g` · [Проверка](ENVIRONMENT_BATCH.md) |
| `color.new` | 0 | PARTIAL | `colors.new` · за пределами прозрачности 0–100 возникает ошибка, архив не задаёт результат · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `color.r` | 0 | FULL | `colors.r` · [Проверка](ENVIRONMENT_BATCH.md) |
| `color.rgb` | 0 | PARTIAL | `colors.rgb` · вне диапазонов RGB 0–255 и прозрачности 0–100 возникает ошибка, архив не задаёт результат · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `color.t` | 0 | FULL | `colors.t` · [Проверка](ENVIRONMENT_BATCH.md) |
| `correlation` | 0 | PARTIAL | `correlation` · [Профиль](NUMERIC_BATCH.md) · нулевая дисперсия и окно из одного значения дают na, архив не задаёт эти случаи · [Проверка](DEPTH_BATCH.md) |
| `cos` | 0 | FULL | `numeric.cos` · [Профиль](NUMERIC_BATCH.md) |
| `cross` | 0 | FULL | `cross` · [Профиль](NUMERIC_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `crossover` | 0 | FULL | `crossover` · [Профиль](NUMERIC_BATCH.md) |
| `crossunder` | 0 | FULL | `crossunder` · [Профиль](NUMERIC_BATCH.md) |
| `cum` | 0 | PARTIAL | `cum` · [Профиль](NUMERIC_BATCH.md) · справочник не уточняет накопление при последовательности na · [Проверка](DEPTH_BATCH.md) |
| `dayofmonth` | 0 | FULL | [Профиль](CALENDAR_ZONES.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `dayofweek` | 0 | FULL | [Профиль](CALENDAR_ZONES.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `dev` | 0 | FULL | `dev` · [Профиль](NUMERIC_BATCH.md) |
| `dividends` | 0 | PARTIAL | [корпоративные события](CORPORATE_ACTIONS.md) · фиксированный рынок и поле, флаги слияния не могут меняться в ходе исполнения · [Проверка](TRADING_BATCH.md) |
| `dmi` | 0 | FULL | `dmi` · [Профиль](NUMERIC_BATCH.md) |
| `earnings` | 0 | PARTIAL | [EPS](EARNINGS.md) · фиксированный рынок и поле, флаги слияния не могут меняться в ходе исполнения · [Проверка](TRADING_BATCH.md) |
| `ema` | 0 | FULL | `ema` · [Профиль](NUMERIC_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `exp` | 0 | FULL | `numeric.exp` · [Профиль](NUMERIC_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `falling` | 0 | FULL | `falling` · [Профиль](NUMERIC_BATCH.md) |
| `fill` | 0 | FULL | `bands.fill_hline` / `bands.fill_plot` · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `financial` | 0 | PARTIAL | [периоды и публикации](FINANCIAL.md) · четыре показателя, периоды FQ, FY и для потоков TTM · [Проверка](TRADING_BATCH.md) |
| `fixnan` | 0 | PARTIAL | `series.fixnan` · [Версии, типы и пропуски](SCALAR_CASTS.md) · архив не задаёт точный тип аргументов x · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `float` | 0 | FULL | `numeric.float` · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `floor` | 0 | FULL | `numeric.floor` · [Профиль](NUMERIC_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `heikinashi` | 0 | PARTIAL | [Профиль](HEIKIN_ASHI.md) · только одно преобразование обычного рынка, без вложенного синтетического источника · [Проверка](ENVIRONMENT_BATCH.md) |
| `highest` | 0 | FULL | `highest` · [Профиль](NUMERIC_BATCH.md) |
| `highestbars` | 0 | FULL | `highestbars` · [Профиль](NUMERIC_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `hline` | 0 | PARTIAL | `bands.hline` · [Профиль](LEGACY_CORE.md) · вместо числового значения linestyle принимаются только токены стиля · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `hma` | 0 | PARTIAL | `hma` · [Профиль](NUMERIC_BATCH.md) · для половины длины и корня принят целый результат с округлением вниз · [Проверка](DEPTH_BATCH.md) |
| `hour` | 0 | FULL | [Профиль](CALENDAR_ZONES.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `iff` | 0 | FULL | `legacy.iff` · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `input` | 0 | PARTIAL | [type=input.session](TRADING_SESSIONS.md) · [type=input.time](DATE_INPUTS.md) · только глобальное объявление, тип source выбирает одно из полей OHLCV · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `int` | 0 | FULL | `numeric.int` · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `kagi` | 0 | PARTIAL | [Профиль](SYNTHETIC_TICKERS.md) · сегменты Kagi публикуются по подтверждённым разворотам без проекции открытой линии · [Проверка](ENVIRONMENT_BATCH.md) |
| `kc` | 0 | FULL | `kc` · [Профиль](NUMERIC_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `kcw` | 0 | FULL | `kcw` · [Профиль](NUMERIC_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `label` | 0 | FULL | [приведение na или ссылки того же вида](SCRIPT_OPERATIONS.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `label.delete` | 0 | FULL | `label.delete` · [Проверка](ENVIRONMENT_BATCH.md) |
| `label.get_text` | 0 | FULL | `label.get_text` · [Проверка](ENVIRONMENT_BATCH.md) |
| `label.get_x` | 0 | FULL | `label.get_x` · [Проверка](ENVIRONMENT_BATCH.md) |
| `label.get_y` | 0 | FULL | `label.get_y` · [Проверка](ENVIRONMENT_BATCH.md) |
| `label.new` | 0 | PARTIAL | `label.new_text` · доступны все стили, но цвет по умолчанию и переменный yloc требуют сверки · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `label.set_color` | 0 | FULL | `label.set_color` · [Проверка](ENVIRONMENT_BATCH.md) |
| `label.set_size` | 0 | FULL | `label.set_size` · [Проверка](ENVIRONMENT_BATCH.md) |
| `label.set_style` | 0 | FULL | `label.set_style` · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `label.set_text` | 0 | FULL | `label.set_text` · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `label.set_textalign` | 0 | FULL | `label.set_textalign` · [Проверка](ENVIRONMENT_BATCH.md) |
| `label.set_textcolor` | 0 | FULL | `label.set_textcolor` · [Проверка](ENVIRONMENT_BATCH.md) |
| `label.set_tooltip` | 0 | FULL | `label.set_tooltip` · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `label.set_x` | 0 | FULL | `label.set_x` · [Проверка](ENVIRONMENT_BATCH.md) |
| `label.set_xloc` | 0 | FULL | `label.set_xloc` · [Проверка](ENVIRONMENT_BATCH.md) |
| `label.set_xy` | 0 | FULL | `label.set_xy` · [Проверка](ENVIRONMENT_BATCH.md) |
| `label.set_y` | 0 | FULL | `label.set_y` · [Проверка](ENVIRONMENT_BATCH.md) |
| `label.set_yloc` | 0 | FULL | `label.set_yloc` · [Проверка](ENVIRONMENT_BATCH.md) |
| `line` | 0 | FULL | [приведение na или ссылки того же вида](SCRIPT_OPERATIONS.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `line.delete` | 0 | FULL | `line.delete` · [Проверка](ENVIRONMENT_BATCH.md) |
| `line.get_price` | 0 | PARTIAL | `line.get_price` · архив не определяет результат для вертикали, отсутствующих координат и удалённого ID · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `line.get_x1` | 0 | FULL | `line.get_x1` · [Проверка](ENVIRONMENT_BATCH.md) |
| `line.get_x2` | 0 | FULL | `line.get_x2` · [Проверка](ENVIRONMENT_BATCH.md) |
| `line.get_y1` | 0 | FULL | `line.get_y1` · [Проверка](ENVIRONMENT_BATCH.md) |
| `line.get_y2` | 0 | FULL | `line.get_y2` · [Проверка](ENVIRONMENT_BATCH.md) |
| `line.new` | 0 | FULL | `line.new_styled` · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `line.set_color` | 0 | FULL | `line.set_color` · [Проверка](ENVIRONMENT_BATCH.md) |
| `line.set_extend` | 0 | FULL | `line.set_extend` · [Проверка](ENVIRONMENT_BATCH.md) |
| `line.set_style` | 0 | FULL | `line.set_style` · [Проверка](ENVIRONMENT_BATCH.md) |
| `line.set_width` | 0 | FULL | `line.set_width` · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `line.set_x1` | 0 | FULL | `line.set_x1` · [Проверка](ENVIRONMENT_BATCH.md) |
| `line.set_x2` | 0 | FULL | `line.set_x2` · [Проверка](ENVIRONMENT_BATCH.md) |
| `line.set_xloc` | 0 | FULL | `line.set_xloc` · [Проверка](ENVIRONMENT_BATCH.md) |
| `line.set_xy1` | 0 | FULL | `line.set_xy1` · [Проверка](ENVIRONMENT_BATCH.md) |
| `line.set_xy2` | 0 | FULL | `line.set_xy2` · [Проверка](ENVIRONMENT_BATCH.md) |
| `line.set_y1` | 0 | FULL | `line.set_y1` · [Проверка](ENVIRONMENT_BATCH.md) |
| `line.set_y2` | 0 | FULL | `line.set_y2` · [Проверка](ENVIRONMENT_BATCH.md) |
| `linebreak` | 0 | PARTIAL | [Профиль](SYNTHETIC_TICKERS.md) · не более 1000 линий, только подтверждённые свечи источника · [Проверка](ENVIRONMENT_BATCH.md) |
| `linreg` | 0 | FULL | `linreg` · [Профиль](NUMERIC_BATCH.md) |
| `log` | 0 | FULL | `numeric.log` · [Профиль](NUMERIC_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `log10` | 0 | FULL | `numeric.log10` · [Профиль](NUMERIC_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `lowest` | 0 | FULL | `lowest` · [Профиль](NUMERIC_BATCH.md) |
| `lowestbars` | 0 | FULL | `lowestbars` · [Профиль](NUMERIC_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `macd` | 0 | FULL | `macd` · [Профиль](NUMERIC_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `max` | 0 | FULL | `numeric.max` · [Профиль](NUMERIC_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `max_bars_back` | 0 | PARTIAL | `history.reserve` · [Границы исторического профиля](SCRIPT_OPERATIONS.md) · архив не раскрывает тип series, резервирование только для именованных чисел, bool и цвета · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `median` | 0 | PARTIAL | `median` · [Профиль](NUMERIC_BATCH.md) · при чётной длине округление дробной медианы целочисленного ряда не определено архивом · [Проверка](DEPTH_BATCH.md) |
| `mfi` | 0 | FULL | `mfi` · [Профиль](NUMERIC_BATCH.md) |
| `min` | 0 | FULL | `numeric.min` · [Профиль](NUMERIC_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `minute` | 0 | FULL | [Профиль](CALENDAR_ZONES.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `mode` | 0 | PARTIAL | `mode` · [Профиль](NUMERIC_BATCH.md) · базовый тип в архиве указан неполно (аргументы source) · [Проверка](DEPTH_BATCH.md) |
| `mom` | 0 | FULL | `mom` · [Профиль](NUMERIC_BATCH.md) |
| `month` | 0 | FULL | [Профиль](CALENDAR_ZONES.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `na` | 0 | PARTIAL | `numeric.na` · архив не задаёт точный тип аргументов x · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `nz` | 0 | PARTIAL | `numeric.nz` · [Версии, типы и пропуски](SCALAR_CASTS.md) · архив не задаёт точный тип аргументов x · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `offset` | 0 | FULL | [индекс прошлого бара через буфер истории](SCRIPT_OPERATIONS.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `percentile_linear_interpolation` | 0 | PARTIAL | `percentile_linear_interpolation` · [Профиль](NUMERIC_BATCH.md) · архив не определяет положение дробного ранга, OpenPine использует (length − 1) × p / 100 · [Проверка](DEPTH_BATCH.md) |
| `percentile_nearest_rank` | 0 | FULL | `percentile_nearest_rank` · [Профиль](NUMERIC_BATCH.md) |
| `percentrank` | 0 | FULL | `percentrank` · [Профиль](NUMERIC_BATCH.md) |
| `pivothigh` | 0 | PARTIAL | `pivothigh` · [Профиль](NUMERIC_BATCH.md) · базовый тип в архиве указан неполно (аргументы source, leftbars, rightbars) · [Проверка](DEPTH_BATCH.md) |
| `pivotlow` | 0 | PARTIAL | `pivotlow` · [Профиль](NUMERIC_BATCH.md) · базовый тип в архиве указан неполно (аргументы source, leftbars, rightbars) · [Проверка](DEPTH_BATCH.md) |
| `plot` | 0 | FULL | `colors.plot` · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `plotarrow` | 0 | FULL | `markers.plotarrow` · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `plotbar` | 0 | FULL | `ohlc.plotbar` · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `plotcandle` | 0 | FULL | `ohlc.plotcandle` · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `plotchar` | 0 | FULL | `markers.plotchar` · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `plotshape` | 0 | FULL | `markers.plotshape` · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `pointfigure` | 0 | PARTIAL | [Профиль](SYNTHETIC_TICKERS.md) · разворот ограничен 1000 клетками, без внутрисвечной последовательности тиков · [Проверка](ENVIRONMENT_BATCH.md) |
| `pow` | 0 | PARTIAL | `numeric.pow` · [Профиль](NUMERIC_BATCH.md) · архив не уточняет доступность меняющейся степени, OpenPine принимает series · [Проверка](DEPTH_BATCH.md) |
| `quandl` | 0 | PARTIAL | [Профиль](LIBRARY_ARCHIVES.md) · дневные закреплённые снимки, источник и идентификатор ряда фиксированы · [Проверка](TRADING_BATCH.md) |
| `random` | 0 | PARTIAL | `script.random` · [Профиль](NUMERIC_BATCH.md) · собственный генератор OpenPine с фиксированным seed по умолчанию, архив не задаёт последовательность · [Проверка](DEPTH_BATCH.md) |
| `range` | 0 | FULL | `range` · [Профиль](NUMERIC_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `renko` | 0 | PARTIAL | [Профиль](SYNTHETIC_TICKERS.md) · до 4096 кирпичей на свечу, фитили реконструируются без истории тиков · [Проверка](ENVIRONMENT_BATCH.md) |
| `rising` | 0 | FULL | `rising` · [Профиль](NUMERIC_BATCH.md) |
| `rma` | 0 | FULL | `rma` · [Профиль](NUMERIC_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `roc` | 0 | FULL | `roc` · [Профиль](NUMERIC_BATCH.md) |
| `round` | 0 | FULL | `numeric.round` · [Профиль](NUMERIC_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `round_to_mintick` | 0 | FULL | `environment.round_to_mintick` · [Профиль](NUMERIC_BATCH.md) |
| `rsi` | 0 | PARTIAL | `rsi` · [Профиль](NUMERIC_BATCH.md) · поддержаны длина и отношение рядов, при нулевых росте и снижении принят na · [Проверка](DEPTH_BATCH.md) |
| `sar` | 0 | FULL | `sar` · [Профиль](NUMERIC_BATCH.md) |
| `second` | 0 | FULL | [Профиль](CALENDAR_ZONES.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `security` | 0 | PARTIAL | `context.request` · выражение ограничено подтверждёнными числовыми и логическими рядами и их кортежами · [Проверка](TRADING_BATCH.md) |
| `sign` | 0 | FULL | `numeric.sign` · [Профиль](NUMERIC_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `sin` | 0 | FULL | `numeric.sin` · [Профиль](NUMERIC_BATCH.md) |
| `sma` | 0 | FULL | `sma` · [Профиль](NUMERIC_BATCH.md) |
| `splits` | 0 | PARTIAL | [корпоративные события](CORPORATE_ACTIONS.md) · фиксированный рынок и поле, флаги слияния не могут меняться в ходе исполнения · [Проверка](TRADING_BATCH.md) |
| `sqrt` | 0 | FULL | `numeric.sqrt` · [Профиль](NUMERIC_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `stdev` | 0 | FULL | `stdev` · [Профиль](NUMERIC_BATCH.md) |
| `stoch` | 0 | FULL | `stoch` · [Профиль](NUMERIC_BATCH.md) |
| `str.format` | 0 | PARTIAL | `strings.format` · [Профиль](STRING_FORMAT.md) · number, date и time с ограниченным набором пользовательских масок · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `str.length` | 0 | FULL | `scalar.length` · [Проверка](ENVIRONMENT_BATCH.md) |
| `str.replace_all` | 0 | FULL | `scalar.replace_all` · [Проверка](ENVIRONMENT_BATCH.md) |
| `str.split` | 0 | FULL | [массивы строк, объединение чисел, ограничения размера и работы](ARRAY_TEXT.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `strategy` | 0 | PARTIAL | `simulation.strategy_cycle` · нет max_bars_back, margin_long и margin_short · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `strategy.cancel` | 0 | FULL | `simulation.cancel` · [Проверка](TRADING_BATCH.md) |
| `strategy.cancel_all` | 0 | FULL | `simulation.cancel_all` · [Проверка](TRADING_BATCH.md) |
| `strategy.close` | 0 | PARTIAL | `simulation.close_partial` · alert_message при исполнении ограничен чистыми выражениями над полями бара, input и глобальными переменными · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `strategy.close_all` | 0 | PARTIAL | `simulation.close_all` · alert_message при исполнении ограничен чистыми выражениями над полями бара, input и глобальными переменными · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `strategy.entry` | 0 | PARTIAL | `simulation.entry_group` · несколько уровней OHLC у лотов требуют ненулевой очереди, иначе после открытия исполняется один вход · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `strategy.exit` | 0 | PARTIAL | `simulation.exit_extended` · выход без from_entry сопровождает позицию до закрытия, не моделируется конкуренция разнонаправленных отложенных входов · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `strategy.order` | 0 | PARTIAL | `simulation.order` · несколько уровней OHLC у лотов требуют ненулевой очереди, иначе после открытия исполняется один вход · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `strategy.risk.allow_entry_in` | 0 | FULL | `simulation.risk_allow_entry_in` · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `strategy.risk.max_cons_loss_days` | 0 | FULL | `simulation.risk_max_cons_loss_days` · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `strategy.risk.max_drawdown` | 0 | FULL | `simulation.risk_max_drawdown` · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `strategy.risk.max_intraday_filled_orders` | 0 | FULL | `simulation.risk_max_intraday_filled_orders` · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `strategy.risk.max_intraday_loss` | 0 | FULL | `simulation.risk_max_intraday_loss` · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `strategy.risk.max_position_size` | 0 | FULL | `simulation.risk_max_position_size` · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `string` | 0 | FULL | `cast.string` · [Версии, типы и пропуски](SCALAR_CASTS.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `study` | 0 | PARTIAL | `harness.indicator` · только автоматическая глубина истории (max_bars_back=0) · resolution и resolution_gaps только по умолчанию · нет linktoseries · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `sum` | 0 | FULL | `signals.sum` · [Профиль](NUMERIC_BATCH.md) |
| `supertrend` | 0 | FULL | `supertrend` · [Профиль](NUMERIC_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `swma` | 0 | FULL | `swma` · [Профиль](NUMERIC_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `table` | 0 | FULL | [приведение na или ссылки того же вида](SCRIPT_OPERATIONS.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `table.cell` | 0 | FULL | `table.cell_layout` · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `table.cell_set_bgcolor` | 0 | FULL | `table.cell_set_bgcolor` · [Проверка](ENVIRONMENT_BATCH.md) |
| `table.cell_set_height` | 0 | FULL | `table.cell_set_height` · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `table.cell_set_text` | 0 | FULL | `table.cell_set_text` · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `table.cell_set_text_color` | 0 | FULL | `table.cell_set_text_color` · [Проверка](ENVIRONMENT_BATCH.md) |
| `table.cell_set_text_halign` | 0 | FULL | `table.cell_set_text_halign` · [Проверка](ENVIRONMENT_BATCH.md) |
| `table.cell_set_text_size` | 0 | FULL | `table.cell_set_text_size` · [Проверка](ENVIRONMENT_BATCH.md) |
| `table.cell_set_text_valign` | 0 | FULL | `table.cell_set_text_valign` · [Проверка](ENVIRONMENT_BATCH.md) |
| `table.cell_set_width` | 0 | FULL | `table.cell_set_width` · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `table.clear` | 0 | FULL | `table.clear` · [Проверка](ENVIRONMENT_BATCH.md) |
| `table.delete` | 0 | PARTIAL | `table.delete` · устаревший ID игнорируется, преобразование всех ссылок в na не подтверждено · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `table.new` | 0 | PARTIAL | `table.new_styled` · `table.new_styled_overlay` поддерживает frame_color, frame_width, border_color, border_width, но действует лимит 256 ячеек · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `table.set_bgcolor` | 0 | FULL | `table.set_bgcolor` · [Проверка](ENVIRONMENT_BATCH.md) |
| `table.set_border_color` | 0 | FULL | `table.set_border_color` · [Проверка](ENVIRONMENT_BATCH.md) |
| `table.set_border_width` | 0 | FULL | `table.set_border_width` · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `table.set_frame_color` | 0 | FULL | `table.set_frame_color` · [Проверка](ENVIRONMENT_BATCH.md) |
| `table.set_frame_width` | 0 | FULL | `table.set_frame_width` · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `table.set_position` | 0 | FULL | `table.set_position` · [Проверка](ENVIRONMENT_BATCH.md) |
| `tan` | 0 | FULL | `numeric.tan` · [Профиль](NUMERIC_BATCH.md) |
| `tickerid` | 0 | PARTIAL | [профиль](MARKET_TICKERS.md) · явные session и adjustment требуют отсутствующих метаданных рынка · [Проверка](ENVIRONMENT_BATCH.md) |
| `time` | 0 | PARTIAL | текущий бар и [старшие периоды UTC](HIGHER_TIMEFRAMES.md) · [Торговые сессии](TRADING_SESSIONS.md) · явные сессии ограничены 1D, неоднозначные и пропущенные границы DST отклоняются · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `time_close` | 0 | PARTIAL | текущий бар и [старшие периоды UTC](HIGHER_TIMEFRAMES.md) · [Торговые сессии](TRADING_SESSIONS.md) · явные сессии ограничены 1D, неоднозначные и пропущенные границы DST отклоняются · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `timestamp` | 0 | PARTIAL | [Профиль](CALENDAR_ZONES.md) · [Константная дата](DATE_INPUTS.md) · строковая дата ограничена ISO или DD Mon YYYY и фиксированным смещением · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `todegrees` | 0 | FULL | `numeric.todegrees` · [Профиль](NUMERIC_BATCH.md) |
| `tonumber` | 0 | PARTIAL | `scalar.tonumber` · [Формы чисел и пределы](PRICE_TEXT.md) · архив v4 не уточняет допустимость экспоненты, OpenPine принимает 1e3 · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `toradians` | 0 | FULL | `numeric.toradians` · [Профиль](NUMERIC_BATCH.md) |
| `tostring` | 0 | FULL | `scalar.tostring.format` · [форматирование по шагу инструмента](TICK_PRICE.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `tr` | 0 | FULL | `tr` · [Профиль](NUMERIC_BATCH.md) |
| `tsi` | 0 | FULL | `tsi` · [Профиль](NUMERIC_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `valuewhen` | 0 | PARTIAL | `valuewhen` · [Профиль](NUMERIC_BATCH.md) · базовый тип в архиве указан неполно (аргументы condition, source, occurrence) · [Проверка](DEPTH_BATCH.md) |
| `variance` | 0 | FULL | `variance` · [Профиль](NUMERIC_BATCH.md) |
| `vwap` | 0 | PARTIAL | `vwap` · [Профиль](NUMERIC_BATCH.md) · расчёт с начала суток UTC, без отдельной биржевой сессии · [Проверка](DEPTH_BATCH.md) |
| `vwma` | 0 | PARTIAL | `vwma` · [Профиль](NUMERIC_BATCH.md) · в v4 OpenPine пропускает неполные пары цены и объёма, архив не задаёт выравнивание окон · [Проверка](DEPTH_BATCH.md) |
| `weekofyear` | 0 | PARTIAL | [Профиль](CALENDAR_ZONES.md) · только нумерация ISO 8601, правило недель на стыке лет в архиве не уточнено · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `wma` | 0 | FULL | `wma` · [Профиль](NUMERIC_BATCH.md) |
| `wpr` | 0 | FULL | `wpr` · [Профиль](NUMERIC_BATCH.md) |
| `year` | 0 | FULL | [Профиль](CALENDAR_ZONES.md) · [Проверка](ENVIRONMENT_BATCH.md) |

## Pine v5

| Функция | Перегрузка | Статус | Граница |
| --- | ---: | --- | --- |
| `alert` | 0 | PARTIAL | `alerts.call` · [Профиль](ALERTS.md) · локальный replay с тремя режимами частоты, сообщение до 4096 байт UTF-8 · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `alertcondition` | 0 | PARTIAL | `alerts.condition` · [Профиль](ALERTS.md) · события локального replay, только ограниченные константные выражения title и message · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.abs` | 0 | FULL | [array.abs](ARRAY_SCALARS.md) |
| `array.abs` | 1 | FULL | [array.abs](ARRAY_SCALARS.md) |
| `array.avg` | 0 | FULL | [array.avg](ARRAY_SCALARS.md) |
| `array.avg` | 1 | PARTIAL | `array.avg` · [Профиль](NUMERIC_BATCH.md) · источники не задают округление дробного результата для int · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.binary_search` | 0 | FULL | `array.binary_search` · [Профиль](NUMERIC_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `array.binary_search_leftmost` | 0 | PARTIAL | `array.binary_search_leftmost` · [Профиль](NUMERIC_BATCH.md) · в v5 не заданы крайние позиции при промахе за пределами массива · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.binary_search_rightmost` | 0 | PARTIAL | `array.binary_search_rightmost` · [Профиль](NUMERIC_BATCH.md) · в v5 не заданы крайние позиции при промахе за пределами массива · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.clear` | 0 | FULL | [array.clear](ARRAYS.md) |
| `array.concat` | 0 | FULL | [array.concat](ARRAYS.md) |
| `array.copy` | 0 | FULL | [array.copy](ARRAYS.md) |
| `array.covariance` | 0 | PARTIAL | `array.covariance` · [Профиль](NUMERIC_BATCH.md) · источники не определяют обработку пар с na и разной длины · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.every` | 0 | FULL | `array.every` · [Профиль](NUMERIC_BATCH.md) |
| `array.fill` | 0 | FULL | [array.fill](ARRAYS.md) |
| `array.first` | 0 | FULL | [array.first](ARRAYS.md) |
| `array.from` | 0 | FULL | `array.from` · [Профиль](NUMERIC_BATCH.md) · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.from` | 1 | FULL | [array.from](ARRAYS.md) |
| `array.from` | 10 | FULL | [array.from](ARRAYS.md) |
| `array.from` | 11 | FULL | [array.from](ARRAYS.md) |
| `array.from` | 2 | FULL | `array.from` · [Профиль](NUMERIC_BATCH.md) · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.from` | 3 | FULL | [array.from](ARRAYS.md) |
| `array.from` | 4 | FULL | [array.from](ARRAYS.md) |
| `array.from` | 5 | FULL | [array.from](ARRAYS.md) |
| `array.from` | 6 | FULL | [array.from](ARRAYS.md) |
| `array.from` | 7 | FULL | [array.from](ARRAYS.md) |
| `array.from` | 8 | FULL | [array.from](ARRAYS.md) |
| `array.from` | 9 | FULL | [array.from](ARRAYS.md) |
| `array.get` | 0 | FULL | [array.get](ARRAYS.md) |
| `array.includes` | 0 | PARTIAL | `array.includes` · [Профиль](NUMERIC_BATCH.md) · архив не определяет совпадение пропусков и равенство ссылочных элементов · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.indexof` | 0 | PARTIAL | `array.indexof` · [Профиль](NUMERIC_BATCH.md) · архив не определяет совпадение пропусков и равенство ссылочных элементов · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.insert` | 0 | FULL | [array.insert](ARRAYS.md) |
| `array.join` | 0 | PARTIAL | `array.join` · [Профиль](NUMERIC_BATCH.md) · архив не уточняет строковое представление дробных чисел и пропусков · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.last` | 0 | FULL | [array.last](ARRAYS.md) |
| `array.lastindexof` | 0 | PARTIAL | `array.lastindexof` · [Профиль](NUMERIC_BATCH.md) · архив не определяет совпадение пропусков и равенство ссылочных элементов · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.max` | 0 | FULL | [array.max](ARRAY_SCALARS.md) |
| `array.max` | 1 | FULL | [array.max](ARRAY_SCALARS.md) |
| `array.max` | 2 | FULL | `array.max` · [Профиль](NUMERIC_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `array.max` | 3 | FULL | `array.max` · [Профиль](NUMERIC_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `array.median` | 0 | FULL | [array.median](ARRAY_SCALARS.md) |
| `array.median` | 1 | PARTIAL | `array.median` · [Профиль](NUMERIC_BATCH.md) · источники не задают округление дробного результата для int · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.min` | 0 | FULL | [array.min](ARRAY_SCALARS.md) |
| `array.min` | 1 | FULL | [array.min](ARRAY_SCALARS.md) |
| `array.min` | 2 | FULL | `array.min` · [Профиль](NUMERIC_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `array.min` | 3 | FULL | `array.min` · [Профиль](NUMERIC_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `array.mode` | 0 | PARTIAL | `array.mode` · [Профиль](NUMERIC_BATCH.md) · руководство и справочник по-разному описывают случай без повторов · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.mode` | 1 | PARTIAL | `array.mode` · [Профиль](NUMERIC_BATCH.md) · руководство и справочник по-разному описывают случай без повторов · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.new<type>` | 0 | FULL | `array.new<type>` · [Профиль](NUMERIC_BATCH.md) · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.new_bool` | 0 | FULL | [array.new_bool](ARRAYS.md) |
| `array.new_box` | 0 | FULL | [array.new_box](ARRAYS.md) |
| `array.new_color` | 0 | FULL | [array.new_color](ARRAYS.md) |
| `array.new_float` | 0 | FULL | [array.new_float](ARRAYS.md) |
| `array.new_int` | 0 | FULL | [array.new_int](ARRAYS.md) |
| `array.new_label` | 0 | FULL | [array.new_label](ARRAYS.md) |
| `array.new_line` | 0 | FULL | [array.new_line](ARRAYS.md) |
| `array.new_linefill` | 0 | PARTIAL | `array.new_linefill` · [Профиль](NUMERIC_BATCH.md) · архив не задаёт значения по умолчанию для size и initial_value · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.new_string` | 0 | FULL | [array.new_string](ARRAYS.md) |
| `array.new_table` | 0 | FULL | [array.new_table](ARRAYS.md) |
| `array.percentile_linear_interpolation` | 0 | PARTIAL | `array.percentile_linear_interpolation` · [Профиль](NUMERIC_BATCH.md) · источники не задают точное соответствие процента соседним рангам · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.percentile_linear_interpolation` | 1 | PARTIAL | `array.percentile_linear_interpolation` · [Профиль](NUMERIC_BATCH.md) · источники не задают точное соответствие процента соседним рангам · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.percentile_nearest_rank` | 0 | FULL | [array.percentile_nearest_rank](ARRAY_SCALARS.md) |
| `array.percentile_nearest_rank` | 1 | FULL | [array.percentile_nearest_rank](ARRAY_SCALARS.md) |
| `array.percentrank` | 0 | FULL | [array.percentrank](ARRAY_SCALARS.md) |
| `array.percentrank` | 1 | PARTIAL | `array.percentrank` · [Профиль](NUMERIC_BATCH.md) · источники не задают округление дробного результата для int · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.pop` | 0 | FULL | [array.pop](ARRAYS.md) |
| `array.push` | 0 | FULL | [array.push](ARRAYS.md) |
| `array.range` | 0 | FULL | [array.range](ARRAY_SCALARS.md) |
| `array.range` | 1 | FULL | [array.range](ARRAY_SCALARS.md) |
| `array.remove` | 0 | FULL | [array.remove](ARRAYS.md) |
| `array.reverse` | 0 | FULL | [array.reverse](ARRAYS.md) |
| `array.set` | 0 | FULL | [array.set](ARRAYS.md) |
| `array.shift` | 0 | FULL | [array.shift](ARRAYS.md) |
| `array.size` | 0 | FULL | [array.size](ARRAYS.md) |
| `array.slice` | 0 | PARTIAL | `array.slice` · [Профиль](NUMERIC_BATCH.md) · граничные случаи вложенных окон и сокращения родителя требуют сверки · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.some` | 0 | FULL | `array.some` · [Профиль](NUMERIC_BATCH.md) |
| `array.sort` | 0 | PARTIAL | `array.sort` · [Профиль](NUMERIC_BATCH.md) · архив v5 не определяет порядок na и пустых строк · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.sort_indices` | 0 | PARTIAL | `array.sort_indices` · [Профиль](NUMERIC_BATCH.md) · архив v5 не определяет порядок na и пустых строк · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.standardize` | 0 | PARTIAL | `array.standardize` · [Профиль](NUMERIC_BATCH.md) · источники не определяют результат при нулевом разбросе и округление int · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.standardize` | 1 | PARTIAL | `array.standardize` · [Профиль](NUMERIC_BATCH.md) · источники не определяют результат при нулевом разбросе и округление int · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.stdev` | 0 | FULL | [array.stdev](ARRAY_SCALARS.md) |
| `array.stdev` | 1 | PARTIAL | `array.stdev` · [Профиль](NUMERIC_BATCH.md) · источники не задают округление дробного результата для int · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.sum` | 0 | FULL | [array.sum](ARRAY_SCALARS.md) |
| `array.sum` | 1 | FULL | [array.sum](ARRAY_SCALARS.md) |
| `array.unshift` | 0 | FULL | [array.unshift](ARRAYS.md) |
| `array.variance` | 0 | FULL | [array.variance](ARRAY_SCALARS.md) |
| `array.variance` | 1 | PARTIAL | `array.variance` · [Профиль](NUMERIC_BATCH.md) · источники не задают округление дробного результата для int · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `barcolor` | 0 | FULL | `markers.barcolor` · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `bgcolor` | 0 | FULL | `markers.bgcolor` · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `bool` | 0 | PARTIAL | [Профиль](SCALAR_COLORS.md) · архив включает input и simple числа в const-форму, движок сохраняет квалификатор · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `bool` | 1 | FULL | [bool](SCALAR_COLORS.md) |
| `bool` | 2 | FULL | [bool](SCALAR_COLORS.md) |
| `bool` | 3 | PARTIAL | [Профиль](SCALAR_COLORS.md) · преобразование числового пропуска в series bool даёт na, архив не задаёт этот результат · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `box` | 0 | FULL | [приведение na или ссылки того же вида](SCRIPT_OPERATIONS.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `box.copy` | 0 | FULL | [box.copy](DRAWING_CORE.md) · вызов через объект |
| `box.delete` | 0 | FULL | [box.delete](DRAWING_CORE.md) · вызов через объект |
| `box.get_bottom` | 0 | FULL | [box.get_bottom](DRAWING_CORE.md) · вызов через объект |
| `box.get_left` | 0 | FULL | [box.get_left](DRAWING_CORE.md) · вызов через объект |
| `box.get_right` | 0 | FULL | [box.get_right](DRAWING_CORE.md) · вызов через объект |
| `box.get_top` | 0 | FULL | [box.get_top](DRAWING_CORE.md) · вызов через объект |
| `box.new` | 0 | FULL | [Профиль](DRAWING_CORE.md) · [Проверка](DEPTH_BATCH.md) |
| `box.new` | 1 | FULL | [Профиль](DRAWING_CORE.md) · [Проверка](DEPTH_BATCH.md) |
| `box.set_bgcolor` | 0 | FULL | [box.set_bgcolor](DRAWING_CORE.md) · вызов через объект |
| `box.set_border_color` | 0 | FULL | [box.set_border_color](DRAWING_CORE.md) · вызов через объект |
| `box.set_border_style` | 0 | FULL | [box.set_border_style](DRAWING_CORE.md) · вызов через объект |
| `box.set_border_width` | 0 | FULL | [Профиль](DRAWING_CORE.md) · [Проверка](DEPTH_BATCH.md) · вызов через объект |
| `box.set_bottom` | 0 | FULL | [box.set_bottom](DRAWING_CORE.md) · вызов через объект |
| `box.set_bottom_right_point` | 0 | FULL | [box.set_bottom_right_point](DRAWING_CORE.md) · вызов через объект |
| `box.set_extend` | 0 | FULL | [box.set_extend](DRAWING_CORE.md) · вызов через объект |
| `box.set_left` | 0 | FULL | [box.set_left](DRAWING_CORE.md) · вызов через объект |
| `box.set_lefttop` | 0 | FULL | [box.set_lefttop](DRAWING_CORE.md) · вызов через объект |
| `box.set_right` | 0 | FULL | [box.set_right](DRAWING_CORE.md) · вызов через объект |
| `box.set_rightbottom` | 0 | FULL | [box.set_rightbottom](DRAWING_CORE.md) · вызов через объект |
| `box.set_text` | 0 | FULL | [Профиль](DRAWING_CORE.md) · [Проверка](DEPTH_BATCH.md) · вызов через объект |
| `box.set_text_color` | 0 | FULL | [box.set_text_color](DRAWING_CORE.md) · вызов через объект |
| `box.set_text_font_family` | 0 | FULL | [box.set_text_font_family](DRAWING_CORE.md) · вызов через объект |
| `box.set_text_halign` | 0 | FULL | [box.set_text_halign](DRAWING_CORE.md) · вызов через объект |
| `box.set_text_size` | 0 | FULL | [box.set_text_size](DRAWING_CORE.md) · вызов через объект |
| `box.set_text_valign` | 0 | FULL | [box.set_text_valign](DRAWING_CORE.md) · вызов через объект |
| `box.set_text_wrap` | 0 | FULL | [box.set_text_wrap](DRAWING_CORE.md) · вызов через объект |
| `box.set_top` | 0 | FULL | [box.set_top](DRAWING_CORE.md) · вызов через объект |
| `box.set_top_left_point` | 0 | FULL | [box.set_top_left_point](DRAWING_CORE.md) · вызов через объект |
| `chart.point.copy` | 0 | FULL | `chart.point.copy` · [Проверка](ENVIRONMENT_BATCH.md) |
| `chart.point.from_index` | 0 | FULL | [chart.point.from_index](CHART_POINTS.md) |
| `chart.point.from_time` | 0 | FULL | [chart.point.from_time](CHART_POINTS.md) |
| `chart.point.new` | 0 | FULL | `chart.point.new` · [Проверка](ENVIRONMENT_BATCH.md) |
| `chart.point.now` | 0 | FULL | `chart.point.now` · [Проверка](ENVIRONMENT_BATCH.md) |
| `color` | 0 | FULL | [color](SCALAR_COLORS.md) |
| `color` | 1 | FULL | [color](SCALAR_COLORS.md) |
| `color` | 2 | FULL | [color](SCALAR_COLORS.md) |
| `color` | 3 | FULL | [color](SCALAR_COLORS.md) |
| `color.b` | 0 | FULL | [color.b](SCALAR_COLORS.md) |
| `color.b` | 1 | FULL | [color.b](SCALAR_COLORS.md) |
| `color.b` | 2 | FULL | [color.b](SCALAR_COLORS.md) |
| `color.b` | 3 | FULL | [color.b](SCALAR_COLORS.md) |
| `color.from_gradient` | 0 | PARTIAL | [Профиль](SCALAR_COLORS.md) · требуются возрастающие границы, равные и обратные границы отклоняются · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `color.g` | 0 | FULL | [color.g](SCALAR_COLORS.md) |
| `color.g` | 1 | FULL | [color.g](SCALAR_COLORS.md) |
| `color.g` | 2 | FULL | [color.g](SCALAR_COLORS.md) |
| `color.g` | 3 | FULL | [color.g](SCALAR_COLORS.md) |
| `color.new` | 0 | PARTIAL | [Профиль](SCALAR_COLORS.md) · за пределами прозрачности 0–100 возникает ошибка, архив не задаёт результат · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `color.new` | 1 | PARTIAL | [Профиль](SCALAR_COLORS.md) · за пределами прозрачности 0–100 возникает ошибка, архив не задаёт результат · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `color.new` | 2 | PARTIAL | [Профиль](SCALAR_COLORS.md) · за пределами прозрачности 0–100 возникает ошибка, архив не задаёт результат · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `color.new` | 3 | PARTIAL | [Профиль](SCALAR_COLORS.md) · за пределами прозрачности 0–100 возникает ошибка, архив не задаёт результат · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `color.r` | 0 | FULL | [color.r](SCALAR_COLORS.md) |
| `color.r` | 1 | FULL | [color.r](SCALAR_COLORS.md) |
| `color.r` | 2 | FULL | [color.r](SCALAR_COLORS.md) |
| `color.r` | 3 | FULL | [color.r](SCALAR_COLORS.md) |
| `color.rgb` | 0 | PARTIAL | [Профиль](SCALAR_COLORS.md) · вне диапазонов RGB 0–255 и прозрачности 0–100 возникает ошибка, архив не задаёт результат · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `color.rgb` | 1 | PARTIAL | [Профиль](SCALAR_COLORS.md) · вне диапазонов RGB 0–255 и прозрачности 0–100 возникает ошибка, архив не задаёт результат · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `color.rgb` | 2 | PARTIAL | [Профиль](SCALAR_COLORS.md) · вне диапазонов RGB 0–255 и прозрачности 0–100 возникает ошибка, архив не задаёт результат · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `color.rgb` | 3 | PARTIAL | [Профиль](SCALAR_COLORS.md) · вне диапазонов RGB 0–255 и прозрачности 0–100 возникает ошибка, архив не задаёт результат · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `color.t` | 0 | FULL | [color.t](SCALAR_COLORS.md) |
| `color.t` | 1 | FULL | [color.t](SCALAR_COLORS.md) |
| `color.t` | 2 | FULL | [color.t](SCALAR_COLORS.md) |
| `color.t` | 3 | FULL | [color.t](SCALAR_COLORS.md) |
| `dayofmonth` | 0 | FULL | `environment.dayofmonth` · [Проверка](ENVIRONMENT_BATCH.md) |
| `dayofmonth` | 1 | FULL | [Профиль](CALENDAR_ZONES.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `dayofweek` | 0 | FULL | `environment.dayofweek` · [Проверка](ENVIRONMENT_BATCH.md) |
| `dayofweek` | 1 | FULL | [Профиль](CALENDAR_ZONES.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `fill` | 0 | FULL | `bands.gradient_plot` · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `fill` | 1 | FULL | `bands.fill_hline` · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `fill` | 2 | FULL | `bands.fill_plot` · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `fixnan` | 0 | FULL | [fixnan](SCALAR_COLORS.md) |
| `fixnan` | 1 | FULL | [fixnan](SCALAR_COLORS.md) |
| `fixnan` | 2 | FULL | [fixnan](SCALAR_COLORS.md) |
| `fixnan` | 3 | FULL | [fixnan](SCALAR_COLORS.md) |
| `float` | 0 | FULL | [float](SCALAR_COLORS.md) |
| `float` | 1 | FULL | [float](SCALAR_COLORS.md) |
| `float` | 2 | FULL | [float](SCALAR_COLORS.md) |
| `float` | 3 | FULL | [float](SCALAR_COLORS.md) |
| `hline` | 0 | FULL | `bands.hline` · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `hour` | 0 | FULL | `environment.hour` · [Проверка](ENVIRONMENT_BATCH.md) |
| `hour` | 1 | FULL | [Профиль](CALENDAR_ZONES.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `indicator` | 0 | PARTIAL | `harness.indicator` · [Профиль](DYNAMIC_REQUESTS.md) · только значения по умолчанию для max_bars_back, timeframe, timeframe_gaps и calc_bars_count · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `input` | 0 | FULL | [Настройки](INPUTS.md) · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `input` | 1 | FULL | [Настройки](INPUTS.md) · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `input` | 2 | FULL | [Настройки](INPUTS.md) · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `input` | 3 | FULL | [Настройки](INPUTS.md) · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `input` | 4 | FULL | [Настройки](INPUTS.md) · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `input` | 5 | PARTIAL | [Настройки](INPUTS.md) · источник OHLCV, hl2, hlc3, ohlc4 или hlcc4, без рядов другого скрипта · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `input.bool` | 0 | FULL | [Настройки](INPUTS.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `input.color` | 0 | FULL | [Настройки](INPUTS.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `input.enum` | 0 | FULL | [Настройки](INPUTS.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `input.float` | 0 | FULL | [Настройки](INPUTS.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `input.float` | 1 | FULL | [Настройки](INPUTS.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `input.int` | 0 | FULL | [Настройки](INPUTS.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `input.int` | 1 | FULL | [Настройки](INPUTS.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `input.price` | 0 | FULL | [Настройки](INPUTS.md) · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `input.session` | 0 | PARTIAL | [глобальный параметр расписания](TRADING_SESSIONS.md) · ввод расписания ограничен синтаксисом локального календаря · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `input.source` | 0 | PARTIAL | [Настройки](INPUTS.md) · источник OHLCV, hl2, hlc3, ohlc4 или hlcc4, без рядов другого скрипта · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `input.string` | 0 | FULL | [Настройки](INPUTS.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `input.symbol` | 0 | PARTIAL | [Настройки](INPUTS.md) · значения ограничены форматом закреплённых инструментов и интервалов · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `input.text_area` | 0 | FULL | [Настройки](INPUTS.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `input.time` | 0 | FULL | [константная дата, параметры запуска и поле UTC](DATE_INPUTS.md) · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `input.timeframe` | 0 | PARTIAL | [Настройки](INPUTS.md) · значения ограничены форматом закреплённых инструментов и интервалов · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `int` | 0 | FULL | [Профиль](SCALAR_COLORS.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `int` | 1 | FULL | [Профиль](SCALAR_COLORS.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `int` | 2 | FULL | [Профиль](SCALAR_COLORS.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `int` | 3 | FULL | [Профиль](SCALAR_COLORS.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `label` | 0 | FULL | [приведение na или ссылки того же вида](SCRIPT_OPERATIONS.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `label.copy` | 0 | FULL | [label.copy](DRAWING_CORE.md) · вызов через объект |
| `label.delete` | 0 | FULL | [label.delete](DRAWING_CORE.md) · вызов через объект |
| `label.get_text` | 0 | FULL | [label.get_text](DRAWING_CORE.md) · вызов через объект |
| `label.get_x` | 0 | FULL | [label.get_x](DRAWING_CORE.md) · вызов через объект |
| `label.get_y` | 0 | FULL | [label.get_y](DRAWING_CORE.md) · вызов через объект |
| `label.new` | 0 | PARTIAL | [Профиль](DRAWING_CORE.md) · доступны все стили, но цвет по умолчанию и переменный yloc требуют сверки · [Проверка](DEPTH_BATCH.md) |
| `label.new` | 1 | PARTIAL | [Профиль](DRAWING_CORE.md) · доступны все стили, но цвет по умолчанию и переменный yloc требуют сверки · [Проверка](DEPTH_BATCH.md) |
| `label.set_color` | 0 | FULL | [label.set_color](DRAWING_CORE.md) · вызов через объект |
| `label.set_point` | 0 | FULL | [label.set_point](DRAWING_CORE.md) · вызов через объект |
| `label.set_size` | 0 | FULL | [Профиль](DRAWING_CORE.md) · [Проверка](DEPTH_BATCH.md) · вызов через объект |
| `label.set_style` | 0 | FULL | [Профиль](DRAWING_CORE.md) · [Проверка](DEPTH_BATCH.md) · вызов через объект |
| `label.set_text` | 0 | FULL | [Профиль](DRAWING_CORE.md) · [Проверка](DEPTH_BATCH.md) · вызов через объект |
| `label.set_text_font_family` | 0 | FULL | [label.set_text_font_family](DRAWING_CORE.md) · вызов через объект |
| `label.set_textalign` | 0 | FULL | [label.set_textalign](DRAWING_CORE.md) · вызов через объект |
| `label.set_textcolor` | 0 | FULL | [label.set_textcolor](DRAWING_CORE.md) · вызов через объект |
| `label.set_tooltip` | 0 | FULL | [Профиль](DRAWING_CORE.md) · [Проверка](DEPTH_BATCH.md) · вызов через объект |
| `label.set_x` | 0 | FULL | [label.set_x](DRAWING_CORE.md) · вызов через объект |
| `label.set_xloc` | 0 | FULL | [label.set_xloc](DRAWING_CORE.md) · вызов через объект |
| `label.set_xy` | 0 | FULL | [label.set_xy](DRAWING_CORE.md) · вызов через объект |
| `label.set_y` | 0 | FULL | [label.set_y](DRAWING_CORE.md) · вызов через объект |
| `label.set_yloc` | 0 | FULL | [label.set_yloc](DRAWING_CORE.md) · вызов через объект |
| `library` | 0 | PARTIAL | локальный импорт типизированных функций · [Профиль](LIBRARY_ARCHIVES.md) |
| `line` | 0 | FULL | [приведение na или ссылки того же вида](SCRIPT_OPERATIONS.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `line.copy` | 0 | FULL | [line.copy](DRAWING_CORE.md) · вызов через объект |
| `line.delete` | 0 | FULL | [line.delete](DRAWING_CORE.md) · вызов через объект |
| `line.get_price` | 0 | PARTIAL | [Профиль](DRAWING_CORE.md) · архив не определяет результат для вертикали, отсутствующих координат и удалённого ID · [Проверка](DEPTH_BATCH.md) · вызов через объект |
| `line.get_x1` | 0 | FULL | [line.get_x1](DRAWING_CORE.md) · вызов через объект |
| `line.get_x2` | 0 | FULL | [line.get_x2](DRAWING_CORE.md) · вызов через объект |
| `line.get_y1` | 0 | FULL | [line.get_y1](DRAWING_CORE.md) · вызов через объект |
| `line.get_y2` | 0 | FULL | [line.get_y2](DRAWING_CORE.md) · вызов через объект |
| `line.new` | 0 | FULL | [Профиль](DRAWING_CORE.md) · [Проверка](DEPTH_BATCH.md) |
| `line.new` | 1 | FULL | [Профиль](DRAWING_CORE.md) · [Проверка](DEPTH_BATCH.md) |
| `line.set_color` | 0 | FULL | [line.set_color](DRAWING_CORE.md) · вызов через объект |
| `line.set_extend` | 0 | FULL | [line.set_extend](DRAWING_CORE.md) · вызов через объект |
| `line.set_first_point` | 0 | FULL | [line.set_first_point](DRAWING_CORE.md) · вызов через объект |
| `line.set_second_point` | 0 | FULL | [line.set_second_point](DRAWING_CORE.md) · вызов через объект |
| `line.set_style` | 0 | FULL | [line.set_style](DRAWING_CORE.md) · вызов через объект |
| `line.set_width` | 0 | FULL | [Профиль](DRAWING_CORE.md) · [Проверка](DEPTH_BATCH.md) · вызов через объект |
| `line.set_x1` | 0 | FULL | [line.set_x1](DRAWING_CORE.md) · вызов через объект |
| `line.set_x2` | 0 | FULL | [line.set_x2](DRAWING_CORE.md) · вызов через объект |
| `line.set_xloc` | 0 | FULL | [line.set_xloc](DRAWING_CORE.md) · вызов через объект |
| `line.set_xy1` | 0 | FULL | [line.set_xy1](DRAWING_CORE.md) · вызов через объект |
| `line.set_xy2` | 0 | FULL | [line.set_xy2](DRAWING_CORE.md) · вызов через объект |
| `line.set_y1` | 0 | FULL | [line.set_y1](DRAWING_CORE.md) · вызов через объект |
| `line.set_y2` | 0 | FULL | [line.set_y2](DRAWING_CORE.md) · вызов через объект |
| `linefill` | 0 | FULL | [приведение na или ссылки того же вида](SCRIPT_OPERATIONS.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `linefill.delete` | 0 | FULL | [linefill.delete](DRAWING_CORE.md) · вызов через объект |
| `linefill.get_line1` | 0 | FULL | [linefill.get_line1](DRAWING_CORE.md) · вызов через объект |
| `linefill.get_line2` | 0 | FULL | [linefill.get_line2](DRAWING_CORE.md) · вызов через объект |
| `linefill.new` | 0 | PARTIAL | [Профиль](DRAWING_CORE.md) · OpenPine считает переставленную пару той же заливкой, архив не определяет обратный порядок и смешанные панели · [Проверка](DEPTH_BATCH.md) |
| `linefill.set_color` | 0 | FULL | [linefill.set_color](DRAWING_CORE.md) · вызов через объект |
| `log.error` | 0 | FULL | `diagnostic.log_error` · [Проверка](ENVIRONMENT_BATCH.md) |
| `log.error` | 1 | FULL | `diagnostic.log_error` · [Профиль](SCRIPT_OPERATIONS.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `log.info` | 0 | FULL | `diagnostic.log_info` · [Проверка](ENVIRONMENT_BATCH.md) |
| `log.info` | 1 | FULL | `diagnostic.log_info` · [Профиль](SCRIPT_OPERATIONS.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `log.warning` | 0 | FULL | `diagnostic.log_warning` · [Проверка](ENVIRONMENT_BATCH.md) |
| `log.warning` | 1 | FULL | `diagnostic.log_warning` · [Профиль](SCRIPT_OPERATIONS.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `map.clear` | 0 | FULL | [закрытый набор типов и лимиты коллекции](MAPS.md) · [Проверка](TRADING_BATCH.md) |
| `map.contains` | 0 | FULL | [закрытый набор типов и лимиты коллекции](MAPS.md) · [Проверка](TRADING_BATCH.md) |
| `map.copy` | 0 | FULL | [закрытый набор типов и лимиты коллекции](MAPS.md) · [Проверка](TRADING_BATCH.md) |
| `map.get` | 0 | FULL | [закрытый набор типов и лимиты коллекции](MAPS.md) · [Проверка](TRADING_BATCH.md) |
| `map.keys` | 0 | FULL | [закрытый набор типов и лимиты коллекции](MAPS.md) · [Проверка](TRADING_BATCH.md) |
| `map.new<type,type>` | 0 | FULL | [закрытый набор типов и лимиты коллекции](MAPS.md) · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `map.put` | 0 | FULL | [закрытый набор типов и лимиты коллекции](MAPS.md) · [Проверка](TRADING_BATCH.md) |
| `map.put_all` | 0 | FULL | [закрытый набор типов и лимиты коллекции](MAPS.md) · [Проверка](TRADING_BATCH.md) |
| `map.remove` | 0 | FULL | [закрытый набор типов и лимиты коллекции](MAPS.md) · [Проверка](TRADING_BATCH.md) |
| `map.size` | 0 | FULL | [закрытый набор типов и лимиты коллекции](MAPS.md) · [Проверка](TRADING_BATCH.md) |
| `map.values` | 0 | FULL | [закрытый набор типов и лимиты коллекции](MAPS.md) · [Проверка](TRADING_BATCH.md) |
| `math.abs` | 0 | FULL | [numeric.abs](MATH_SCALARS.md) |
| `math.abs` | 1 | FULL | [numeric.abs](MATH_SCALARS.md) |
| `math.abs` | 2 | FULL | [numeric.abs](MATH_SCALARS.md) |
| `math.abs` | 3 | FULL | [numeric.abs](MATH_SCALARS.md) |
| `math.abs` | 4 | FULL | [numeric.abs](MATH_SCALARS.md) |
| `math.abs` | 5 | FULL | [numeric.abs](MATH_SCALARS.md) |
| `math.abs` | 6 | FULL | [numeric.abs](MATH_SCALARS.md) |
| `math.abs` | 7 | FULL | [numeric.abs](MATH_SCALARS.md) |
| `math.acos` | 0 | FULL | [numeric.acos](MATH_SCALARS.md) |
| `math.acos` | 1 | FULL | [numeric.acos](MATH_SCALARS.md) |
| `math.acos` | 2 | FULL | [numeric.acos](MATH_SCALARS.md) |
| `math.acos` | 3 | FULL | [numeric.acos](MATH_SCALARS.md) |
| `math.asin` | 0 | FULL | [numeric.asin](MATH_SCALARS.md) |
| `math.asin` | 1 | FULL | [numeric.asin](MATH_SCALARS.md) |
| `math.asin` | 2 | FULL | [numeric.asin](MATH_SCALARS.md) |
| `math.asin` | 3 | FULL | [numeric.asin](MATH_SCALARS.md) |
| `math.atan` | 0 | FULL | [numeric.atan](MATH_SCALARS.md) |
| `math.atan` | 1 | FULL | [numeric.atan](MATH_SCALARS.md) |
| `math.atan` | 2 | FULL | [numeric.atan](MATH_SCALARS.md) |
| `math.atan` | 3 | FULL | [numeric.atan](MATH_SCALARS.md) |
| `math.avg` | 0 | FULL | `numeric.avg` · [Профиль](NUMERIC_BATCH.md) |
| `math.avg` | 1 | FULL | `numeric.avg` · [Профиль](NUMERIC_BATCH.md) |
| `math.ceil` | 0 | FULL | [numeric.ceil](MATH_SCALARS.md) |
| `math.ceil` | 1 | FULL | [numeric.ceil](MATH_SCALARS.md) |
| `math.ceil` | 2 | FULL | [numeric.ceil](MATH_SCALARS.md) |
| `math.ceil` | 3 | FULL | [numeric.ceil](MATH_SCALARS.md) |
| `math.cos` | 0 | FULL | [numeric.cos](MATH_SCALARS.md) |
| `math.cos` | 1 | FULL | [numeric.cos](MATH_SCALARS.md) |
| `math.cos` | 2 | FULL | [numeric.cos](MATH_SCALARS.md) |
| `math.cos` | 3 | FULL | [numeric.cos](MATH_SCALARS.md) |
| `math.exp` | 0 | FULL | [numeric.exp](MATH_SCALARS.md) |
| `math.exp` | 1 | FULL | [numeric.exp](MATH_SCALARS.md) |
| `math.exp` | 2 | FULL | [numeric.exp](MATH_SCALARS.md) |
| `math.exp` | 3 | FULL | [numeric.exp](MATH_SCALARS.md) |
| `math.floor` | 0 | FULL | [numeric.floor](MATH_SCALARS.md) |
| `math.floor` | 1 | FULL | [numeric.floor](MATH_SCALARS.md) |
| `math.floor` | 2 | FULL | [numeric.floor](MATH_SCALARS.md) |
| `math.floor` | 3 | FULL | [numeric.floor](MATH_SCALARS.md) |
| `math.log` | 0 | FULL | [numeric.log](MATH_SCALARS.md) |
| `math.log` | 1 | FULL | [numeric.log](MATH_SCALARS.md) |
| `math.log` | 2 | FULL | [numeric.log](MATH_SCALARS.md) |
| `math.log` | 3 | FULL | [numeric.log](MATH_SCALARS.md) |
| `math.log10` | 0 | FULL | [numeric.log10](MATH_SCALARS.md) |
| `math.log10` | 1 | FULL | [numeric.log10](MATH_SCALARS.md) |
| `math.log10` | 2 | FULL | [numeric.log10](MATH_SCALARS.md) |
| `math.log10` | 3 | FULL | [numeric.log10](MATH_SCALARS.md) |
| `math.max` | 0 | FULL | `numeric.max` · [Профиль](NUMERIC_BATCH.md) |
| `math.max` | 1 | FULL | `numeric.max` · [Профиль](NUMERIC_BATCH.md) |
| `math.max` | 2 | FULL | `numeric.max` · [Профиль](NUMERIC_BATCH.md) |
| `math.max` | 3 | FULL | `numeric.max` · [Профиль](NUMERIC_BATCH.md) |
| `math.max` | 4 | FULL | `numeric.max` · [Профиль](NUMERIC_BATCH.md) |
| `math.max` | 5 | FULL | `numeric.max` · [Профиль](NUMERIC_BATCH.md) |
| `math.max` | 6 | FULL | `numeric.max` · [Профиль](NUMERIC_BATCH.md) |
| `math.max` | 7 | FULL | `numeric.max` · [Профиль](NUMERIC_BATCH.md) |
| `math.min` | 0 | FULL | `numeric.min` · [Профиль](NUMERIC_BATCH.md) |
| `math.min` | 1 | FULL | `numeric.min` · [Профиль](NUMERIC_BATCH.md) |
| `math.min` | 2 | FULL | `numeric.min` · [Профиль](NUMERIC_BATCH.md) |
| `math.min` | 3 | FULL | `numeric.min` · [Профиль](NUMERIC_BATCH.md) |
| `math.min` | 4 | FULL | `numeric.min` · [Профиль](NUMERIC_BATCH.md) |
| `math.min` | 5 | FULL | `numeric.min` · [Профиль](NUMERIC_BATCH.md) |
| `math.min` | 6 | FULL | `numeric.min` · [Профиль](NUMERIC_BATCH.md) |
| `math.min` | 7 | FULL | `numeric.min` · [Профиль](NUMERIC_BATCH.md) |
| `math.pow` | 0 | FULL | [numeric.pow](MATH_SCALARS.md) |
| `math.pow` | 1 | FULL | [numeric.pow](MATH_SCALARS.md) |
| `math.pow` | 2 | FULL | [numeric.pow](MATH_SCALARS.md) |
| `math.pow` | 3 | FULL | [numeric.pow](MATH_SCALARS.md) |
| `math.random` | 0 | PARTIAL | `script.random` · [Профиль](NUMERIC_BATCH.md) · собственный генератор OpenPine с фиксированным seed по умолчанию, архив не задаёт последовательность · [Проверка](DEPTH_BATCH.md) |
| `math.round` | 0 | FULL | [numeric.round](MATH_SCALARS.md) |
| `math.round` | 1 | FULL | [numeric.round](MATH_SCALARS.md) |
| `math.round` | 2 | FULL | [numeric.round](MATH_SCALARS.md) |
| `math.round` | 3 | FULL | [numeric.round](MATH_SCALARS.md) |
| `math.round` | 4 | FULL | [numeric.round](MATH_SCALARS.md) |
| `math.round` | 5 | FULL | [numeric.round](MATH_SCALARS.md) |
| `math.round` | 6 | FULL | [numeric.round](MATH_SCALARS.md) |
| `math.round` | 7 | FULL | [numeric.round](MATH_SCALARS.md) |
| `math.round_to_mintick` | 0 | FULL | `environment.round_to_mintick` · [Профиль](NUMERIC_BATCH.md) |
| `math.round_to_mintick` | 1 | FULL | `environment.round_to_mintick` · [Профиль](NUMERIC_BATCH.md) |
| `math.sign` | 0 | FULL | [numeric.sign](MATH_SCALARS.md) |
| `math.sign` | 1 | FULL | [numeric.sign](MATH_SCALARS.md) |
| `math.sign` | 2 | FULL | [numeric.sign](MATH_SCALARS.md) |
| `math.sign` | 3 | FULL | [numeric.sign](MATH_SCALARS.md) |
| `math.sin` | 0 | FULL | [numeric.sin](MATH_SCALARS.md) |
| `math.sin` | 1 | FULL | [numeric.sin](MATH_SCALARS.md) |
| `math.sin` | 2 | FULL | [numeric.sin](MATH_SCALARS.md) |
| `math.sin` | 3 | FULL | [numeric.sin](MATH_SCALARS.md) |
| `math.sqrt` | 0 | FULL | [numeric.sqrt](MATH_SCALARS.md) |
| `math.sqrt` | 1 | FULL | [numeric.sqrt](MATH_SCALARS.md) |
| `math.sqrt` | 2 | FULL | [numeric.sqrt](MATH_SCALARS.md) |
| `math.sqrt` | 3 | FULL | [numeric.sqrt](MATH_SCALARS.md) |
| `math.sum` | 0 | FULL | `signals.sum` · [Профиль](NUMERIC_BATCH.md) |
| `math.tan` | 0 | FULL | [numeric.tan](MATH_SCALARS.md) |
| `math.tan` | 1 | FULL | [numeric.tan](MATH_SCALARS.md) |
| `math.tan` | 2 | FULL | [numeric.tan](MATH_SCALARS.md) |
| `math.tan` | 3 | FULL | [numeric.tan](MATH_SCALARS.md) |
| `math.todegrees` | 0 | FULL | [numeric.todegrees](MATH_SCALARS.md) |
| `math.toradians` | 0 | FULL | [numeric.toradians](MATH_SCALARS.md) |
| `matrix.add_col` | 0 | PARTIAL | [Профиль](MATRICES.md) · архив расходится в описании позиции вставки и не определяет форму с нулевым измерением · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.add_col` | 1 | PARTIAL | [Профиль](MATRICES.md) · архив расходится в описании позиции вставки и не определяет форму с нулевым измерением · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.add_row` | 0 | PARTIAL | [Профиль](MATRICES.md) · архив расходится в описании позиции вставки и не определяет форму с нулевым измерением · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.add_row` | 1 | PARTIAL | [Профиль](MATRICES.md) · архив расходится в описании позиции вставки и не определяет форму с нулевым измерением · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.avg` | 0 | PARTIAL | [Профиль](MATRICES.md) · архив не определяет обработку пропусков · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.avg` | 1 | PARTIAL | [Профиль](MATRICES.md) · архив не определяет пропуски и округление дробного среднего · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.col` | 0 | FULL | [matrix.col](MATRICES.md) |
| `matrix.columns` | 0 | FULL | [matrix.columns](MATRICES.md) |
| `matrix.concat` | 0 | FULL | [matrix.concat](MATRICES.md) |
| `matrix.copy` | 0 | FULL | [matrix.copy](MATRICES.md) |
| `matrix.det` | 0 | FULL | [закрытый набор типов и лимиты коллекции](MATRICES.md) · [Проверка](TRADING_BATCH.md) |
| `matrix.det` | 1 | FULL | [закрытый набор типов и лимиты коллекции](MATRICES.md) · [Проверка](TRADING_BATCH.md) |
| `matrix.diff` | 0 | PARTIAL | [Профиль](MATRICES.md) · сигнатура matrix<int> включает скаляр float, OpenPine повышает смешанные операции до float · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.diff` | 1 | FULL | [Профиль](MATRICES.md) · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.eigenvalues` | 0 | PARTIAL | [закрытый набор типов и лимиты коллекции](MATRICES.md) · только действительный спектр, для кратных корней действуют численные пороги · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.eigenvalues` | 1 | PARTIAL | [закрытый набор типов и лимиты коллекции](MATRICES.md) · целочисленная форма требует целого спектра и представимого базиса · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.eigenvectors` | 0 | PARTIAL | [закрытый набор типов и лимиты коллекции](MATRICES.md) · только действительный спектр, для кратных корней действуют численные пороги · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.eigenvectors` | 1 | PARTIAL | [закрытый набор типов и лимиты коллекции](MATRICES.md) · целочисленная форма требует целого спектра и представимого базиса · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.elements_count` | 0 | FULL | [matrix.elements_count](MATRICES.md) |
| `matrix.fill` | 0 | FULL | [matrix.fill](MATRICES.md) |
| `matrix.get` | 0 | FULL | [matrix.get](MATRICES.md) |
| `matrix.inv` | 0 | FULL | [закрытый набор типов и лимиты коллекции](MATRICES.md) · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.inv` | 1 | PARTIAL | [закрытый набор типов и лимиты коллекции](MATRICES.md) · целочисленный результат требует точной представимости всех элементов обратной матрицы · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.is_antidiagonal` | 0 | FULL | [matrix.is_antidiagonal](MATRICES.md) |
| `matrix.is_antisymmetric` | 0 | FULL | [matrix.is_antisymmetric](MATRICES.md) |
| `matrix.is_binary` | 0 | FULL | [matrix.is_binary](MATRICES.md) |
| `matrix.is_diagonal` | 0 | FULL | [matrix.is_diagonal](MATRICES.md) |
| `matrix.is_identity` | 0 | FULL | [matrix.is_identity](MATRICES.md) |
| `matrix.is_square` | 0 | FULL | [matrix.is_square](MATRICES.md) |
| `matrix.is_stochastic` | 0 | PARTIAL | [Профиль](MATRICES.md) · архив не задаёт направление нормирования и допуск суммы · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.is_symmetric` | 0 | FULL | [matrix.is_symmetric](MATRICES.md) |
| `matrix.is_triangular` | 0 | FULL | [matrix.is_triangular](MATRICES.md) |
| `matrix.is_zero` | 0 | FULL | [matrix.is_zero](MATRICES.md) |
| `matrix.kron` | 0 | FULL | [Профиль](MATRICES.md) · [Проверка](TRADING_BATCH.md) |
| `matrix.kron` | 1 | FULL | [matrix.kron](MATRICES.md) |
| `matrix.max` | 0 | FULL | [matrix.max](MATRICES.md) |
| `matrix.max` | 1 | FULL | [matrix.max](MATRICES.md) |
| `matrix.median` | 0 | FULL | [matrix.median](MATRICES.md) |
| `matrix.median` | 1 | PARTIAL | [Профиль](MATRICES.md) · архив не определяет округление дробной медианы · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.min` | 0 | FULL | [matrix.min](MATRICES.md) |
| `matrix.min` | 1 | FULL | [matrix.min](MATRICES.md) |
| `matrix.mode` | 0 | FULL | [matrix.mode](MATRICES.md) |
| `matrix.mode` | 1 | FULL | [matrix.mode](MATRICES.md) |
| `matrix.mult` | 0 | PARTIAL | [Профиль](MATRICES.md) · сигнатура matrix<int> включает скаляр float, OpenPine повышает смешанные операции до float · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.mult` | 1 | FULL | [Профиль](MATRICES.md) · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.mult` | 2 | FULL | [matrix.mult](MATRICES.md) |
| `matrix.mult` | 3 | FULL | [Профиль](MATRICES.md) · [Проверка](TRADING_BATCH.md) |
| `matrix.new<type>` | 0 | PARTIAL | [Профиль](MATRICES.md) · каждая размерность ограничена 100 000, в том числе при нулевой длине второй оси · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.pinv` | 0 | FULL | [закрытый набор типов и лимиты коллекции](MATRICES.md) · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.pinv` | 1 | PARTIAL | [закрытый набор типов и лимиты коллекции](MATRICES.md) · целочисленный результат требует точной представимости всех элементов обратной матрицы · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.pow` | 0 | PARTIAL | [Профиль](MATRICES.md) · архив не задаёт нулевую и отрицательную степени, профиль требует представимой обратной матрицы для отрицательной · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.pow` | 1 | PARTIAL | [Профиль](MATRICES.md) · архив не задаёт нулевую и отрицательную степени, профиль требует представимой обратной матрицы для отрицательной · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.rank` | 0 | PARTIAL | [закрытый набор типов и лимиты коллекции](MATRICES.md) · профиль принимает только числа и применяет масштабный порог для float, архив задаёт matrix<> · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.remove_col` | 0 | PARTIAL | [Профиль](MATRICES.md) · архивный индекс по умолчанию равен размеру и выходит за границу · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.remove_row` | 0 | PARTIAL | [Профиль](MATRICES.md) · архивный индекс по умолчанию равен размеру и выходит за границу · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.reshape` | 0 | FULL | [matrix.reshape](MATRICES.md) |
| `matrix.reverse` | 0 | FULL | [matrix.reverse](MATRICES.md) |
| `matrix.row` | 0 | FULL | [matrix.row](MATRICES.md) |
| `matrix.rows` | 0 | FULL | [matrix.rows](MATRICES.md) |
| `matrix.set` | 0 | FULL | [matrix.set](MATRICES.md) |
| `matrix.sort` | 0 | PARTIAL | [Профиль](MATRICES.md) · архив не определяет порядок равных ключей и пропусков · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.submatrix` | 0 | FULL | [matrix.submatrix](MATRICES.md) |
| `matrix.sum` | 0 | PARTIAL | [Профиль](MATRICES.md) · сигнатура matrix<int> включает скаляр float, OpenPine повышает смешанные операции до float · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.sum` | 1 | FULL | [Профиль](MATRICES.md) · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.swap_columns` | 0 | FULL | [matrix.swap_columns](MATRICES.md) |
| `matrix.swap_rows` | 0 | FULL | [matrix.swap_rows](MATRICES.md) |
| `matrix.trace` | 0 | FULL | [matrix.trace](MATRICES.md) |
| `matrix.trace` | 1 | FULL | [matrix.trace](MATRICES.md) |
| `matrix.transpose` | 0 | FULL | [matrix.transpose](MATRICES.md) |
| `max_bars_back` | 0 | PARTIAL | `history.reserve` · [Границы исторического профиля](SCRIPT_OPERATIONS.md) · требуется именованный series, архив также перечисляет const, input и simple · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `minute` | 0 | FULL | `environment.minute` · [Проверка](ENVIRONMENT_BATCH.md) |
| `minute` | 1 | FULL | [Профиль](CALENDAR_ZONES.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `month` | 0 | FULL | `environment.month` · [Проверка](ENVIRONMENT_BATCH.md) |
| `month` | 1 | FULL | [Профиль](CALENDAR_ZONES.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `na` | 0 | FULL | [na](SCALAR_COLORS.md) |
| `na` | 1 | PARTIAL | [Профиль](SCALAR_COLORS.md) · идентификаторы рисунков проверяются, но архив не задаёт полный перечень типов для <arg_type> · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `nz` | 0 | FULL | [nz](SCALAR_COLORS.md) |
| `nz` | 1 | FULL | [nz](SCALAR_COLORS.md) |
| `nz` | 10 | FULL | [nz](SCALAR_COLORS.md) |
| `nz` | 11 | FULL | [nz](SCALAR_COLORS.md) |
| `nz` | 12 | FULL | [nz](SCALAR_COLORS.md) |
| `nz` | 13 | FULL | [nz](SCALAR_COLORS.md) |
| `nz` | 14 | FULL | [nz](SCALAR_COLORS.md) |
| `nz` | 15 | FULL | [nz](SCALAR_COLORS.md) |
| `nz` | 2 | FULL | [nz](SCALAR_COLORS.md) |
| `nz` | 3 | FULL | [nz](SCALAR_COLORS.md) |
| `nz` | 4 | FULL | [nz](SCALAR_COLORS.md) |
| `nz` | 5 | FULL | [nz](SCALAR_COLORS.md) |
| `nz` | 6 | FULL | [nz](SCALAR_COLORS.md) |
| `nz` | 7 | FULL | [nz](SCALAR_COLORS.md) |
| `nz` | 8 | FULL | [nz](SCALAR_COLORS.md) |
| `nz` | 9 | FULL | [nz](SCALAR_COLORS.md) |
| `plot` | 0 | FULL | `colors.plot` · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `plotarrow` | 0 | FULL | `markers.plotarrow` · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `plotbar` | 0 | FULL | `ohlc.plotbar` · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `plotcandle` | 0 | FULL | `ohlc.plotcandle` · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `plotchar` | 0 | FULL | `markers.plotchar` · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `plotshape` | 0 | FULL | `markers.plotshape` · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `polyline.delete` | 0 | FULL | `polyline.delete` · [Проверка](ENVIRONMENT_BATCH.md) · вызов через объект |
| `polyline.new` | 0 | PARTIAL | `polyline.new_styled` · прямая или сглаженная ломаная, до 512 точек на ID и 8192 живых точек, curved задаётся константой · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `request.currency_rate` | 0 | PARTIAL | [дневные курсы](CURRENCY_RATES.md) · закреплённая валютная пара, без смены валют на каждом баре · [Проверка](TRADING_BATCH.md) |
| `request.dividends` | 0 | PARTIAL | [дневные курсы](CURRENCY_RATES.md) · фиксированный рынок и поле, флаги слияния не могут меняться в ходе исполнения · [Проверка](TRADING_BATCH.md) |
| `request.earnings` | 0 | PARTIAL | [дневные курсы](CURRENCY_RATES.md) · фиксированный рынок и поле, флаги слияния не могут меняться в ходе исполнения · [Проверка](TRADING_BATCH.md) |
| `request.economic` | 0 | PARTIAL | [макроданные](ECONOMIC_DATA.md) · только US и пять полей GDP, GDPQQ, GDPYY, UR и INTR · [Проверка](TRADING_BATCH.md) |
| `request.financial` | 0 | PARTIAL | [периоды и публикации](FINANCIAL.md) · девять показателей, идентификатор и период фиксированы при компиляции · [Проверка](TRADING_BATCH.md) |
| `request.quandl` | 0 | PARTIAL | [Профиль](LIBRARY_ARCHIVES.md) · дневные закреплённые снимки, источник и идентификатор ряда фиксированы · [Проверка](TRADING_BATCH.md) |
| `request.security` | 0 | PARTIAL | `context.request` · часть типов expression вне профиля · gaps ограничен const · lookahead ограничен const · ignore_invalid_symbol ограничен const · currency ограничен const · calc_bars_count ограничен const · calc_bars_count по фактическим свечам, пересчёт цен по закреплённой валютной паре · [Профиль](SECURITY_CURRENCY.md) · до 32 рынков, вложенный выбор по свечам вызывающего рынка, первое обращение на истории · [Профиль](DYNAMIC_REQUESTS.md) · локальные массивы и плоский UDT внутри скалярной функции · [Примеры](CONTEXT_GRAPH.md) · параметр calc_bars_count фиксируется при компиляции, снимки рынков выбираются до исполнения · [Проверка](TRADING_BATCH.md) |
| `request.security_lower_tf` | 0 | PARTIAL | `context.lower_tf` · часть типов expression вне профиля · ignore_invalid_symbol ограничен const · currency ограничен const · ignore_invalid_timeframe ограничен const · calc_bars_count ограничен const · na-ссылка для неизвестного символа, пересчёт цены на закрытии каждой младшей свечи · [Профиль](SECURITY_CURRENCY.md) · до 32 рынков, вложенный выбор по свечам вызывающего рынка, первое обращение на истории · [Профиль](DYNAMIC_REQUESTS.md) · параметр calc_bars_count фиксируется при компиляции, снимки рынков выбираются до исполнения · [Проверка](TRADING_BATCH.md) |
| `request.seed` | 0 | PARTIAL | [Профиль](LIBRARY_ARCHIVES.md) · дневные закреплённые снимки, источник и идентификатор ряда фиксированы · [Проверка](TRADING_BATCH.md) |
| `request.splits` | 0 | PARTIAL | [корпоративные события](CORPORATE_ACTIONS.md) · фиксированный рынок и поле, флаги слияния не могут меняться в ходе исполнения · [Проверка](TRADING_BATCH.md) |
| `runtime.error` | 0 | FULL | `diagnostic.error` · [Границы исторического профиля](SCRIPT_OPERATIONS.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `second` | 0 | FULL | `environment.second` · [Проверка](ENVIRONMENT_BATCH.md) |
| `second` | 1 | FULL | [Профиль](CALENDAR_ZONES.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `str.contains` | 0 | FULL | [scalar.contains](STRING_SCALARS.md) |
| `str.contains` | 1 | FULL | [scalar.contains](STRING_SCALARS.md) |
| `str.contains` | 2 | FULL | [scalar.contains](STRING_SCALARS.md) |
| `str.endswith` | 0 | FULL | [scalar.endswith](STRING_SCALARS.md) |
| `str.endswith` | 1 | FULL | [scalar.endswith](STRING_SCALARS.md) |
| `str.endswith` | 2 | FULL | [scalar.endswith](STRING_SCALARS.md) |
| `str.format` | 0 | PARTIAL | `strings.format` · [Профиль](STRING_FORMAT.md) · number, date и time с ограниченным набором пользовательских масок · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `str.format` | 1 | PARTIAL | `strings.format` · [Профиль](STRING_FORMAT.md) · number, date и time с ограниченным набором пользовательских масок · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `str.format_time` | 0 | PARTIAL | `strings.format_time` · [Профиль](TIME_FORMAT.md) · подмножество календарных масок и закреплённые часовые пояса · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `str.length` | 0 | FULL | [scalar.length](STRING_SCALARS.md) |
| `str.length` | 1 | FULL | [scalar.length](STRING_SCALARS.md) |
| `str.length` | 2 | FULL | [scalar.length](STRING_SCALARS.md) |
| `str.lower` | 0 | FULL | [scalar.lower](STRING_SCALARS.md) |
| `str.lower` | 1 | FULL | [scalar.lower](STRING_SCALARS.md) |
| `str.lower` | 2 | FULL | [scalar.lower](STRING_SCALARS.md) |
| `str.match` | 0 | PARTIAL | `scalar.match` · [Профиль](STRING_MATCH.md) · есть счётные повторы и классы, нет групп и альтернатив · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `str.match` | 1 | PARTIAL | `scalar.match` · [Профиль](STRING_MATCH.md) · есть счётные повторы и классы, нет групп и альтернатив · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `str.pos` | 0 | PARTIAL | [Профиль](STRING_SCALARS.md) · архив v5 не определяет результат поиска na · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `str.pos` | 1 | PARTIAL | [Профиль](STRING_SCALARS.md) · архив v5 не определяет результат поиска na · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `str.pos` | 2 | PARTIAL | [Профиль](STRING_SCALARS.md) · архив v5 не определяет результат поиска na · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `str.repeat` | 0 | FULL | [scalar.repeat](STRING_SCALARS.md) |
| `str.repeat` | 1 | FULL | [scalar.repeat](STRING_SCALARS.md) |
| `str.repeat` | 2 | FULL | [scalar.repeat](STRING_SCALARS.md) |
| `str.repeat` | 3 | FULL | [scalar.repeat](STRING_SCALARS.md) |
| `str.replace` | 0 | FULL | [scalar.replace](STRING_SCALARS.md) |
| `str.replace` | 1 | FULL | [scalar.replace](STRING_SCALARS.md) |
| `str.replace` | 2 | FULL | [scalar.replace](STRING_SCALARS.md) |
| `str.replace_all` | 0 | FULL | [scalar.replace_all](STRING_SCALARS.md) |
| `str.replace_all` | 1 | FULL | [scalar.replace_all](STRING_SCALARS.md) |
| `str.split` | 0 | FULL | [массивы строк, объединение чисел, ограничения размера и работы](ARRAY_TEXT.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `str.startswith` | 0 | FULL | [scalar.startswith](STRING_SCALARS.md) |
| `str.startswith` | 1 | FULL | [scalar.startswith](STRING_SCALARS.md) |
| `str.startswith` | 2 | FULL | [scalar.startswith](STRING_SCALARS.md) |
| `str.substring` | 0 | PARTIAL | [Профиль](STRING_SCALARS.md) · архив v5 не определяет выход за правую границу и индексы na · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `str.substring` | 1 | PARTIAL | [Профиль](STRING_SCALARS.md) · архив v5 не определяет выход за правую границу и индексы na · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `str.substring` | 2 | PARTIAL | [Профиль](STRING_SCALARS.md) · архив v5 не определяет выход за правую границу и индексы na · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `str.substring` | 3 | PARTIAL | [Профиль](STRING_SCALARS.md) · архив v5 не определяет выход за правую границу и индексы na · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `str.substring` | 4 | PARTIAL | [Профиль](STRING_SCALARS.md) · архив v5 не определяет выход за правую границу и индексы na · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `str.substring` | 5 | PARTIAL | [Профиль](STRING_SCALARS.md) · архив v5 не определяет выход за правую границу и индексы na · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `str.tonumber` | 0 | PARTIAL | [Профиль](STRING_SCALARS.md) · архив v5 не уточняет допуск экспоненциальной записи · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `str.tonumber` | 1 | PARTIAL | [Профиль](STRING_SCALARS.md) · архив v5 не уточняет допуск экспоненциальной записи · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `str.tonumber` | 2 | PARTIAL | [Профиль](STRING_SCALARS.md) · архив v5 не уточняет допуск экспоненциальной записи · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `str.tonumber` | 3 | PARTIAL | [Профиль](STRING_SCALARS.md) · архив v5 не уточняет допуск экспоненциальной записи · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `str.tostring` | 0 | FULL | `scalar.tostring` · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `str.tostring` | 1 | FULL | `scalar.tostring` · [Проверка](ENVIRONMENT_BATCH.md) |
| `str.tostring` | 2 | FULL | `scalar.tostring.format` · [форматирование по шагу инструмента](TICK_PRICE.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `str.tostring` | 3 | FULL | `scalar.tostring.format` · [форматирование по шагу инструмента](TICK_PRICE.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `str.trim` | 0 | PARTIAL | [Профиль](STRING_SCALARS.md) · архив v5 не задаёт точный набор пробелов и управляющих символов · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `str.trim` | 1 | PARTIAL | [Профиль](STRING_SCALARS.md) · архив v5 не задаёт точный набор пробелов и управляющих символов · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `str.trim` | 2 | PARTIAL | [Профиль](STRING_SCALARS.md) · архив v5 не задаёт точный набор пробелов и управляющих символов · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `str.trim` | 3 | PARTIAL | [Профиль](STRING_SCALARS.md) · архив v5 не задаёт точный набор пробелов и управляющих символов · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `str.upper` | 0 | FULL | [scalar.upper](STRING_SCALARS.md) |
| `str.upper` | 1 | FULL | [scalar.upper](STRING_SCALARS.md) |
| `str.upper` | 2 | FULL | [scalar.upper](STRING_SCALARS.md) |
| `strategy` | 0 | PARTIAL | `simulation.strategy_magnifier` · [Профиль](DYNAMIC_REQUESTS.md) · нет max_bars_back, margin_long и margin_short · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `strategy.cancel` | 0 | FULL | `simulation.cancel` · [Проверка](TRADING_BATCH.md) |
| `strategy.cancel_all` | 0 | FULL | `simulation.cancel_all` · [Проверка](TRADING_BATCH.md) |
| `strategy.close` | 0 | PARTIAL | `simulation.close_partial` · alert_message при исполнении ограничен чистыми выражениями над полями бара, input и глобальными переменными · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `strategy.close_all` | 0 | PARTIAL | `simulation.close_all` · alert_message при исполнении ограничен чистыми выражениями над полями бара, input и глобальными переменными · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `strategy.close_all` | 1 | PARTIAL | `simulation.close_all` · alert_message при исполнении ограничен чистыми выражениями над полями бара, input и глобальными переменными · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `strategy.closedtrades.commission` | 0 | FULL | `trade.read` · [Проверка](TRADING_BATCH.md) |
| `strategy.closedtrades.entry_bar_index` | 0 | FULL | `trade.read` · [Проверка](TRADING_BATCH.md) |
| `strategy.closedtrades.entry_comment` | 0 | FULL | `trade.read` · [Проверка](TRADING_BATCH.md) |
| `strategy.closedtrades.entry_id` | 0 | FULL | `trade.read` · [Проверка](TRADING_BATCH.md) |
| `strategy.closedtrades.entry_price` | 0 | FULL | `trade.read` · [Проверка](TRADING_BATCH.md) |
| `strategy.closedtrades.entry_time` | 0 | FULL | `trade.read` · [Проверка](TRADING_BATCH.md) |
| `strategy.closedtrades.exit_bar_index` | 0 | FULL | `trade.read` · [Проверка](TRADING_BATCH.md) |
| `strategy.closedtrades.exit_comment` | 0 | FULL | `trade.read` · [Проверка](TRADING_BATCH.md) |
| `strategy.closedtrades.exit_id` | 0 | FULL | `trade.read` · [Проверка](TRADING_BATCH.md) |
| `strategy.closedtrades.exit_price` | 0 | FULL | `trade.read` · [Проверка](TRADING_BATCH.md) |
| `strategy.closedtrades.exit_time` | 0 | FULL | `trade.read` · [Проверка](TRADING_BATCH.md) |
| `strategy.closedtrades.max_drawdown` | 0 | FULL | `trade.read` · [Профиль](PERFORMANCE.md) · [Проверка](TRADING_BATCH.md) |
| `strategy.closedtrades.max_drawdown_percent` | 0 | FULL | `trade.read` · [Профиль](PERFORMANCE.md) · [Проверка](TRADING_BATCH.md) |
| `strategy.closedtrades.max_runup` | 0 | FULL | `trade.read` · [Профиль](PERFORMANCE.md) · [Проверка](TRADING_BATCH.md) |
| `strategy.closedtrades.max_runup_percent` | 0 | FULL | `trade.read` · [Профиль](PERFORMANCE.md) · [Проверка](TRADING_BATCH.md) |
| `strategy.closedtrades.profit` | 0 | FULL | `trade.read` · [Проверка](TRADING_BATCH.md) |
| `strategy.closedtrades.profit_percent` | 0 | FULL | `trade.read` · [Профиль](PERFORMANCE.md) · [Проверка](TRADING_BATCH.md) |
| `strategy.closedtrades.size` | 0 | FULL | `trade.read` · [Проверка](TRADING_BATCH.md) |
| `strategy.convert_to_account` | 0 | FULL | `trade.convert_to_account` · [Количество и валютные курсы](PERFORMANCE.md) · [Проверка](TRADING_BATCH.md) |
| `strategy.convert_to_symbol` | 0 | FULL | `trade.convert_to_symbol` · [Количество и валютные курсы](PERFORMANCE.md) · [Проверка](TRADING_BATCH.md) |
| `strategy.default_entry_qty` | 0 | PARTIAL | `trade.default_entry_qty` · [Количество и валютные курсы](PERFORMANCE.md) · множитель pointvalue, отличный от единицы, доступен только в расчёте без исполнения заявок · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `strategy.entry` | 0 | PARTIAL | `simulation.entry_group` · несколько уровней OHLC у лотов требуют ненулевой очереди, иначе после открытия исполняется один вход · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `strategy.exit` | 0 | PARTIAL | `simulation.exit_extended` · выход без from_entry сопровождает позицию до закрытия, не моделируется конкуренция разнонаправленных отложенных входов · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `strategy.opentrades.commission` | 0 | FULL | `trade.read` · [Проверка](TRADING_BATCH.md) |
| `strategy.opentrades.entry_bar_index` | 0 | FULL | `trade.read` · [Проверка](TRADING_BATCH.md) |
| `strategy.opentrades.entry_comment` | 0 | FULL | `trade.read` · [Проверка](TRADING_BATCH.md) |
| `strategy.opentrades.entry_id` | 0 | FULL | `trade.read` · [Проверка](TRADING_BATCH.md) |
| `strategy.opentrades.entry_price` | 0 | FULL | `trade.read` · [Проверка](TRADING_BATCH.md) |
| `strategy.opentrades.entry_time` | 0 | FULL | `trade.read` · [Проверка](TRADING_BATCH.md) |
| `strategy.opentrades.max_drawdown` | 0 | FULL | `trade.read` · [Профиль](PERFORMANCE.md) · [Проверка](TRADING_BATCH.md) |
| `strategy.opentrades.max_drawdown_percent` | 0 | FULL | `trade.read` · [Профиль](PERFORMANCE.md) · [Проверка](TRADING_BATCH.md) |
| `strategy.opentrades.max_runup` | 0 | FULL | `trade.read` · [Профиль](PERFORMANCE.md) · [Проверка](TRADING_BATCH.md) |
| `strategy.opentrades.max_runup_percent` | 0 | FULL | `trade.read` · [Профиль](PERFORMANCE.md) · [Проверка](TRADING_BATCH.md) |
| `strategy.opentrades.profit` | 0 | FULL | `trade.read` · [Проверка](TRADING_BATCH.md) |
| `strategy.opentrades.profit_percent` | 0 | FULL | `trade.read` · [Профиль](PERFORMANCE.md) · [Проверка](TRADING_BATCH.md) |
| `strategy.opentrades.size` | 0 | FULL | `trade.read` · [Проверка](TRADING_BATCH.md) |
| `strategy.order` | 0 | PARTIAL | `simulation.order` · несколько уровней OHLC у лотов требуют ненулевой очереди, иначе после открытия исполняется один вход · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `strategy.risk.allow_entry_in` | 0 | FULL | `simulation.risk_allow_entry_in` · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `strategy.risk.max_cons_loss_days` | 0 | FULL | `simulation.risk_max_cons_loss_days` · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `strategy.risk.max_drawdown` | 0 | FULL | `simulation.risk_max_drawdown` · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `strategy.risk.max_intraday_filled_orders` | 0 | FULL | `simulation.risk_max_intraday_filled_orders` · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `strategy.risk.max_intraday_loss` | 0 | FULL | `simulation.risk_max_intraday_loss` · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `strategy.risk.max_position_size` | 0 | FULL | `simulation.risk_max_position_size` · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `string` | 0 | FULL | [string](SCALAR_COLORS.md) |
| `string` | 1 | FULL | [string](SCALAR_COLORS.md) |
| `string` | 2 | FULL | [string](SCALAR_COLORS.md) |
| `string` | 3 | FULL | [string](SCALAR_COLORS.md) |
| `syminfo.prefix` | 0 | FULL | `ticker.prefix` · [Границы исторического профиля](SCRIPT_OPERATIONS.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `syminfo.prefix` | 1 | FULL | `ticker.prefix` · [Границы исторического профиля](SCRIPT_OPERATIONS.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `syminfo.ticker` | 0 | FULL | `ticker.ticker` · [Границы исторического профиля](SCRIPT_OPERATIONS.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `syminfo.ticker` | 1 | FULL | `ticker.ticker` · [Границы исторического профиля](SCRIPT_OPERATIONS.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `ta.alma` | 0 | FULL | `ta.alma` · [Профиль](NUMERIC_BATCH.md) |
| `ta.alma` | 1 | FULL | `ta.alma` · [Профиль](NUMERIC_BATCH.md) |
| `ta.atr` | 0 | FULL | [ta.atr](TA_WINDOWS.md) |
| `ta.barssince` | 0 | FULL | [ta.barssince](TA_WINDOWS.md) |
| `ta.bb` | 0 | FULL | `ta.bb` · [Профиль](NUMERIC_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `ta.bbw` | 0 | FULL | `ta.bbw` · [Профиль](NUMERIC_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `ta.cci` | 0 | FULL | `ta.cci` · [Профиль](NUMERIC_BATCH.md) |
| `ta.change` | 0 | FULL | [ta.change](TA_WINDOWS.md) |
| `ta.change` | 1 | FULL | `ta.change` · [Профиль](NUMERIC_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `ta.change` | 2 | FULL | [ta.change](TA_WINDOWS.md) |
| `ta.change` | 3 | FULL | [ta.change](TA_WINDOWS.md) |
| `ta.change` | 4 | FULL | `ta.change` · [Профиль](NUMERIC_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `ta.change` | 5 | FULL | [ta.change](TA_WINDOWS.md) |
| `ta.cmo` | 0 | FULL | `ta.cmo` · [Профиль](NUMERIC_BATCH.md) |
| `ta.cog` | 0 | FULL | `ta.cog` · [Профиль](NUMERIC_BATCH.md) |
| `ta.correlation` | 0 | PARTIAL | `ta.correlation` · [Профиль](NUMERIC_BATCH.md) · нулевая дисперсия и окно из одного значения дают na, архив не задаёт эти случаи · [Проверка](DEPTH_BATCH.md) |
| `ta.cross` | 0 | FULL | `ta.cross` · [Профиль](NUMERIC_BATCH.md) |
| `ta.crossover` | 0 | FULL | `ta.crossover` · [Профиль](NUMERIC_BATCH.md) |
| `ta.crossunder` | 0 | FULL | `ta.crossunder` · [Профиль](NUMERIC_BATCH.md) |
| `ta.cum` | 0 | PARTIAL | `ta.cum` · [Профиль](NUMERIC_BATCH.md) · справочник не уточняет накопление при последовательности na · [Проверка](DEPTH_BATCH.md) |
| `ta.dev` | 0 | PARTIAL | `ta.dev` · [Профиль](NUMERIC_BATCH.md) · пример индексирует исходные бары, примечание предлагает игнорировать пропуски · [Проверка](DEPTH_BATCH.md) |
| `ta.dmi` | 0 | FULL | `ta.dmi` · [Профиль](NUMERIC_BATCH.md) |
| `ta.ema` | 0 | FULL | [ta.ema](TA_WINDOWS.md) |
| `ta.falling` | 0 | FULL | `ta.falling` · [Профиль](NUMERIC_BATCH.md) |
| `ta.highest` | 0 | FULL | [ta.highest](TA_WINDOWS.md) |
| `ta.highest` | 1 | FULL | [ta.highest](TA_WINDOWS.md) |
| `ta.highestbars` | 0 | FULL | `ta.highestbars` · [Профиль](NUMERIC_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `ta.highestbars` | 1 | FULL | `ta.highestbars` · [Профиль](NUMERIC_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `ta.hma` | 0 | PARTIAL | `ta.hma` · [Профиль](NUMERIC_BATCH.md) · округление половины длины и квадратного корня вниз требует сверки · [Проверка](DEPTH_BATCH.md) |
| `ta.kc` | 0 | FULL | `ta.kc` · [Профиль](NUMERIC_BATCH.md) |
| `ta.kc` | 1 | FULL | `ta.kc` · [Профиль](NUMERIC_BATCH.md) |
| `ta.kcw` | 0 | FULL | `ta.kcw` · [Профиль](NUMERIC_BATCH.md) |
| `ta.kcw` | 1 | FULL | `ta.kcw` · [Профиль](NUMERIC_BATCH.md) |
| `ta.linreg` | 0 | FULL | `ta.linreg` · [Профиль](NUMERIC_BATCH.md) |
| `ta.lowest` | 0 | FULL | [ta.lowest](TA_WINDOWS.md) |
| `ta.lowest` | 1 | FULL | [ta.lowest](TA_WINDOWS.md) |
| `ta.lowestbars` | 0 | FULL | `ta.lowestbars` · [Профиль](NUMERIC_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `ta.lowestbars` | 1 | FULL | `ta.lowestbars` · [Профиль](NUMERIC_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `ta.macd` | 0 | FULL | [ta.macd](TA_WINDOWS.md) |
| `ta.max` | 0 | FULL | [ta.max](TA_WINDOWS.md) |
| `ta.median` | 0 | FULL | [ta.median](TA_WINDOWS.md) |
| `ta.median` | 1 | PARTIAL | `ta.median` · [Профиль](NUMERIC_BATCH.md) · архив не задаёт округление дробной медианы для int · [Проверка](DEPTH_BATCH.md) |
| `ta.mfi` | 0 | FULL | `ta.mfi` · [Профиль](NUMERIC_BATCH.md) |
| `ta.min` | 0 | FULL | [ta.min](TA_WINDOWS.md) |
| `ta.mode` | 0 | FULL | [ta.mode](TA_WINDOWS.md) |
| `ta.mode` | 1 | FULL | [ta.mode](TA_WINDOWS.md) |
| `ta.mom` | 0 | FULL | `ta.mom` · [Профиль](NUMERIC_BATCH.md) |
| `ta.percentile_linear_interpolation` | 0 | PARTIAL | `ta.percentile_linear_interpolation` · [Профиль](NUMERIC_BATCH.md) · архив не задаёт точное отображение процента между соседними отсчётами · [Проверка](DEPTH_BATCH.md) |
| `ta.percentile_nearest_rank` | 0 | FULL | [ta.percentile_nearest_rank](TA_WINDOWS.md) |
| `ta.percentrank` | 0 | FULL | [ta.percentrank](TA_WINDOWS.md) |
| `ta.pivot_point_levels` | 0 | FULL | `ta.pivot_point_levels` · [Профиль](NUMERIC_BATCH.md) |
| `ta.pivothigh` | 0 | PARTIAL | `ta.pivothigh` · [Профиль](NUMERIC_BATCH.md) · дробные плечи усечены, равные соседи исключены, эти правила не уточнены в архиве · [Проверка](DEPTH_BATCH.md) |
| `ta.pivothigh` | 1 | PARTIAL | `ta.pivothigh` · [Профиль](NUMERIC_BATCH.md) · дробные плечи усечены, равные соседи исключены, эти правила не уточнены в архиве · [Проверка](DEPTH_BATCH.md) |
| `ta.pivotlow` | 0 | PARTIAL | `ta.pivotlow` · [Профиль](NUMERIC_BATCH.md) · дробные плечи усечены, равные соседи исключены, эти правила не уточнены в архиве · [Проверка](DEPTH_BATCH.md) |
| `ta.pivotlow` | 1 | PARTIAL | `ta.pivotlow` · [Профиль](NUMERIC_BATCH.md) · дробные плечи усечены, равные соседи исключены, эти правила не уточнены в архиве · [Проверка](DEPTH_BATCH.md) |
| `ta.range` | 0 | FULL | [ta.range](TA_WINDOWS.md) |
| `ta.range` | 1 | FULL | [ta.range](TA_WINDOWS.md) |
| `ta.rising` | 0 | FULL | `ta.rising` · [Профиль](NUMERIC_BATCH.md) |
| `ta.rma` | 0 | FULL | [ta.rma](TA_WINDOWS.md) |
| `ta.roc` | 0 | FULL | `ta.roc` · [Профиль](NUMERIC_BATCH.md) |
| `ta.rsi` | 0 | PARTIAL | `ta.rsi` · [Профиль](NUMERIC_BATCH.md) · источник не задаёт результат при нулевых средних росте и снижении · [Проверка](DEPTH_BATCH.md) |
| `ta.sar` | 0 | FULL | `ta.sar` · [Профиль](NUMERIC_BATCH.md) |
| `ta.sma` | 0 | FULL | [ta.sma](TA_WINDOWS.md) |
| `ta.stdev` | 0 | FULL | [ta.stdev](TA_WINDOWS.md) |
| `ta.stoch` | 0 | FULL | `ta.stoch` · [Профиль](NUMERIC_BATCH.md) |
| `ta.supertrend` | 0 | FULL | `ta.supertrend` · [Профиль](NUMERIC_BATCH.md) |
| `ta.swma` | 0 | FULL | [ta.swma](TA_WINDOWS.md) |
| `ta.tr` | 0 | FULL | [ta.tr](TA_WINDOWS.md) |
| `ta.tsi` | 0 | FULL | `ta.tsi` · [Профиль](NUMERIC_BATCH.md) |
| `ta.valuewhen` | 0 | FULL | [ta.valuewhen](TA_WINDOWS.md) |
| `ta.valuewhen` | 1 | FULL | [ta.valuewhen](TA_WINDOWS.md) |
| `ta.valuewhen` | 2 | FULL | [ta.valuewhen](TA_WINDOWS.md) |
| `ta.valuewhen` | 3 | FULL | [ta.valuewhen](TA_WINDOWS.md) |
| `ta.variance` | 0 | FULL | [ta.variance](TA_WINDOWS.md) |
| `ta.vwap` | 0 | PARTIAL | `ta.vwap` · [Профиль](NUMERIC_BATCH.md) · сброс по границе суток UTC, торговый календарь биржи не моделируется · [Проверка](DEPTH_BATCH.md) |
| `ta.vwap` | 1 | FULL | `ta.vwap` · [Профиль](NUMERIC_BATCH.md) |
| `ta.vwap` | 2 | PARTIAL | `ta.vwap` · [Профиль](NUMERIC_BATCH.md) · полосы используют взвешенную дисперсию, архив не уточняет способ расчёта отклонения · [Проверка](DEPTH_BATCH.md) |
| `ta.vwma` | 0 | PARTIAL | `ta.vwma` · [Профиль](NUMERIC_BATCH.md) · формула с двумя SMA и краткое примечание об игнорировании na допускают разное выравнивание окон · [Проверка](DEPTH_BATCH.md) |
| `ta.wma` | 0 | FULL | [ta.wma](TA_WINDOWS.md) |
| `ta.wpr` | 0 | FULL | `ta.wpr` · [Профиль](NUMERIC_BATCH.md) |
| `table` | 0 | FULL | [приведение na или ссылки того же вида](SCRIPT_OPERATIONS.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `table.cell` | 0 | FULL | [Профиль](DRAWING_CORE.md) · [Проверка](DEPTH_BATCH.md) · вызов через объект |
| `table.cell_set_bgcolor` | 0 | FULL | [table.cell_set_bgcolor](DRAWING_CORE.md) · вызов через объект |
| `table.cell_set_height` | 0 | FULL | [Профиль](DRAWING_CORE.md) · [Проверка](DEPTH_BATCH.md) · вызов через объект |
| `table.cell_set_text` | 0 | FULL | [Профиль](DRAWING_CORE.md) · [Проверка](DEPTH_BATCH.md) · вызов через объект |
| `table.cell_set_text_color` | 0 | FULL | [table.cell_set_text_color](DRAWING_CORE.md) · вызов через объект |
| `table.cell_set_text_font_family` | 0 | FULL | [table.cell_set_text_font_family](DRAWING_CORE.md) · вызов через объект |
| `table.cell_set_text_halign` | 0 | FULL | [table.cell_set_text_halign](DRAWING_CORE.md) · вызов через объект |
| `table.cell_set_text_size` | 0 | FULL | [table.cell_set_text_size](DRAWING_CORE.md) · вызов через объект |
| `table.cell_set_text_valign` | 0 | FULL | [table.cell_set_text_valign](DRAWING_CORE.md) · вызов через объект |
| `table.cell_set_tooltip` | 0 | FULL | [Профиль](DRAWING_CORE.md) · [Проверка](DEPTH_BATCH.md) · вызов через объект |
| `table.cell_set_width` | 0 | FULL | [Профиль](DRAWING_CORE.md) · [Проверка](DEPTH_BATCH.md) · вызов через объект |
| `table.clear` | 0 | PARTIAL | [Профиль](DRAWING_CORE.md) · OpenPine сохраняет объединения при очистке, архив не определяет эту комбинацию · [Проверка](DEPTH_BATCH.md) · вызов через объект |
| `table.delete` | 0 | PARTIAL | [Профиль](DRAWING_CORE.md) · устаревший ID игнорируется, преобразование всех ссылок в na не подтверждено · [Проверка](DEPTH_BATCH.md) · вызов через объект |
| `table.merge_cells` | 0 | PARTIAL | [Профиль](DRAWING_CORE.md) · очистка и частичное пересечение объединённых диапазонов требуют сверки · [Проверка](DEPTH_BATCH.md) · вызов через объект |
| `table.new` | 0 | PARTIAL | [Профиль](DRAWING_CORE.md) · `table.new_styled_overlay` поддерживает frame_color, frame_width, border_color, border_width, но действует лимит 256 ячеек · [Проверка](DEPTH_BATCH.md) |
| `table.set_bgcolor` | 0 | FULL | [table.set_bgcolor](DRAWING_CORE.md) · вызов через объект |
| `table.set_border_color` | 0 | FULL | [table.set_border_color](DRAWING_CORE.md) · вызов через объект |
| `table.set_border_width` | 0 | FULL | [Профиль](DRAWING_CORE.md) · [Проверка](DEPTH_BATCH.md) · вызов через объект |
| `table.set_frame_color` | 0 | FULL | [table.set_frame_color](DRAWING_CORE.md) · вызов через объект |
| `table.set_frame_width` | 0 | FULL | [Профиль](DRAWING_CORE.md) · [Проверка](DEPTH_BATCH.md) · вызов через объект |
| `table.set_position` | 0 | FULL | [table.set_position](DRAWING_CORE.md) · вызов через объект |
| `ticker.heikinashi` | 0 | PARTIAL | [Профиль](HEIKIN_ASHI.md) · только одно преобразование обычного рынка, без вложенного синтетического источника · [Проверка](ENVIRONMENT_BATCH.md) |
| `ticker.inherit` | 0 | PARTIAL | [профиль](MARKET_TICKERS.md) · переносятся только преобразования свечей, без сессий и корректировок цен · [Проверка](ENVIRONMENT_BATCH.md) |
| `ticker.kagi` | 0 | PARTIAL | [Профиль](SYNTHETIC_TICKERS.md) · сегменты Kagi публикуются по подтверждённым разворотам без проекции открытой линии · [Проверка](ENVIRONMENT_BATCH.md) |
| `ticker.linebreak` | 0 | PARTIAL | [Профиль](SYNTHETIC_TICKERS.md) · не более 1000 линий, только подтверждённые свечи источника · [Проверка](ENVIRONMENT_BATCH.md) |
| `ticker.modify` | 0 | PARTIAL | [профиль](MARKET_TICKERS.md) · явные session и adjustment требуют отсутствующих метаданных рынка · [Проверка](ENVIRONMENT_BATCH.md) |
| `ticker.new` | 0 | PARTIAL | [профиль](MARKET_TICKERS.md) · явные session и adjustment требуют отсутствующих метаданных рынка · [Проверка](ENVIRONMENT_BATCH.md) |
| `ticker.pointfigure` | 0 | PARTIAL | [Профиль](SYNTHETIC_TICKERS.md) · разворот ограничен 1000 клетками, без внутрисвечной последовательности тиков · [Проверка](ENVIRONMENT_BATCH.md) |
| `ticker.renko` | 0 | PARTIAL | [Профиль](SYNTHETIC_TICKERS.md) · до 4096 кирпичей на свечу, фитили реконструируются без истории тиков · [Проверка](ENVIRONMENT_BATCH.md) |
| `ticker.standard` | 0 | FULL | [профиль](MARKET_TICKERS.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `time` | 0 | PARTIAL | текущий бар и [старшие периоды UTC](HIGHER_TIMEFRAMES.md) · [Торговые сессии](TRADING_SESSIONS.md) · [Смещения времени](TIME_OFFSETS.md) · рыночные границы рассчитаны по непрерывному UTC-календарю, без праздников биржи · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `time` | 1 | PARTIAL | текущий бар и [старшие периоды UTC](HIGHER_TIMEFRAMES.md) · [Торговые сессии](TRADING_SESSIONS.md) · [Смещения времени](TIME_OFFSETS.md) · явные сессии ограничены 1D, неоднозначные и пропущенные границы DST отклоняются · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `time` | 2 | PARTIAL | текущий бар и [старшие периоды UTC](HIGHER_TIMEFRAMES.md) · [Торговые сессии](TRADING_SESSIONS.md) · [Смещения времени](TIME_OFFSETS.md) · явные сессии ограничены 1D, неоднозначные и пропущенные границы DST отклоняются · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `time_close` | 0 | PARTIAL | текущий бар и [старшие периоды UTC](HIGHER_TIMEFRAMES.md) · [Торговые сессии](TRADING_SESSIONS.md) · [Смещения времени](TIME_OFFSETS.md) · рыночные границы рассчитаны по непрерывному UTC-календарю, без праздников биржи · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `time_close` | 1 | PARTIAL | текущий бар и [старшие периоды UTC](HIGHER_TIMEFRAMES.md) · [Торговые сессии](TRADING_SESSIONS.md) · [Смещения времени](TIME_OFFSETS.md) · явные сессии ограничены 1D, неоднозначные и пропущенные границы DST отклоняются · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `time_close` | 2 | PARTIAL | текущий бар и [старшие периоды UTC](HIGHER_TIMEFRAMES.md) · [Торговые сессии](TRADING_SESSIONS.md) · [Смещения времени](TIME_OFFSETS.md) · явные сессии ограничены 1D, неоднозначные и пропущенные границы DST отклоняются · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `timeframe.change` | 0 | FULL | `environment.timeframe_change` · [Профиль](PIVOT_LEVELS.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `timeframe.from_seconds` | 0 | PARTIAL | `scalar.from_seconds` · выбор единицы при равной длительности и округлении задан локальной таблицей · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `timeframe.from_seconds` | 1 | PARTIAL | `scalar.from_seconds` · выбор единицы при равной длительности и округлении задан локальной таблицей · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `timeframe.in_seconds` | 0 | FULL | `scalar.in_seconds` · [Проверка](ENVIRONMENT_BATCH.md) |
| `timeframe.in_seconds` | 1 | FULL | `scalar.in_seconds` · [Проверка](ENVIRONMENT_BATCH.md) |
| `timestamp` | 0 | PARTIAL | [Профиль](DATE_INPUTS.md) · строковая дата ограничена ISO или DD Mon YYYY и фиксированным смещением · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `timestamp` | 1 | FULL | `environment.timestamp6` · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `timestamp` | 2 | FULL | `environment.timestamp6` · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `timestamp` | 3 | PARTIAL | [Профиль](CALENDAR_ZONES.md) · при переходе DST приняты ранняя копия часа и перенос вперёд через разрыв, выбор в архиве не задан · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `timestamp` | 4 | PARTIAL | [Профиль](CALENDAR_ZONES.md) · при переходе DST приняты ранняя копия часа и перенос вперёд через разрыв, выбор в архиве не задан · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `weekofyear` | 0 | PARTIAL | [Профиль](CALENDAR_ZONES.md) · только нумерация ISO 8601, правило недель на стыке лет в архиве не уточнено · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `weekofyear` | 1 | PARTIAL | [Профиль](CALENDAR_ZONES.md) · только нумерация ISO 8601, правило недель на стыке лет в архиве не уточнено · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `year` | 0 | FULL | `environment.year` · [Проверка](ENVIRONMENT_BATCH.md) |
| `year` | 1 | FULL | [Профиль](CALENDAR_ZONES.md) · [Проверка](ENVIRONMENT_BATCH.md) |

## Pine v6

| Функция | Перегрузка | Статус | Граница |
| --- | ---: | --- | --- |
| `alert` | 0 | PARTIAL | `alerts.call` · [Профиль](ALERTS.md) · локальный replay с тремя режимами частоты, сообщение до 4096 байт UTF-8 · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `alertcondition` | 0 | PARTIAL | `alerts.condition` · [Профиль](ALERTS.md) · события локального replay, только ограниченные константные выражения title и message · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.abs` | 0 | FULL | [array.abs](ARRAY_SCALARS.md) |
| `array.abs` | 1 | FULL | [array.abs](ARRAY_SCALARS.md) |
| `array.avg` | 0 | FULL | [array.avg](ARRAY_SCALARS.md) |
| `array.avg` | 1 | PARTIAL | `array.avg` · [Профиль](NUMERIC_BATCH.md) · источники не задают округление дробного результата для int · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.binary_search` | 0 | FULL | `array.binary_search` · [Профиль](NUMERIC_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `array.binary_search` | 1 | PARTIAL | `array.binary_search` · [Профиль](NUMERIC_BATCH.md) · описание поиска требует числового поля, в сигнатуре допускается также строка · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.binary_search_leftmost` | 0 | FULL | `array.binary_search_leftmost` · [Профиль](NUMERIC_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `array.binary_search_leftmost` | 1 | PARTIAL | `array.binary_search_leftmost` · [Профиль](NUMERIC_BATCH.md) · описание поиска требует числового поля, в сигнатуре допускается также строка · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.binary_search_rightmost` | 0 | FULL | `array.binary_search_rightmost` · [Профиль](NUMERIC_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `array.binary_search_rightmost` | 1 | PARTIAL | `array.binary_search_rightmost` · [Профиль](NUMERIC_BATCH.md) · описание поиска требует числового поля, в сигнатуре допускается также строка · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.clear` | 0 | FULL | [array.clear](ARRAYS.md) |
| `array.concat` | 0 | FULL | [array.concat](ARRAYS.md) |
| `array.copy` | 0 | FULL | [array.copy](ARRAYS.md) |
| `array.covariance` | 0 | PARTIAL | `array.covariance` · [Профиль](NUMERIC_BATCH.md) · источники не определяют обработку пар с na и разной длины · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.every` | 0 | FULL | `array.every` · [Профиль](NUMERIC_BATCH.md) |
| `array.fill` | 0 | FULL | [array.fill](ARRAYS.md) |
| `array.first` | 0 | FULL | [array.first](ARRAYS.md) |
| `array.from` | 0 | FULL | `array.from` · [Профиль](NUMERIC_BATCH.md) · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.from` | 1 | FULL | [array.from](ARRAYS.md) |
| `array.from` | 10 | FULL | [array.from](ARRAYS.md) |
| `array.from` | 11 | FULL | [array.from](ARRAYS.md) |
| `array.from` | 2 | FULL | `array.from` · [Профиль](NUMERIC_BATCH.md) · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.from` | 3 | FULL | [array.from](ARRAYS.md) |
| `array.from` | 4 | FULL | [array.from](ARRAYS.md) |
| `array.from` | 5 | FULL | [array.from](ARRAYS.md) |
| `array.from` | 6 | FULL | [array.from](ARRAYS.md) |
| `array.from` | 7 | FULL | [array.from](ARRAYS.md) |
| `array.from` | 8 | FULL | [array.from](ARRAYS.md) |
| `array.from` | 9 | FULL | [array.from](ARRAYS.md) |
| `array.get` | 0 | FULL | [array.get](ARRAYS.md) |
| `array.includes` | 0 | PARTIAL | `array.includes` · [Профиль](NUMERIC_BATCH.md) · архив не определяет совпадение пропусков и равенство ссылочных элементов · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.indexof` | 0 | PARTIAL | `array.indexof` · [Профиль](NUMERIC_BATCH.md) · архив не определяет совпадение пропусков и равенство ссылочных элементов · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.insert` | 0 | FULL | [array.insert](ARRAYS.md) |
| `array.join` | 0 | PARTIAL | `array.join` · [Профиль](NUMERIC_BATCH.md) · архив не уточняет строковое представление дробных чисел и пропусков · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.last` | 0 | FULL | [array.last](ARRAYS.md) |
| `array.lastindexof` | 0 | PARTIAL | `array.lastindexof` · [Профиль](NUMERIC_BATCH.md) · архив не определяет совпадение пропусков и равенство ссылочных элементов · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.max` | 0 | FULL | `array.max` · [Профиль](NUMERIC_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `array.max` | 1 | FULL | `array.max` · [Профиль](NUMERIC_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `array.median` | 0 | FULL | [array.median](ARRAY_SCALARS.md) |
| `array.median` | 1 | PARTIAL | `array.median` · [Профиль](NUMERIC_BATCH.md) · источники не задают округление дробного результата для int · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.min` | 0 | FULL | `array.min` · [Профиль](NUMERIC_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `array.min` | 1 | FULL | `array.min` · [Профиль](NUMERIC_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `array.mode` | 0 | PARTIAL | `array.mode` · [Профиль](NUMERIC_BATCH.md) · руководство и справочник по-разному описывают случай без повторов · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.mode` | 1 | PARTIAL | `array.mode` · [Профиль](NUMERIC_BATCH.md) · руководство и справочник по-разному описывают случай без повторов · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.new<type>` | 0 | FULL | `array.new<type>` · [Профиль](NUMERIC_BATCH.md) · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.new_bool` | 0 | FULL | [array.new_bool](ARRAYS.md) |
| `array.new_box` | 0 | FULL | [array.new_box](ARRAYS.md) |
| `array.new_color` | 0 | FULL | [array.new_color](ARRAYS.md) |
| `array.new_float` | 0 | FULL | [array.new_float](ARRAYS.md) |
| `array.new_int` | 0 | FULL | [array.new_int](ARRAYS.md) |
| `array.new_label` | 0 | FULL | [array.new_label](ARRAYS.md) |
| `array.new_line` | 0 | FULL | [array.new_line](ARRAYS.md) |
| `array.new_linefill` | 0 | PARTIAL | `array.new_linefill` · [Профиль](NUMERIC_BATCH.md) · архив не задаёт значения по умолчанию для size и initial_value · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.new_string` | 0 | FULL | [array.new_string](ARRAYS.md) |
| `array.new_table` | 0 | FULL | [array.new_table](ARRAYS.md) |
| `array.percentile_linear_interpolation` | 0 | PARTIAL | `array.percentile_linear_interpolation` · [Профиль](NUMERIC_BATCH.md) · источники не задают точное соответствие процента соседним рангам · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.percentile_linear_interpolation` | 1 | PARTIAL | `array.percentile_linear_interpolation` · [Профиль](NUMERIC_BATCH.md) · источники не задают точное соответствие процента соседним рангам · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.percentile_nearest_rank` | 0 | FULL | [array.percentile_nearest_rank](ARRAY_SCALARS.md) |
| `array.percentile_nearest_rank` | 1 | FULL | [array.percentile_nearest_rank](ARRAY_SCALARS.md) |
| `array.percentrank` | 0 | FULL | [array.percentrank](ARRAY_SCALARS.md) |
| `array.percentrank` | 1 | PARTIAL | `array.percentrank` · [Профиль](NUMERIC_BATCH.md) · источники не задают округление дробного результата для int · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.pop` | 0 | FULL | [array.pop](ARRAYS.md) |
| `array.push` | 0 | FULL | [array.push](ARRAYS.md) |
| `array.range` | 0 | FULL | [array.range](ARRAY_SCALARS.md) |
| `array.range` | 1 | FULL | [array.range](ARRAY_SCALARS.md) |
| `array.remove` | 0 | FULL | [array.remove](ARRAYS.md) |
| `array.reverse` | 0 | FULL | [array.reverse](ARRAYS.md) |
| `array.set` | 0 | FULL | [array.set](ARRAYS.md) |
| `array.shift` | 0 | FULL | [array.shift](ARRAYS.md) |
| `array.size` | 0 | FULL | [array.size](ARRAYS.md) |
| `array.slice` | 0 | PARTIAL | `array.slice` · [Профиль](NUMERIC_BATCH.md) · разделы руководства расходятся о сокращении корня, окно остаётся фиксированным · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.some` | 0 | FULL | `array.some` · [Профиль](NUMERIC_BATCH.md) |
| `array.sort` | 0 | FULL | [array.sort](ARRAY_SCALARS.md) |
| `array.sort` | 1 | FULL | `array.sort` · [Профиль](NUMERIC_BATCH.md) · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.sort_indices` | 0 | FULL | [array.sort_indices](ARRAY_SCALARS.md) |
| `array.sort_indices` | 1 | FULL | `array.sort_indices` · [Профиль](NUMERIC_BATCH.md) · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.standardize` | 0 | PARTIAL | `array.standardize` · [Профиль](NUMERIC_BATCH.md) · источники не определяют результат при нулевом разбросе и округление int · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.standardize` | 1 | PARTIAL | `array.standardize` · [Профиль](NUMERIC_BATCH.md) · источники не определяют результат при нулевом разбросе и округление int · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.stdev` | 0 | FULL | [array.stdev](ARRAY_SCALARS.md) |
| `array.stdev` | 1 | PARTIAL | `array.stdev` · [Профиль](NUMERIC_BATCH.md) · источники не задают округление дробного результата для int · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `array.sum` | 0 | FULL | [array.sum](ARRAY_SCALARS.md) |
| `array.sum` | 1 | FULL | [array.sum](ARRAY_SCALARS.md) |
| `array.unshift` | 0 | FULL | [array.unshift](ARRAYS.md) |
| `array.variance` | 0 | FULL | [array.variance](ARRAY_SCALARS.md) |
| `array.variance` | 1 | PARTIAL | `array.variance` · [Профиль](NUMERIC_BATCH.md) · источники не задают округление дробного результата для int · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `barcolor` | 0 | FULL | `markers.barcolor` · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `bgcolor` | 0 | FULL | `markers.bgcolor` · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `bool` | 0 | PARTIAL | [Профиль](SCALAR_COLORS.md) · архив включает input и simple числа в const-форму, движок сохраняет квалификатор · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `bool` | 1 | FULL | [bool](SCALAR_COLORS.md) |
| `bool` | 2 | FULL | [bool](SCALAR_COLORS.md) |
| `bool` | 3 | FULL | [bool](SCALAR_COLORS.md) |
| `box` | 0 | FULL | [приведение na или ссылки того же вида](SCRIPT_OPERATIONS.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `box.copy` | 0 | FULL | [box.copy](DRAWING_CORE.md) · вызов через объект |
| `box.delete` | 0 | FULL | [box.delete](DRAWING_CORE.md) · вызов через объект |
| `box.get_bottom` | 0 | FULL | [box.get_bottom](DRAWING_CORE.md) · вызов через объект |
| `box.get_left` | 0 | FULL | [box.get_left](DRAWING_CORE.md) · вызов через объект |
| `box.get_right` | 0 | FULL | [box.get_right](DRAWING_CORE.md) · вызов через объект |
| `box.get_top` | 0 | FULL | [box.get_top](DRAWING_CORE.md) · вызов через объект |
| `box.new` | 0 | FULL | [Профиль](DRAWING_CORE.md) · [Проверка](DEPTH_BATCH.md) |
| `box.new` | 1 | FULL | [Профиль](DRAWING_CORE.md) · [Проверка](DEPTH_BATCH.md) |
| `box.set_bgcolor` | 0 | FULL | [box.set_bgcolor](DRAWING_CORE.md) · вызов через объект |
| `box.set_border_color` | 0 | FULL | [box.set_border_color](DRAWING_CORE.md) · вызов через объект |
| `box.set_border_style` | 0 | FULL | [box.set_border_style](DRAWING_CORE.md) · вызов через объект |
| `box.set_border_width` | 0 | FULL | [Профиль](DRAWING_CORE.md) · [Проверка](DEPTH_BATCH.md) · вызов через объект |
| `box.set_bottom` | 0 | FULL | [box.set_bottom](DRAWING_CORE.md) · вызов через объект |
| `box.set_bottom_right_point` | 0 | FULL | [box.set_bottom_right_point](DRAWING_CORE.md) · вызов через объект |
| `box.set_extend` | 0 | FULL | [box.set_extend](DRAWING_CORE.md) · вызов через объект |
| `box.set_left` | 0 | FULL | [box.set_left](DRAWING_CORE.md) · вызов через объект |
| `box.set_lefttop` | 0 | FULL | [box.set_lefttop](DRAWING_CORE.md) · вызов через объект |
| `box.set_right` | 0 | FULL | [box.set_right](DRAWING_CORE.md) · вызов через объект |
| `box.set_rightbottom` | 0 | FULL | [box.set_rightbottom](DRAWING_CORE.md) · вызов через объект |
| `box.set_text` | 0 | FULL | [Профиль](DRAWING_CORE.md) · [Проверка](DEPTH_BATCH.md) · вызов через объект |
| `box.set_text_color` | 0 | FULL | [box.set_text_color](DRAWING_CORE.md) · вызов через объект |
| `box.set_text_font_family` | 0 | FULL | [box.set_text_font_family](DRAWING_CORE.md) · вызов через объект |
| `box.set_text_formatting` | 0 | FULL | [Профиль](DRAWING_CORE.md) · [Проверка](DEPTH_BATCH.md) · вызов через объект |
| `box.set_text_halign` | 0 | FULL | [box.set_text_halign](DRAWING_CORE.md) · вызов через объект |
| `box.set_text_size` | 0 | FULL | [box.set_text_size](DRAWING_CORE.md) · вызов через объект |
| `box.set_text_valign` | 0 | FULL | [box.set_text_valign](DRAWING_CORE.md) · вызов через объект |
| `box.set_text_wrap` | 0 | FULL | [box.set_text_wrap](DRAWING_CORE.md) · вызов через объект |
| `box.set_top` | 0 | FULL | [box.set_top](DRAWING_CORE.md) · вызов через объект |
| `box.set_top_left_point` | 0 | FULL | [box.set_top_left_point](DRAWING_CORE.md) · вызов через объект |
| `box.set_xloc` | 0 | FULL | [box.set_xloc](DRAWING_CORE.md) · вызов через объект |
| `chart.point.copy` | 0 | FULL | `chart.point.copy` · [Проверка](ENVIRONMENT_BATCH.md) |
| `chart.point.from_index` | 0 | FULL | [chart.point.from_index](CHART_POINTS.md) |
| `chart.point.from_time` | 0 | FULL | [chart.point.from_time](CHART_POINTS.md) |
| `chart.point.new` | 0 | FULL | `chart.point.new` · [Проверка](ENVIRONMENT_BATCH.md) |
| `chart.point.now` | 0 | FULL | `chart.point.now` · [Проверка](ENVIRONMENT_BATCH.md) |
| `color` | 0 | FULL | [color](SCALAR_COLORS.md) |
| `color` | 1 | FULL | [color](SCALAR_COLORS.md) |
| `color` | 2 | FULL | [color](SCALAR_COLORS.md) |
| `color` | 3 | FULL | [color](SCALAR_COLORS.md) |
| `color.b` | 0 | FULL | [color.b](SCALAR_COLORS.md) |
| `color.b` | 1 | FULL | [color.b](SCALAR_COLORS.md) |
| `color.b` | 2 | FULL | [color.b](SCALAR_COLORS.md) |
| `color.b` | 3 | FULL | [color.b](SCALAR_COLORS.md) |
| `color.from_gradient` | 0 | PARTIAL | [Профиль](SCALAR_COLORS.md) · требуются возрастающие границы, равные и обратные границы отклоняются · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `color.g` | 0 | FULL | [color.g](SCALAR_COLORS.md) |
| `color.g` | 1 | FULL | [color.g](SCALAR_COLORS.md) |
| `color.g` | 2 | FULL | [color.g](SCALAR_COLORS.md) |
| `color.g` | 3 | FULL | [color.g](SCALAR_COLORS.md) |
| `color.new` | 0 | FULL | [color.new](SCALAR_COLORS.md) |
| `color.new` | 1 | FULL | [color.new](SCALAR_COLORS.md) |
| `color.new` | 2 | FULL | [color.new](SCALAR_COLORS.md) |
| `color.new` | 3 | FULL | [color.new](SCALAR_COLORS.md) |
| `color.r` | 0 | FULL | [color.r](SCALAR_COLORS.md) |
| `color.r` | 1 | FULL | [color.r](SCALAR_COLORS.md) |
| `color.r` | 2 | FULL | [color.r](SCALAR_COLORS.md) |
| `color.r` | 3 | FULL | [color.r](SCALAR_COLORS.md) |
| `color.rgb` | 0 | FULL | [color.rgb](SCALAR_COLORS.md) |
| `color.rgb` | 1 | FULL | [color.rgb](SCALAR_COLORS.md) |
| `color.rgb` | 2 | FULL | [color.rgb](SCALAR_COLORS.md) |
| `color.rgb` | 3 | FULL | [color.rgb](SCALAR_COLORS.md) |
| `color.t` | 0 | FULL | [color.t](SCALAR_COLORS.md) |
| `color.t` | 1 | FULL | [color.t](SCALAR_COLORS.md) |
| `color.t` | 2 | FULL | [color.t](SCALAR_COLORS.md) |
| `color.t` | 3 | FULL | [color.t](SCALAR_COLORS.md) |
| `dayofmonth` | 0 | FULL | [Профиль](CALENDAR_ZONES.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `dayofweek` | 0 | FULL | [Профиль](CALENDAR_ZONES.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `fill` | 0 | FULL | `bands.gradient_plot` · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `fill` | 1 | FULL | `bands.fill_hline` · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `fill` | 2 | FULL | `bands.fill_plot` · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `fixnan` | 0 | FULL | [fixnan](SCALAR_COLORS.md) |
| `fixnan` | 1 | FULL | [fixnan](SCALAR_COLORS.md) |
| `fixnan` | 2 | FULL | [fixnan](SCALAR_COLORS.md) |
| `float` | 0 | FULL | [float](SCALAR_COLORS.md) |
| `float` | 1 | FULL | [float](SCALAR_COLORS.md) |
| `float` | 2 | FULL | [float](SCALAR_COLORS.md) |
| `float` | 3 | FULL | [float](SCALAR_COLORS.md) |
| `footprint.buy_volume` | 0 | FULL | [Профиль](FOOTPRINT.md) · [Проверка](TRADING_BATCH.md) |
| `footprint.delta` | 0 | FULL | [Профиль](FOOTPRINT.md) · [Проверка](TRADING_BATCH.md) |
| `footprint.get_row_by_price` | 0 | FULL | [Профиль](FOOTPRINT.md) · [Проверка](TRADING_BATCH.md) |
| `footprint.poc` | 0 | FULL | [Профиль](FOOTPRINT.md) · [Проверка](TRADING_BATCH.md) |
| `footprint.rows` | 0 | FULL | [Профиль](FOOTPRINT.md) · [Проверка](TRADING_BATCH.md) |
| `footprint.sell_volume` | 0 | FULL | [Профиль](FOOTPRINT.md) · [Проверка](TRADING_BATCH.md) |
| `footprint.total_volume` | 0 | FULL | [Профиль](FOOTPRINT.md) · [Проверка](TRADING_BATCH.md) |
| `footprint.vah` | 0 | FULL | [Профиль](FOOTPRINT.md) · [Проверка](TRADING_BATCH.md) |
| `footprint.val` | 0 | FULL | [Профиль](FOOTPRINT.md) · [Проверка](TRADING_BATCH.md) |
| `hline` | 0 | FULL | `bands.hline` · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `hour` | 0 | FULL | [Профиль](CALENDAR_ZONES.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `indicator` | 0 | PARTIAL | `harness.indicator` · [Профиль](DYNAMIC_REQUESTS.md) · только значения по умолчанию для max_bars_back, timeframe, timeframe_gaps и calc_bars_count · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `input` | 0 | FULL | [Настройки](INPUTS.md) · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `input` | 1 | FULL | [Настройки](INPUTS.md) · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `input` | 2 | FULL | [Настройки](INPUTS.md) · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `input` | 3 | FULL | [Настройки](INPUTS.md) · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `input` | 4 | FULL | [Настройки](INPUTS.md) · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `input` | 5 | PARTIAL | [Настройки](INPUTS.md) · источник OHLCV, hl2, hlc3, ohlc4 или hlcc4, без рядов другого скрипта · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `input.bool` | 0 | FULL | [Настройки](INPUTS.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `input.color` | 0 | FULL | [Настройки](INPUTS.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `input.enum` | 0 | FULL | [Настройки](INPUTS.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `input.float` | 0 | FULL | [Настройки](INPUTS.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `input.float` | 1 | FULL | [Настройки](INPUTS.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `input.int` | 0 | FULL | [Настройки](INPUTS.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `input.int` | 1 | FULL | [Настройки](INPUTS.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `input.price` | 0 | FULL | [Настройки](INPUTS.md) · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `input.session` | 0 | PARTIAL | [глобальный параметр расписания](TRADING_SESSIONS.md) · ввод расписания ограничен синтаксисом локального календаря · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `input.source` | 0 | PARTIAL | [Настройки](INPUTS.md) · источник OHLCV, hl2, hlc3, ohlc4 или hlcc4, без рядов другого скрипта · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `input.string` | 0 | FULL | [Настройки](INPUTS.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `input.symbol` | 0 | PARTIAL | [Настройки](INPUTS.md) · значения ограничены форматом закреплённых инструментов и интервалов · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `input.text_area` | 0 | FULL | [Настройки](INPUTS.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `input.time` | 0 | FULL | [константная дата, параметры запуска и поле UTC](DATE_INPUTS.md) · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `input.timeframe` | 0 | PARTIAL | [Настройки](INPUTS.md) · значения ограничены форматом закреплённых инструментов и интервалов · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `int` | 0 | FULL | [Профиль](SCALAR_COLORS.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `int` | 1 | FULL | [Профиль](SCALAR_COLORS.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `int` | 2 | FULL | [Профиль](SCALAR_COLORS.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `int` | 3 | FULL | [Профиль](SCALAR_COLORS.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `label` | 0 | FULL | [приведение na или ссылки того же вида](SCRIPT_OPERATIONS.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `label.copy` | 0 | FULL | [label.copy](DRAWING_CORE.md) · вызов через объект |
| `label.delete` | 0 | FULL | [label.delete](DRAWING_CORE.md) · вызов через объект |
| `label.get_text` | 0 | FULL | [label.get_text](DRAWING_CORE.md) · вызов через объект |
| `label.get_x` | 0 | FULL | [label.get_x](DRAWING_CORE.md) · вызов через объект |
| `label.get_y` | 0 | FULL | [label.get_y](DRAWING_CORE.md) · вызов через объект |
| `label.new` | 0 | PARTIAL | [Профиль](DRAWING_CORE.md) · доступны все стили, но цвет по умолчанию и переменный yloc требуют сверки · [Проверка](DEPTH_BATCH.md) |
| `label.new` | 1 | PARTIAL | [Профиль](DRAWING_CORE.md) · доступны все стили, но цвет по умолчанию и переменный yloc требуют сверки · [Проверка](DEPTH_BATCH.md) |
| `label.set_color` | 0 | FULL | [label.set_color](DRAWING_CORE.md) · вызов через объект |
| `label.set_point` | 0 | FULL | [label.set_point](DRAWING_CORE.md) · вызов через объект |
| `label.set_size` | 0 | FULL | [Профиль](DRAWING_CORE.md) · [Проверка](DEPTH_BATCH.md) · вызов через объект |
| `label.set_style` | 0 | FULL | [Профиль](DRAWING_CORE.md) · [Проверка](DEPTH_BATCH.md) · вызов через объект |
| `label.set_text` | 0 | FULL | [Профиль](DRAWING_CORE.md) · [Проверка](DEPTH_BATCH.md) · вызов через объект |
| `label.set_text_font_family` | 0 | FULL | [label.set_text_font_family](DRAWING_CORE.md) · вызов через объект |
| `label.set_text_formatting` | 0 | FULL | [Профиль](DRAWING_CORE.md) · [Проверка](DEPTH_BATCH.md) · вызов через объект |
| `label.set_textalign` | 0 | FULL | [label.set_textalign](DRAWING_CORE.md) · вызов через объект |
| `label.set_textcolor` | 0 | FULL | [label.set_textcolor](DRAWING_CORE.md) · вызов через объект |
| `label.set_tooltip` | 0 | FULL | [Профиль](DRAWING_CORE.md) · [Проверка](DEPTH_BATCH.md) · вызов через объект |
| `label.set_x` | 0 | FULL | [label.set_x](DRAWING_CORE.md) · вызов через объект |
| `label.set_xloc` | 0 | FULL | [label.set_xloc](DRAWING_CORE.md) · вызов через объект |
| `label.set_xy` | 0 | FULL | [label.set_xy](DRAWING_CORE.md) · вызов через объект |
| `label.set_y` | 0 | FULL | [label.set_y](DRAWING_CORE.md) · вызов через объект |
| `label.set_yloc` | 0 | FULL | [label.set_yloc](DRAWING_CORE.md) · вызов через объект |
| `library` | 0 | PARTIAL | локальный импорт типизированных функций · [Профиль](LIBRARY_ARCHIVES.md) |
| `line` | 0 | FULL | [приведение na или ссылки того же вида](SCRIPT_OPERATIONS.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `line.copy` | 0 | FULL | [line.copy](DRAWING_CORE.md) · вызов через объект |
| `line.delete` | 0 | FULL | [line.delete](DRAWING_CORE.md) · вызов через объект |
| `line.get_price` | 0 | PARTIAL | [Профиль](DRAWING_CORE.md) · архив не определяет результат для вертикали, отсутствующих координат и удалённого ID · [Проверка](DEPTH_BATCH.md) · вызов через объект |
| `line.get_x1` | 0 | FULL | [line.get_x1](DRAWING_CORE.md) · вызов через объект |
| `line.get_x2` | 0 | FULL | [line.get_x2](DRAWING_CORE.md) · вызов через объект |
| `line.get_y1` | 0 | FULL | [line.get_y1](DRAWING_CORE.md) · вызов через объект |
| `line.get_y2` | 0 | FULL | [line.get_y2](DRAWING_CORE.md) · вызов через объект |
| `line.new` | 0 | FULL | [Профиль](DRAWING_CORE.md) · [Проверка](DEPTH_BATCH.md) |
| `line.new` | 1 | FULL | [Профиль](DRAWING_CORE.md) · [Проверка](DEPTH_BATCH.md) |
| `line.set_color` | 0 | FULL | [line.set_color](DRAWING_CORE.md) · вызов через объект |
| `line.set_extend` | 0 | FULL | [line.set_extend](DRAWING_CORE.md) · вызов через объект |
| `line.set_first_point` | 0 | FULL | [line.set_first_point](DRAWING_CORE.md) · вызов через объект |
| `line.set_second_point` | 0 | FULL | [line.set_second_point](DRAWING_CORE.md) · вызов через объект |
| `line.set_style` | 0 | FULL | [line.set_style](DRAWING_CORE.md) · вызов через объект |
| `line.set_width` | 0 | FULL | [Профиль](DRAWING_CORE.md) · [Проверка](DEPTH_BATCH.md) · вызов через объект |
| `line.set_x1` | 0 | FULL | [line.set_x1](DRAWING_CORE.md) · вызов через объект |
| `line.set_x2` | 0 | FULL | [line.set_x2](DRAWING_CORE.md) · вызов через объект |
| `line.set_xloc` | 0 | FULL | [line.set_xloc](DRAWING_CORE.md) · вызов через объект |
| `line.set_xy1` | 0 | FULL | [line.set_xy1](DRAWING_CORE.md) · вызов через объект |
| `line.set_xy2` | 0 | FULL | [line.set_xy2](DRAWING_CORE.md) · вызов через объект |
| `line.set_y1` | 0 | FULL | [line.set_y1](DRAWING_CORE.md) · вызов через объект |
| `line.set_y2` | 0 | FULL | [line.set_y2](DRAWING_CORE.md) · вызов через объект |
| `linefill` | 0 | FULL | [приведение na или ссылки того же вида](SCRIPT_OPERATIONS.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `linefill.delete` | 0 | FULL | [linefill.delete](DRAWING_CORE.md) · вызов через объект |
| `linefill.get_line1` | 0 | FULL | [linefill.get_line1](DRAWING_CORE.md) · вызов через объект |
| `linefill.get_line2` | 0 | FULL | [linefill.get_line2](DRAWING_CORE.md) · вызов через объект |
| `linefill.new` | 0 | PARTIAL | [Профиль](DRAWING_CORE.md) · OpenPine считает переставленную пару той же заливкой, архив не определяет обратный порядок и смешанные панели · [Проверка](DEPTH_BATCH.md) |
| `linefill.set_color` | 0 | FULL | [linefill.set_color](DRAWING_CORE.md) · вызов через объект |
| `log.error` | 0 | FULL | `diagnostic.log_error` · [Проверка](ENVIRONMENT_BATCH.md) |
| `log.error` | 1 | FULL | `diagnostic.log_error` · [Профиль](SCRIPT_OPERATIONS.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `log.info` | 0 | FULL | `diagnostic.log_info` · [Проверка](ENVIRONMENT_BATCH.md) |
| `log.info` | 1 | FULL | `diagnostic.log_info` · [Профиль](SCRIPT_OPERATIONS.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `log.warning` | 0 | FULL | `diagnostic.log_warning` · [Проверка](ENVIRONMENT_BATCH.md) |
| `log.warning` | 1 | FULL | `diagnostic.log_warning` · [Профиль](SCRIPT_OPERATIONS.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `map.clear` | 0 | FULL | [закрытый набор типов и лимиты коллекции](MAPS.md) · [Проверка](TRADING_BATCH.md) |
| `map.contains` | 0 | FULL | [закрытый набор типов и лимиты коллекции](MAPS.md) · [Проверка](TRADING_BATCH.md) |
| `map.copy` | 0 | FULL | [закрытый набор типов и лимиты коллекции](MAPS.md) · [Проверка](TRADING_BATCH.md) |
| `map.get` | 0 | FULL | [закрытый набор типов и лимиты коллекции](MAPS.md) · [Проверка](TRADING_BATCH.md) |
| `map.keys` | 0 | FULL | [закрытый набор типов и лимиты коллекции](MAPS.md) · [Проверка](TRADING_BATCH.md) |
| `map.new<type,type>` | 0 | FULL | [закрытый набор типов и лимиты коллекции](MAPS.md) · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `map.put` | 0 | FULL | [закрытый набор типов и лимиты коллекции](MAPS.md) · [Проверка](TRADING_BATCH.md) |
| `map.put_all` | 0 | FULL | [закрытый набор типов и лимиты коллекции](MAPS.md) · [Проверка](TRADING_BATCH.md) |
| `map.remove` | 0 | FULL | [закрытый набор типов и лимиты коллекции](MAPS.md) · [Проверка](TRADING_BATCH.md) |
| `map.size` | 0 | FULL | [закрытый набор типов и лимиты коллекции](MAPS.md) · [Проверка](TRADING_BATCH.md) |
| `map.values` | 0 | FULL | [закрытый набор типов и лимиты коллекции](MAPS.md) · [Проверка](TRADING_BATCH.md) |
| `math.abs` | 0 | FULL | [numeric.abs](MATH_SCALARS.md) |
| `math.abs` | 1 | FULL | [numeric.abs](MATH_SCALARS.md) |
| `math.abs` | 2 | FULL | [numeric.abs](MATH_SCALARS.md) |
| `math.abs` | 3 | FULL | [numeric.abs](MATH_SCALARS.md) |
| `math.abs` | 4 | FULL | [numeric.abs](MATH_SCALARS.md) |
| `math.abs` | 5 | FULL | [numeric.abs](MATH_SCALARS.md) |
| `math.abs` | 6 | FULL | [numeric.abs](MATH_SCALARS.md) |
| `math.abs` | 7 | FULL | [numeric.abs](MATH_SCALARS.md) |
| `math.acos` | 0 | FULL | [numeric.acos](MATH_SCALARS.md) |
| `math.acos` | 1 | FULL | [numeric.acos](MATH_SCALARS.md) |
| `math.acos` | 2 | FULL | [numeric.acos](MATH_SCALARS.md) |
| `math.acos` | 3 | FULL | [numeric.acos](MATH_SCALARS.md) |
| `math.asin` | 0 | FULL | [numeric.asin](MATH_SCALARS.md) |
| `math.asin` | 1 | FULL | [numeric.asin](MATH_SCALARS.md) |
| `math.asin` | 2 | FULL | [numeric.asin](MATH_SCALARS.md) |
| `math.asin` | 3 | FULL | [numeric.asin](MATH_SCALARS.md) |
| `math.atan` | 0 | FULL | [numeric.atan](MATH_SCALARS.md) |
| `math.atan` | 1 | FULL | [numeric.atan](MATH_SCALARS.md) |
| `math.atan` | 2 | FULL | [numeric.atan](MATH_SCALARS.md) |
| `math.atan` | 3 | FULL | [numeric.atan](MATH_SCALARS.md) |
| `math.avg` | 0 | FULL | `numeric.avg` · [Профиль](NUMERIC_BATCH.md) |
| `math.avg` | 1 | FULL | `numeric.avg` · [Профиль](NUMERIC_BATCH.md) |
| `math.ceil` | 0 | FULL | [numeric.ceil](MATH_SCALARS.md) |
| `math.ceil` | 1 | FULL | [numeric.ceil](MATH_SCALARS.md) |
| `math.ceil` | 2 | FULL | [numeric.ceil](MATH_SCALARS.md) |
| `math.ceil` | 3 | FULL | [numeric.ceil](MATH_SCALARS.md) |
| `math.cos` | 0 | FULL | [numeric.cos](MATH_SCALARS.md) |
| `math.cos` | 1 | FULL | [numeric.cos](MATH_SCALARS.md) |
| `math.cos` | 2 | FULL | [numeric.cos](MATH_SCALARS.md) |
| `math.cos` | 3 | FULL | [numeric.cos](MATH_SCALARS.md) |
| `math.exp` | 0 | FULL | [numeric.exp](MATH_SCALARS.md) |
| `math.exp` | 1 | FULL | [numeric.exp](MATH_SCALARS.md) |
| `math.exp` | 2 | FULL | [numeric.exp](MATH_SCALARS.md) |
| `math.exp` | 3 | FULL | [numeric.exp](MATH_SCALARS.md) |
| `math.floor` | 0 | FULL | [numeric.floor](MATH_SCALARS.md) |
| `math.floor` | 1 | FULL | [numeric.floor](MATH_SCALARS.md) |
| `math.floor` | 2 | FULL | [numeric.floor](MATH_SCALARS.md) |
| `math.floor` | 3 | FULL | [numeric.floor](MATH_SCALARS.md) |
| `math.log` | 0 | FULL | [numeric.log](MATH_SCALARS.md) |
| `math.log` | 1 | FULL | [numeric.log](MATH_SCALARS.md) |
| `math.log` | 2 | FULL | [numeric.log](MATH_SCALARS.md) |
| `math.log` | 3 | FULL | [numeric.log](MATH_SCALARS.md) |
| `math.log10` | 0 | FULL | [numeric.log10](MATH_SCALARS.md) |
| `math.log10` | 1 | FULL | [numeric.log10](MATH_SCALARS.md) |
| `math.log10` | 2 | FULL | [numeric.log10](MATH_SCALARS.md) |
| `math.log10` | 3 | FULL | [numeric.log10](MATH_SCALARS.md) |
| `math.max` | 0 | FULL | `numeric.max` · [Профиль](NUMERIC_BATCH.md) |
| `math.max` | 1 | FULL | `numeric.max` · [Профиль](NUMERIC_BATCH.md) |
| `math.max` | 2 | FULL | `numeric.max` · [Профиль](NUMERIC_BATCH.md) |
| `math.max` | 3 | FULL | `numeric.max` · [Профиль](NUMERIC_BATCH.md) |
| `math.max` | 4 | FULL | `numeric.max` · [Профиль](NUMERIC_BATCH.md) |
| `math.max` | 5 | FULL | `numeric.max` · [Профиль](NUMERIC_BATCH.md) |
| `math.max` | 6 | FULL | `numeric.max` · [Профиль](NUMERIC_BATCH.md) |
| `math.max` | 7 | FULL | `numeric.max` · [Профиль](NUMERIC_BATCH.md) |
| `math.min` | 0 | FULL | `numeric.min` · [Профиль](NUMERIC_BATCH.md) |
| `math.min` | 1 | FULL | `numeric.min` · [Профиль](NUMERIC_BATCH.md) |
| `math.min` | 2 | FULL | `numeric.min` · [Профиль](NUMERIC_BATCH.md) |
| `math.min` | 3 | FULL | `numeric.min` · [Профиль](NUMERIC_BATCH.md) |
| `math.min` | 4 | FULL | `numeric.min` · [Профиль](NUMERIC_BATCH.md) |
| `math.min` | 5 | FULL | `numeric.min` · [Профиль](NUMERIC_BATCH.md) |
| `math.min` | 6 | FULL | `numeric.min` · [Профиль](NUMERIC_BATCH.md) |
| `math.min` | 7 | FULL | `numeric.min` · [Профиль](NUMERIC_BATCH.md) |
| `math.pow` | 0 | FULL | [numeric.pow](MATH_SCALARS.md) |
| `math.pow` | 1 | FULL | [numeric.pow](MATH_SCALARS.md) |
| `math.pow` | 2 | FULL | [numeric.pow](MATH_SCALARS.md) |
| `math.pow` | 3 | FULL | [numeric.pow](MATH_SCALARS.md) |
| `math.random` | 0 | PARTIAL | `script.random` · [Профиль](NUMERIC_BATCH.md) · собственный генератор OpenPine с фиксированным seed по умолчанию, архив не задаёт последовательность · [Проверка](DEPTH_BATCH.md) |
| `math.round` | 0 | FULL | [numeric.round](MATH_SCALARS.md) |
| `math.round` | 1 | FULL | [numeric.round](MATH_SCALARS.md) |
| `math.round` | 2 | FULL | [numeric.round](MATH_SCALARS.md) |
| `math.round` | 3 | FULL | [numeric.round](MATH_SCALARS.md) |
| `math.round` | 4 | FULL | [numeric.round](MATH_SCALARS.md) |
| `math.round` | 5 | FULL | [numeric.round](MATH_SCALARS.md) |
| `math.round` | 6 | FULL | [numeric.round](MATH_SCALARS.md) |
| `math.round` | 7 | FULL | [numeric.round](MATH_SCALARS.md) |
| `math.round_to_mintick` | 0 | FULL | `environment.round_to_mintick` · [Профиль](NUMERIC_BATCH.md) |
| `math.round_to_mintick` | 1 | FULL | `environment.round_to_mintick` · [Профиль](NUMERIC_BATCH.md) |
| `math.sign` | 0 | FULL | [numeric.sign](MATH_SCALARS.md) |
| `math.sign` | 1 | FULL | [numeric.sign](MATH_SCALARS.md) |
| `math.sign` | 2 | FULL | [numeric.sign](MATH_SCALARS.md) |
| `math.sign` | 3 | FULL | [numeric.sign](MATH_SCALARS.md) |
| `math.sin` | 0 | FULL | [numeric.sin](MATH_SCALARS.md) |
| `math.sin` | 1 | FULL | [numeric.sin](MATH_SCALARS.md) |
| `math.sin` | 2 | FULL | [numeric.sin](MATH_SCALARS.md) |
| `math.sin` | 3 | FULL | [numeric.sin](MATH_SCALARS.md) |
| `math.sqrt` | 0 | FULL | [numeric.sqrt](MATH_SCALARS.md) |
| `math.sqrt` | 1 | FULL | [numeric.sqrt](MATH_SCALARS.md) |
| `math.sqrt` | 2 | FULL | [numeric.sqrt](MATH_SCALARS.md) |
| `math.sqrt` | 3 | FULL | [numeric.sqrt](MATH_SCALARS.md) |
| `math.sum` | 0 | FULL | `signals.sum` · [Профиль](NUMERIC_BATCH.md) |
| `math.tan` | 0 | FULL | [numeric.tan](MATH_SCALARS.md) |
| `math.tan` | 1 | FULL | [numeric.tan](MATH_SCALARS.md) |
| `math.tan` | 2 | FULL | [numeric.tan](MATH_SCALARS.md) |
| `math.tan` | 3 | FULL | [numeric.tan](MATH_SCALARS.md) |
| `math.todegrees` | 0 | FULL | [numeric.todegrees](MATH_SCALARS.md) |
| `math.toradians` | 0 | FULL | [numeric.toradians](MATH_SCALARS.md) |
| `matrix.add_col` | 0 | PARTIAL | [Профиль](MATRICES.md) · архив не поясняет, считается ли пустой форма 0×N или N×0 · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.add_row` | 0 | PARTIAL | [Профиль](MATRICES.md) · архив не поясняет, считается ли пустой форма 0×N или N×0 · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.avg` | 0 | PARTIAL | [Профиль](MATRICES.md) · архив не определяет обработку пропусков · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.avg` | 1 | PARTIAL | [Профиль](MATRICES.md) · архив не определяет пропуски и округление дробного среднего · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.col` | 0 | FULL | [matrix.col](MATRICES.md) |
| `matrix.columns` | 0 | FULL | [matrix.columns](MATRICES.md) |
| `matrix.concat` | 0 | FULL | [matrix.concat](MATRICES.md) |
| `matrix.copy` | 0 | FULL | [matrix.copy](MATRICES.md) |
| `matrix.det` | 0 | FULL | [закрытый набор типов и лимиты коллекции](MATRICES.md) · [Проверка](TRADING_BATCH.md) |
| `matrix.det` | 1 | FULL | [закрытый набор типов и лимиты коллекции](MATRICES.md) · [Проверка](TRADING_BATCH.md) |
| `matrix.diff` | 0 | PARTIAL | [Профиль](MATRICES.md) · сигнатура matrix<int> включает скаляр float, OpenPine повышает смешанные операции до float · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.diff` | 1 | FULL | [Профиль](MATRICES.md) · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.eigenvalues` | 0 | PARTIAL | [закрытый набор типов и лимиты коллекции](MATRICES.md) · только действительный спектр, для кратных корней действуют численные пороги · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.eigenvalues` | 1 | PARTIAL | [закрытый набор типов и лимиты коллекции](MATRICES.md) · целочисленная форма требует целого спектра и представимого базиса · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.eigenvectors` | 0 | PARTIAL | [закрытый набор типов и лимиты коллекции](MATRICES.md) · только действительный спектр, для кратных корней действуют численные пороги · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.eigenvectors` | 1 | PARTIAL | [закрытый набор типов и лимиты коллекции](MATRICES.md) · целочисленная форма требует целого спектра и представимого базиса · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.elements_count` | 0 | FULL | [matrix.elements_count](MATRICES.md) |
| `matrix.fill` | 0 | FULL | [matrix.fill](MATRICES.md) |
| `matrix.get` | 0 | FULL | [matrix.get](MATRICES.md) |
| `matrix.inv` | 0 | FULL | [закрытый набор типов и лимиты коллекции](MATRICES.md) · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.inv` | 1 | PARTIAL | [закрытый набор типов и лимиты коллекции](MATRICES.md) · целочисленный результат требует точной представимости всех элементов обратной матрицы · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.is_antidiagonal` | 0 | FULL | [matrix.is_antidiagonal](MATRICES.md) |
| `matrix.is_antisymmetric` | 0 | FULL | [matrix.is_antisymmetric](MATRICES.md) |
| `matrix.is_binary` | 0 | FULL | [matrix.is_binary](MATRICES.md) |
| `matrix.is_diagonal` | 0 | FULL | [matrix.is_diagonal](MATRICES.md) |
| `matrix.is_identity` | 0 | FULL | [matrix.is_identity](MATRICES.md) |
| `matrix.is_square` | 0 | FULL | [matrix.is_square](MATRICES.md) |
| `matrix.is_stochastic` | 0 | PARTIAL | [Профиль](MATRICES.md) · архив не задаёт направление нормирования и допуск суммы · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.is_symmetric` | 0 | FULL | [matrix.is_symmetric](MATRICES.md) |
| `matrix.is_triangular` | 0 | FULL | [matrix.is_triangular](MATRICES.md) |
| `matrix.is_zero` | 0 | FULL | [matrix.is_zero](MATRICES.md) |
| `matrix.kron` | 0 | FULL | [Профиль](MATRICES.md) · [Проверка](TRADING_BATCH.md) |
| `matrix.kron` | 1 | FULL | [matrix.kron](MATRICES.md) |
| `matrix.max` | 0 | FULL | [matrix.max](MATRICES.md) |
| `matrix.max` | 1 | FULL | [matrix.max](MATRICES.md) |
| `matrix.median` | 0 | FULL | [matrix.median](MATRICES.md) |
| `matrix.median` | 1 | PARTIAL | [Профиль](MATRICES.md) · архив не определяет округление дробной медианы · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.min` | 0 | FULL | [matrix.min](MATRICES.md) |
| `matrix.min` | 1 | FULL | [matrix.min](MATRICES.md) |
| `matrix.mode` | 0 | FULL | [matrix.mode](MATRICES.md) |
| `matrix.mode` | 1 | FULL | [matrix.mode](MATRICES.md) |
| `matrix.mult` | 0 | PARTIAL | [Профиль](MATRICES.md) · сигнатура matrix<int> включает скаляр float, OpenPine повышает смешанные операции до float · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.mult` | 1 | FULL | [Профиль](MATRICES.md) · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.mult` | 2 | FULL | [matrix.mult](MATRICES.md) |
| `matrix.mult` | 3 | FULL | [Профиль](MATRICES.md) · [Проверка](TRADING_BATCH.md) |
| `matrix.new<type>` | 0 | PARTIAL | [Профиль](MATRICES.md) · каждая размерность ограничена 100 000, в том числе при нулевой длине второй оси · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.pinv` | 0 | FULL | [закрытый набор типов и лимиты коллекции](MATRICES.md) · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.pinv` | 1 | PARTIAL | [закрытый набор типов и лимиты коллекции](MATRICES.md) · целочисленный результат требует точной представимости всех элементов обратной матрицы · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.pow` | 0 | PARTIAL | [Профиль](MATRICES.md) · архив не задаёт нулевую и отрицательную степени, профиль требует представимой обратной матрицы для отрицательной · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.pow` | 1 | PARTIAL | [Профиль](MATRICES.md) · архив не задаёт нулевую и отрицательную степени, профиль требует представимой обратной матрицы для отрицательной · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.rank` | 0 | PARTIAL | [закрытый набор типов и лимиты коллекции](MATRICES.md) · профиль принимает только числа и применяет масштабный порог для float, архив задаёт matrix<> · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.remove_col` | 0 | PARTIAL | [Профиль](MATRICES.md) · архивный индекс по умолчанию равен размеру и выходит за границу · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.remove_row` | 0 | PARTIAL | [Профиль](MATRICES.md) · архивный индекс по умолчанию равен размеру и выходит за границу · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.reshape` | 0 | FULL | [matrix.reshape](MATRICES.md) |
| `matrix.reverse` | 0 | FULL | [matrix.reverse](MATRICES.md) |
| `matrix.row` | 0 | FULL | [matrix.row](MATRICES.md) |
| `matrix.rows` | 0 | FULL | [matrix.rows](MATRICES.md) |
| `matrix.set` | 0 | FULL | [matrix.set](MATRICES.md) |
| `matrix.sort` | 0 | FULL | [Профиль](MATRICES.md) · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.sort` | 1 | FULL | [Профиль](MATRICES.md) · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.submatrix` | 0 | FULL | [matrix.submatrix](MATRICES.md) |
| `matrix.sum` | 0 | PARTIAL | [Профиль](MATRICES.md) · сигнатура matrix<int> включает скаляр float, OpenPine повышает смешанные операции до float · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.sum` | 1 | FULL | [Профиль](MATRICES.md) · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `matrix.swap_columns` | 0 | FULL | [matrix.swap_columns](MATRICES.md) |
| `matrix.swap_rows` | 0 | FULL | [matrix.swap_rows](MATRICES.md) |
| `matrix.trace` | 0 | FULL | [matrix.trace](MATRICES.md) |
| `matrix.trace` | 1 | FULL | [matrix.trace](MATRICES.md) |
| `matrix.transpose` | 0 | FULL | [matrix.transpose](MATRICES.md) |
| `max_bars_back` | 0 | PARTIAL | `history.reserve` · [Границы исторического профиля](SCRIPT_OPERATIONS.md) · числа, bool, цвета и графические ID, без коллекций и пользовательских типов · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `minute` | 0 | FULL | [Профиль](CALENDAR_ZONES.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `month` | 0 | FULL | [Профиль](CALENDAR_ZONES.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `na` | 0 | FULL | [na](SCALAR_COLORS.md) |
| `na` | 1 | FULL | [Профиль](SCALAR_COLORS.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `nz` | 0 | FULL | [nz](SCALAR_COLORS.md) |
| `nz` | 1 | FULL | [nz](SCALAR_COLORS.md) |
| `nz` | 2 | FULL | [nz](SCALAR_COLORS.md) |
| `nz` | 3 | FULL | [nz](SCALAR_COLORS.md) |
| `nz` | 4 | FULL | [nz](SCALAR_COLORS.md) |
| `nz` | 5 | FULL | [nz](SCALAR_COLORS.md) |
| `plot` | 0 | FULL | `colors.plot` · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `plotarrow` | 0 | FULL | `markers.plotarrow` · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `plotbar` | 0 | FULL | `ohlc.plotbar` · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `plotcandle` | 0 | FULL | `ohlc.plotcandle` · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](TRADING_BATCH.md) |
| `plotchar` | 0 | FULL | `markers.plotchar` · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `plotshape` | 0 | FULL | `markers.plotshape` · [Проверка](TRADING_BATCH.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `polyline.delete` | 0 | FULL | `polyline.delete` · [Проверка](ENVIRONMENT_BATCH.md) · вызов через объект |
| `polyline.new` | 0 | PARTIAL | `polyline.new_styled` · прямая или сглаженная ломаная, до 512 точек на ID и 8192 живых точек, curved задаётся константой · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `request.currency_rate` | 0 | PARTIAL | [дневные курсы](CURRENCY_RATES.md) · закреплённая валютная пара, без смены валют на каждом баре · [Проверка](TRADING_BATCH.md) |
| `request.dividends` | 0 | PARTIAL | [дневные курсы](CURRENCY_RATES.md) · фиксированный рынок и поле, флаги слияния не могут меняться в ходе исполнения · [Проверка](TRADING_BATCH.md) |
| `request.earnings` | 0 | PARTIAL | [дневные курсы](CURRENCY_RATES.md) · фиксированный рынок и поле, флаги слияния не могут меняться в ходе исполнения · [Проверка](TRADING_BATCH.md) |
| `request.economic` | 0 | PARTIAL | [макроданные](ECONOMIC_DATA.md) · только US и пять полей GDP, GDPQQ, GDPYY, UR и INTR · [Проверка](TRADING_BATCH.md) |
| `request.financial` | 0 | PARTIAL | [периоды и публикации](FINANCIAL.md) · девять показателей, идентификатор и период фиксированы при компиляции · [Проверка](TRADING_BATCH.md) |
| `request.footprint` | 0 | PARTIAL | [Профиль](FOOTPRINT.md) · один запрос по закрытым минутам, до 4096 уровней, объём агрегируется по цене закрытия · [Проверка](TRADING_BATCH.md) |
| `request.quandl` | 0 | PARTIAL | [Профиль](LIBRARY_ARCHIVES.md) · дневные закреплённые снимки, источник и идентификатор ряда фиксированы · [Проверка](TRADING_BATCH.md) |
| `request.security` | 0 | PARTIAL | `context.request` · часть типов expression вне профиля · gaps ограничен const · lookahead ограничен const · ignore_invalid_symbol ограничен const · currency ограничен const · calc_bars_count ограничен const · calc_bars_count по фактическим свечам, пересчёт цен по закреплённой валютной паре · [Профиль](SECURITY_CURRENCY.md) · до 32 рынков, вложенный выбор по свечам вызывающего рынка, первое обращение на истории · [Профиль](DYNAMIC_REQUESTS.md) · локальные массивы и плоский UDT внутри скалярной функции · [Примеры](CONTEXT_GRAPH.md) · параметр calc_bars_count фиксируется при компиляции, снимки рынков выбираются до исполнения · [Проверка](TRADING_BATCH.md) |
| `request.security_lower_tf` | 0 | PARTIAL | `context.lower_tf` · часть типов expression вне профиля · ignore_invalid_symbol ограничен const · currency ограничен const · ignore_invalid_timeframe ограничен const · calc_bars_count ограничен const · na-ссылка для неизвестного символа, пересчёт цены на закрытии каждой младшей свечи · [Профиль](SECURITY_CURRENCY.md) · до 32 рынков, вложенный выбор по свечам вызывающего рынка, первое обращение на истории · [Профиль](DYNAMIC_REQUESTS.md) · параметр calc_bars_count фиксируется при компиляции, снимки рынков выбираются до исполнения · [Проверка](TRADING_BATCH.md) |
| `request.seed` | 0 | PARTIAL | [Профиль](LIBRARY_ARCHIVES.md) · дневные закреплённые снимки, источник и идентификатор ряда фиксированы · [Проверка](TRADING_BATCH.md) |
| `request.splits` | 0 | PARTIAL | [корпоративные события](CORPORATE_ACTIONS.md) · фиксированный рынок и поле, флаги слияния не могут меняться в ходе исполнения · [Проверка](TRADING_BATCH.md) |
| `runtime.error` | 0 | FULL | `diagnostic.error` · [Границы исторического профиля](SCRIPT_OPERATIONS.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `second` | 0 | FULL | [Профиль](CALENDAR_ZONES.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `str.contains` | 0 | FULL | [scalar.contains](STRING_SCALARS.md) |
| `str.contains` | 1 | FULL | [scalar.contains](STRING_SCALARS.md) |
| `str.contains` | 2 | FULL | [scalar.contains](STRING_SCALARS.md) |
| `str.endswith` | 0 | FULL | [scalar.endswith](STRING_SCALARS.md) |
| `str.endswith` | 1 | FULL | [scalar.endswith](STRING_SCALARS.md) |
| `str.endswith` | 2 | FULL | [scalar.endswith](STRING_SCALARS.md) |
| `str.format` | 0 | PARTIAL | `strings.format` · [Профиль](STRING_FORMAT.md) · number, date и time с ограниченным набором пользовательских масок · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `str.format` | 1 | PARTIAL | `strings.format` · [Профиль](STRING_FORMAT.md) · number, date и time с ограниченным набором пользовательских масок · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `str.format_time` | 0 | PARTIAL | `strings.format_time` · [Профиль](TIME_FORMAT.md) · подмножество календарных масок и закреплённые часовые пояса · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `str.length` | 0 | FULL | [scalar.length](STRING_SCALARS.md) |
| `str.length` | 1 | FULL | [scalar.length](STRING_SCALARS.md) |
| `str.length` | 2 | FULL | [scalar.length](STRING_SCALARS.md) |
| `str.lower` | 0 | FULL | [scalar.lower](STRING_SCALARS.md) |
| `str.lower` | 1 | FULL | [scalar.lower](STRING_SCALARS.md) |
| `str.lower` | 2 | FULL | [scalar.lower](STRING_SCALARS.md) |
| `str.match` | 0 | PARTIAL | `scalar.match` · [Профиль](STRING_MATCH.md) · есть счётные повторы и классы, нет групп и альтернатив · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `str.match` | 1 | PARTIAL | `scalar.match` · [Профиль](STRING_MATCH.md) · есть счётные повторы и классы, нет групп и альтернатив · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `str.pos` | 0 | FULL | [scalar.pos](STRING_SCALARS.md) |
| `str.pos` | 1 | FULL | [scalar.pos](STRING_SCALARS.md) |
| `str.pos` | 2 | FULL | [scalar.pos](STRING_SCALARS.md) |
| `str.repeat` | 0 | FULL | [scalar.repeat](STRING_SCALARS.md) |
| `str.repeat` | 1 | FULL | [scalar.repeat](STRING_SCALARS.md) |
| `str.repeat` | 2 | FULL | [scalar.repeat](STRING_SCALARS.md) |
| `str.repeat` | 3 | FULL | [scalar.repeat](STRING_SCALARS.md) |
| `str.replace` | 0 | FULL | [scalar.replace](STRING_SCALARS.md) |
| `str.replace` | 1 | FULL | [scalar.replace](STRING_SCALARS.md) |
| `str.replace` | 2 | FULL | [scalar.replace](STRING_SCALARS.md) |
| `str.replace_all` | 0 | FULL | [scalar.replace_all](STRING_SCALARS.md) |
| `str.replace_all` | 1 | FULL | [scalar.replace_all](STRING_SCALARS.md) |
| `str.split` | 0 | FULL | [массивы строк, объединение чисел, ограничения размера и работы](ARRAY_TEXT.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `str.startswith` | 0 | FULL | [scalar.startswith](STRING_SCALARS.md) |
| `str.startswith` | 1 | FULL | [scalar.startswith](STRING_SCALARS.md) |
| `str.startswith` | 2 | FULL | [scalar.startswith](STRING_SCALARS.md) |
| `str.substring` | 0 | FULL | [scalar.substring.end](STRING_SCALARS.md) |
| `str.substring` | 1 | FULL | [scalar.substring.end](STRING_SCALARS.md) |
| `str.substring` | 2 | FULL | [scalar.substring.end](STRING_SCALARS.md) |
| `str.tonumber` | 0 | FULL | [scalar.tonumber](STRING_SCALARS.md) |
| `str.tonumber` | 1 | FULL | [scalar.tonumber](STRING_SCALARS.md) |
| `str.tonumber` | 2 | FULL | [scalar.tonumber](STRING_SCALARS.md) |
| `str.tonumber` | 3 | FULL | [scalar.tonumber](STRING_SCALARS.md) |
| `str.tostring` | 0 | FULL | `scalar.tostring` · `strings.collection` · [версионный контракт](ENUMS.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `str.tostring` | 1 | FULL | `scalar.tostring` · [версионный контракт](ENUMS.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `str.tostring` | 2 | FULL | подпись константного члена enum · [Версии и квалификаторы](ENUMS.md) |
| `str.tostring` | 3 | FULL | `scalar.tostring.format` · [форматирование по шагу инструмента](TICK_PRICE.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `str.tostring` | 4 | FULL | `scalar.tostring.format` · [форматирование по шагу инструмента](TICK_PRICE.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `str.trim` | 0 | FULL | [scalar.trim](STRING_SCALARS.md) |
| `str.trim` | 1 | FULL | [scalar.trim](STRING_SCALARS.md) |
| `str.trim` | 2 | FULL | [scalar.trim](STRING_SCALARS.md) |
| `str.trim` | 3 | FULL | [scalar.trim](STRING_SCALARS.md) |
| `str.upper` | 0 | FULL | [scalar.upper](STRING_SCALARS.md) |
| `str.upper` | 1 | FULL | [scalar.upper](STRING_SCALARS.md) |
| `str.upper` | 2 | FULL | [scalar.upper](STRING_SCALARS.md) |
| `strategy` | 0 | PARTIAL | `simulation.strategy_magnifier` · [Профиль](DYNAMIC_REQUESTS.md) · нет max_bars_back, margin_long и margin_short · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `strategy.cancel` | 0 | FULL | `simulation.cancel` · [Проверка](TRADING_BATCH.md) |
| `strategy.cancel_all` | 0 | FULL | `simulation.cancel_all` · [Проверка](TRADING_BATCH.md) |
| `strategy.close` | 0 | PARTIAL | `simulation.close_partial` · alert_message при исполнении ограничен чистыми выражениями над полями бара, input и глобальными переменными · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `strategy.close_all` | 0 | PARTIAL | `simulation.close_all` · alert_message при исполнении ограничен чистыми выражениями над полями бара, input и глобальными переменными · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `strategy.closedtrades.commission` | 0 | FULL | `trade.read` · [Проверка](TRADING_BATCH.md) |
| `strategy.closedtrades.entry_bar_index` | 0 | FULL | `trade.read` · [Проверка](TRADING_BATCH.md) |
| `strategy.closedtrades.entry_comment` | 0 | FULL | `trade.read` · [Проверка](TRADING_BATCH.md) |
| `strategy.closedtrades.entry_id` | 0 | FULL | `trade.read` · [Проверка](TRADING_BATCH.md) |
| `strategy.closedtrades.entry_price` | 0 | FULL | `trade.read` · [Проверка](TRADING_BATCH.md) |
| `strategy.closedtrades.entry_time` | 0 | FULL | `trade.read` · [Проверка](TRADING_BATCH.md) |
| `strategy.closedtrades.exit_bar_index` | 0 | FULL | `trade.read` · [Проверка](TRADING_BATCH.md) |
| `strategy.closedtrades.exit_comment` | 0 | FULL | `trade.read` · [Проверка](TRADING_BATCH.md) |
| `strategy.closedtrades.exit_id` | 0 | FULL | `trade.read` · [Проверка](TRADING_BATCH.md) |
| `strategy.closedtrades.exit_price` | 0 | FULL | `trade.read` · [Проверка](TRADING_BATCH.md) |
| `strategy.closedtrades.exit_time` | 0 | FULL | `trade.read` · [Проверка](TRADING_BATCH.md) |
| `strategy.closedtrades.max_drawdown` | 0 | FULL | `trade.read` · [Профиль](PERFORMANCE.md) · [Проверка](TRADING_BATCH.md) |
| `strategy.closedtrades.max_drawdown_percent` | 0 | FULL | `trade.read` · [Профиль](PERFORMANCE.md) · [Проверка](TRADING_BATCH.md) |
| `strategy.closedtrades.max_runup` | 0 | FULL | `trade.read` · [Профиль](PERFORMANCE.md) · [Проверка](TRADING_BATCH.md) |
| `strategy.closedtrades.max_runup_percent` | 0 | FULL | `trade.read` · [Профиль](PERFORMANCE.md) · [Проверка](TRADING_BATCH.md) |
| `strategy.closedtrades.profit` | 0 | FULL | `trade.read` · [Проверка](TRADING_BATCH.md) |
| `strategy.closedtrades.profit_percent` | 0 | FULL | `trade.read` · [Профиль](PERFORMANCE.md) · [Проверка](TRADING_BATCH.md) |
| `strategy.closedtrades.size` | 0 | FULL | `trade.read` · [Проверка](TRADING_BATCH.md) |
| `strategy.convert_to_account` | 0 | FULL | `trade.convert_to_account` · [Количество и валютные курсы](PERFORMANCE.md) · [Проверка](TRADING_BATCH.md) |
| `strategy.convert_to_symbol` | 0 | FULL | `trade.convert_to_symbol` · [Количество и валютные курсы](PERFORMANCE.md) · [Проверка](TRADING_BATCH.md) |
| `strategy.default_entry_qty` | 0 | PARTIAL | `trade.default_entry_qty` · [Количество и валютные курсы](PERFORMANCE.md) · множитель pointvalue, отличный от единицы, доступен только в расчёте без исполнения заявок · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `strategy.entry` | 0 | PARTIAL | `simulation.entry_group` · несколько уровней OHLC у лотов требуют ненулевой очереди, иначе после открытия исполняется один вход · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `strategy.exit` | 0 | PARTIAL | `simulation.exit_extended` · выход без from_entry сопровождает позицию до закрытия, не моделируется конкуренция разнонаправленных отложенных входов · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `strategy.opentrades.commission` | 0 | FULL | `trade.read` · [Проверка](TRADING_BATCH.md) |
| `strategy.opentrades.entry_bar_index` | 0 | FULL | `trade.read` · [Проверка](TRADING_BATCH.md) |
| `strategy.opentrades.entry_comment` | 0 | FULL | `trade.read` · [Проверка](TRADING_BATCH.md) |
| `strategy.opentrades.entry_id` | 0 | FULL | `trade.read` · [Проверка](TRADING_BATCH.md) |
| `strategy.opentrades.entry_price` | 0 | FULL | `trade.read` · [Проверка](TRADING_BATCH.md) |
| `strategy.opentrades.entry_time` | 0 | FULL | `trade.read` · [Проверка](TRADING_BATCH.md) |
| `strategy.opentrades.max_drawdown` | 0 | FULL | `trade.read` · [Профиль](PERFORMANCE.md) · [Проверка](TRADING_BATCH.md) |
| `strategy.opentrades.max_drawdown_percent` | 0 | FULL | `trade.read` · [Профиль](PERFORMANCE.md) · [Проверка](TRADING_BATCH.md) |
| `strategy.opentrades.max_runup` | 0 | FULL | `trade.read` · [Профиль](PERFORMANCE.md) · [Проверка](TRADING_BATCH.md) |
| `strategy.opentrades.max_runup_percent` | 0 | FULL | `trade.read` · [Профиль](PERFORMANCE.md) · [Проверка](TRADING_BATCH.md) |
| `strategy.opentrades.profit` | 0 | FULL | `trade.read` · [Проверка](TRADING_BATCH.md) |
| `strategy.opentrades.profit_percent` | 0 | FULL | `trade.read` · [Профиль](PERFORMANCE.md) · [Проверка](TRADING_BATCH.md) |
| `strategy.opentrades.size` | 0 | FULL | `trade.read` · [Проверка](TRADING_BATCH.md) |
| `strategy.order` | 0 | PARTIAL | `simulation.order` · несколько уровней OHLC у лотов требуют ненулевой очереди, иначе после открытия исполняется один вход · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `strategy.risk.allow_entry_in` | 0 | FULL | `simulation.risk_allow_entry_in` · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `strategy.risk.max_cons_loss_days` | 0 | FULL | `simulation.risk_max_cons_loss_days` · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `strategy.risk.max_drawdown` | 0 | FULL | `simulation.risk_max_drawdown` · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `strategy.risk.max_intraday_filled_orders` | 0 | FULL | `simulation.risk_max_intraday_filled_orders` · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `strategy.risk.max_intraday_loss` | 0 | FULL | `simulation.risk_max_intraday_loss` · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `strategy.risk.max_position_size` | 0 | FULL | `simulation.risk_max_position_size` · [Проверка](TRADING_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `string` | 0 | FULL | [string](SCALAR_COLORS.md) |
| `string` | 1 | FULL | [string](SCALAR_COLORS.md) |
| `string` | 2 | FULL | [string](SCALAR_COLORS.md) |
| `string` | 3 | FULL | [string](SCALAR_COLORS.md) |
| `syminfo.prefix` | 0 | FULL | `ticker.prefix` · [Границы исторического профиля](SCRIPT_OPERATIONS.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `syminfo.prefix` | 1 | FULL | `ticker.prefix` · [Границы исторического профиля](SCRIPT_OPERATIONS.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `syminfo.ticker` | 0 | FULL | `ticker.ticker` · [Границы исторического профиля](SCRIPT_OPERATIONS.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `syminfo.ticker` | 1 | FULL | `ticker.ticker` · [Границы исторического профиля](SCRIPT_OPERATIONS.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `ta.alma` | 0 | FULL | `ta.alma` · [Профиль](NUMERIC_BATCH.md) |
| `ta.atr` | 0 | FULL | [ta.atr](TA_WINDOWS.md) |
| `ta.barssince` | 0 | FULL | [ta.barssince](TA_WINDOWS.md) |
| `ta.bb` | 0 | FULL | `ta.bb` · [Профиль](NUMERIC_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `ta.bbw` | 0 | FULL | `ta.bbw` · [Профиль](NUMERIC_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `ta.cci` | 0 | FULL | `ta.cci` · [Профиль](NUMERIC_BATCH.md) |
| `ta.change` | 0 | FULL | [ta.change](TA_WINDOWS.md) |
| `ta.change` | 1 | FULL | `ta.change` · [Профиль](NUMERIC_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `ta.change` | 2 | FULL | [ta.change](TA_WINDOWS.md) |
| `ta.cmo` | 0 | FULL | `ta.cmo` · [Профиль](NUMERIC_BATCH.md) |
| `ta.cog` | 0 | FULL | `ta.cog` · [Профиль](NUMERIC_BATCH.md) |
| `ta.correlation` | 0 | PARTIAL | `ta.correlation` · [Профиль](NUMERIC_BATCH.md) · нулевая дисперсия и окно из одного значения дают na, архив не задаёт эти случаи · [Проверка](DEPTH_BATCH.md) |
| `ta.cross` | 0 | FULL | `ta.cross` · [Профиль](NUMERIC_BATCH.md) |
| `ta.crossover` | 0 | FULL | `ta.crossover` · [Профиль](NUMERIC_BATCH.md) |
| `ta.crossunder` | 0 | FULL | `ta.crossunder` · [Профиль](NUMERIC_BATCH.md) |
| `ta.cum` | 0 | PARTIAL | `ta.cum` · [Профиль](NUMERIC_BATCH.md) · справочник не уточняет накопление при последовательности na · [Проверка](DEPTH_BATCH.md) |
| `ta.dev` | 0 | PARTIAL | `ta.dev` · [Профиль](NUMERIC_BATCH.md) · пример индексирует исходные бары, примечание предлагает игнорировать пропуски · [Проверка](DEPTH_BATCH.md) |
| `ta.dmi` | 0 | FULL | `ta.dmi` · [Профиль](NUMERIC_BATCH.md) |
| `ta.ema` | 0 | FULL | [ta.ema](TA_WINDOWS.md) |
| `ta.falling` | 0 | FULL | `ta.falling` · [Профиль](NUMERIC_BATCH.md) |
| `ta.highest` | 0 | FULL | [ta.highest](TA_WINDOWS.md) |
| `ta.highestbars` | 0 | FULL | `ta.highestbars` · [Профиль](NUMERIC_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `ta.hma` | 0 | PARTIAL | `ta.hma` · [Профиль](NUMERIC_BATCH.md) · округление половины длины и квадратного корня вниз требует сверки · [Проверка](DEPTH_BATCH.md) |
| `ta.kc` | 0 | FULL | `ta.kc` · [Профиль](NUMERIC_BATCH.md) |
| `ta.kcw` | 0 | FULL | `ta.kcw` · [Профиль](NUMERIC_BATCH.md) |
| `ta.linreg` | 0 | FULL | `ta.linreg` · [Профиль](NUMERIC_BATCH.md) |
| `ta.lowest` | 0 | FULL | [ta.lowest](TA_WINDOWS.md) |
| `ta.lowestbars` | 0 | FULL | `ta.lowestbars` · [Профиль](NUMERIC_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `ta.macd` | 0 | FULL | [ta.macd](TA_WINDOWS.md) |
| `ta.max` | 0 | FULL | [ta.max](TA_WINDOWS.md) |
| `ta.median` | 0 | FULL | [ta.median](TA_WINDOWS.md) |
| `ta.median` | 1 | PARTIAL | `ta.median` · [Профиль](NUMERIC_BATCH.md) · архив не задаёт округление дробной медианы для int · [Проверка](DEPTH_BATCH.md) |
| `ta.mfi` | 0 | FULL | `ta.mfi` · [Профиль](NUMERIC_BATCH.md) |
| `ta.min` | 0 | FULL | [ta.min](TA_WINDOWS.md) |
| `ta.mode` | 0 | FULL | [ta.mode](TA_WINDOWS.md) |
| `ta.mode` | 1 | FULL | [ta.mode](TA_WINDOWS.md) |
| `ta.mom` | 0 | FULL | `ta.mom` · [Профиль](NUMERIC_BATCH.md) |
| `ta.percentile_linear_interpolation` | 0 | PARTIAL | `ta.percentile_linear_interpolation` · [Профиль](NUMERIC_BATCH.md) · архив не задаёт точное отображение процента между соседними отсчётами · [Проверка](DEPTH_BATCH.md) |
| `ta.percentile_nearest_rank` | 0 | FULL | [ta.percentile_nearest_rank](TA_WINDOWS.md) |
| `ta.percentrank` | 0 | FULL | [ta.percentrank](TA_WINDOWS.md) |
| `ta.pivot_point_levels` | 0 | FULL | `ta.pivot_point_levels` · [Профиль](NUMERIC_BATCH.md) |
| `ta.pivothigh` | 0 | PARTIAL | `ta.pivothigh` · [Профиль](NUMERIC_BATCH.md) · дробные плечи усечены, равные соседи исключены, эти правила не уточнены в архиве · [Проверка](DEPTH_BATCH.md) |
| `ta.pivothigh` | 1 | PARTIAL | `ta.pivothigh` · [Профиль](NUMERIC_BATCH.md) · дробные плечи усечены, равные соседи исключены, эти правила не уточнены в архиве · [Проверка](DEPTH_BATCH.md) |
| `ta.pivotlow` | 0 | PARTIAL | `ta.pivotlow` · [Профиль](NUMERIC_BATCH.md) · дробные плечи усечены, равные соседи исключены, эти правила не уточнены в архиве · [Проверка](DEPTH_BATCH.md) |
| `ta.pivotlow` | 1 | PARTIAL | `ta.pivotlow` · [Профиль](NUMERIC_BATCH.md) · дробные плечи усечены, равные соседи исключены, эти правила не уточнены в архиве · [Проверка](DEPTH_BATCH.md) |
| `ta.range` | 0 | FULL | [ta.range](TA_WINDOWS.md) |
| `ta.range` | 1 | FULL | [ta.range](TA_WINDOWS.md) |
| `ta.rci` | 0 | PARTIAL | `ta.rci` · [Профиль](NUMERIC_BATCH.md) · нулевая дисперсия и окно из одного значения дают na, архив не задаёт эти случаи · [Проверка](DEPTH_BATCH.md) |
| `ta.rising` | 0 | FULL | `ta.rising` · [Профиль](NUMERIC_BATCH.md) |
| `ta.rma` | 0 | FULL | [ta.rma](TA_WINDOWS.md) |
| `ta.roc` | 0 | FULL | `ta.roc` · [Профиль](NUMERIC_BATCH.md) |
| `ta.rsi` | 0 | PARTIAL | `ta.rsi` · [Профиль](NUMERIC_BATCH.md) · источник не задаёт результат при нулевых средних росте и снижении · [Проверка](DEPTH_BATCH.md) |
| `ta.sar` | 0 | FULL | `ta.sar` · [Профиль](NUMERIC_BATCH.md) |
| `ta.sma` | 0 | FULL | [ta.sma](TA_WINDOWS.md) |
| `ta.stdev` | 0 | FULL | [ta.stdev](TA_WINDOWS.md) |
| `ta.stoch` | 0 | FULL | `ta.stoch` · [Профиль](NUMERIC_BATCH.md) |
| `ta.supertrend` | 0 | FULL | `ta.supertrend` · [Профиль](NUMERIC_BATCH.md) |
| `ta.swma` | 0 | FULL | [ta.swma](TA_WINDOWS.md) |
| `ta.tr` | 0 | FULL | [ta.tr](TA_WINDOWS.md) |
| `ta.tsi` | 0 | FULL | `ta.tsi` · [Профиль](NUMERIC_BATCH.md) |
| `ta.valuewhen` | 0 | FULL | [ta.valuewhen](TA_WINDOWS.md) |
| `ta.valuewhen` | 1 | FULL | [ta.valuewhen](TA_WINDOWS.md) |
| `ta.valuewhen` | 2 | FULL | [ta.valuewhen](TA_WINDOWS.md) |
| `ta.valuewhen` | 3 | FULL | [ta.valuewhen](TA_WINDOWS.md) |
| `ta.variance` | 0 | FULL | [ta.variance](TA_WINDOWS.md) |
| `ta.vwap` | 0 | FULL | `ta.vwap` · [Профиль](NUMERIC_BATCH.md) |
| `ta.vwap` | 1 | PARTIAL | `ta.vwap` · [Профиль](NUMERIC_BATCH.md) · полосы используют взвешенную дисперсию, архив не уточняет способ расчёта отклонения · [Проверка](DEPTH_BATCH.md) |
| `ta.vwma` | 0 | PARTIAL | `ta.vwma` · [Профиль](NUMERIC_BATCH.md) · формула с двумя SMA и краткое примечание об игнорировании na допускают разное выравнивание окон · [Проверка](DEPTH_BATCH.md) |
| `ta.wma` | 0 | FULL | [ta.wma](TA_WINDOWS.md) |
| `ta.wpr` | 0 | FULL | `ta.wpr` · [Профиль](NUMERIC_BATCH.md) |
| `table` | 0 | FULL | [приведение na или ссылки того же вида](SCRIPT_OPERATIONS.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `table.cell` | 0 | FULL | [Профиль](DRAWING_CORE.md) · [Проверка](DEPTH_BATCH.md) · вызов через объект |
| `table.cell_set_bgcolor` | 0 | FULL | [table.cell_set_bgcolor](DRAWING_CORE.md) · вызов через объект |
| `table.cell_set_height` | 0 | FULL | [Профиль](DRAWING_CORE.md) · [Проверка](DEPTH_BATCH.md) · вызов через объект |
| `table.cell_set_text` | 0 | FULL | [Профиль](DRAWING_CORE.md) · [Проверка](DEPTH_BATCH.md) · вызов через объект |
| `table.cell_set_text_color` | 0 | FULL | [table.cell_set_text_color](DRAWING_CORE.md) · вызов через объект |
| `table.cell_set_text_font_family` | 0 | FULL | [table.cell_set_text_font_family](DRAWING_CORE.md) · вызов через объект |
| `table.cell_set_text_formatting` | 0 | FULL | [Профиль](DRAWING_CORE.md) · [Проверка](DEPTH_BATCH.md) · вызов через объект |
| `table.cell_set_text_halign` | 0 | FULL | [table.cell_set_text_halign](DRAWING_CORE.md) · вызов через объект |
| `table.cell_set_text_size` | 0 | FULL | [Профиль](DRAWING_CORE.md) · [Проверка](DEPTH_BATCH.md) · вызов через объект |
| `table.cell_set_text_valign` | 0 | FULL | [table.cell_set_text_valign](DRAWING_CORE.md) · вызов через объект |
| `table.cell_set_tooltip` | 0 | FULL | [Профиль](DRAWING_CORE.md) · [Проверка](DEPTH_BATCH.md) · вызов через объект |
| `table.cell_set_width` | 0 | FULL | [Профиль](DRAWING_CORE.md) · [Проверка](DEPTH_BATCH.md) · вызов через объект |
| `table.clear` | 0 | PARTIAL | [Профиль](DRAWING_CORE.md) · OpenPine сохраняет объединения при очистке, архив не определяет эту комбинацию · [Проверка](DEPTH_BATCH.md) · вызов через объект |
| `table.delete` | 0 | PARTIAL | [Профиль](DRAWING_CORE.md) · устаревший ID игнорируется, преобразование всех ссылок в na не подтверждено · [Проверка](DEPTH_BATCH.md) · вызов через объект |
| `table.merge_cells` | 0 | PARTIAL | [Профиль](DRAWING_CORE.md) · очистка и частичное пересечение объединённых диапазонов требуют сверки · [Проверка](DEPTH_BATCH.md) · вызов через объект |
| `table.new` | 0 | PARTIAL | [Профиль](DRAWING_CORE.md) · `table.new_styled_overlay` поддерживает frame_color, frame_width, border_color, border_width, но действует лимит 256 ячеек · [Проверка](DEPTH_BATCH.md) |
| `table.set_bgcolor` | 0 | FULL | [table.set_bgcolor](DRAWING_CORE.md) · вызов через объект |
| `table.set_border_color` | 0 | FULL | [table.set_border_color](DRAWING_CORE.md) · вызов через объект |
| `table.set_border_width` | 0 | FULL | [Профиль](DRAWING_CORE.md) · [Проверка](DEPTH_BATCH.md) · вызов через объект |
| `table.set_frame_color` | 0 | FULL | [table.set_frame_color](DRAWING_CORE.md) · вызов через объект |
| `table.set_frame_width` | 0 | FULL | [Профиль](DRAWING_CORE.md) · [Проверка](DEPTH_BATCH.md) · вызов через объект |
| `table.set_position` | 0 | FULL | [table.set_position](DRAWING_CORE.md) · вызов через объект |
| `ticker.heikinashi` | 0 | PARTIAL | [Профиль](HEIKIN_ASHI.md) · только одно преобразование обычного рынка, без вложенного синтетического источника · [Проверка](ENVIRONMENT_BATCH.md) |
| `ticker.heikinashi` | 1 | PARTIAL | [Профиль](SYNTHETIC_TICKERS.md) · только одно преобразование обычного рынка, без вложенного синтетического источника · [Проверка](ENVIRONMENT_BATCH.md) |
| `ticker.inherit` | 0 | PARTIAL | [профиль](MARKET_TICKERS.md) · переносятся только преобразования свечей, без сессий и корректировок цен · [Проверка](ENVIRONMENT_BATCH.md) |
| `ticker.inherit` | 1 | PARTIAL | [Профиль](SYNTHETIC_TICKERS.md) · переносятся только преобразования свечей, без сессий и корректировок цен · [Проверка](ENVIRONMENT_BATCH.md) |
| `ticker.kagi` | 0 | PARTIAL | [Профиль](SYNTHETIC_TICKERS.md) · сегменты Kagi публикуются по подтверждённым разворотам без проекции открытой линии · [Проверка](ENVIRONMENT_BATCH.md) |
| `ticker.kagi` | 1 | PARTIAL | [Профиль](SYNTHETIC_TICKERS.md) · сегменты Kagi публикуются по подтверждённым разворотам без проекции открытой линии · [Проверка](ENVIRONMENT_BATCH.md) |
| `ticker.kagi` | 2 | PARTIAL | [Профиль](SYNTHETIC_TICKERS.md) · сегменты Kagi публикуются по подтверждённым разворотам без проекции открытой линии · [Проверка](ENVIRONMENT_BATCH.md) |
| `ticker.kagi` | 3 | PARTIAL | [Профиль](SYNTHETIC_TICKERS.md) · сегменты Kagi публикуются по подтверждённым разворотам без проекции открытой линии · [Проверка](ENVIRONMENT_BATCH.md) |
| `ticker.linebreak` | 0 | PARTIAL | [Профиль](SYNTHETIC_TICKERS.md) · не более 1000 линий, только подтверждённые свечи источника · [Проверка](ENVIRONMENT_BATCH.md) |
| `ticker.linebreak` | 1 | PARTIAL | [Профиль](SYNTHETIC_TICKERS.md) · не более 1000 линий, только подтверждённые свечи источника · [Проверка](ENVIRONMENT_BATCH.md) |
| `ticker.modify` | 0 | PARTIAL | [профиль](MARKET_TICKERS.md) · явные session и adjustment требуют отсутствующих метаданных рынка · [Проверка](ENVIRONMENT_BATCH.md) |
| `ticker.modify` | 1 | PARTIAL | [Профиль](SYNTHETIC_TICKERS.md) · явные session и adjustment требуют отсутствующих метаданных рынка · [Проверка](ENVIRONMENT_BATCH.md) |
| `ticker.new` | 0 | PARTIAL | [профиль](MARKET_TICKERS.md) · явные session и adjustment требуют отсутствующих метаданных рынка · [Проверка](ENVIRONMENT_BATCH.md) |
| `ticker.new` | 1 | PARTIAL | [Профиль](SYNTHETIC_TICKERS.md) · явные session и adjustment требуют отсутствующих метаданных рынка · [Проверка](ENVIRONMENT_BATCH.md) |
| `ticker.pointfigure` | 0 | PARTIAL | [Профиль](SYNTHETIC_TICKERS.md) · разворот ограничен 1000 клетками, без внутрисвечной последовательности тиков · [Проверка](ENVIRONMENT_BATCH.md) |
| `ticker.pointfigure` | 1 | PARTIAL | [Профиль](SYNTHETIC_TICKERS.md) · разворот ограничен 1000 клетками, без внутрисвечной последовательности тиков · [Проверка](ENVIRONMENT_BATCH.md) |
| `ticker.renko` | 0 | PARTIAL | [Профиль](SYNTHETIC_TICKERS.md) · до 4096 кирпичей на свечу, фитили реконструируются без истории тиков · [Проверка](ENVIRONMENT_BATCH.md) |
| `ticker.renko` | 1 | PARTIAL | [Профиль](SYNTHETIC_TICKERS.md) · до 4096 кирпичей на свечу, фитили реконструируются без истории тиков · [Проверка](ENVIRONMENT_BATCH.md) |
| `ticker.standard` | 0 | FULL | [профиль](MARKET_TICKERS.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `ticker.standard` | 1 | FULL | [Профиль](SYNTHETIC_TICKERS.md) · [Проверка](ENVIRONMENT_BATCH.md) |
| `time` | 0 | PARTIAL | текущий бар и [старшие периоды UTC](HIGHER_TIMEFRAMES.md) · [Торговые сессии](TRADING_SESSIONS.md) · [Смещения времени](TIME_OFFSETS.md) · смещение по целевому периоду требует непрерывного UTC-календаря и кратного интервала · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `time` | 1 | PARTIAL | текущий бар и [старшие периоды UTC](HIGHER_TIMEFRAMES.md) · [Торговые сессии](TRADING_SESSIONS.md) · [Смещения времени](TIME_OFFSETS.md) · смещение по целевому периоду требует непрерывного UTC-календаря и кратного интервала · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `time_close` | 0 | PARTIAL | текущий бар и [старшие периоды UTC](HIGHER_TIMEFRAMES.md) · [Торговые сессии](TRADING_SESSIONS.md) · [Смещения времени](TIME_OFFSETS.md) · смещение по целевому периоду требует непрерывного UTC-календаря и кратного интервала · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `time_close` | 1 | PARTIAL | текущий бар и [старшие периоды UTC](HIGHER_TIMEFRAMES.md) · [Торговые сессии](TRADING_SESSIONS.md) · [Смещения времени](TIME_OFFSETS.md) · смещение по целевому периоду требует непрерывного UTC-календаря и кратного интервала · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `timeframe.change` | 0 | FULL | `environment.timeframe_change` · [Профиль](PIVOT_LEVELS.md) · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `timeframe.from_seconds` | 0 | PARTIAL | `scalar.from_seconds` · выбор единицы при равной длительности и округлении задан локальной таблицей · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `timeframe.from_seconds` | 1 | PARTIAL | `scalar.from_seconds` · выбор единицы при равной длительности и округлении задан локальной таблицей · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `timeframe.in_seconds` | 0 | FULL | `scalar.in_seconds` · [Проверка](ENVIRONMENT_BATCH.md) |
| `timeframe.in_seconds` | 1 | FULL | `scalar.in_seconds` · [Проверка](ENVIRONMENT_BATCH.md) |
| `timestamp` | 0 | PARTIAL | [Профиль](DATE_INPUTS.md) · строковая дата ограничена ISO или DD Mon YYYY и фиксированным смещением · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `timestamp` | 1 | PARTIAL | `environment.date_string` · строковая дата ограничена ISO или DD Mon YYYY и фиксированным смещением · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `timestamp` | 2 | FULL | `environment.timestamp6` · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `timestamp` | 3 | FULL | `environment.timestamp6` · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `timestamp` | 4 | PARTIAL | [Профиль](CALENDAR_ZONES.md) · при переходе DST приняты ранняя копия часа и перенос вперёд через разрыв, выбор в архиве не задан · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `timestamp` | 5 | PARTIAL | [Профиль](CALENDAR_ZONES.md) · при переходе DST приняты ранняя копия часа и перенос вперёд через разрыв, выбор в архиве не задан · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `volume_row.buy_volume` | 0 | FULL | [Профиль](FOOTPRINT.md) · [Проверка](TRADING_BATCH.md) |
| `volume_row.delta` | 0 | FULL | [Профиль](FOOTPRINT.md) · [Проверка](TRADING_BATCH.md) |
| `volume_row.down_price` | 0 | FULL | [Профиль](FOOTPRINT.md) · [Проверка](TRADING_BATCH.md) |
| `volume_row.has_buy_imbalance` | 0 | FULL | [Профиль](FOOTPRINT.md) · [Проверка](TRADING_BATCH.md) |
| `volume_row.has_sell_imbalance` | 0 | FULL | [Профиль](FOOTPRINT.md) · [Проверка](TRADING_BATCH.md) |
| `volume_row.sell_volume` | 0 | FULL | [Профиль](FOOTPRINT.md) · [Проверка](TRADING_BATCH.md) |
| `volume_row.total_volume` | 0 | FULL | [Профиль](FOOTPRINT.md) · [Проверка](TRADING_BATCH.md) |
| `volume_row.up_price` | 0 | FULL | [Профиль](FOOTPRINT.md) · [Проверка](TRADING_BATCH.md) |
| `weekofyear` | 0 | PARTIAL | [Профиль](CALENDAR_ZONES.md) · только нумерация ISO 8601, правило недель на стыке лет в архиве не уточнено · [Проверка](ENVIRONMENT_BATCH.md) · [Проверка](DEPTH_BATCH.md) |
| `year` | 0 | FULL | [Профиль](CALENDAR_ZONES.md) · [Проверка](ENVIRONMENT_BATCH.md) |

## Недоступность по версиям

| Функция | N/A |
| --- | --- |
| `abs` | v5, v6 |
| `acos` | v5, v6 |
| `alert` | v1, v2, v3 |
| `alertcondition` | v1 |
| `alma` | v5, v6 |
| `array.abs` | v1, v2, v3, v4 |
| `array.avg` | v1, v2, v3 |
| `array.binary_search` | v1, v2, v3, v4 |
| `array.binary_search_leftmost` | v1, v2, v3, v4 |
| `array.binary_search_rightmost` | v1, v2, v3, v4 |
| `array.clear` | v1, v2, v3 |
| `array.concat` | v1, v2, v3 |
| `array.copy` | v1, v2, v3 |
| `array.covariance` | v1, v2, v3 |
| `array.every` | v1, v2, v3, v4 |
| `array.fill` | v1, v2, v3 |
| `array.first` | v1, v2, v3, v4 |
| `array.from` | v1, v2, v3 |
| `array.get` | v1, v2, v3 |
| `array.includes` | v1, v2, v3 |
| `array.indexof` | v1, v2, v3 |
| `array.insert` | v1, v2, v3 |
| `array.join` | v1, v2, v3 |
| `array.last` | v1, v2, v3, v4 |
| `array.lastindexof` | v1, v2, v3 |
| `array.max` | v1, v2, v3 |
| `array.median` | v1, v2, v3 |
| `array.min` | v1, v2, v3 |
| `array.mode` | v1, v2, v3 |
| `array.new<type>` | v1, v2, v3, v4 |
| `array.new_bool` | v1, v2, v3 |
| `array.new_box` | v1, v2, v3 |
| `array.new_color` | v1, v2, v3 |
| `array.new_float` | v1, v2, v3 |
| `array.new_int` | v1, v2, v3 |
| `array.new_label` | v1, v2, v3 |
| `array.new_line` | v1, v2, v3 |
| `array.new_linefill` | v1, v2, v3, v4 |
| `array.new_string` | v1, v2, v3 |
| `array.new_table` | v1, v2, v3 |
| `array.percentile_linear_interpolation` | v1, v2, v3, v4 |
| `array.percentile_nearest_rank` | v1, v2, v3, v4 |
| `array.percentrank` | v1, v2, v3, v4 |
| `array.pop` | v1, v2, v3 |
| `array.push` | v1, v2, v3 |
| `array.range` | v1, v2, v3 |
| `array.remove` | v1, v2, v3 |
| `array.reverse` | v1, v2, v3 |
| `array.set` | v1, v2, v3 |
| `array.shift` | v1, v2, v3 |
| `array.size` | v1, v2, v3 |
| `array.slice` | v1, v2, v3 |
| `array.some` | v1, v2, v3, v4 |
| `array.sort` | v1, v2, v3 |
| `array.sort_indices` | v1, v2, v3, v4 |
| `array.standardize` | v1, v2, v3 |
| `array.stdev` | v1, v2, v3 |
| `array.sum` | v1, v2, v3 |
| `array.unshift` | v1, v2, v3 |
| `array.variance` | v1, v2, v3 |
| `asin` | v5, v6 |
| `atan` | v5, v6 |
| `atr` | v5, v6 |
| `avg` | v5, v6 |
| `barssince` | v5, v6 |
| `bb` | v1, v2, v3, v5, v6 |
| `bbw` | v1, v2, v3, v5, v6 |
| `bool` | v1, v2, v3 |
| `box` | v1, v2, v3 |
| `box.copy` | v1, v2, v3, v4 |
| `box.delete` | v1, v2, v3 |
| `box.get_bottom` | v1, v2, v3 |
| `box.get_left` | v1, v2, v3 |
| `box.get_right` | v1, v2, v3 |
| `box.get_top` | v1, v2, v3 |
| `box.new` | v1, v2, v3 |
| `box.set_bgcolor` | v1, v2, v3 |
| `box.set_border_color` | v1, v2, v3 |
| `box.set_border_style` | v1, v2, v3 |
| `box.set_border_width` | v1, v2, v3 |
| `box.set_bottom` | v1, v2, v3 |
| `box.set_bottom_right_point` | v1, v2, v3, v4 |
| `box.set_extend` | v1, v2, v3 |
| `box.set_left` | v1, v2, v3 |
| `box.set_lefttop` | v1, v2, v3 |
| `box.set_right` | v1, v2, v3 |
| `box.set_rightbottom` | v1, v2, v3 |
| `box.set_text` | v1, v2, v3, v4 |
| `box.set_text_color` | v1, v2, v3, v4 |
| `box.set_text_font_family` | v1, v2, v3, v4 |
| `box.set_text_formatting` | v1, v2, v3, v4, v5 |
| `box.set_text_halign` | v1, v2, v3, v4 |
| `box.set_text_size` | v1, v2, v3, v4 |
| `box.set_text_valign` | v1, v2, v3, v4 |
| `box.set_text_wrap` | v1, v2, v3, v4 |
| `box.set_top` | v1, v2, v3 |
| `box.set_top_left_point` | v1, v2, v3, v4 |
| `box.set_xloc` | v1, v2, v3, v4, v5 |
| `cci` | v5, v6 |
| `ceil` | v5, v6 |
| `change` | v5, v6 |
| `chart.point.copy` | v1, v2, v3, v4 |
| `chart.point.from_index` | v1, v2, v3, v4 |
| `chart.point.from_time` | v1, v2, v3, v4 |
| `chart.point.new` | v1, v2, v3, v4 |
| `chart.point.now` | v1, v2, v3, v4 |
| `cmo` | v1, v2, v3, v5, v6 |
| `cog` | v5, v6 |
| `color` | v1 |
| `color.b` | v1, v2, v3 |
| `color.from_gradient` | v1, v2, v3 |
| `color.g` | v1, v2, v3 |
| `color.new` | v1, v2, v3 |
| `color.r` | v1, v2, v3 |
| `color.rgb` | v1, v2, v3 |
| `color.t` | v1, v2, v3 |
| `correlation` | v5, v6 |
| `cos` | v5, v6 |
| `cross` | v5, v6 |
| `crossover` | v5, v6 |
| `crossunder` | v5, v6 |
| `cum` | v5, v6 |
| `dev` | v5, v6 |
| `dividends` | v1, v2, v3, v5, v6 |
| `dmi` | v1, v2, v3, v5, v6 |
| `earnings` | v1, v2, v3, v5, v6 |
| `ema` | v5, v6 |
| `exp` | v5, v6 |
| `falling` | v5, v6 |
| `financial` | v1, v2, v3, v5, v6 |
| `float` | v1, v2, v3 |
| `floor` | v5, v6 |
| `footprint.buy_volume` | v1, v2, v3, v4, v5 |
| `footprint.delta` | v1, v2, v3, v4, v5 |
| `footprint.get_row_by_price` | v1, v2, v3, v4, v5 |
| `footprint.poc` | v1, v2, v3, v4, v5 |
| `footprint.rows` | v1, v2, v3, v4, v5 |
| `footprint.sell_volume` | v1, v2, v3, v4, v5 |
| `footprint.total_volume` | v1, v2, v3, v4, v5 |
| `footprint.vah` | v1, v2, v3, v4, v5 |
| `footprint.val` | v1, v2, v3, v4, v5 |
| `heikenashi` | v3, v4, v5, v6 |
| `heikinashi` | v1, v5, v6 |
| `highest` | v5, v6 |
| `highestbars` | v5, v6 |
| `hma` | v1, v2, v3, v5, v6 |
| `iff` | v5, v6 |
| `indicator` | v1, v2, v3, v4 |
| `input.bool` | v1, v2, v3, v4 |
| `input.color` | v1, v2, v3, v4 |
| `input.enum` | v1, v2, v3, v4 |
| `input.float` | v1, v2, v3, v4 |
| `input.int` | v1, v2, v3, v4 |
| `input.price` | v1, v2, v3, v4 |
| `input.session` | v1, v2, v3, v4 |
| `input.source` | v1, v2, v3, v4 |
| `input.string` | v1, v2, v3, v4 |
| `input.symbol` | v1, v2, v3, v4 |
| `input.text_area` | v1, v2, v3, v4 |
| `input.time` | v1, v2, v3, v4 |
| `input.timeframe` | v1, v2, v3, v4 |
| `int` | v1, v2, v3 |
| `kagi` | v5, v6 |
| `kc` | v1, v2, v3, v5, v6 |
| `kcw` | v1, v2, v3, v5, v6 |
| `label` | v1, v2, v3 |
| `label.copy` | v1, v2, v3, v4 |
| `label.delete` | v1, v2, v3 |
| `label.get_text` | v1, v2, v3 |
| `label.get_x` | v1, v2, v3 |
| `label.get_y` | v1, v2, v3 |
| `label.new` | v1, v2, v3 |
| `label.set_color` | v1, v2, v3 |
| `label.set_point` | v1, v2, v3, v4 |
| `label.set_size` | v1, v2, v3 |
| `label.set_style` | v1, v2, v3 |
| `label.set_text` | v1, v2, v3 |
| `label.set_text_font_family` | v1, v2, v3, v4 |
| `label.set_text_formatting` | v1, v2, v3, v4, v5 |
| `label.set_textalign` | v1, v2, v3 |
| `label.set_textcolor` | v1, v2, v3 |
| `label.set_tooltip` | v1, v2, v3 |
| `label.set_x` | v1, v2, v3 |
| `label.set_xloc` | v1, v2, v3 |
| `label.set_xy` | v1, v2, v3 |
| `label.set_y` | v1, v2, v3 |
| `label.set_yloc` | v1, v2, v3 |
| `library` | v1, v2, v3, v4 |
| `line` | v1, v2, v3 |
| `line.copy` | v1, v2, v3, v4 |
| `line.delete` | v1, v2, v3 |
| `line.get_price` | v1, v2, v3 |
| `line.get_x1` | v1, v2, v3 |
| `line.get_x2` | v1, v2, v3 |
| `line.get_y1` | v1, v2, v3 |
| `line.get_y2` | v1, v2, v3 |
| `line.new` | v1, v2, v3 |
| `line.set_color` | v1, v2, v3 |
| `line.set_extend` | v1, v2, v3 |
| `line.set_first_point` | v1, v2, v3, v4 |
| `line.set_second_point` | v1, v2, v3, v4 |
| `line.set_style` | v1, v2, v3 |
| `line.set_width` | v1, v2, v3 |
| `line.set_x1` | v1, v2, v3 |
| `line.set_x2` | v1, v2, v3 |
| `line.set_xloc` | v1, v2, v3 |
| `line.set_xy1` | v1, v2, v3 |
| `line.set_xy2` | v1, v2, v3 |
| `line.set_y1` | v1, v2, v3 |
| `line.set_y2` | v1, v2, v3 |
| `linebreak` | v5, v6 |
| `linefill` | v1, v2, v3, v4 |
| `linefill.delete` | v1, v2, v3, v4 |
| `linefill.get_line1` | v1, v2, v3, v4 |
| `linefill.get_line2` | v1, v2, v3, v4 |
| `linefill.new` | v1, v2, v3, v4 |
| `linefill.set_color` | v1, v2, v3, v4 |
| `linreg` | v5, v6 |
| `log` | v5, v6 |
| `log.error` | v1, v2, v3, v4 |
| `log.info` | v1, v2, v3, v4 |
| `log.warning` | v1, v2, v3, v4 |
| `log10` | v5, v6 |
| `lowest` | v5, v6 |
| `lowestbars` | v5, v6 |
| `macd` | v5, v6 |
| `map.clear` | v1, v2, v3, v4 |
| `map.contains` | v1, v2, v3, v4 |
| `map.copy` | v1, v2, v3, v4 |
| `map.get` | v1, v2, v3, v4 |
| `map.keys` | v1, v2, v3, v4 |
| `map.new<type,type>` | v1, v2, v3, v4 |
| `map.put` | v1, v2, v3, v4 |
| `map.put_all` | v1, v2, v3, v4 |
| `map.remove` | v1, v2, v3, v4 |
| `map.size` | v1, v2, v3, v4 |
| `map.values` | v1, v2, v3, v4 |
| `math.abs` | v1, v2, v3, v4 |
| `math.acos` | v1, v2, v3, v4 |
| `math.asin` | v1, v2, v3, v4 |
| `math.atan` | v1, v2, v3, v4 |
| `math.avg` | v1, v2, v3, v4 |
| `math.ceil` | v1, v2, v3, v4 |
| `math.cos` | v1, v2, v3, v4 |
| `math.exp` | v1, v2, v3, v4 |
| `math.floor` | v1, v2, v3, v4 |
| `math.log` | v1, v2, v3, v4 |
| `math.log10` | v1, v2, v3, v4 |
| `math.max` | v1, v2, v3, v4 |
| `math.min` | v1, v2, v3, v4 |
| `math.pow` | v1, v2, v3, v4 |
| `math.random` | v1, v2, v3, v4 |
| `math.round` | v1, v2, v3, v4 |
| `math.round_to_mintick` | v1, v2, v3, v4 |
| `math.sign` | v1, v2, v3, v4 |
| `math.sin` | v1, v2, v3, v4 |
| `math.sqrt` | v1, v2, v3, v4 |
| `math.sum` | v1, v2, v3, v4 |
| `math.tan` | v1, v2, v3, v4 |
| `math.todegrees` | v1, v2, v3, v4 |
| `math.toradians` | v1, v2, v3, v4 |
| `matrix.add_col` | v1, v2, v3, v4 |
| `matrix.add_row` | v1, v2, v3, v4 |
| `matrix.avg` | v1, v2, v3, v4 |
| `matrix.col` | v1, v2, v3, v4 |
| `matrix.columns` | v1, v2, v3, v4 |
| `matrix.concat` | v1, v2, v3, v4 |
| `matrix.copy` | v1, v2, v3, v4 |
| `matrix.det` | v1, v2, v3, v4 |
| `matrix.diff` | v1, v2, v3, v4 |
| `matrix.eigenvalues` | v1, v2, v3, v4 |
| `matrix.eigenvectors` | v1, v2, v3, v4 |
| `matrix.elements_count` | v1, v2, v3, v4 |
| `matrix.fill` | v1, v2, v3, v4 |
| `matrix.get` | v1, v2, v3, v4 |
| `matrix.inv` | v1, v2, v3, v4 |
| `matrix.is_antidiagonal` | v1, v2, v3, v4 |
| `matrix.is_antisymmetric` | v1, v2, v3, v4 |
| `matrix.is_binary` | v1, v2, v3, v4 |
| `matrix.is_diagonal` | v1, v2, v3, v4 |
| `matrix.is_identity` | v1, v2, v3, v4 |
| `matrix.is_square` | v1, v2, v3, v4 |
| `matrix.is_stochastic` | v1, v2, v3, v4 |
| `matrix.is_symmetric` | v1, v2, v3, v4 |
| `matrix.is_triangular` | v1, v2, v3, v4 |
| `matrix.is_zero` | v1, v2, v3, v4 |
| `matrix.kron` | v1, v2, v3, v4 |
| `matrix.max` | v1, v2, v3, v4 |
| `matrix.median` | v1, v2, v3, v4 |
| `matrix.min` | v1, v2, v3, v4 |
| `matrix.mode` | v1, v2, v3, v4 |
| `matrix.mult` | v1, v2, v3, v4 |
| `matrix.new<type>` | v1, v2, v3, v4 |
| `matrix.pinv` | v1, v2, v3, v4 |
| `matrix.pow` | v1, v2, v3, v4 |
| `matrix.rank` | v1, v2, v3, v4 |
| `matrix.remove_col` | v1, v2, v3, v4 |
| `matrix.remove_row` | v1, v2, v3, v4 |
| `matrix.reshape` | v1, v2, v3, v4 |
| `matrix.reverse` | v1, v2, v3, v4 |
| `matrix.row` | v1, v2, v3, v4 |
| `matrix.rows` | v1, v2, v3, v4 |
| `matrix.set` | v1, v2, v3, v4 |
| `matrix.sort` | v1, v2, v3, v4 |
| `matrix.submatrix` | v1, v2, v3, v4 |
| `matrix.sum` | v1, v2, v3, v4 |
| `matrix.swap_columns` | v1, v2, v3, v4 |
| `matrix.swap_rows` | v1, v2, v3, v4 |
| `matrix.trace` | v1, v2, v3, v4 |
| `matrix.transpose` | v1, v2, v3, v4 |
| `max` | v5, v6 |
| `max_bars_back` | v1, v2, v3 |
| `median` | v1, v2, v3, v5, v6 |
| `mfi` | v1, v3, v5, v6 |
| `min` | v5, v6 |
| `mode` | v1, v2, v3, v5, v6 |
| `mom` | v5, v6 |
| `offset` | v5, v6 |
| `percentile_linear_interpolation` | v5, v6 |
| `percentile_nearest_rank` | v5, v6 |
| `percentrank` | v5, v6 |
| `pivothigh` | v5, v6 |
| `pivotlow` | v5, v6 |
| `pointfigure` | v5, v6 |
| `polyline.delete` | v1, v2, v3, v4 |
| `polyline.new` | v1, v2, v3, v4 |
| `pow` | v5, v6 |
| `quandl` | v1, v2, v3, v5, v6 |
| `random` | v1, v2, v3, v5, v6 |
| `range` | v1, v2, v3, v5, v6 |
| `renko` | v5, v6 |
| `request.currency_rate` | v1, v2, v3, v4 |
| `request.dividends` | v1, v2, v3, v4 |
| `request.earnings` | v1, v2, v3, v4 |
| `request.economic` | v1, v2, v3, v4 |
| `request.financial` | v1, v2, v3, v4 |
| `request.footprint` | v1, v2, v3, v4, v5 |
| `request.quandl` | v1, v2, v3, v4 |
| `request.security` | v1, v2, v3, v4 |
| `request.security_lower_tf` | v1, v2, v3, v4 |
| `request.seed` | v1, v2, v3, v4 |
| `request.splits` | v1, v2, v3, v4 |
| `rising` | v5, v6 |
| `rma` | v5, v6 |
| `roc` | v5, v6 |
| `round` | v5, v6 |
| `round_to_mintick` | v1, v2, v3, v5, v6 |
| `rsi` | v5, v6 |
| `runtime.error` | v1, v2, v3, v4 |
| `sar` | v5, v6 |
| `security` | v5, v6 |
| `sign` | v5, v6 |
| `sin` | v5, v6 |
| `sma` | v5, v6 |
| `splits` | v1, v2, v3, v5, v6 |
| `sqrt` | v5, v6 |
| `stdev` | v5, v6 |
| `stoch` | v5, v6 |
| `str.contains` | v1, v2, v3, v4 |
| `str.endswith` | v1, v2, v3, v4 |
| `str.format` | v1, v2, v3 |
| `str.format_time` | v1, v2, v3, v4 |
| `str.length` | v1, v2, v3 |
| `str.lower` | v1, v2, v3, v4 |
| `str.match` | v1, v2, v3, v4 |
| `str.pos` | v1, v2, v3, v4 |
| `str.repeat` | v1, v2, v3, v4 |
| `str.replace` | v1, v2, v3, v4 |
| `str.replace_all` | v1, v2, v3 |
| `str.split` | v1, v2, v3 |
| `str.startswith` | v1, v2, v3, v4 |
| `str.substring` | v1, v2, v3, v4 |
| `str.tonumber` | v1, v2, v3, v4 |
| `str.tostring` | v1, v2, v3, v4 |
| `str.trim` | v1, v2, v3, v4 |
| `str.upper` | v1, v2, v3, v4 |
| `strategy.closedtrades.commission` | v1, v2, v3, v4 |
| `strategy.closedtrades.entry_bar_index` | v1, v2, v3, v4 |
| `strategy.closedtrades.entry_comment` | v1, v2, v3, v4 |
| `strategy.closedtrades.entry_id` | v1, v2, v3, v4 |
| `strategy.closedtrades.entry_price` | v1, v2, v3, v4 |
| `strategy.closedtrades.entry_time` | v1, v2, v3, v4 |
| `strategy.closedtrades.exit_bar_index` | v1, v2, v3, v4 |
| `strategy.closedtrades.exit_comment` | v1, v2, v3, v4 |
| `strategy.closedtrades.exit_id` | v1, v2, v3, v4 |
| `strategy.closedtrades.exit_price` | v1, v2, v3, v4 |
| `strategy.closedtrades.exit_time` | v1, v2, v3, v4 |
| `strategy.closedtrades.max_drawdown` | v1, v2, v3, v4 |
| `strategy.closedtrades.max_drawdown_percent` | v1, v2, v3, v4 |
| `strategy.closedtrades.max_runup` | v1, v2, v3, v4 |
| `strategy.closedtrades.max_runup_percent` | v1, v2, v3, v4 |
| `strategy.closedtrades.profit` | v1, v2, v3, v4 |
| `strategy.closedtrades.profit_percent` | v1, v2, v3, v4 |
| `strategy.closedtrades.size` | v1, v2, v3, v4 |
| `strategy.convert_to_account` | v1, v2, v3, v4 |
| `strategy.convert_to_symbol` | v1, v2, v3, v4 |
| `strategy.default_entry_qty` | v1, v2, v3, v4 |
| `strategy.opentrades.commission` | v1, v2, v3, v4 |
| `strategy.opentrades.entry_bar_index` | v1, v2, v3, v4 |
| `strategy.opentrades.entry_comment` | v1, v2, v3, v4 |
| `strategy.opentrades.entry_id` | v1, v2, v3, v4 |
| `strategy.opentrades.entry_price` | v1, v2, v3, v4 |
| `strategy.opentrades.entry_time` | v1, v2, v3, v4 |
| `strategy.opentrades.max_drawdown` | v1, v2, v3, v4 |
| `strategy.opentrades.max_drawdown_percent` | v1, v2, v3, v4 |
| `strategy.opentrades.max_runup` | v1, v2, v3, v4 |
| `strategy.opentrades.max_runup_percent` | v1, v2, v3, v4 |
| `strategy.opentrades.profit` | v1, v2, v3, v4 |
| `strategy.opentrades.profit_percent` | v1, v2, v3, v4 |
| `strategy.opentrades.size` | v1, v2, v3, v4 |
| `string` | v1, v2, v3 |
| `study` | v5, v6 |
| `sum` | v5, v6 |
| `supertrend` | v1, v2, v3, v5, v6 |
| `swma` | v5, v6 |
| `syminfo.prefix` | v1, v2, v3, v4 |
| `syminfo.ticker` | v1, v2, v3, v4 |
| `ta.alma` | v1, v2, v3, v4 |
| `ta.atr` | v1, v2, v3, v4 |
| `ta.barssince` | v1, v2, v3, v4 |
| `ta.bb` | v1, v2, v3, v4 |
| `ta.bbw` | v1, v2, v3, v4 |
| `ta.cci` | v1, v2, v3, v4 |
| `ta.change` | v1, v2, v3, v4 |
| `ta.cmo` | v1, v2, v3, v4 |
| `ta.cog` | v1, v2, v3, v4 |
| `ta.correlation` | v1, v2, v3, v4 |
| `ta.cross` | v1, v2, v3, v4 |
| `ta.crossover` | v1, v2, v3, v4 |
| `ta.crossunder` | v1, v2, v3, v4 |
| `ta.cum` | v1, v2, v3, v4 |
| `ta.dev` | v1, v2, v3, v4 |
| `ta.dmi` | v1, v2, v3, v4 |
| `ta.ema` | v1, v2, v3, v4 |
| `ta.falling` | v1, v2, v3, v4 |
| `ta.highest` | v1, v2, v3, v4 |
| `ta.highestbars` | v1, v2, v3, v4 |
| `ta.hma` | v1, v2, v3, v4 |
| `ta.kc` | v1, v2, v3, v4 |
| `ta.kcw` | v1, v2, v3, v4 |
| `ta.linreg` | v1, v2, v3, v4 |
| `ta.lowest` | v1, v2, v3, v4 |
| `ta.lowestbars` | v1, v2, v3, v4 |
| `ta.macd` | v1, v2, v3, v4 |
| `ta.max` | v1, v2, v3, v4 |
| `ta.median` | v1, v2, v3, v4 |
| `ta.mfi` | v1, v2, v3, v4 |
| `ta.min` | v1, v2, v3, v4 |
| `ta.mode` | v1, v2, v3, v4 |
| `ta.mom` | v1, v2, v3, v4 |
| `ta.percentile_linear_interpolation` | v1, v2, v3, v4 |
| `ta.percentile_nearest_rank` | v1, v2, v3, v4 |
| `ta.percentrank` | v1, v2, v3, v4 |
| `ta.pivot_point_levels` | v1, v2, v3, v4 |
| `ta.pivothigh` | v1, v2, v3, v4 |
| `ta.pivotlow` | v1, v2, v3, v4 |
| `ta.range` | v1, v2, v3, v4 |
| `ta.rci` | v1, v2, v3, v4, v5 |
| `ta.rising` | v1, v2, v3, v4 |
| `ta.rma` | v1, v2, v3, v4 |
| `ta.roc` | v1, v2, v3, v4 |
| `ta.rsi` | v1, v2, v3, v4 |
| `ta.sar` | v1, v2, v3, v4 |
| `ta.sma` | v1, v2, v3, v4 |
| `ta.stdev` | v1, v2, v3, v4 |
| `ta.stoch` | v1, v2, v3, v4 |
| `ta.supertrend` | v1, v2, v3, v4 |
| `ta.swma` | v1, v2, v3, v4 |
| `ta.tr` | v1, v2, v3, v4 |
| `ta.tsi` | v1, v2, v3, v4 |
| `ta.valuewhen` | v1, v2, v3, v4 |
| `ta.variance` | v1, v2, v3, v4 |
| `ta.vwap` | v1, v2, v3, v4 |
| `ta.vwma` | v1, v2, v3, v4 |
| `ta.wma` | v1, v2, v3, v4 |
| `ta.wpr` | v1, v2, v3, v4 |
| `table` | v1, v2, v3 |
| `table.cell` | v1, v2, v3 |
| `table.cell_set_bgcolor` | v1, v2, v3 |
| `table.cell_set_height` | v1, v2, v3 |
| `table.cell_set_text` | v1, v2, v3 |
| `table.cell_set_text_color` | v1, v2, v3 |
| `table.cell_set_text_font_family` | v1, v2, v3, v4 |
| `table.cell_set_text_formatting` | v1, v2, v3, v4, v5 |
| `table.cell_set_text_halign` | v1, v2, v3 |
| `table.cell_set_text_size` | v1, v2, v3 |
| `table.cell_set_text_valign` | v1, v2, v3 |
| `table.cell_set_tooltip` | v1, v2, v3, v4 |
| `table.cell_set_width` | v1, v2, v3 |
| `table.clear` | v1, v2, v3 |
| `table.delete` | v1, v2, v3 |
| `table.merge_cells` | v1, v2, v3, v4 |
| `table.new` | v1, v2, v3 |
| `table.set_bgcolor` | v1, v2, v3 |
| `table.set_border_color` | v1, v2, v3 |
| `table.set_border_width` | v1, v2, v3 |
| `table.set_frame_color` | v1, v2, v3 |
| `table.set_frame_width` | v1, v2, v3 |
| `table.set_position` | v1, v2, v3 |
| `tan` | v5, v6 |
| `ticker.heikinashi` | v1, v2, v3, v4 |
| `ticker.inherit` | v1, v2, v3, v4 |
| `ticker.kagi` | v1, v2, v3, v4 |
| `ticker.linebreak` | v1, v2, v3, v4 |
| `ticker.modify` | v1, v2, v3, v4 |
| `ticker.new` | v1, v2, v3, v4 |
| `ticker.pointfigure` | v1, v2, v3, v4 |
| `ticker.renko` | v1, v2, v3, v4 |
| `ticker.standard` | v1, v2, v3, v4 |
| `tickerid` | v5, v6 |
| `time_close` | v1, v2, v3 |
| `timeframe.change` | v1, v2, v3, v4 |
| `timeframe.from_seconds` | v1, v2, v3, v4 |
| `timeframe.in_seconds` | v1, v2, v3, v4 |
| `timestamp` | v1 |
| `todegrees` | v1, v2, v3, v5, v6 |
| `tonumber` | v1, v2, v3, v5, v6 |
| `toradians` | v1, v2, v3, v5, v6 |
| `tostring` | v5, v6 |
| `tr` | v5, v6 |
| `tsi` | v5, v6 |
| `valuewhen` | v5, v6 |
| `variance` | v5, v6 |
| `volume_row.buy_volume` | v1, v2, v3, v4, v5 |
| `volume_row.delta` | v1, v2, v3, v4, v5 |
| `volume_row.down_price` | v1, v2, v3, v4, v5 |
| `volume_row.has_buy_imbalance` | v1, v2, v3, v4, v5 |
| `volume_row.has_sell_imbalance` | v1, v2, v3, v4, v5 |
| `volume_row.sell_volume` | v1, v2, v3, v4, v5 |
| `volume_row.total_volume` | v1, v2, v3, v4, v5 |
| `volume_row.up_price` | v1, v2, v3, v4, v5 |
| `vwap` | v5, v6 |
| `vwma` | v5, v6 |
| `wma` | v5, v6 |
| `wpr` | v1, v3, v5, v6 |

## Дополнительные сигнатуры

В v5–v6 также допущен вертикальный градиент между двумя `hline`.
Эта сигнатура подтверждена материалами TradingView и учитывается отдельно от строк закреплённого справочника.
[ADR 0032](adr/0032-gradient-fill.md)

## Переменные графических объектов

| Переменная | v1–v4 | v5–v6 | Граница |
| --- | --- | --- | --- |
| `box.all` | N/A | PARTIAL | [Снимок живых ID, чтение и перебор](DRAWING_OBJECTS.md) |
| `label.all` | N/A | PARTIAL | [Снимок живых ID, чтение и перебор](DRAWING_OBJECTS.md) |
| `line.all` | N/A | PARTIAL | [Снимок живых ID, чтение и перебор](DRAWING_OBJECTS.md) |
| `linefill.all` | N/A | PARTIAL | [Снимок живых ID, чтение и перебор](DRAWING_OBJECTS.md) |
| `polyline.all` | N/A | PARTIAL | [Снимок живых ID, чтение и перебор](DRAWING_OBJECTS.md) |
| `table.all` | N/A | PARTIAL | [Снимок живых ID, чтение и перебор](DRAWING_OBJECTS.md) |

## Встроенные переменные объёма

| Переменная | Pine | Статус | Граница |
| --- | --- | --- | --- |
| `accdist` | v1 | PARTIAL | [Профиль](VOLUME_INDICATORS.md) |
| `vwap` | v1 | PARTIAL | [Профиль](VOLUME_INDICATORS.md) |
| `accdist` | v2 | PARTIAL | [Профиль](VOLUME_INDICATORS.md) |
| `vwap` | v2 | PARTIAL | [Профиль](VOLUME_INDICATORS.md) |
| `accdist` | v3 | PARTIAL | [Профиль](VOLUME_INDICATORS.md) |
| `vwap` | v3 | PARTIAL | [Профиль](VOLUME_INDICATORS.md) |
| `accdist` | v4 | PARTIAL | [Профиль](VOLUME_INDICATORS.md) |
| `vwap` | v4 | PARTIAL | [Профиль](VOLUME_INDICATORS.md) |
| `obv` | v4 | PARTIAL | [Профиль](VOLUME_INDICATORS.md) |
| `pvt` | v4 | PARTIAL | [Профиль](VOLUME_INDICATORS.md) |
| `ta.accdist` | v5 | PARTIAL | [Профиль](VOLUME_INDICATORS.md) |
| `ta.vwap` | v5 | PARTIAL | [Профиль](VOLUME_INDICATORS.md) |
| `ta.obv` | v5 | PARTIAL | [Профиль](VOLUME_INDICATORS.md) |
| `ta.pvt` | v5 | PARTIAL | [Профиль](VOLUME_INDICATORS.md) |
| `ta.accdist` | v6 | PARTIAL | [Профиль](VOLUME_INDICATORS.md) |
| `ta.vwap` | v6 | PARTIAL | [Профиль](VOLUME_INDICATORS.md) |
| `ta.obv` | v6 | PARTIAL | [Профиль](VOLUME_INDICATORS.md) |
| `ta.pvt` | v6 | PARTIAL | [Профиль](VOLUME_INDICATORS.md) |

## Встроенные переменные границ графика

| Переменная | Pine | Статус | Граница |
| --- | --- | --- | --- |
| `last_bar_index` | v5–v6 | PARTIAL | [Профиль](CHART_CLOCK.md) |
| `last_bar_index` | v1–v4 | N/A | — |
| `last_bar_time` | v5–v6 | PARTIAL | [Профиль](CHART_CLOCK.md) |
| `last_bar_time` | v1–v4 | N/A | — |
| `time_tradingday` | v4–v6 | PARTIAL | [Профиль](CHART_CLOCK.md) |
| `time_tradingday` | v1–v3 | N/A | — |

## Флаги торговой сессии инструмента

| Переменная | Pine | Статус | Граница |
| --- | --- | --- | --- |
| `session.isfirstbar` | v5–v6 | PARTIAL | [Профиль UTC 24×7](SESSION_FLAGS.md) |
| `session.isfirstbar` | v1–v4 | N/A | — |
| `session.isfirstbar_regular` | v5–v6 | PARTIAL | [Профиль UTC 24×7](SESSION_FLAGS.md) |
| `session.isfirstbar_regular` | v1–v4 | N/A | — |
| `session.islastbar` | v5–v6 | PARTIAL | [Профиль UTC 24×7](SESSION_FLAGS.md) |
| `session.islastbar` | v1–v4 | N/A | — |
| `session.islastbar_regular` | v5–v6 | PARTIAL | [Профиль UTC 24×7](SESSION_FLAGS.md) |
| `session.islastbar_regular` | v1–v4 | N/A | — |
| `session.ismarket` | v4–v6 | PARTIAL | [Профиль UTC 24×7](SESSION_FLAGS.md) |
| `session.ismarket` | v1–v3 | N/A | — |
| `session.ispostmarket` | v4–v6 | PARTIAL | [Профиль UTC 24×7](SESSION_FLAGS.md) |
| `session.ispostmarket` | v1–v3 | N/A | — |
| `session.ispremarket` | v4–v6 | PARTIAL | [Профиль UTC 24×7](SESSION_FLAGS.md) |
| `session.ispremarket` | v1–v3 | N/A | — |

## Время исполнения

| Переменная | Pine | Статус | Граница |
| --- | --- | --- | --- |
| `timenow` | v3–v6 | PARTIAL | [Закреплённые часы истории и события replay](EXECUTION_TIME.md) |
| `timenow` | v1–v2 | N/A | — |

## Видимый диапазон графика

| Переменная | Pine | Статус | Граница |
| --- | --- | --- | --- |
| `chart.left_visible_bar_time` | v5–v6 | PARTIAL | [Исторический снимок](VISIBLE_RANGE.md) |
| `chart.left_visible_bar_time` | v1–v4 | N/A | — |
| `chart.right_visible_bar_time` | v5–v6 | PARTIAL | [Исторический снимок](VISIBLE_RANGE.md) |
| `chart.right_visible_bar_time` | v1–v4 | N/A | — |

## Инвентарь сценариев

Здесь указаны ожидаемые исходы по файлам сценариев.

| Профиль | Исполнения | Ожидаемые отказы |
| --- | ---: | ---: |
| [alerts](../conformance/alerts/cases.json) | 13 | 17 |
| [array-operations](../conformance/array-operations/cases.json) | 84 | 72 |
| [array-order](../conformance/array-order/cases.json) | 69 | 69 |
| [array-scalars](../conformance/array-scalars/cases.json) | 8 | 6 |
| [array-slice](../conformance/array-slice/cases.json) | 72 | 39 |
| [arrays](../conformance/arrays/cases.json) | 46 | 54 |
| [box-borders](../conformance/box-borders/cases.json) | 12 | 18 |
| [box-text](../conformance/box-text/cases.json) | 9 | 30 |
| [boxes](../conformance/boxes/cases.json) | 12 | 15 |
| [calendar-zones](../conformance/calendar-zones/cases.json) | 20 | 7 |
| [change-valuewhen](../conformance/change-valuewhen/cases.json) | 22 | 6 |
| [channel-indicators](../conformance/channel-indicators/cases.json) | 12 | 18 |
| [chart-clock](../conformance/chart-clock/cases.json) | 14 | 11 |
| [chart-points](../conformance/chart-points/cases.json) | 6 | 16 |
| [colors](../conformance/colors/cases.json) | 75 | 38 |
| [composite](../conformance/composite/cases.json) | 42 | 30 |
| [computed-targets](../conformance/computed-targets/cases.json) | 16 | 6 |
| [context-graph](../conformance/context-graph/cases.json) | 60 | 30 |
| [contexts](../conformance/contexts/cases.json) | 38 | 0 |
| [corporate-actions](../conformance/corporate-actions/cases.json) | 7 | 6 |
| [correlation](../conformance/correlation/cases.json) | 10 | 15 |
| [currency-rates](../conformance/currency-rates/cases.json) | 9 | 8 |
| [date-inputs](../conformance/date-inputs/cases.json) | 7 | 17 |
| [drawing-xloc](../conformance/drawing-xloc/cases.json) | 8 | 15 |
| [drawing-xloc-mutations](../conformance/drawing-xloc-mutations/cases.json) | 9 | 26 |
| [dynamic-signals](../conformance/dynamic-signals/cases.json) | 18 | 30 |
| [dynamic-windows](../conformance/dynamic-windows/cases.json) | 26 | 36 |
| [earnings](../conformance/earnings/cases.json) | 10 | 14 |
| [economic-data](../conformance/economic-data/cases.json) | 8 | 18 |
| [economics](../conformance/economics/cases.json) | 78 | 43 |
| [enums](../conformance/enums/cases.json) | 45 | 39 |
| [environment](../conformance/environment/cases.json) | 65 | 16 |
| [execution-time](../conformance/execution-time/cases.json) | 4 | 6 |
| [exits](../conformance/exits/cases.json) | 18 | 6 |
| [extrema](../conformance/extrema/cases.json) | 20 | 10 |
| [financial](../conformance/financial/cases.json) | 49 | 33 |
| [footprint](../conformance/footprint/cases.json) | 1 | 2 |
| [function-overloads](../conformance/function-overloads/cases.json) | 20 | 20 |
| [function-targets](../conformance/function-targets/cases.json) | 32 | 6 |
| [functions](../conformance/functions/cases.json) | 60 | 48 |
| [heikin-ashi](../conformance/heikin-ashi/cases.json) | 10 | 1 |
| [higher-timeframes](../conformance/higher-timeframes/cases.json) | 24 | 0 |
| [historical-bars](../conformance/historical-bars/cases.json) | 6 | 5 |
| [inputs](../conformance/inputs/cases.json) | 24 | 0 |
| [label-styles](../conformance/label-styles/cases.json) | 13 | 27 |
| [label-text](../conformance/label-text/cases.json) | 9 | 36 |
| [label-yloc](../conformance/label-yloc/cases.json) | 6 | 19 |
| [labels](../conformance/labels/cases.json) | 9 | 17 |
| [language](../conformance/language/cases.json) | 50 | 34 |
| [legacy-core](../conformance/legacy-core/cases.json) | 4 | 0 |
| [library-archives](../conformance/library-archives/cases.json) | 3 | 3 |
| [line-extensions](../conformance/line-extensions/cases.json) | 6 | 9 |
| [line-styles](../conformance/line-styles/cases.json) | 16 | 26 |
| [linefills](../conformance/linefills/cases.json) | 24 | 37 |
| [lines](../conformance/lines/cases.json) | 9 | 17 |
| [literal-harness](../conformance/literal-harness/cases.json) | 5 | 3 |
| [loops](../conformance/loops/cases.json) | 60 | 32 |
| [lots](../conformance/lots/cases.json) | 120 | 30 |
| [lower-tf](../conformance/lower-tf/cases.json) | 12 | 10 |
| [maps](../conformance/maps/cases.json) | 60 | 41 |
| [market-tickers](../conformance/market-tickers/cases.json) | 7 | 5 |
| [math-scalars](../conformance/math-scalars/cases.json) | 8 | 6 |
| [matrices](../conformance/matrices/cases.json) | 92 | 42 |
| [methods](../conformance/methods/cases.json) | 20 | 24 |
| [momentum](../conformance/momentum/cases.json) | 16 | 14 |
| [numeric-aggregates](../conformance/numeric-aggregates/cases.json) | 21 | 3 |
| [numeric-targets](../conformance/numeric-targets/cases.json) | 36 | 22 |
| [object-arrays](../conformance/object-arrays/cases.json) | 42 | 26 |
| [object-graphs](../conformance/object-graphs/cases.json) | 48 | 46 |
| [objects](../conformance/objects/cases.json) | 36 | 30 |
| [optional-lower-symbols](../conformance/optional-lower-symbols/cases.json) | 6 | 14 |
| [optional-symbols](../conformance/optional-symbols/cases.json) | 11 | 16 |
| [order-groups](../conformance/order-groups/cases.json) | 134 | 52 |
| [partial-exits](../conformance/partial-exits/cases.json) | 60 | 24 |
| [pending-entries](../conformance/pending-entries/cases.json) | 94 | 26 |
| [performance](../conformance/performance/cases.json) | 50 | 14 |
| [pivot-levels](../conformance/pivot-levels/cases.json) | 8 | 12 |
| [pivots](../conformance/pivots/cases.json) | 14 | 8 |
| [polylines](../conformance/polylines/cases.json) | 20 | 35 |
| [prepared-requests](../conformance/prepared-requests/cases.json) | 14 | 6 |
| [primary-targets](../conformance/primary-targets/cases.json) | 32 | 6 |
| [product-results](../conformance/product-results/cases.json) | 40 | 12 |
| [request-environment](../conformance/request-environment/cases.json) | 27 | 15 |
| [risk](../conformance/risk/cases.json) | 40 | 56 |
| [scalar-colors](../conformance/scalar-colors/cases.json) | 10 | 3 |
| [scalar-targets](../conformance/scalar-targets/cases.json) | 35 | 12 |
| [script-operations](../conformance/script-operations/cases.json) | 6 | 2 |
| [security-count](../conformance/security-count/cases.json) | 8 | 12 |
| [security-currency](../conformance/security-currency/cases.json) | 8 | 6 |
| [semantic-core](../conformance/semantic-core/cases.json) | 12 | 10 |
| [series](../conformance/series/cases.json) | 57 | 39 |
| [session-flags](../conformance/session-flags/cases.json) | 19 | 31 |
| [signals](../conformance/signals/cases.json) | 108 | 20 |
| [strategies](../conformance/strategies/cases.json) | 24 | 0 |
| [string-format](../conformance/string-format/cases.json) | 12 | 15 |
| [string-scalars](../conformance/string-scalars/cases.json) | 8 | 6 |
| [synthetic-tickers](../conformance/synthetic-tickers/cases.json) | 11 | 0 |
| [ta-windows](../conformance/ta-windows/cases.json) | 12 | 4 |
| [tables](../conformance/tables/cases.json) | 35 | 69 |
| [technical](../conformance/technical/cases.json) | 54 | 18 |
| [tick-price](../conformance/tick-price/cases.json) | 12 | 12 |
| [time-format](../conformance/time-format/cases.json) | 12 | 16 |
| [time-offsets](../conformance/time-offsets/cases.json) | 7 | 7 |
| [trading-sessions](../conformance/trading-sessions/cases.json) | 33 | 12 |
| [trailing](../conformance/trailing/cases.json) | 111 | 51 |
| [trend-indicators](../conformance/trend-indicators/cases.json) | 12 | 9 |
| [trigonometry](../conformance/trigonometry/cases.json) | 22 | 19 |
| [versions](../conformance/versions/cases.json) | 36 | 26 |
| [visible-range](../conformance/visible-range/cases.json) | 8 | 10 |
| [visual-bands](../conformance/visual-bands/cases.json) | 66 | 88 |
| [visual-ohlc](../conformance/visual-ohlc/cases.json) | 27 | 24 |
| [visual-signals](../conformance/visual-signals/cases.json) | 49 | 68 |
| [volume-indicators](../conformance/volume-indicators/cases.json) | 17 | 7 |
| [weighted-indicators](../conformance/weighted-indicators/cases.json) | 19 | 17 |
| [window-indicators](../conformance/window-indicators/cases.json) | 9 | 9 |
| [window-statistics](../conformance/window-statistics/cases.json) | 9 | 15 |
