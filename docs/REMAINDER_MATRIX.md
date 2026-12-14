# Матрицы и bool в Pine v5 и v6

Сверка 14 декабря 2026 года по [закреплённым записям](../spec/lock.json)
и [журналу противоречий](../spec/reviews/pine-review-20261214.1/review.json).
Номера перегрузок в таблицах относятся к каждой версии отдельно.
Примеры проверялись в OpenPine после экспорта и импорта программы.
Наблюдений исполнения этих случаев в TradingView нет.

## Вставка строки и столбца

| Версия | Сигнатуры для функций и методов | Решение |
|---|---|---|
| v5 | `matrix.add_row`, `matrix.add_col` № 0 и 1 | Сохранить FULL функций. В № 0 массива нет, в № 1 он передан. |
| v6 | `matrix.add_row`, `matrix.add_col` № 0 | Сохранить FULL функций. У функции и метода `array_id` можно опустить. |

У v6 метаданные требуют массив, а описания параметра в архиве Wiki
(`catalog-v6.js`, снимок от 15 октября 2026 года) прямо указывают на
необязательность и определяют содержимое при пропуске. Для обоих текстов
архив указывает один [источник TradingView](https://static.tradingview.com/static/bundles/en.60766.cedcc0def2d3d4dd1e5a.js)
с SHA-256 `2f7bac9642b873844a37c43659b5e3b91039bf2134d16f07bebca2b3735932d4`.
Сообщение 733753 относится к [строке](https://www.tradingview.com/pine-script-reference/v6/#fun_matrix.add_row),
601154 к [столбцу](https://www.tradingview.com/pine-script-reference/v6/#fun_matrix.add_col).
В пользу этой трактовки также говорят отдельные формы без массива в
[v5 для строки](https://www.tradingview.com/pine-script-reference/v5/#fun_matrix.add_row)
и [v5 для столбца](https://www.tradingview.com/pine-script-reference/v5/#fun_matrix.add_col).
При пропуске вставляются типизированные пропуски, для bool в v6 это false.
Методы проверены отдельно и не добавляют строк в счётчик функций.

[Пример v5](https://www.tradingview.com/pine-script-docs/v5/language/matrices/#inserting)
и [пример v6](https://www.tradingview.com/pine-script-docs/language/matrices/#inserting)
показывают вставку по указанному индексу со сдвигом прежней строки.
Оба используют `array.from` с целыми значениями в `matrix<float>`.
Исправлен выбор метода для этого случая. После поиска точной пользовательской
перегрузки компилятор учитывает тип результата нового вектора, как при
вызове функции. Существующая ссылка `array<int>` сохраняет свой тип.
Границы пустых измерений описаны в [профиле матриц](MATRICES.md).

## Оставшиеся 18 строк PARTIAL

| Перегрузка в v5 и v6 | Поведение OpenPine | Какое правило не установлено |
|---|---|---|
| `bool` № 0 | Сохраняет квалификатор числа | В const-форме перечислены также input и simple числа. Для них доступна и series-форма. |
| `matrix.rank` № 0 | Ранг матрицы из семёрок равен 1 | Оговорка в руководстве даёт 0 вопреки определению. |
| `matrix.is_stochastic` № 0 | Непустая квадратная матрица с неотрицательными вероятностями и суммой каждой строки ровно 1 | Выбор оси и допуск сравнения |
| `matrix.inv`, `matrix.pinv` № 1 | Целый результат проверяется точно. Дробная ячейка даёт `MATRIX_FRACTIONAL`. | Реакция целочисленной формы на дробный результат |
| `matrix.eigenvalues`, `matrix.eigenvectors` № 1 | Для целого результата требуются целые корни | Обработка иррациональных корней |
| `matrix.eigenvalues` № 0 | При комплексной паре возникает `MATRIX_COMPLEX` | Представление пары в вещественном массиве или ошибка |
| `matrix.eigenvectors` № 0 | При комплексной паре возникает `MATRIX_COMPLEX`, при нехватке линейно независимых векторов возникает `MATRIX_EIGENBASIS` | Результат при отсутствии полного вещественного базиса |

**Квалификаторы.** [Справочник v5](https://www.tradingview.com/pine-script-reference/v5/#fun_bool)
и [v6](https://www.tradingview.com/pine-script-reference/v6/#fun_bool) задают
четыре формы результата. Иерархия [v5](https://www.tradingview.com/pine-script-docs/v5/language/type-system/#qualifiers)
и [v6](https://www.tradingview.com/pine-script-docs/language/type-system/#qualifiers)
запрещает ослабление квалификатора. В формах input и simple перечислены
логические аргументы. [Правило явного преобразования v6](https://www.tradingview.com/pine-script-docs/migration-guides/to-pine-version-6/#explicit-bool-casting)
определяет значения, но оставляет выбор квалификатора числового аргумента открытым.

**Ранг и вероятности.** Сразу под примером ранга в
[руководстве v5](https://www.tradingview.com/pine-script-docs/v5/language/matrices/#matrixrank)
и [руководстве v6](https://www.tradingview.com/pine-script-docs/language/matrices/#matrixrank)
нулевой ранг приписан любым матрицам из одинаковых значений. По приведённому
там же определению один ненулевой вектор образует независимый набор.
Справочник стохастичности [v5](https://www.tradingview.com/pine-script-reference/v5/#fun_matrix.is_stochastic)
и [v6](https://www.tradingview.com/pine-script-reference/v6/#fun_matrix.is_stochastic)
ссылается на общее определение. [Проверка направления и малого отклонения](../tests/test_finish_coll.py)
фиксирует выбор OpenPine.

**Пересекающиеся численные формы.** В примерах
[inv v5](https://www.tradingview.com/pine-script-reference/v5/#fun_matrix.inv),
[inv v6](https://www.tradingview.com/pine-script-reference/v6/#fun_matrix.inv),
[pinv v5](https://www.tradingview.com/pine-script-reference/v5/#fun_matrix.pinv)
и [pinv v6](https://www.tradingview.com/pine-script-reference/v6/#fun_matrix.pinv)
для целой матрицы `[[1,2],[3,4]]` обе обратные равны `[[-2,1],[1.5,-0.5]]`.
В примерах [eigenvalues v5](https://www.tradingview.com/pine-script-reference/v5/#fun_matrix.eigenvalues),
[eigenvalues v6](https://www.tradingview.com/pine-script-reference/v6/#fun_matrix.eigenvalues),
[eigenvectors v5](https://www.tradingview.com/pine-script-reference/v5/#fun_matrix.eigenvectors)
и [eigenvectors v6](https://www.tradingview.com/pine-script-reference/v6/#fun_matrix.eigenvectors)
для `[[2,4],[6,8]]` получаются корни 5 ± √33.
У всех четырёх функций целый вход допустим и для вещественной формы.
Примеры оставляют тип результата на усмотрение компилятора. В OpenPine
показанные значения получаются при явном выборе вещественного результата.
Без указания типа обе матрицы приводят к отказу целочисленной формы.
Примеры не содержат зафиксированных значений вывода TradingView.

[Тесты сверки](../tests/test_remainder_matrix.py) также проверяют отдельный
блок 2×2 внутри матрицы 3×3. При вычислении вещественного спектра алгоритм
QR теперь сначала отделяет независимые блоки. Для блока второго порядка
он вычисляет дискриминант до отбрасывания малых элементов. Это сохраняет
корни −10⁻²⁰⁰ и 2·10⁻²⁰⁰ и выявляет комплексную пару в контрольном примере.
