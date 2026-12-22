#!/usr/bin/env python3
"""Verify SPSS tool entry and recent competition items on the running stack."""
from __future__ import annotations

import json, os, sys, time
from pathlib import Path
import httpx

BASE = os.getenv("MATHHUB_API_URL", "http://127.0.0.1:8081").rstrip("/")
OUT = Path(os.getenv("MATHHUB_ACCEPT_DIR", "docs/analysis/acceptance/latest"))
OUT.mkdir(parents=True, exist_ok=True)
checks = []

def check(name, ok, detail=""):
    checks.append({"name": name, "ok": bool(ok), "detail": str(detail)})
    print(("PASS " if ok else "FAIL ") + name + ((" | " + str(detail)) if detail else ""))

with httpx.Client(base_url=BASE, timeout=60) as c:
    tools = c.get("/api/v1/tools")
    tool_items = tools.json() if tools.status_code == 200 else []
    spss = next((item for item in tool_items if item.get("slug") == "spss"), None)
    check("tools endpoint", tools.status_code == 200, str(tools.status_code))
    check("SPSS tool present", bool(spss), json.dumps(spss, ensure_ascii=False)[:220] if spss else "missing")
    detail = c.get("/api/v1/tools/spss")
    check("SPSS tool detail", detail.status_code == 200 and (detail.json() or {}).get("name", "").find("SPSS") >= 0, str(detail.status_code))

    competitions = c.get("/api/v1/competitions")
    competition_items = competitions.json() if competitions.status_code == 200 else []
    check("competitions endpoint", competitions.status_code == 200 and len(competition_items) >= 10, str(len(competition_items)))
    expected = {2024, 2025, 2026}
    years_by_slug = {}
    for competition in competition_items:
        slug = competition["slug"]
        response = c.get(f"/api/v1/competitions/{slug}/items", params={"page": 0, "size": 100})
        payload = response.json() if response.status_code == 200 else {}
        items = payload.get("items") if isinstance(payload, dict) else payload
        years = {item.get("year") for item in items or []}
        years_by_slug[slug] = sorted(year for year in years if year)
        check("recent years " + slug, response.status_code == 200 and expected.issubset(years), "years=" + str(sorted(years)))

result = {"timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"), "tools": tool_items, "years": years_by_slug, "checks": checks, "passed": all(item["ok"] for item in checks)}
(OUT / "catalog-result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
print("SUMMARY " + ("PASS" if result["passed"] else "FAIL") + " checks=" + str(len(checks)))
sys.exit(0 if result["passed"] else 1)
