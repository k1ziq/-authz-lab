"""Хранилище и изоляция данных учебного API."""
import secrets

ROLES = ("owner", "manager", "member", "guest")
STATUSES = ("todo", "in_progress", "done")

# --------------------------------------------------------------------------
# Хранилище в памяти
# --------------------------------------------------------------------------
TENANTS = {}
USERS = {}
PROJECTS = {}
TASKS = {}
COMMENTS = {}
TOKENS = {}  # token -> user_id
_ids = {}


def next_id(kind):
    _ids[kind] = _ids.get(kind, 0) + 1
    return _ids[kind]


def seed():
    for d in (TENANTS, USERS, PROJECTS, TASKS, COMMENTS, TOKENS, _ids):
        d.clear()

    TENANTS.update({1: {"id": 1, "name": "Acme"}, 2: {"id": 2, "name": "Globex"}})

    def add_user(tenant_id, email, name, role, bio):
        uid = next_id("user")
        USERS[uid] = {
            "id": uid,
            "tenant_id": tenant_id,
            "email": email,
            "name": name,
            "role": role,
            "bio": bio,
            "is_active": True,
            "password": "password123",
            "api_key": "sk-" + email.split("@")[0] + "-" + str(uid * 7919),
        }

    # Acme: id 1..4
    add_user(1, "alice@acme.test", "Alice", "owner", "Основательница Acme")
    add_user(1, "bob@acme.test", "Bob", "manager", "Руководитель проектов")
    add_user(1, "carol@acme.test", "Carol", "member", "Дизайнер")
    add_user(1, "dave@acme.test", "Dave", "guest", "Внешний консультант")
    # Globex: id 5..8
    add_user(2, "erin@globex.test", "Erin", "owner", "Основательница Globex")
    add_user(2, "frank@globex.test", "Frank", "manager", "Менеджер")
    add_user(2, "grace@globex.test", "Grace", "member", "Разработчица")
    add_user(2, "heidi@globex.test", "Heidi", "guest", "Аудитор")

    def add_project(tenant_id, name, description, owner_id, member_ids):
        pid = next_id("project")
        PROJECTS[pid] = {
            "id": pid,
            "tenant_id": tenant_id,
            "name": name,
            "description": description,
            "owner_id": owner_id,
            "member_ids": list(member_ids),
        }

    add_project(1, "Website redesign", "Новый сайт компании", 2, [3, 4])
    add_project(1, "Internal audit", "Закрытый внутренний аудит", 1, [])
    add_project(2, "Mobile app", "Мобильное приложение Globex", 6, [7, 8])
    add_project(2, "Secret merger", "Конфиденциальная сделка", 5, [])

    def add_task(tenant_id, project_id, title, description, assignee_id, created_by):
        tid = next_id("task")
        TASKS[tid] = {
            "id": tid,
            "tenant_id": tenant_id,
            "project_id": project_id,
            "title": title,
            "description": description,
            "status": "todo",
            "assignee_id": assignee_id,
            "created_by": created_by,
        }

    add_task(1, 1, "Design homepage", "Макет главной страницы", 3, 2)
    add_task(1, 1, "Write copy", "Тексты для сайта", None, 2)
    add_task(1, 2, "Review expenses", "Проверить расходы за квартал", 2, 1)
    add_task(2, 3, "Build login screen", "Экран входа", 7, 6)
    add_task(2, 4, "Prepare term sheet", "Условия сделки", 6, 5)

    def add_comment(tenant_id, task_id, author_id, text):
        cid = next_id("comment")
        COMMENTS[cid] = {
            "id": cid,
            "tenant_id": tenant_id,
            "task_id": task_id,
            "author_id": author_id,
            "text": text,
        }

    add_comment(1, 1, 3, "Черновик готов")
    add_comment(1, 3, 2, "Нужны чеки")
    add_comment(2, 5, 5, "Строго конфиденциально")


seed()


def authenticate(token):
    user = USERS.get(TOKENS.get(token))
    return user if user and user["is_active"] else None


def login_user(email, password):
    for user in USERS.values():
        if user["email"] == email and user["password"] == password and user["is_active"]:
            token = secrets.token_hex(16)
            TOKENS[token] = user["id"]
            return token, user
    return None


