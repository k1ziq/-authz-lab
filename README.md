# Authz Lab — выполненное задание

Вариант: Python. Запускать только локально.

- python/ — исправленный сервер (app.py, storage.py).
- baseline/ — исходный сервер для воспроизведения результатов аудита, не разворачивать публично.
- inventory.md, matrix.md, REPORT.md — отчётные материалы.
- tests/ — неизменённые стартовые тесты и расширенная матрица.
- evidence/ — фактические результаты двух прогонов pytest и эксперимента.
- verify_layers.py — проверка запрета по умолчанию и независимой изоляции.

## Запуск (из папки authz-lab)

```sh
python -m venv .venv
```

Активация: Windows PowerShell — `.venv\Scripts\Activate.ps1`, Linux/macOS — `source .venv/bin/activate`.

```sh
python -m pip install -r python/requirements.txt -r tests/requirements.txt
python python/app.py
```

Во втором терминале (активировать то же окружение):

```sh
python -m pytest -q tests
python verify_layers.py
```

Для запуска исходной версии остановить исправленный сервер (Ctrl+C), выполнить `python baseline/app.py`, затем повторить pytest.

Сервер слушает 127.0.0.1:8000. При другом порте задайте PORT для сервера и BASE_URL для тестов. Для тестов не отключайте /_reset.

Результат: исходный сервер — 221 failed, 451 passed; исправленный — 672 passed. Эксперимент с отключением объектной политики подтверждает, что чужой объект по-прежнему недоступен.
