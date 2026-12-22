#!/usr/bin/env python3
"""Phase 12 acceptance harness: API + validation checks against a running stack.

Requires env: MATHHUB_ADMIN_USER, MATHHUB_ADMIN_PASSWORD.
Optional: MATHHUB_STUDENT_USER/PASSWORD, MATHHUB_API_URL, MATHHUB_ACCEPT_DIR,
          MATHHUB_SAMPLE_CSV, AI model expectation.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from pathlib import Path

import httpx
from docx import Document


def main() -> int:
    api = os.getenv("MATHHUB_API_URL", "http://127.0.0.1:8080").rstrip("/")
    web = os.getenv("MATHHUB_WEB_URL", "http://127.0.0.1:5173").rstrip("/")
    user = os.environ["MATHHUB_ADMIN_USER"]
    password = os.environ["MATHHUB_ADMIN_PASSWORD"]
    student_user = os.getenv("MATHHUB_STUDENT_USER", "")
    student_password = os.getenv("MATHHUB_STUDENT_PASSWORD", "")
    out = Path(os.getenv("MATHHUB_ACCEPT_DIR", "docs/analysis/acceptance/latest"))
    out.mkdir(parents=True, exist_ok=True)
    sample = Path(os.getenv("MATHHUB_SAMPLE_CSV", "prototype/ai-analysis-poc/data/sample_questionnaire.csv"))
    checks = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        checks.append({"name": name, "ok": bool(ok), "detail": detail})
        print(("PASS " if ok else "FAIL ") + name + ((" | " + detail) if detail else ""))

    def csrf(client: httpx.Client) -> str:
        client.get("/api/v1/auth/csrf")
        return client.cookies.get("XSRF-TOKEN") or ""

    with httpx.Client(base_url=api, timeout=300, follow_redirects=True) as admin:
        health = admin.get("/api/v1/health")
        check("backend health", health.status_code == 200, str(health.status_code))
        token = csrf(admin)
        login = admin.post("/api/v1/auth/login", json={"username": user, "password": password}, headers={"X-XSRF-TOKEN": token})
        check("admin login", login.status_code == 200, str(login.status_code))
        if login.status_code != 200:
            (out / "api-result.json").write_text(json.dumps(checks, ensure_ascii=False, indent=2), encoding="utf-8")
            return 1
        token = csrf(admin)
        title = "验收-" + time.strftime("%Y%m%d-%H%M%S")
        with sample.open("rb") as handle:
            upload = admin.post("/api/v1/analysis/datasets", files={"file": (sample.name, handle, "text/csv")}, data={"title": title}, headers={"X-XSRF-TOKEN": token})
        check("dataset upload", upload.status_code == 200, str(upload.status_code))
        if upload.status_code != 200:
            (out / "api-result.json").write_text(json.dumps(checks, ensure_ascii=False, indent=2), encoding="utf-8")
            return 1
        dataset = upload.json()
        dataset_id = dataset.get("id")
        check("dataset ready", dataset.get("status") == "ready", str(dataset.get("status")))
        check("dataset 176 rows", dataset.get("rowCount") == 176, str(dataset.get("rowCount")))
        check("dataset 21 columns", dataset.get("columnCount") == 21, str(dataset.get("columnCount")))
        check("dataset sha256", (dataset.get("sha256") or "").startswith("2fc26ee1"), str(dataset.get("sha256"))[:16])
        token = csrf(admin)
        goal = "比较不同性别与专业的学习动机和成绩差异，并分析学习动机与成绩的关系"
        started = time.time()
        run = admin.post(f"/api/v1/analysis/datasets/{dataset_id}/runs", json={"mode": "auto", "goal": goal, "options": {"alpha": 0.05, "includeInterpretation": True}}, headers={"X-XSRF-TOKEN": token})
        elapsed = time.time() - started
        check("analysis run 200", run.status_code == 200, str(run.status_code))
        run_doc = run.json() if run.status_code == 200 else {}
        result = run_doc.get("result") or {}
        tables = sum(len(item.get("tables") or []) for item in result.get("results") or [])
        interpretation = run_doc.get("interpretation") or ""
        check("run succeeded", run_doc.get("status") == "succeeded", str(run_doc.get("status")))
        check("run has interpretation", len(interpretation) >= 50, str(len(interpretation)) + " chars")
        check("run model qwen2.5:7b", run_doc.get("modelName") == "qwen2.5:7b", str(run_doc.get("modelName")))
        check("run tables >= 6", tables >= 6, str(tables))
        check("run duration recorded", isinstance(run_doc.get("durationMs"), int), str(run_doc.get("durationMs")) + " ms")
        run_id = run_doc.get("id")
        check("run under 180s", elapsed < 180, str(round(elapsed, 1)) + " s")
        history = admin.get(f"/api/v1/analysis/datasets/{dataset_id}/runs?page=0&size=20")
        history_doc = history.json() if history.status_code == 200 else {}
        check("history contains run", any(item.get("id") == run_id for item in history_doc.get("items") or []), "total=" + str(history_doc.get("total")))
        report = admin.get(f"/api/v1/analysis/runs/{run_id}/report?format=docx")
        report_path = out / "e2e-report.docx"
        report_path.write_bytes(report.content)
        doc = Document(str(report_path))
        text = "\n".join(paragraph.text for paragraph in doc.paragraphs)
        check("report 200 docx", report.status_code == 200 and len(report.content) > 10000, str(len(report.content)) + " B")
        check("report has tables", len(doc.tables) >= 10, str(len(doc.tables)))
        check("report has AI section", "AI 解读" in text, "found" if "AI 解读" in text else "missing")
        methods = admin.get("/api/v1/analysis/methods")
        check("methods catalog", methods.status_code == 200 and len((methods.json() or {}).get("methods") or []) >= 10, str(len((methods.json() or {}).get("methods") or [])))
        missing_csrf = admin.post("/api/v1/analysis/datasets", data={"title": "csrf-missing"})
        check("csrf missing 403", missing_csrf.status_code == 403, str(missing_csrf.status_code))
        bad_type = admin.post("/api/v1/analysis/datasets", files={"file": ("bad.txt", b"x", "text/plain")}, data={"title": "bad"}, headers={"X-XSRF-TOKEN": csrf(admin)})
        check("invalid file type 415", bad_type.status_code == 415, str(bad_type.status_code))

    anonymous = httpx.Client(base_url=api, timeout=30)
    check("anonymous 401", anonymous.get("/api/v1/analysis/datasets").status_code == 401)
    if student_user and student_password:
        with httpx.Client(base_url=api, timeout=60, follow_redirects=True) as student:
            token = csrf(student)
            login = student.post("/api/v1/auth/login", json={"username": student_user, "password": student_password}, headers={"X-XSRF-TOKEN": token})
            check("student login", login.status_code == 200, str(login.status_code))
            for label, path in (("dataset", f"/api/v1/analysis/datasets/{dataset_id}"), ("run", f"/api/v1/analysis/runs/{run_id}"), ("report", f"/api/v1/analysis/runs/{run_id}/report?format=docx"), ("download", f"/api/v1/analysis/datasets/{dataset_id}/download")):
                status = student.get(path).status_code
                check("student denied " + label, status == 404, str(status))

    result = {"timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"), "api": api, "web": web, "checks": checks, "passed": all(item["ok"] for item in checks)}
    (out / "api-result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print("SUMMARY " + ("PASS" if result["passed"] else "FAIL") + " checks=" + str(len(checks)))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
