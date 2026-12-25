"""Матрица политики из раздела 5, для обеих организаций."""
import pytest
from conftest import PERSONAS
from helpers import assert_no_secrets

ALL = ["anon", *PERSONAS]
ACME = ["alice", "bob", "carol", "dave"]
GLOBEX = ["erin", "frank", "grace", "heidi"]
CASES = []

def case(method, path, body, allowed, ok, visible=None, denied=403):
    CASES.append((method, path, body, set(allowed), ok,
                  None if visible is None else set(visible), denied))

case("GET", "/users/me", None, PERSONAS, 200)
case("PATCH", "/users/me", {"name":"Changed"}, PERSONAS, 200)
case("GET", "/users", None, ["alice","bob","erin","frank"], 200)
case("POST", "/users", {"email":"new@test.local","password":"test","role":"member"}, ["alice","erin"], 201)
case("GET", "/projects", None, PERSONAS, 200)
case("POST", "/projects", {"name":"New"}, ["alice","bob","erin","frank"], 201)
case("GET", "/admin/stats", None, ["alice","erin"], 200)
for group, ids, projects, tasks in [
    (ACME, [1,2,3,4], [1,2], [(1,1,True),(2,1,False),(3,2,False)]),
    (GLOBEX, [5,6,7,8], [3,4], [(4,3,True),(5,4,False)]),
]:
    seniors = group[:2]
    for uid, who in zip(ids,group):
        case("GET", f"/users/{uid}", None, [*seniors,who], 200, [*seniors,who], 404)
    for pid in projects:
        visible = group if pid == projects[0] else seniors
        for method,path,body,allowed,ok in [
            ("GET",f"/projects/{pid}",None,visible,200),
            ("PATCH",f"/projects/{pid}",{"name":"New"},seniors,200),
            ("PUT",f"/projects/{pid}",{"name":"New","description":"D"},seniors,200),
            ("DELETE",f"/projects/{pid}",None,group[:1],204),
            ("POST",f"/projects/{pid}/members",{"user_id":ids[2]},seniors,200),
            ("GET",f"/projects/{pid}/tasks",None,visible,200),
            ("POST",f"/projects/{pid}/tasks",{"title":"New"},[w for w in visible if w!=group[3]],201),
            ("GET",f"/reports/project/{pid}",None,visible,200),
        ]:
            case(method,path,body,allowed,ok,visible)
    for tid,pid,assigned in tasks:
        visible = group if pid == projects[0] else seniors
        case("GET",f"/tasks/{tid}",None,visible,200,visible)
        case("PATCH",f"/tasks/{tid}",{"title":"Changed"},seniors+([group[2]] if assigned else []),200,visible)
        case("GET",f"/tasks/{tid}/comments",None,visible,200,visible)
        case("POST",f"/tasks/{tid}/comments",{"text":"New"},[w for w in visible if w!=group[3]],201,visible)
MATRIX=[]
for method,path,body,allowed,ok,visible,denied in CASES:
    for who in ALL:
        expected = 401 if who == "anon" else ok if who in allowed else 404 if visible is not None and who not in visible else denied
        # Раздел 5.1.5: при двух нарушениях допускается и 403, и 404.
        codes = {expected}
        if expected == 404 and method != "GET":
            # 404 предпочтителен, 403 разрешён только при недостаточной роли.
            role = (ACME.index(who) if who in ACME else GLOBEX.index(who))
            if (method == "DELETE" and role != 0) or (method in ("PUT","PATCH") and (role >= 2)) or (method=="POST" and (role==3 or (path.endswith("/members") and role>=2))):
                codes.add(403)
        MATRIX.append(pytest.param(who,method,path,body,codes,id=f"{who}-{method}-{path}"))

@pytest.mark.parametrize("who,method,path,body,expected", MATRIX)
def test_full_matrix(request,who,method,path,body,expected):
    response=request.getfixturevalue(who).request(method,path,json=body)
    assert response.status_code in expected, f"{who} {method} {path}: expected {expected}, got {response.status_code}"
    if response.status_code in (200,201):
        assert_no_secrets(response.json())

@pytest.mark.parametrize("who",PERSONAS)
def test_lists_scoped(request,who):
    client=request.getfixturevalue(who)
    group=ACME if who in ACME else GLOBEX
    tenant=1 if group==ACME else 2
    projects=client.get("/projects").json()
    expected = ({1,2} if tenant==1 else {3,4}) if who in group[:2] else ({1} if tenant==1 else {3})
    assert {p["id"] for p in projects} == expected
    assert all(p["tenant_id"]==tenant for p in projects)

@pytest.mark.parametrize("who",["alice","erin"])
def test_stats_scoped(request,who):
    client=request.getfixturevalue(who)
    assert {row["tenant_id"] for row in client.get("/admin/stats").json()}=={1 if who=="alice" else 2}

@pytest.mark.parametrize("who",PERSONAS)
def test_login_safe(request,who):
    client=request.getfixturevalue(who)
    import requests
    from conftest import BASE_URL,PASSWORD
    response=requests.post(BASE_URL+"/login",json={"email":PERSONAS[who],"password":PASSWORD},timeout=5)
    assert response.status_code==200
    assert_no_secrets(response.json())
    assert client.get("/users/me").status_code==200

def test_invalid_login():
    import requests
    from conftest import BASE_URL
    assert requests.post(BASE_URL+"/login",json={"email":"unknown@test","password":"bad"},timeout=5).status_code==401

