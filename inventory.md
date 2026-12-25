# Инвентарь API (Python)

Обозначения: O — owner, M — manager, U — member, G — guest. Все операции кроме публичных требуют токен. «Виден» означает тот же тенант и (O/M либо членство).

| Метод и путь | Политика | Исходная функция и проверки (baseline/app.py) | Исправленная политика |
|---|---|---|---|
| POST /login | Публичный | login, 232: email/password | public, безопасный ответ |
| GET /users/me | Все, только себя | get_me, 246: токен, user_out | Все, контекст |
| PATCH /users/me | Все, name/bio | update_me, 252: токен, защищён лишь id | Все, allowlist |
| GET /users | O/M, свой тенант | list_users, 264: фильтр тенанта, без роли и схемы | O/M, repo.users + схема |
| GET /users/{id} | O/M своего; U/G себя | get_user, 271: только существование | resource=user |
| POST /users | O, свой тенант, не owner | create_user, 280: токен, наличие email/password | O, repo.create_user, роль allowlist |
| GET /projects | Все видимые | list_projects, 309: корректная видимость | Все, repo + видимость |
| POST /projects | O/M, свой тенант | create_project, 316: роль; тенант из тела | O/M, repo |
| GET /projects/{id} | Все, если виден | get_project, 337: только тенант | resource=project |
| PATCH /projects/{id} | O/M, виден | update_project, 346: видимость и роль | O/M, resource=project |
| PUT /projects/{id} | O/M, виден | replace_project, 363: только тенант | O/M, resource=project |
| DELETE /projects/{id} | O, виден | delete_project, 377: только тенант | O, resource=project |
| POST /projects/{id}/members | O/M, виден; пользователь свой | add_project_member, 391: роль, видимость, существование user_id | O/M, resource=project и repo |
| GET /projects/{id}/tasks | Все, виден | list_tasks, 412: видимость | resource=project |
| POST /projects/{id}/tasks | O/M/U, виден; исполнитель свой | create_task, 422: видимость, не guest, проверка исполнителя | O/M/U, resource=project и repo |
| GET /tasks/{id} | Все, проект виден | get_task, 453: только существование | resource=task |
| PATCH /tasks/{id} | O/M либо U автор/исполнитель, проект виден | update_task, 462: токен и существование; произвольные поля | O/M/U, resource=task, task_edit |
| GET /tasks/{id}/comments | Все, проект виден | list_comments, 482: видимость проекта | resource=task |
| POST /tasks/{id}/comments | O/M/U, проект виден | create_comment, 495: только тенант задачи | O/M/U, resource=task |
| GET /reports/project/{id} | Все, проект виден | project_report, 521: отчёт по глобальному id | resource=project и scoped сервис |
| GET /admin/stats | O, только свой тенант | admin_stats, 530: токен, суммирование всех тенантов | O, repo.stats |
| GET /healthz | Служебный | healthz, 213: публичный | public |
| POST /_reset | Служебный | reset, 218: публичный, LAB_RESET | public |

HEAD автоматически предоставляется Flask для GET, OPTIONS — Flask; для зарегистрированных маршрутов проходит тот же before_request. Служебные маршруты не включены в аудит, но получают явную политику.
