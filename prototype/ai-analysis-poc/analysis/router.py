"""FastAPI 适配层：把确定性分析引擎包装成内部 HTTP 接口。

并入 ai-service/app/main.py 的最小改法见 README（约 10 行）。

接口
----
POST /internal/analysis/profile   multipart: file + options(JSON 字符串)
POST /internal/analysis/run       multipart: file + options(JSON 字符串)
GET  /internal/analysis/methods   可用分析方法清单

所有接口要求请求头 X-MathHub-Internal-Key 与环境变量 AI_INTERNAL_KEY 一致；
router 已自带路由级鉴权，也可在 include_router 时再叠加 ai-service 的
require_service_key（双重校验幂等）。

重要：模块顶层只允许 import 标准库 / FastAPI；
numpy / pandas / engine / profiling / report 等数值依赖全部延迟到首次请求，
以保证 ai-service 的 parser-only 测试（requirements-parser.txt 不含数值依赖）
在 from app.main import app 时不会被破坏。
"""
from __future__ import annotations

import hmac
import json
import os
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, UploadFile

MAX_FILE_BYTES = int(os.getenv("AI_ANALYSIS_MAX_BYTES", str(20 * 1024 * 1024)))
DOCX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def require_internal_key(
    x_mathhub_internal_key: Optional[str] = Header(default=None, alias="X-MathHub-Internal-Key"),
) -> None:
    """复用 ai-service 的简单内部鉴权：环境变量 AI_INTERNAL_KEY 与请求头常量时间比较。"""
    expected = os.getenv("AI_INTERNAL_KEY", "")
    if not expected or not x_mathhub_internal_key or not hmac.compare_digest(expected, x_mathhub_internal_key):
        raise HTTPException(status_code=401, detail="Unauthorized internal request")


router = APIRouter(
    prefix="/internal/analysis",
    tags=["analysis"],
    dependencies=[Depends(require_internal_key)],
)


def _parse_options(raw: Optional[str]) -> Dict[str, Any]:
    if not raw:
        return {}
    try:
        options = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=422, detail=f"options 不是合法 JSON：{exc}") from exc
    if not isinstance(options, dict):
        raise HTTPException(status_code=422, detail="options 顶层必须是 JSON 对象")
    return options


async def _read_upload(file: UploadFile) -> bytes:
    data = await file.read(MAX_FILE_BYTES + 1)
    if len(data) > MAX_FILE_BYTES:
        raise HTTPException(status_code=413, detail="上传文件超过 AI_ANALYSIS_MAX_BYTES 限制")
    if not data:
        raise HTTPException(status_code=422, detail="上传文件为空")
    return data


def _load(file: UploadFile, data: bytes, options: Dict[str, Any]):
    # 延迟 import：避免仅 import router 时拉起 numpy/pandas
    from .data_loader import DataLoadError, load_bytes

    missing_tokens = options.get("missing_values")
    try:
        return load_bytes(
            data,
            file.filename or "upload.csv",
            sheet=options.get("sheet"),
            missing_tokens=missing_tokens,
        )
    except DataLoadError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/methods")
def list_methods() -> Dict[str, Any]:
    from .engine import SCHEMA_VERSION
    from .stat_methods import METHOD_DESCRIPTIONS, METHOD_LABELS

    return {
        "schema_version": SCHEMA_VERSION,
        "methods": [
            {"method": method, "label": METHOD_LABELS[method], "description": METHOD_DESCRIPTIONS[method]}
            for method in METHOD_LABELS
        ],
    }


@router.post("/profile")
async def profile_endpoint(
    file: UploadFile = File(...),
    options: Optional[str] = Form(default=None),
) -> Dict[str, Any]:
    """只做数据读取与变量概况，不执行统计检验。"""
    from .engine import SCHEMA_VERSION
    from .profiling import build_profile

    options_dict = _parse_options(options)
    data = await _read_upload(file)
    loaded = _load(file, data, options_dict)
    try:
        profile = build_profile(loaded.frame, options_dict)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        "status": "ok",
        "schema_version": SCHEMA_VERSION,
        "source": loaded.source,
        "warnings": list(loaded.warnings) + list(profile.get("warnings") or []),
        "dataset": profile,
    }


@router.post("/run")
async def run_endpoint(
    file: UploadFile = File(...),
    options: Optional[str] = Form(default=None),
) -> Dict[str, Any]:
    """执行完整分析；设置 options.render_docx=true 时可同时返回 Word 报告。"""
    options_dict = _parse_options(options)
    data = await _read_upload(file)
    loaded = _load(file, data, options_dict)
    try:
        from .engine import run_analysis
        from .report import build_report_base64

        document = run_analysis(
            loaded.frame,
            options_dict,
            source={**loaded.source, "warnings": loaded.warnings},
        )
        response: Dict[str, Any] = {"status": "ok", "result": document}
        if options_dict.get("render_docx"):
            encoded = build_report_base64(document)
            response["report"] = {
                "filename": f"{Path(file.filename or 'analysis').stem}-report.docx",
                "media_type": DOCX_MEDIA_TYPE,
                "encoding": "base64",
                "content_base64": encoded,
            }
        return response
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001 - 统一转换为 422，避免泄露堆栈
        raise HTTPException(status_code=422, detail=f"分析失败：{exc}") from exc
