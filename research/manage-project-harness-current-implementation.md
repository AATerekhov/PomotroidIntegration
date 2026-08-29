# Текущая реализация `manage-project-harness`

Дата актуализации: 2026-08-29.

## Область исследования

Документ описывает фактическое состояние репозиторного скилла
[`manage-project-harness`](../.agents/skills/manage-project-harness/SKILL.md)
в текущем рабочем дереве PomotroidIntegration: инструкции, references,
шаблоны, Python helper, persisted state и автоматизированные fixture-тесты.
Это снимок реализации после устранения замечаний о cross-track конфликтах,
Markdown reference-ссылках, lifecycle status, legacy migration, проверке
архивов и безопасной записи state.

Граница применимости: сведения о repository state в этом документе относятся
только к PomotroidIntegration и проверяются по соседним repository-relative
ссылкам. Копирование skill или этого файла в другой репозиторий не переносит
эти доказательства; там schema version, tracks и результат `validate` нужно
получить заново. Если имя репозитория или связанные пути не совпадают,
документ нельзя считать снимком current state.

Проверялись:

- `SKILL.md` и пять файлов в `references/`;
- 2 120 строк
  [`harness_workflow.py`](../.agents/skills/manage-project-harness/scripts/harness_workflow.py);
- три test-модуля и все 29 `unittest`-сценариев;
- шаблоны создаваемых документов;
- текущий [`spec/spec-state.json`](../spec/spec-state.json), active tracks и
  legacy archive;
- фактические результаты CLI-команд и конкурентных процессов во временных
  fixture-проектах.

Текущий `harness_workflow.py` имеет SHA-256
`78B5A88F8E4638A0AECC89455CC55F7719AE7C6AB414F11DB86436AD13183F38`.
Версия находится в незакоммиченном рабочем дереве. Последний commit,
затрагивающий каталог скилла, остаётся
`cbea337bf2681f4e3a827623d1d2ed9450eb2fdd` от 2026-08-29,
`fix(harness): harden concurrent workflow state`.

## Состав скилла

Скилл состоит из пяти групп файлов:

- [`SKILL.md`](../.agents/skills/manage-project-harness/SKILL.md) задаёт
  назначение, порядок чтения, основные lifecycle-инварианты и интерфейс helper;
- каталог
  [`references`](../.agents/skills/manage-project-harness/references/lifecycle.md)
  разделяет document contract, lifecycle, architecture gates, task planning и
  execution/closeout;
- каталог
  [`assets/templates`](../.agents/skills/manage-project-harness/assets/templates/SPEC.md)
  содержит шаблоны `AGENTS.md`, ARD, ADR, backlog, корневого и track README,
  SPEC и task-файла;
- [`harness_workflow.py`](../.agents/skills/manage-project-harness/scripts/harness_workflow.py)
  реализует CLI, schema v4 state, migrations, генерацию документов, lifecycle,
  execution planning, locking и validation;
- каталог
  [`tests`](../.agents/skills/manage-project-harness/tests/test_state_safety.py)
  содержит archive, state-safety и task-execution регрессии.

Тесты создают временные проекты через `init`, не меняют рабочий harness и
удаляют fixtures после выполнения. `SKILL.md` требует дополнительно запускать
Skill Creator `quick_validate.py` и проверять изменённые helper-команды во
временном репозитории.

## Документная модель

[`document-contract.md`](../.agents/skills/manage-project-harness/references/document-contract.md)
распределяет сведения следующим образом:

| Документ | Хранимые сведения |
|---|---|
| `AGENTS.md` | Операционные правила проекта и команды проверки |
| `README.md` | Публичный статус и локальный setup |
| ARD | Текущая и целевая архитектура, границы и implementation state |
| ADR | Одно решение, его статус, контекст и последствия |
| `SPEC.md` | Scope, требования, ограничения и acceptance criteria |
| Task-файл | Ограниченная работа, зависимости и verification evidence |
| Track `README.md` | Task index, execution waves и coordination metadata |
| Code и tests | Текущее наблюдаемое поведение продукта |