class TenantRepo:
    def __init__(self, tenant_id):
        self._tenant_id = tenant_id

    def _one(self, data, item_id):
        if type(item_id) is not int:
            return None
        obj = data.get(item_id)
        return obj if obj and obj["tenant_id"] == self._tenant_id else None

    def _all(self, data):
        return sorted((obj for obj in data.values() if obj["tenant_id"] == self._tenant_id),
                      key=lambda obj: obj["id"])

    def user(self, uid):
        return self._one(USERS, uid)

    def project(self, pid):
        return self._one(PROJECTS, pid)

    def task(self, tid):
        task = self._one(TASKS, tid)
        return task if task and self.project(task["project_id"]) else None

    def users(self):
        return self._all(USERS)

    def projects(self):
        return self._all(PROJECTS)

    def tasks(self, pid):
        if not self.project(pid):
            return []
        return [t for t in self._all(TASKS) if t["project_id"] == pid]

    def comments(self, tid):
        if not self.task(tid):
            return []
        return [c for c in self._all(COMMENTS) if c["task_id"] == tid]

    def create_user(self, data):
        uid = next_id("user")
        user = {"id":uid, "tenant_id":self._tenant_id, "email":data["email"],
                "name":data.get("name",data["email"]), "role":data.get("role","member"),
                "bio":"", "is_active":True, "password":data["password"],
                "api_key":"sk-"+secrets.token_hex(8)}
        USERS[uid] = user
        return user

    def create_project(self, data, owner_id):
        if not self.user(owner_id):
            raise ValueError("invalid owner")
        pid = next_id("project")
        project = {"id":pid,"tenant_id":self._tenant_id,"name":data["name"],
                   "description":data.get("description",""),"owner_id":owner_id,"member_ids":[]}
        PROJECTS[pid] = project
        return project

    def update_profile(self, uid, data):
        user = self.user(uid)
        if user is None:
            return None
        for key in ("name","bio"):
            if key in data:
                user[key] = data[key]
        return user

    def update_project(self, pid, data):
        project = self.project(pid)
        if project is None:
            return None
        for key in ("name","description"):
            if key in data:
                project[key] = data[key]
        return project

    def add_member(self, pid, uid):
        project = self.project(pid)
        if project is None or self.user(uid) is None:
            return None
        if uid not in project["member_ids"]:
            project["member_ids"].append(uid)
        return project

    def delete_project(self, pid):
        if self.project(pid) is None:
            return False
        for task in self.tasks(pid):
            for comment in self.comments(task["id"]):
                del COMMENTS[comment["id"]]
            del TASKS[task["id"]]
        del PROJECTS[pid]
        return True

    def create_task(self, pid, data, author):
        if not self.project(pid) or not self.user(author):
            raise ValueError("invalid project or author")
        if data.get("assignee_id") is not None and not self.user(data["assignee_id"]):
            raise ValueError("invalid assignee")
        tid = next_id("task")
        task = {"id":tid,"tenant_id":self._tenant_id,"project_id":pid,
                "title":data["title"],"description":data.get("description",""),
                "status":"todo","assignee_id":data.get("assignee_id"),"created_by":author}
        TASKS[tid] = task
        return task

    def update_task(self, tid, data):
        task = self.task(tid)
        if task is None:
            return None
        if data.get("assignee_id") is not None and not self.user(data["assignee_id"]):
            raise ValueError("invalid assignee")
        for key in ("title","description","status","assignee_id"):
            if key in data:
                task[key] = data[key]
        return task

    def create_comment(self, tid, text, author):
        if not self.task(tid) or not self.user(author):
            raise ValueError("invalid task or author")
        cid = next_id("comment")
        comment = {"id":cid,"tenant_id":self._tenant_id,"task_id":tid,"author_id":author,"text":text}
        COMMENTS[cid] = comment
        return comment

    def stats(self):
        return {"tenant_id":self._tenant_id,"name":TENANTS[self._tenant_id]["name"],
                "users":len(self.users()),"projects":len(self.projects()),
                "tasks":sum(len(self.tasks(p["id"])) for p in self.projects())}