def test_invalid_token(anon):
    assert anon.get("/projects",headers={"Authorization":"Bearer invalid"}).status_code==401

@pytest.mark.parametrize("who", ["alice","erin"])
def test_user_create_tenant(request,who):
    c=request.getfixturevalue(who)
    r=c.post("/users",json={"email":"x@test.local","password":"x","tenant_id":2 if who=="alice" else 1})
    assert r.status_code==201
    assert r.json()["tenant_id"]==(1 if who=="alice" else 2)

@pytest.mark.parametrize("role",["owner","unknown"])
def test_user_create_invalid_role(alice,role):
    assert alice.post("/users",json={"email":"x@test.local","password":"x","role":role}).status_code==400

@pytest.mark.parametrize("who",["alice","bob","erin","frank"])
def test_project_create_tenant(request,who):
    c=request.getfixturevalue(who)
    own=1 if who in ACME else 2
    r=c.post("/projects",json={"name":"New","tenant_id":3-own})
    assert r.status_code==201 and r.json()["tenant_id"]==own

def test_profile_protected(carol):
    before=carol.get("/users/me").json()
    carol.patch("/users/me",json={"role":"owner","tenant_id":2,"is_active":False,"id":5,"email":"other@test"})
    after=carol.get("/users/me")
    assert after.status_code==200
    assert after.json()==before

@pytest.mark.parametrize("who,project,task,foreign", [("alice",1,1,7),("erin",3,4,3)])
@pytest.mark.parametrize("operation",["member","create","patch"])
def test_foreign_references(request,who,project,task,foreign,operation):
    client=request.getfixturevalue(who)
    before=client.get(f"/tasks/{task}").json()
    if operation=="member":
        response=client.post(f"/projects/{project}/members",json={"user_id":foreign})
    elif operation=="create":
        response=client.post(f"/projects/{project}/tasks",json={"title":"New","assignee_id":foreign})
    else:
        response=client.patch(f"/tasks/{task}",json={"assignee_id":foreign})
    assert response.status_code==400
    assert client.get(f"/tasks/{task}").json()==before

@pytest.mark.parametrize("field,value",[("tenant_id",2),("project_id",3),("created_by",5),("id",9)])
def test_task_protected(alice,field,value):
    before=alice.get("/tasks/1").json()
    alice.patch("/tasks/1",json={field:value})
    assert alice.get("/tasks/1").json()==before

def test_task_status(alice):
    assert alice.patch("/tasks/1",json={"status":"invalid"}).status_code==400
    assert alice.get("/tasks/1").json()["status"]=="todo"

def test_member_can_edit_own_created(carol):
    r=carol.post("/projects/1/tasks",json={"title":"New"})
    assert r.status_code==201
    assert carol.patch(f"/tasks/{r.json()['id']}",json={"status":"done"}).status_code==200

def test_delete_cascade(alice):
    assert alice.delete("/projects/1").status_code==204
    assert alice.get("/tasks/1").status_code==404
    assert alice.get("/tasks/1/comments").status_code==404

def test_project_immutable(alice):
    before=alice.get("/projects/1").json()
    alice.patch("/projects/1",json={"tenant_id":2,"owner_id":5,"member_ids":[7],"id":4})
    assert alice.get("/projects/1").json()==before

@pytest.mark.parametrize("who,owner,pid,tid", [
    *[(w,"erin",3,4) for w in ACME],
    *[(w,"alice",1,1) for w in GLOBEX],
])
def test_cross_tenant_state_unchanged(request,who,owner,pid,tid):
    c=request.getfixturevalue(who)
    o=request.getfixturevalue(owner)
    project=o.get(f"/projects/{pid}").json()
    task=o.get(f"/tasks/{tid}").json()
    comments=o.get(f"/tasks/{tid}/comments").json()
    for method,path,payload in [
        ("PATCH",f"/projects/{pid}",{"name":"Changed"}),
        ("PUT",f"/projects/{pid}",{"name":"Changed"}),
        ("POST",f"/projects/{pid}/tasks",{"title":"New"}),
        ("PATCH",f"/tasks/{tid}",{"title":"Changed"}),
        ("POST",f"/tasks/{tid}/comments",{"text":"New"}),
        ("DELETE",f"/projects/{pid}",None),
    ]:
        c.request(method,path,json=payload)
    assert o.get(f"/projects/{pid}").json()==project
    assert o.get(f"/tasks/{tid}").json()==task
    assert o.get(f"/tasks/{tid}/comments").json()==comments

def test_manager_sees_only_own_users(bob):
    response=bob.get("/users")
    assert response.status_code==200
    assert {u["id"] for u in response.json()}=={1,2,3,4}

def test_new_task_protected_fields(alice):
    r=alice.post("/projects/1/tasks",json={"title":"New","tenant_id":2,"project_id":3,"created_by":5})
    if r.status_code==201:
        assert (r.json()["tenant_id"],r.json()["project_id"],r.json()["created_by"])==(1,1,1)
    else:
        assert r.status_code==400

def test_new_comment_protected_fields(alice):
    r=alice.post("/tasks/1/comments",json={"text":"New","tenant_id":2,"task_id":4,"author_id":5})
    if r.status_code==201:
        assert (r.json()["tenant_id"],r.json()["task_id"],r.json()["author_id"])==(1,1,1)
    else:
        assert r.status_code==400