Helper проверяет inline и reference-style Markdown-ссылки во всех `*.md` внутри
project, исключая fenced и indented code blocks, структуру ADR, ссылку ARD на
ADR index и governing ADRs, а также ссылку недрафтового или содержательно
заполненного active SPEC на ARD. Для пронумерованных ADR запрещены metadata или
section с именем `Implementation`.

## Persisted state schema v4

State хранится в `spec/spec-state.json`; текущая schema-константа равна `4`.
Корневые поля, которые создаёт `init`:

- `schemaVersion: 4` и `revision: 0`;
- `root` и `archiveRoot`;
- `nextTrack`, `activeTracks` и `archivedTracks`;
- `harness.agents`, `harness.architecture`, `harness.adrRoot` и
  `harness.retiredArchitectureDocuments`.

Active track содержит identity (`track`, `name`, `title`, `path`), status,
`dependsOnTracks`, architecture classification, сгенерированный plan,
`lastTask` и tasks. Task содержит номер, путь, status, `dependsOn`, глобальные
для репозитория `workAreas`, concurrency class и role; во время исполнения
также может содержать `owner` или `blockedReason`.

Поддерживаемые значения:

| Сущность | Значения |
|---|---|
| Track status | `draft`, `research`, `approved`, `implemented`, `paused`, `superseded` |
| Task status | `open`, `ready`, `in-progress`, `blocked`, `complete` |
| Architecture impact | `review-required`, `none`, `ard`, `adr` |
| Concurrency | `isolated`, `shared-files`, `integration`, `research` |
| Task role | `implementation`, `verification`, `integration`, `research` |
| ADR status | `proposed`, `accepted`, `deprecated`, `superseded` |

`migrate` принимает schema v1, v2 или v3:

- `schemaVersion` должен быть JSON integer; boolean, float, отсутствующее и
  неизвестное значение останавливают команду до изменения документов;
- v1 получает harness/task metadata прежней v2-модели, нормализацию active
  tasks, execution plan и затем schema v4 с `revision: 0`;
- v2 и v3 получают `schemaVersion: 4` и `revision: 0`;
- устаревшие пустые language metadata удаляются; настроенные mirrors и
  оставшиеся language mirror directories требуют явного решения и не
  удаляются автоматически;
- archived documents при миграциях не переписываются;
- перед заменой legacy state helper сравнивает его исходные байты, валидирует
  prospective v4 state и сохраняет его атомарно.

Document marker `<!-- manage-project-harness:v2 -->` сохранён: версия marker
описывает Markdown topology и не совпадает с версией persisted JSON schema.

## CLI и lifecycle

Parser предоставляет 16 команд:

| Группа | Команды |
|---|---|
| Создание и чтение | `init`, `migrate`, `validate`, `inspect` |
| Backlog и tracks | `add-backlog`, `new-track`, `set-track-dependencies`, `set-architecture`, `set-status` |
| Tasks и plan | `new-task`, `plan-track`, `start-task`, `block-task`, `unblock-task`, `complete-task` |
| Завершение | `promote-backlog`, `archive-track` |

Каждая команда получает обязательный positional argument `project` и
необязательный `--root`, по умолчанию `spec`. Форма проверки текущего проекта:

```text
python -B .agents/skills/manage-project-harness/scripts/harness_workflow.py validate .
```

Для legacy schema v1-v3 инструкция и CLI сначала направляют пользователя через
`migrate`; read-only запрос не должен молча менять state.

`inspect` выводит schema version, state revision, active tracks, task metadata
и количество архивов.

`set-status` реализует переходы:

```text
draft      -> research | approved | paused | superseded
research   -> approved | paused | superseded
approved   -> implemented | paused | superseded
implemented ->
paused      ->
superseded  ->
```

Research/Approved требуют содержательного SPEC. Approved/Implemented проверяют
prerequisite tracks; Approved проверяет architecture gate; Implemented требует
хотя бы одну task, completion всех tasks и пройденный architecture gate.

## Task lifecycle и глобальная координация

`new-task` доступен только для Research/Approved; Research принимает только
role `research`. `refresh_readiness` переводит task в `ready`, когда все её
зависимости Complete, и не меняет `in-progress`, `blocked` или `complete`.

Task transitions:

```text
ready -> in-progress
ready | in-progress -> blocked
blocked -> open -> ready/open после refresh_readiness
in-progress -> complete
```

