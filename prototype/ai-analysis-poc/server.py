"""独立演示服务（可选）：

    python server.py
    # 或 uvicorn server:app --host 127.0.0.1 --port 8011

演示前请设置内部密钥环境变量，例如 PowerShell：
    $env:AI_INTERNAL_KEY="demo-internal-key"
"""
from __future__ import annotations

import os

from fastapi import FastAPI

from analysis.router import router as analysis_router

app = FastAPI(title="MathHub AI 智能数据分析 POC", version="0.1.0")
app.include_router(analysis_router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "mathhub-ai-analysis-poc"}


@app.get("/")
def index() -> dict[str, str]:
    return {
        "service": "mathhub-ai-analysis-poc",
        "profile": "POST /internal/analysis/profile",
        "run": "POST /internal/analysis/run",
        "methods": "GET /internal/analysis/methods",
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=os.getenv("ANALYSIS_HOST", "127.0.0.1"),
                port=int(os.getenv("ANALYSIS_PORT", "8011")))
