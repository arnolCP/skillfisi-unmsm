"""Recorrido HTTP de los seis módulos con un único proyecto sintético."""

import hashlib
import json
import re
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
from fastapi.testclient import TestClient

from main import app
from routers import auth_profiles, llm_extraction, projects, teacher_reviews
from services.llm_service import AIExtractionSchema, LLMAdapterService


STUDENT_EMAIL = "estudiante.e2e@unmsm.edu.pe"
STUDENT_ID = "052e065e-408c-4f87-8dcf-adf292c84347"
TEACHER_EMAIL = "docente.e2e@unmsm.edu.pe"
TEACHER_ID = "59275150-c5bf-4468-af18-4e60dc9ae28d"
COURSE = "Ingeniería de Software"
PASSWORD = "Clave-sintetica-2026"
API = "/api/v1"


@pytest.fixture
def client(monkeypatch):
    # Sustituye los servicios externos y deja activos los routers, la
    # autorización, la caché y las agregaciones reales de la aplicación.
    profiles = {TEACHER_ID: {"email": TEACHER_EMAIL, "role": "Docente"}}
    student = SimpleNamespace(id=STUDENT_ID, email=STUDENT_EMAIL)
    teacher = SimpleNamespace(id=TEACHER_ID, email=TEACHER_EMAIL)
    admin = Mock()
    admin.auth.admin.create_user.return_value = SimpleNamespace(user=student)
    users = admin.table.return_value

    def insert(row):
        profiles[row["id"]] = dict(row)
        return Mock()

    def select_user(user_id):
        row = profiles.get(user_id)
        result = SimpleNamespace(data=[row.copy()] if row else [])
        return Mock(**{"limit.return_value.execute.return_value": result})

    def get_user(token):
        return SimpleNamespace(user={"token-estudiante": student, "token-docente": teacher}.get(token))

    def update(changes):
        def update_user(user_id):
            profiles[user_id].update(changes)
            return Mock(**{"execute.return_value": SimpleNamespace(data=[profiles[user_id].copy()])})
        return Mock(**{"eq.side_effect": lambda field, user_id: update_user(user_id)})

    users.insert.side_effect = insert
    users.select.return_value.eq.side_effect = lambda field, user_id: select_user(user_id)
    users.update.side_effect = update
    admin.auth.get_user.side_effect = get_user
    login = Mock()

    def sign_in(credentials):
        assert credentials == {"email": STUDENT_EMAIL, "password": PASSWORD}
        assert STUDENT_ID in profiles
        return SimpleNamespace(
            user=student,
            session=SimpleNamespace(access_token="token-estudiante", expires_in=3600),
        )

    login.auth.sign_in_with_password.side_effect = sign_in
    monkeypatch.setattr(auth_profiles, "get_admin_client", lambda: admin)
    monkeypatch.setattr(auth_profiles, "create_auth_client", lambda: login)

    # Los routers importan el diccionario compartido por referencia.
    with patch.dict(projects.PROJECTS_DB, clear=True), TestClient(app) as http:
        yield http, admin.auth.admin.create_user


def response_json(response, expected=200):
    assert response.status_code == expected, response.text
    return response.json()


def register_and_login(http, create_user):
    payload = {"email": STUDENT_EMAIL, "password": PASSWORD, "full_name": "Estudiante QA"}
    response_json(http.post(f"{API}/auth/register", json={**payload, "email": "qa@gmail.com"}), 403)
    create_user.assert_not_called()
    registered = response_json(http.post(f"{API}/auth/register", json=payload), 201)
    assert registered["user"]["role"] == "Estudiante"
    create_user.assert_called_once()
    session = response_json(http.post(f"{API}/auth/login", json={
        "email": registered["user"]["email"],
        "password": PASSWORD,
    }))
    assert session["user"] == {"id": STUDENT_ID, "email": STUDENT_EMAIL, "role": "Estudiante"}
    return {"Authorization": f"Bearer {session['access_token']}"}


