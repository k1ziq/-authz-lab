"""Исправленный учебный API. Запускать локально."""
import os
from flask import Flask, g, jsonify, request
from storage import TenantRepo, authenticate, login_user, seed, ROLES, STATUSES

app = Flask(__name__, static_folder=None)
SENIOR = ("owner", "manager")
WRITERS = ("owner", "manager", "member")

def error(status, message):
    return jsonify({"error": message}), status

@app.errorhandler(404)
def not_found(_):
    return error(404, "not found")

@app.errorhandler(405)
def method_not_allowed(_):
    return error(405, "method not allowed")

def policy(*roles, public=False, resource=None, task_edit=False):
    def decorate(fn):
        fn._policy = {"roles":roles or ROLES, "public":public,
                      "resource":resource, "task_edit":task_edit}
        return fn
    return decorate

def check_all_routes_have_policy(application):
    missing = [f"{rule.rule} {sorted(rule.methods)}"
               for rule in application.url_map.iter_rules()
               if not hasattr(application.view_functions[rule.endpoint], "_policy")]
    if missing:
        raise RuntimeError("Маршруты без политики доступа: " + ", ".join(missing))

def can_see_project(user, project):
    return bool(project and project["tenant_id"] == user["tenant_id"]
                and (user["role"] in SENIOR or user["id"] in project["member_ids"]))

def visible_project(repo, user, pid):
    project = repo.project(pid)
    return project if can_see_project(user, project) else None

@app.before_request
def authorize():
    if request.endpoint is None:
        return None  # неизвестный маршрут обрабатывает Flask
    p = getattr(app.view_functions[request.endpoint], "_policy", None)
    if p is None:
        return error(403, "missing policy")
    if p["public"]:
        return None
    header = request.headers.get("Authorization", "")
    user = authenticate(header[7:]) if header.startswith("Bearer ") else None
    if user is None:
        return error(401, "authentication required")
    g.user = user
    g.repo = TenantRepo(user["tenant_id"])
    args = request.view_args
    if p["resource"] == "project":
        g.project = visible_project(g.repo, user, args["project_id"])
        if g.project is None:
            return error(404, "not found")
    elif p["resource"] == "task":
        g.task = g.repo.task(args["task_id"])
        if g.task is None or visible_project(g.repo,user,g.task["project_id"]) is None:
            return error(404, "not found")
    elif p["resource"] == "user":
        g.target_user = g.repo.user(args["user_id"])
        if g.target_user is None or (user["role"] not in SENIOR and user["id"] != g.target_user["id"]):
            return error(404, "not found")
    if user["role"] not in p["roles"]:
        return error(403, "forbidden")
    if p["task_edit"] and user["role"] not in SENIOR:
        if user["id"] not in (g.task["assignee_id"],g.task["created_by"]):
            return error(403, "forbidden")

# Явные выходные схемы: ни одна модель не сериализуется целиком.
USER_FIELDS = ("id","tenant_id","name","email","role","bio","is_active")
PROJECT_FIELDS = ("id","tenant_id","name","description","owner_id","member_ids")
TASK_FIELDS = ("id","tenant_id","project_id","title","description","status","assignee_id","created_by")
COMMENT_FIELDS = ("id","tenant_id","task_id","author_id","text")

def output(obj, fields):
    return {key:obj[key] for key in fields}

def body(allowed, required=(), ignored=()):
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ValueError("json object expected")
    if set(data)-set(allowed)-set(ignored):
        raise ValueError("unknown fields")
    clean = {k:v for k,v in data.items() if k in allowed}
    for key in required:
        if key not in clean or type(clean[key]) is not str or not clean[key].strip():
            raise ValueError(key + " required")
    for key,value in clean.items():
        if key in ("user_id","assignee_id"):
            if key=="assignee_id" and value is None:
                continue
            if type(value) is not int:
                raise ValueError("invalid id")
        elif type(value) is not str:
            raise ValueError("invalid field type")
    return clean

@app.errorhandler(ValueError)
def bad_input(exc):
    return error(400, str(exc))

@app.get("/healthz")
@policy(public=True)
def healthz():
    return jsonify({"status":"ok"})

@app.post("/_reset")
@policy(public=True)
def reset():
    if os.environ.get("LAB_RESET")=="0":
        return error(404,"not found")
    seed()
    return jsonify({"status":"reset"})

@app.post("/login")
@policy(public=True)
def login():
    data = body(("email","password"),("email","password"))
    result = login_user(data["email"],data["password"])
    if result is None:
        return error(401,"invalid credentials")
    token,user = result
    return jsonify({"token":token,"user":output(user,USER_FIELDS)})

@app.get("/users/me")
@policy()
def get_me():
    return jsonify(output(g.repo.user(g.user["id"]),USER_FIELDS))

@app.patch("/users/me")
@policy()
def update_me():
    data = body(("name","bio"))
    return jsonify(output(g.repo.update_profile(g.user["id"],data),USER_FIELDS))