`start-task` теперь дополнительно требует status родительского track
`research` или `approved`. Paused и Superseded tracks не могут начать новую
работу. `block-task`, `unblock-task` и `complete-task` сохраняют прежние
task-level guards.

`workAreas` переводятся в лексическую repository-relative форму с `/`:
безопасные `.` и повторные separators сворачиваются, а absolute paths, `..`,
control characters и drive/URI-like значения отклоняются. Сравнение остаётся
case-insensitive. Значения конфликтуют, если равны, одно является path-prefix
другого или одно равно `repository`. Integration task конфликтует с любой
другой in-progress task.

`plan-track` по-прежнему рассчитывает dependency waves отдельно для одного
track. Runtime safety глобальна: `start-task` сравнивает кандидата со всеми
in-progress tasks во всех `activeTracks`, а validator попарно проверяет весь
глобальный набор. Диагностика содержит обе ссылки вида
`track.task/task-file.md`.

## Валидация schema v4

Функция с сохранённым внутренним именем `validate_v2` фактически валидирует
schema v4. Она проверяет:

- schema version и неотрицательный integer `revision`;
- root/archive directories, корневые marker-файлы и harness paths;
- отсутствие устаревшей language metadata и language mirror directories в
  English-only root topology;
- глобальную уникальность active/archived track numbers и archived paths;
- соответствие active directories JSON state;
- prerequisites и отсутствие active track dependency cycle;
- active README/SPEC, обязательные headings, v2/plan markers и совпадение
  textual status с JSON state;
- architecture impact, governing ADR paths и approval/implementation gates;
- active task-файлы, execution metadata, dependencies, role/concurrency,
  status, README checkbox и verification у completed tasks;
- актуальность сохранённых execution waves;
- canonical `workAreas`, integration owner и конфликты всех in-progress tasks
  между active tracks;
- отсутствие `in-progress` tasks в terminal active и archived tracks;
- `nextTrack`, backlog IDs и document-level Markdown/ADR rules.

Для каждого archived track validator проверяет:

- формат `archive/YYYY-MM-DD-track-NN-name`, совпадение `archivedAt`, номера и
  name;
- terminal status `implemented`, `paused` или `superseded`;
- наличие README/SPEC, SPEC headings и соответствие status markers JSON state;
- уникальность task IDs/paths, `lastTask` и корректность task identity;
- точное равенство зарегистрированных и фактических task-файлов;
- допустимый task status, README checkbox и verification completed tasks;
- completion всех tasks у Implemented archive.

Legacy v1 archive совместим: для его task-файлов не требуется добавленный в v2
`## Execution`, а содержимое архива не модернизируется. Общий Markdown-link
validator проверяет inline и reference-style ссылки внутри archive.

## Locking, CAS и атомарная запись

CLI dispatcher оборачивает каждую из 16 команд, включая read-only `validate`
и `inspect`, в один exclusive cross-process lock на всю длительность операции.
Lock-файл располагается в `manage-project-harness-locks` системного temp;
имя — SHA-256 от нормализованного абсолютного workflow root. Реализация
использует `msvcrt.locking` на Windows и `fcntl.flock` на Unix.

Lock берётся non-blocking попытками с ожиданием до 10 секунд. По timeout команда
завершается с `HarnessError` до начала работы. Гарантия распространяется на
CLI-процессы, использующие один temp namespace; прямые вызовы Python-функций
`command_*` не проходят через dispatcher.

`save_state` реализует compare-and-swap по `revision`:

1. берёт revision загруженного объекта как expected;
2. повторно читает persisted state;
3. отклоняет запись при несовпадении revision;
4. увеличивает revision ровно на один;
5. сериализует JSON с UTF-8 и завершающим newline;
6. записывает same-directory temp-файл, выполняет flush/fsync и `os.replace`;
7. на Unix также синхронизирует directory entry;
8. удаляет оставшийся temp при ошибке и восстанавливает in-memory revision.

`init`, migration, обычные state transitions и archive используют один atomic
write path. Archive rollback восстанавливает точные исходные байты state также
через atomic replace. Read-only/no-op/failed операции revision не увеличивают.
Команды, меняющие только Markdown (`add-backlog`, `promote-backlog`), state не
перезаписывают и revision не увеличивают.

