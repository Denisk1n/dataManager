# Data Manager

Настольное приложение для нечётких множеств. Расчёт выполняется PostgreSQL; Python отвечает за файлы, интерфейс и визуализацию.

## Установка

Python 3.10+ (для macOS рекомендуется 3.12), PostgreSQL 17.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e '.[dev]'
```

Для Docker: создайте `.env` с `POSTGRES_PASSWORD`, выполните `docker compose up -d`.
Укажите подключение в переменной окружения `DATABASE_URL`, например:

```sh
export DATABASE_URL='postgresql://fuzzy_admin:YOUR_PASSWORD@localhost:5432/fuzzy_manager'
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f sql/001_schema.sql
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f sql/002_functions.sql
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f sql/003_import.sql
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f sql/004_demo.sql
data-manager
```

`.env` не загружается приложением автоматически: экспортируйте DATABASE_URL в оболочке.

## Формат определений

JSON — массив объектов, CSV — заголовок `variable_name,range_min,range_max,term_name,type,params`.
`params` — JSON-объект даже в CSV. Примеры в `examples/temperature.*` эквивалентны.
Переменная содержит название и диапазон, терм ссылается на переменную.
Типы: triangular (a ≤ b ≤ c, a < c), trapezoidal (a ≤ b ≤ c ≤ d, a < d), gaussian (center, sigma > 0).
При совпадении a=b или c=d вертикальное плечо имеет mu=1 на соответствующей границе.
Дополнительный тип tabular: `{"points":[[0,0],[10,1],[20,0]]}`, x строго возрастают, mu от 0 до 1.
Табличная функция линейно интерполируется, вне диапазона используется крайнее значение.

## Транзакции

Каждая запись помещается в промежуточную таблицу с номером. БД проверяет данные.
Корректные записи сохраняются, ошибки данных остаются в журнале импорта.
Техническая ошибка откатывает весь импорт. Повторный импорт обновляет терм по паре (переменная, название).
Диапазон существующей переменной должен совпадать с файлом.

## Точки и экспорт

N — размер равномерной базовой сетки (2…100000). Границы включены.
Режим характерных точек добавляет вершины/границы внутри диапазона; итоговых точек может быть больше N.
График и экспорт используют один сохранённый результат расчёта.
CSV UTF-8: `variable_name,term_name,type,x,mu`. JSON — массив термов с этими тремя полями и `points: [[x,mu],…]`.
Внутри терма x отсортированы.

```sh
psql "$DATABASE_URL" -v term_id=2 -v start=0 -v stop=40 -v n=41 -v features=true -f sql/export_csv.sql > points.csv
psql "$DATABASE_URL" -v term_id=2 -v start=0 -v stop=40 -v n=41 -v features=true -f sql/export_json.sql > points.json
python scripts/plot_csv.py points.csv
python scripts/plot_json.py points.json
pytest
DATABASE_URL="$DATABASE_URL" pytest tests/test_database.py
```

Для headless-визуализации укажите `--output graph.png`.

## Расширенные возможности

CSV: предпросмотр первых 10 строк, выбор UTF-8/Windows-1251, разделителя, десятичного знака диапазона и сопоставление столбцов. Определение кодировки эвристическое; проверьте предпросмотр. В JSON внутри params всегда используется точка.
Нормирование табличных значений выполняется только после подтверждения: `(mu−min)/(max−min)`; постоянные значения вне [0,1] отклоняются.
Журнал показывает последние 300 записей импорта и 100 изменений термов. Параметры отображаются в интерфейсе; изменение терма выполняется повторным импортом.

`sql/005_roles.sql` создаёт групповые роли без логина. Запускайте от владельца БД с CREATEROLE, затем назначьте fuzzy_app отдельному пользователю входа. Пароли задавайте вне репозитория. Это разделение прав для учебного приложения, без защиты аудита от владельца БД.

`sql/optional_plpython.sql` требует серверного пакета PL/Python для PostgreSQL 17 и прав суперпользователя. Основная программа расширение не использует.

## Сборка

На целевой ОС после установки зависимостей:

```sh
pyinstaller --noconfirm --windowed --name DataManager --paths src scripts/launch.py
```

На macOS результат: `dist/DataManager.app`; на Windows: `dist/DataManager/DataManager.exe`.
PostgreSQL устанавливается отдельно; SQL-скрипты запускаются до приложения. DATABASE_URL должна быть доступна процессу, в том числе при запуске сборки.

## Демонстрация

1. Импортируйте examples/temperature.json или CSV.
2. Выберите Температура → Тепло, диапазон 0…40, N=41.
3. Постройте график: точка (22,1) присутствует.
4. Сохраните points.csv и points.json; запустите внешние скрипты.
5. Импортируйте examples/mixed.json: одна запись сохраняется, другая отклоняется с причиной sigma > 0.

Интеграционные тесты записывают демонстрационные данные: используйте отдельную тестовую БД.