def upload_and_extract(http, project_url, project_id, monkeypatch):
    service = LLMAdapterService()
    service.api_key = "clave-de-prueba-local"
    provider = Mock(return_value=AIExtractionSchema(
        stack_tecnologico=["Python", "FastAPI"],
        resumen_profesional="API académica para gestionar proyectos y evidencias de inventario.",
    ))
    monkeypatch.setattr(service, "_call_gemini", provider)
    monkeypatch.setattr(llm_extraction, "llm_service", service)

    notebook = {
        "cells": [{"cell_type": "markdown", "source": ["Python y FastAPI en el inventario. " * 500]}],
    }
    upload = response_json(http.post(f"{project_url}/evidences", files={
        "evidence_file": ("proyecto.ipynb", json.dumps(notebook), "application/json"),
    }))
    evidence = upload["extracted_evidence_text"]
    assert upload["project_id"] == project_id
    assert upload["char_count"] == len(evidence) == 12_000
    assert "Python y FastAPI" in evidence

    data = {"project_id": project_id, "extracted_evidence_text": evidence + " texto fuera del límite"}
    first = response_json(http.post(f"{API}/llm/extract", json=data))
    second = response_json(http.post(f"{API}/llm/extract", json=data))
    provider.assert_called_once_with(evidence)
    assert first["project_id"] == second["project_id"] == project_id
    assert first["evidence_hash"] == second["evidence_hash"] == hashlib.sha256(evidence.strip().encode()).hexdigest()
    assert first["cached"] is False and second["cached"] is True
    assert first["stack_tecnologico"] == second["stack_tecnologico"] == ["Python", "FastAPI"]
    assert first["resumen_profesional"] == second["resumen_profesional"]
    return first


def review_project(http, project_url, project_id, extraction, owner_headers, monkeypatch):
    class ReviewClock(datetime):
        instant = datetime.now(timezone.utc)

        @classmethod
        def now(cls, tz):
            return cls.instant.astimezone(tz)

    monkeypatch.setattr(teacher_reviews, "datetime", ReviewClock)
    teacher_headers = {"Authorization": "Bearer token-docente"}
    review_url = f"{API}/reviews/{project_id}"
    edited = {
        "tech_stack": extraction["stack_tecnologico"] + ["SQLite"],
        "professional_summary": extraction["resumen_profesional"] + " Resumen revisado por el estudiante.",
        "consent_law_29733": True,
    }
    response_json(http.put(f"{project_url}/submit-review", json={
        **edited, "consent_law_29733": False,
    }, headers=owner_headers), 400)
    submitted = response_json(http.put(
        f"{project_url}/submit-review", json=edited, headers=owner_headers,
    ))["project"]
    assert submitted["status"] == "En Revisión"
    assert submitted["consent_law_29733"] is True
    assert submitted["professional_summary"] == edited["professional_summary"]
    pending = response_json(http.get(f"{API}/reviews/pending", headers=teacher_headers))
    assert [item["id"] for item in pending["projects"]] == [project_id]

    response_json(http.post(f"{review_url}/open", headers=teacher_headers))
    ReviewClock.instant += timedelta(seconds=90)
    feedback = "Aclarar la capa de persistencia."
    observed = response_json(http.post(f"{review_url}/decision", headers=teacher_headers, json={
        "decision": "Observado", "teacher_feedback": feedback,
    }))
    assert observed["new_status"] == "Observado"
    revised = response_json(http.put(
        f"{project_url}/resubmit", json=edited, headers=owner_headers,
    ))["project"]
    assert revised["status"] == "En Revisión"
    assert revised["previous_teacher_feedback"] == feedback

    response_json(http.post(f"{review_url}/open", headers=teacher_headers))
    ReviewClock.instant += timedelta(seconds=240)
    final_stack = ["Python", "SQLite"]
    categories = response_json(http.post(f"{API}/llm/categorize", json={"technologies": final_stack}))
    assert categories["categorias"]["Lenguajes de Programación"] == ["Python"]
    assert categories["categorias"]["Bases de Datos"] == ["SQLite"]
    approved = response_json(http.post(f"{review_url}/decision", headers=teacher_headers, json={
        "decision": "Validado", "validated_technologies": final_stack,
    }))
    assert approved["new_status"] == "Validado"
    assert approved["project"]["tech_stack"] == final_stack
    assert approved["telemetry"]["active_review_seconds"] == 240
    assert approved["telemetry"]["sla_compliant"] is True
    code = approved["project"]["verification_code"]
    assert re.fullmatch(r"FISI-2026-[0-9A-F]{6}", code)
    return code