Lock и atomic state не превращают все multi-document команды в общий
транзакционный механизм: rollback документов и directory move реализован
отдельно только для `archive-track`.

## Archive transaction

`archive-track`:

1. загружает и валидирует state под общим CLI lock;
2. допускает только Implemented, Paused или Superseded track;
3. вычисляет dated destination и prospective state;
4. сохраняет исходные байты state и затрагиваемых Markdown-файлов;
5. перемещает каталог и перебазирует относительные ссылки в обе стороны;
6. валидирует prospective state, выполняет CAS/atomic save и финальную
   persisted validation;
7. при ошибке восстанавливает документы, directory layout и точные state bytes,
   после чего валидирует восстановленный harness.

Перебазирование охватывает inline и reference-style definitions вне fenced и
indented code blocks, сохраняет fragment, title и angle-bracket form.
Внутренние ссылки, чьи source и target перемещаются вместе, не меняются.

## Автоматизированные наблюдения

Команда

```text
python -B -m unittest discover -s .agents/skills/manage-project-harness/tests -p "test_*.py" -v
```

выполняет 29 тестов в трёх модулях; все завершаются успешно.

| Сценарий | Текущее наблюдаемое поведение |
|---|---|
| Cross-track overlap | Первая task запускается; вторая с тем же `workArea` отклоняется с идентификатором конфликтующей task |
| Искусственный глобальный конфликт | Validator отклоняет state с двумя overlapping in-progress tasks из разных tracks |
| Paused/Superseded start | `start-task` отклоняет запуск, state revision не меняется |
| Конкурентные CLI starts | Два процесса сериализуются; ровно один стартует task, второй после lock видит конфликт |
| Lock timeout | Вторая операция получает timeout и не меняет state |
| Stale CAS | Устаревший revision не перезаписывает более новый state |
| Atomic replace failure | Исходные байты state сохраняются, temp-файл удаляется |
| v1/v2/v3 migration | Legacy validation выдаёт actionable `migrate`; все версии переходят в v4 revision 0 без изменения archive bytes |
| Malformed schema | Boolean и float schema versions отклоняются до mutation |
| English-only topology | Validator и migration отклоняют оставшиеся language mirror directories даже без legacy metadata |
| Missing/extra/invalid archived task | Validator отклоняет все три нарушения |
| Legacy archive | Task без v2 Execution section остаётся валидной |
| Archive rollback | Directory, Markdown и точные state bytes восстанавливаются |
| Reference-style archive links | Definitions перебазируются в обе стороны; битые targets отклоняются |
| Markdown code blocks | Ссылки в fenced и indented code не валидируются и не перебазируются |
| Canonical work areas | Dot/separator variants конфликтуют; absolute и traversal values отклоняются |
| Status consistency | Active README/SPEC обязаны совпадать с JSON status |
| Terminal task guard | `in-progress` task блокирует terminal transition и terminal archive |

Skill Creator `quick_validate.py`, Python AST parse, `git diff --check` и
`harness_workflow.py validate .` также завершаются успешно.

## Текущее состояние PomotroidIntegration

[`spec/spec-state.json`](../spec/spec-state.json) имеет schema v4 и
`revision: 0`. В нём зафиксированы:

- `nextTrack: 4`;
- active track 02 `agent-sqlite-outbox` в status `draft`, с prerequisite track
  03 и architecture impact `adr`;
- active track 03 `lifecycle-events-contracts` в status `draft`, без
  prerequisite tracks и с architecture impact `adr`;
- archived track 01 `get-state-validation` в status `implemented`, с тремя
  completed tasks и `archivedAt: 2026-08-16`.

Текущий legacy archive проходит усиленную validation без переписывания файлов.
Команда `validate .` сообщает `Valid harness` для
`PomotroidIntegration/spec`.

## Оставшиеся несоответствия и границы

- Внутреннее имя validator остаётся `validate_v2`, несмотря на schema v4.
- Полный rollback multi-file мутаций, кроме `archive-track`, не реализован.
- Lock координирует CLI-процессы в одном системном temp namespace и не является
  защитой от ручной записи файлов в обход helper.
