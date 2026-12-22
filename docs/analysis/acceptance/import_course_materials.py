#!/usr/bin/env python3
"""Import demo course materials and verify the AI assistant against the running stack."""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import httpx

BASE = os.getenv("MATHHUB_API_URL", "http://127.0.0.1:8081").rstrip("/")
USER = os.environ["MATHHUB_ADMIN_USER"]
PASSWORD = os.environ["MATHHUB_ADMIN_PASSWORD"]
STUDENT = os.getenv("MATHHUB_STUDENT_USER", "student01")
STUDENT_PASSWORD = os.environ["MATHHUB_STUDENT_PASSWORD"]
OUT = Path(os.getenv("MATHHUB_ACCEPT_DIR", "docs/analysis/acceptance/latest"))
MATERIALS = Path(__file__).resolve().parent / "course-materials"


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    checks = []

    def check(name, ok, detail=""):
        checks.append({"name": name, "ok": bool(ok), "detail": str(detail)})
        print(("PASS " if ok else "FAIL ") + name + ((" | " + str(detail)) if detail else ""))

    def csrf(client):
        client.get("/api/v1/auth/csrf")
        return client.cookies.get("XSRF-TOKEN") or ""

    with httpx.Client(base_url=BASE, timeout=180, follow_redirects=True) as c:
        c.get("/api/v1/auth/csrf")
        login = c.post("/api/v1/auth/login", json={"username": USER, "password": PASSWORD}, headers={"X-XSRF-TOKEN": csrf(c)})
        check("admin login", login.status_code == 200, login.status_code)
        if login.status_code != 200:
            return 1
        # Ensure the demo student exists before attaching the course membership.
        users = c.get("/api/v1/admin/users?page=0&size=100")
        user_items = (users.json() or {}).get("items") or []
        student = next((item for item in user_items if item.get("username") == STUDENT), None)
        if not student:
            created = c.post("/api/v1/admin/users", json={"username": STUDENT, "displayName": "验收学生", "password": STUDENT_PASSWORD, "roles": ["student"]}, headers={"X-XSRF-TOKEN": csrf(c)})
            check("student create", created.status_code in (200, 201), created.status_code)
            users = c.get("/api/v1/admin/users?page=0&size=100")
            user_items = (users.json() or {}).get("items") or []
            student = next((item for item in user_items if item.get("username") == STUDENT), None)
        check("student available", student is not None, STUDENT)

        token = csrf(c)
        course = c.post("/api/v1/courses", json={"code": "MM-ACCEPT-2026", "title": "数学建模方法与实践（验收课程）", "description": "验收用课程：线性规划、论文写作与 SPSS 问卷分析资料。"}, headers={"X-XSRF-TOKEN": token})
        if course.status_code in (200, 201):
            course_doc = course.json()
        else:
            listing = c.get("/api/v1/courses?page=0&size=100&q=验收课程")
            items = (listing.json() or {}).get("items") or []
            course_doc = next((item for item in items if item.get("code") == "MM-ACCEPT-2026"), None)
            if not course_doc:
                check("course create", False, "status=" + str(course.status_code) + " body=" + course.text[:200])
                return 1
        course_id = course_doc["id"]
        check("course available", True, "id=" + str(course_id))

        resources = []
        existing = {}
        listed = c.get(f"/api/v1/courses/{course_id}/resources?page=0&size=100")
        if listed.status_code == 200:
            payload = listed.json()
            for item in (payload.get("items") if isinstance(payload, dict) else payload) or []:
                if item.get("status") == "published":
                    existing[item.get("title")] = item
        for path in sorted(MATERIALS.glob("*.*")):
            if path.stem in existing:
                resources.append({"file": path.name, "id": existing[path.stem]["id"], "status": "published", "reused": True})
                check("reuse " + path.name, True, "id=" + str(existing[path.stem]["id"]))
                continue
            token = csrf(c)
            with path.open("rb") as handle:
                uploaded = c.post(f"/api/v1/courses/{course_id}/resources", data={"title": path.stem, "visibility": "course"}, files={"file": (path.name, handle, "application/octet-stream")}, headers={"X-XSRF-TOKEN": token})
            check("upload " + path.name, uploaded.status_code == 200, uploaded.status_code)
            if uploaded.status_code != 200:
                continue
            resource = uploaded.json()
            token = csrf(c)
            published = c.post(f"/api/v1/resources/{resource["id"]}/publish", headers={"X-XSRF-TOKEN": token})
            check("publish " + path.name, published.status_code == 200 and published.json().get("status") == "published", published.status_code)
            resources.append({"file": path.name, "id": resource["id"], "status": published.json().get("status") if published.status_code == 200 else None})

        # Add the demo student to the course so the course is visible in the student workspace.
        if student:
            token = csrf(c)
            member = c.post(f"/api/v1/courses/{course_id}/members", json={"userId": student["id"], "memberRole": "student"}, headers={"X-XSRF-TOKEN": token})
            check("student course member", member.status_code in (200, 201, 409), member.status_code)

        session = c.post("/api/v1/chat/sessions", json={"title": "课程资料与 AI 验收"}, headers={"X-XSRF-TOKEN": csrf(c)})
        check("chat session", session.status_code == 200, session.status_code)
        session_id = session.json()["id"] if session.status_code == 200 else None
        questions = [
            ("线性规划建模的一般步骤是什么？", ["决策变量", "目标函数", "约束"]),
            ("数学建模论文摘要应该包含哪些内容？", ["摘要", "问题", "方法", "结果"]),
            ("SPSS 问卷数据分析中，信度和效度如何检验？", ["Cronbach", "KMO", "Bartlett", "信度", "效度"]),
        ]
        answers = []
        for question, keywords in questions:
            answer = None
            for attempt in range(6):
                token = csrf(c)
                response = c.post(f"/api/v1/chat/sessions/{session_id}/messages", json={"content": question}, headers={"X-XSRF-TOKEN": token})
                if response.status_code == 200:
                    answer = response.json()
                    if not answer.get("refused") and answer.get("citations"):
                        break
                time.sleep(3)
            if answer is None:
                check("AI answer: " + question, False, "no answer")
                continue
            text = answer.get("answer") or ""
            citations = answer.get("citations") or []
            hit_keywords = [word for word in keywords if word.lower() in text.lower()]
            check("AI answer: " + question, (not answer.get("refused")) and len(citations) > 0 and len(hit_keywords) >= 2, "citations=" + str(len(citations)) + " keywords=" + str(hit_keywords) + " len=" + str(len(text)))
            answers.append({"question": question, "answer": text, "citations": citations, "refused": answer.get("refused")})

    result = {"timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"), "courseId": course_id, "resources": resources, "answers": answers, "checks": checks, "passed": all(item["ok"] for item in checks)}
    (OUT / "course-import.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print("SUMMARY " + ("PASS" if result["passed"] else "FAIL") + " checks=" + str(len(checks)))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