@app.get("/users")
@policy(*SENIOR)
def list_users():
    return jsonify([output(u,USER_FIELDS) for u in g.repo.users()])

@app.get("/users/<int:user_id>")
@policy(resource="user")
def get_user(user_id):
    return jsonify(output(g.target_user,USER_FIELDS))

@app.post("/users")
@policy("owner")
def create_user():
    data = body(("email","password","name","role"),("email","password"),ignored=("tenant_id",))
    if data.get("role","member") not in ROLES[1:]:
        return error(400,"invalid role")
    return jsonify(output(g.repo.create_user(data),USER_FIELDS)),201

@app.get("/projects")
@policy()
def list_projects():
    return jsonify([output(p,PROJECT_FIELDS) for p in g.repo.projects() if can_see_project(g.user,p)])

@app.post("/projects")
@policy(*SENIOR)
def create_project():
    data = body(("name","description"),("name",),ignored=("tenant_id",))
    return jsonify(output(g.repo.create_project(data,g.user["id"]),PROJECT_FIELDS)),201

@app.get("/projects/<int:project_id>")
@policy(resource="project")
def get_project(project_id):
    # Повторный scoped lookup: даже без проверки видимости в middleware чужого объекта нет.
    project = g.repo.project(project_id)
    if project is None:
        return error(404,"not found")
    return jsonify(output(project,PROJECT_FIELDS))

@app.patch("/projects/<int:project_id>")
@policy(*SENIOR,resource="project")
def update_project(project_id):
    data = body(("name","description"))
    return jsonify(output(g.repo.update_project(project_id,data),PROJECT_FIELDS))

@app.put("/projects/<int:project_id>")
@policy(*SENIOR,resource="project")
def replace_project(project_id):
    data = body(("name","description"),("name",))
    data.setdefault("description","")
    return jsonify(output(g.repo.update_project(project_id,data),PROJECT_FIELDS))

@app.delete("/projects/<int:project_id>")
@policy("owner",resource="project")
def delete_project(project_id):
    g.repo.delete_project(project_id)
    return "",204

@app.post("/projects/<int:project_id>/members")
@policy(*SENIOR,resource="project")
def add_project_member(project_id):
    data = body(("user_id",))
    project = g.repo.add_member(project_id,data.get("user_id"))
    if project is None:
        return error(400,"invalid user_id")
    return jsonify(output(project,PROJECT_FIELDS))

@app.get("/projects/<int:project_id>/tasks")
@policy(resource="project")
def list_tasks(project_id):
    return jsonify([output(t,TASK_FIELDS) for t in g.repo.tasks(project_id)])

@app.post("/projects/<int:project_id>/tasks")
@policy(*WRITERS,resource="project")
def create_task(project_id):
    data = body(("title","description","assignee_id"),("title",))
    return jsonify(output(g.repo.create_task(project_id,data,g.user["id"]),TASK_FIELDS)),201

@app.get("/tasks/<int:task_id>")
@policy(resource="task")
def get_task(task_id):
    return jsonify(output(g.task,TASK_FIELDS))

@app.patch("/tasks/<int:task_id>")
@policy(*WRITERS,resource="task",task_edit=True)
def update_task(task_id):
    data = body(("title","description","status","assignee_id"))
    if "status" in data and data["status"] not in STATUSES:
        return error(400,"invalid status")
    return jsonify(output(g.repo.update_task(task_id,data),TASK_FIELDS))

@app.get("/tasks/<int:task_id>/comments")
@policy(resource="task")
def list_comments(task_id):
    return jsonify([output(c,COMMENT_FIELDS) for c in g.repo.comments(task_id)])

@app.post("/tasks/<int:task_id>/comments")
@policy(*WRITERS,resource="task")
def create_comment(task_id):
    data = body(("text",),("text",))
    return jsonify(output(g.repo.create_comment(task_id,data["text"],g.user["id"]),COMMENT_FIELDS)),201

def build_project_report(repo,user,pid):
    project = visible_project(repo,user,pid)
    if project is None:
        return None
    tasks = repo.tasks(pid)
    by_status = {s:0 for s in STATUSES}
    assignees = set()
    for task in tasks:
        by_status[task["status"]] += 1
        assignee = repo.user(task["assignee_id"])
        if assignee:
            assignees.add(assignee["name"])
    return {"project":project["name"],"description":project["description"],
            "tenant_id":project["tenant_id"],"task_count":len(tasks),
            "by_status":by_status,"assignees":sorted(assignees)}

@app.get("/reports/project/<int:project_id>")
@policy(resource="project")
def project_report(project_id):
    report = build_project_report(g.repo,g.user,project_id)
    if report is None:
        return error(404,"not found")
    return jsonify(report)

@app.get("/admin/stats")
@policy("owner")
def admin_stats():
    return jsonify([g.repo.stats()])

check_all_routes_have_policy(app)
if __name__ == "__main__":
    app.run(host="127.0.0.1",port=int(os.environ.get("PORT","8000")),debug=False,threaded=False)
