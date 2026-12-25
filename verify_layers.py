"""Локальный эксперимент; изменения исходника сохраняются только в памяти."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent/"python"))
from flask import Flask
from app import app, check_all_routes_have_policy, seed

# Новый маршрут без политики должен сломать startup-check.
probe=Flask("probe",static_folder=None)
@probe.get("/forgotten")
def forgotten():
    return "x"
try:
    check_all_routes_have_policy(probe)
except RuntimeError as exc:
    print("Startup guard:",exc)
else:
    raise AssertionError("startup accepted route without policy")

# Временно отключаем объектную проверку только для GET проекта.
seed()
with app.test_client() as client:
    login=client.post("/login",json={"email":"alice@acme.test","password":"password123"})
    headers={"Authorization":"Bearer "+login.json["token"]}
    assert client.get("/projects/3",headers=headers).status_code==404
    fn=app.view_functions["get_project"]
    old=fn._policy
    try:
        fn._policy={**old,"resource":None}
        own=client.get("/projects/1",headers=headers)
        foreign=client.get("/projects/3",headers=headers)
        print("Object policy disabled: own =",own.status_code,"foreign =",foreign.status_code)
        assert own.status_code==200 and foreign.status_code==404
    finally:
        fn._policy=old
    assert client.get("/projects/3",headers=headers).status_code==404
print("Policy restored; both checks passed.")
