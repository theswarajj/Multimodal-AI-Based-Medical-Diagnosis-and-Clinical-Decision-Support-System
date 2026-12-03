import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient
from backend.main import app
from backend.config import ADMIN_EMAIL, ADMIN_PASSWORD

client = TestClient(app)


def _get_admin_headers():
    res = client.post(
        "/api/auth/admin/login",
        json={
            "email": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD,
        },
    )
    assert res.status_code == 200, res.text
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _get_doctor_headers():
    res = client.post(
        "/api/auth/doctor/login",
        json={
            "reg_number": "MC-2015-88412",
            "password": "DoctorSecure#1",
        },
    )
    assert res.status_code == 200, res.text
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_admin_llm_rbac():
    unauth = client.get("/api/admin/llm/status")
    assert unauth.status_code == 401

    doc_headers = _get_doctor_headers()
    doc_res = client.get("/api/admin/llm/status", headers=doc_headers)
    assert doc_res.status_code == 403

    doc_post = client.post(
        "/api/admin/llm/test",
        json={"prompt": "test"},
        headers=doc_headers,
    )
    assert doc_post.status_code == 403
    print("✓ Admin LLM endpoints enforce strict RBAC (401/403)")


def test_admin_llm_status_and_validation():
    admin_headers = _get_admin_headers()
    status_res = client.get("/api/admin/llm/status", headers=admin_headers)
    assert status_res.status_code == 200, status_res.text
    data = status_res.json()
    assert data["configured_model"] == "medgemma-text"
    assert "defaults" in data and "gpu" in data and "recent_tests" in data

    empty_res = client.post(
        "/api/admin/llm/test",
        json={"prompt": "   "},
        headers=admin_headers,
    )
    assert empty_res.status_code == 400
    print("✓ Admin LLM status payload & empty-prompt validation OK")


def test_admin_llm_test_and_stream_with_mock_ollama():
    admin_headers = _get_admin_headers()

    fake_non_stream = {
        "message": {"content": "Findings: Test verified.\nDisclaimer: Clinician review required."},
        "eval_count": 12,
        "prompt_eval_count": 18,
        "eval_duration": 250_000_000,
        "done_reason": "stop",
    }

    fake_stream_chunks = [
        {"message": {"content": "Findings: "}, "done": False},
        {"message": {"content": "System healthy."}, "done": False},
        {
            "message": {"content": ""},
            "done": True,
            "eval_count": 6,
            "prompt_eval_count": 10,
            "eval_duration": 100_000_000,
            "done_reason": "stop",
        },
    ]

    def fake_chat(*args, **kwargs):
        if kwargs.get("stream"):
            return iter(fake_stream_chunks)
        return fake_non_stream

    with patch("ollama.chat", side_effect=fake_chat):
        res = client.post(
            "/api/admin/llm/test",
            json={
                "model": "medgemma-text",
                "prompt": "Verify readiness",
                "temperature": 0.2,
                "num_ctx": 4096,
                "max_tokens": 256,
                "preset_id": "unit_test",
            },
            headers=admin_headers,
        )
        assert res.status_code == 200, res.text
        payload = res.json()
        assert payload["status"] == "success"
        assert "Findings:" in payload["response"]
        assert payload["eval_count"] == 12
        assert payload["tokens_per_sec"] > 0

        stream_res = client.post(
            "/api/admin/llm/test-stream",
            json={
                "model": "medgemma-text",
                "prompt": "Stream readiness test",
                "temperature": 0.2,
                "num_ctx": 4096,
                "max_tokens": 128,
                "preset_id": "unit_stream",
            },
            headers=admin_headers,
        )
        assert stream_res.status_code == 200, stream_res.text
        body = stream_res.text
        assert "event: start" in body
        assert "event: token" in body
        assert "event: done" in body
        assert "System healthy." in body

    status_after = client.get("/api/admin/llm/status", headers=admin_headers).json()
    assert len(status_after["recent_tests"]) >= 2

    chain_res = client.get("/api/admin/security/verify-chain", headers=admin_headers)
    assert chain_res.status_code == 200
    assert chain_res.json()["is_intact"] is True
    print("✓ Admin LLM test, SSE streaming, history, and SHA-256 audit chain OK")


if __name__ == "__main__":
    test_admin_llm_rbac()
    test_admin_llm_status_and_validation()
    test_admin_llm_test_and_stream_with_mock_ollama()
    print("\nALL ADMIN LLM DIAGNOSTIC TESTS PASSED!")