def test_six_modules_from_institutional_registration_to_curricular_report(client, monkeypatch):
    http, create_user = client
    health = response_json(http.get("/"))
    assert all(health[f"module_3_{number}"] == "active" for number in range(1, 7))

    owner_headers = register_and_login(http, create_user)
    profile_url = f"{API}/profile/{STUDENT_ID}"
    response_json(http.put(profile_url, headers=owner_headers, json={"current_cycle": 8}))
    assert response_json(http.get(profile_url, headers=owner_headers))["current_cycle"] == 8

    draft = response_json(http.post(f"{API}/projects/", headers=owner_headers, json={
        "title": "Inventario académico E2E",
        "course_name": COURSE,
        "cycle": "8",
        "student_email": STUDENT_EMAIL,
        "teacher_email": TEACHER_EMAIL,
    }), 201)["project"]
    assert draft["status"] == "Borrador"
    project_id = draft["id"]
    project_url = f"{API}/projects/{project_id}"
    extraction = upload_and_extract(http, project_url, project_id, monkeypatch)
    code = review_project(http, project_url, project_id, extraction, owner_headers, monkeypatch)

    portfolio = f"{API}/portfolio/{STUDENT_EMAIL}"
    seal = f"{API}/reviews/{project_id}/seal"
    verifier = f"{API}/portfolio/verify/{code}"
    published, = response_json(http.get(portfolio))["validated_projects"]
    assert published["project_id"] == project_id
    assert published["official_seal"]["verification_code"] == code
    assert response_json(http.get(seal))["official_seal"]["verification_code"] == code
    assert response_json(http.get(verifier))["valid_seal"] is True

    filters = {"course_name": COURSE, "cycle": "8", "semester": "2026-2"}
    dashboard_url = f"{API}/analytics/dashboard"
    assert response_json(http.get(dashboard_url, params=filters))["public_portfolio_count"] == 1

    revoked = response_json(http.patch(
        f"{API}/portfolio/projects/{project_id}/privacy",
        headers=owner_headers,
        json={"consent_law_29733": False},
    ))
    assert revoked["is_publicly_visible"] is False
    assert response_json(http.get(portfolio))["validated_projects"] == []
    response_json(http.get(seal), 404)
    response_json(http.get(verifier), 404)

    dashboard = response_json(http.get(dashboard_url, params=filters))
    assert dashboard["data_source"] == "local_memory"
    assert dashboard["total_projects"] == dashboard["total_validated_projects"] == 1
    assert dashboard["validation_rate_percent"] == 100
    assert dashboard["public_portfolio_count"] == 0
    assert dashboard["avg_review_seconds"] == 240
    assert {item["technology"]: item["project_count"] for item in dashboard["top_technologies"]} == {
        "Python": 1, "SQLite": 1,
    }
    report = response_json(http.get(f"{API}/analytics/syllabus-report", params=filters))
    course, = report["courses"]
    assert report["total_validated_projects"] == course["total_validated_projects"] == 1
    assert (course["course_name"], course["cycles"], course["semesters"]) == (COURSE, ["8"], ["2026-2"])
    empty = response_json(http.get(dashboard_url, params={**filters, "cycle": "9"}))
    assert empty["total_validated_projects"] == 0
