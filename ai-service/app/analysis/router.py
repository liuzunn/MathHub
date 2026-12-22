"""FastAPI 适配层：把确定性分析引擎包装成 ai-service 内部 HTTP 接口。

端点（均需 X-MathHub-Internal-Key，与 ai-service 既有内部接口一致）::

    POST /internal/analysis/profile   multipart: file + options(JSON 字符串)
    POST /internal/analysis/run       multipart: file + options(JSON 字符串)
    POST /internal/analysis/report    JSON: {"document": <POC result 文档>} -> docx bytes
    GET  /internal/analysis/methods   可用分析方法清单

惰性 import 约束（必须保持）
--------------------------
模块顶层只 import 标准库、FastAPI 与 app.internal_auth（后者同样只依赖
标准库与 FastAPI）。numpy / pandas / engine / profiling / report / stat_methods /
data_loader 全部延迟到 handler 首次请求时 import，保证 parser-only 环境
（只装 requirements-parser.txt）下 import app.main 不会拉起数值依赖。

options 兼容
------------
options 既接受 POC 原生选项（analyses、variable_types、roles、scales、sheet、
missing_values、level_orders、report 等），也接受批 A 运行请求
（docs/analysis/02 §5.1、06 §1.2）的字段别名。Spring 的 specJson 形如
{mode, goal, variables, typeOverrides, options:{...}}，其中嵌套 options 会
先展开到顶层，再应用下列映射：

* plan -> options.analyses（数组，或含 items/analyses 的对象）；
* typeOverrides -> 合并进 options.variable_types；
* variables -> 角色映射：items 生成量表（scales）；group + dv 生成独立样本
  t 检验（二分）或单因素 ANOVA（3–10 类）；dependent + predictors 生成
  一元/多元 OLS；
* mode：auto / explicit；explicit 且无法得到分析计划时返回 422；
* goal：作为 options.report.title 的缺省值（不覆盖显式标题）；
* alpha / includeInterpretation：原样记录在 result.meta.options。
  本批统计结论仍使用 POC 固定 0.05 显著性口径与确定性模板结论，不改变
  result 文档 schema（LLM 解读在后续批次接入）。

响应契约（docs/analysis/06 §1.2）
--------------------------------
* /profile 返回 POC profile 响应 {status, schema_version, source, warnings, dataset}；
* /run 返回 POC result 文档（与 prototype 的 out/sample-result.json 同 schema），
  并在统计完成后**追加**批 B 顶层字段 interpretation / interpretation_error / model
  （additive，既有 POC 字段不变；AI_ANALYSIS_INTERPRET=0 时三者恒为 null，
  LLM 不可用/数字回查失败也只降级这三个字段，HTTP 仍为 200）；
* /report 返回 application/vnd.openxmlformats-officedocument.wordprocessingml.document 字节。
"""
from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response

from ..internal_auth import require_service_key

DEFAULT_MAX_BYTES = 20 * 1024 * 1024
DOCX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
DOCX_FILENAME = "analysis-report.docx"

router = APIRouter(
    prefix="/internal/analysis",
    tags=["analysis"],
    dependencies=[Depends(require_service_key)],
)


# ---------------------------------------------------------------------------
# 请求解析与 options 兼容
# ---------------------------------------------------------------------------
def _max_upload_bytes() -> int:
    """上传大小上限；每次请求读取 AI_ANALYSIS_MAX_BYTES，非法值回退 20MB。"""
    raw = os.getenv("AI_ANALYSIS_MAX_BYTES", "")
    try:
        limit = int(raw) if str(raw).strip() else DEFAULT_MAX_BYTES
    except (TypeError, ValueError):
        limit = DEFAULT_MAX_BYTES
    return max(limit, 1)


def _parse_options(raw: Optional[str]) -> Dict[str, Any]:
    if not raw or not raw.strip():
        return {}
    try:
        options = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=422, detail=f"options 不是合法 JSON：{exc}") from exc
    if not isinstance(options, dict):
        raise HTTPException(status_code=422, detail="options 顶层必须是 JSON 对象")
    return options


def _normalize_options(options: Dict[str, Any]) -> Dict[str, Any]:
    """把运行请求字段别名映射为 POC 原生 options（静态部分，不需要数据）。"""
    normalized = dict(options or {})

    # Spring specJson 把浏览器 options 嵌套在 "options" 下，先展开到顶层；
    # 顶层 mode/goal/variables/typeOverrides 优先级更高。
    nested = normalized.pop("options", None)
    if nested is not None:
        if not isinstance(nested, dict):
            raise HTTPException(status_code=422, detail="options.options 必须是 JSON 对象")
        merged = dict(nested)
        merged.update(normalized)
        normalized = merged

    overrides = normalized.pop("typeOverrides", None)
    if overrides is not None:
        if not isinstance(overrides, dict):
            raise HTTPException(status_code=422, detail="options.typeOverrides 必须是对象（列名 -> 类型）")
        declared = dict(normalized.get("variable_types") or {})
        declared.update({str(name): str(value) for name, value in overrides.items()})
        normalized["variable_types"] = declared

    plan = normalized.pop("plan", None)
    if plan is not None:
        if isinstance(plan, dict):
            candidate = plan.get("analyses")
            if candidate is None:
                candidate = plan.get("items")
            plan = candidate or []
        if not isinstance(plan, list):
            raise HTTPException(status_code=422, detail="options.plan 必须是分析数组，或含 items/analyses 的对象")
        if plan:
            normalized.setdefault("analyses", plan)

    mode = normalized.get("mode")
    if mode is not None and str(mode) not in {"auto", "explicit"}:
        raise HTTPException(status_code=422, detail="options.mode 只能是 auto 或 explicit")

    goal = normalized.get("goal")
    if goal:
        report = dict(normalized.get("report") or {})
        report.setdefault("title", str(goal))
        normalized["report"] = report
    return normalized


def _apply_variables(loaded, options: Dict[str, Any], *, allow_analyses: bool) -> None:
    """消费 options.variables 角色映射；数据已加载（pandas 已惰性 import）。"""
    variables = options.pop("variables", None)
    if variables is None:
        return
    if not isinstance(variables, dict):
        raise HTTPException(status_code=422, detail="options.variables 必须是对象（角色 -> 变量）")

    items = variables.get("items")
    if items:
        if not isinstance(items, (list, tuple)) or not items:
            raise HTTPException(status_code=422, detail="options.variables.items 必须是非空数组")
        scales = list(options.get("scales") or [])
        scales.append({"name": "用户指定量表", "items": [str(item) for item in items]})
        options["scales"] = scales

    if not allow_analyses:
        return

    frame = loaded.frame
    analyses: List[Dict[str, Any]] = list(options.get("analyses") or [])
    group = variables.get("group")
    outcome = variables.get("dv")
    if group and outcome and not analyses:
        analyses.append(_group_analysis(frame, str(group), str(outcome)))

    dependent = variables.get("dependent")
    predictors = variables.get("predictors")
    if dependent and predictors and not analyses:
        if isinstance(predictors, str):
            predictors = [predictors]
        if not isinstance(predictors, (list, tuple)) or not predictors:
            raise HTTPException(status_code=422, detail="options.variables.predictors 必须是非空数组")
        predictors = [str(item) for item in predictors]
        for column in [str(dependent)] + predictors:
            _require_column(frame, column)
        analyses.append(
            {
                "method": "ols_simple" if len(predictors) == 1 else "ols_multiple",
                "dependent": str(dependent),
                "predictors": predictors,
            }
        )

    if analyses:
        options["analyses"] = analyses


def _require_column(frame, column: str) -> None:
    if column not in frame.columns:
        raise HTTPException(status_code=422, detail=f"数据中不存在变量：{column!r}")


def _group_analysis(frame, group: str, outcome: str) -> Dict[str, Any]:
    _require_column(frame, group)
    _require_column(frame, outcome)
    levels = int(frame[group].dropna().nunique())
    if levels == 2:
        return {"method": "independent_t_test", "group": group, "outcome": outcome}
    if 3 <= levels <= 10:
        return {"method": "one_way_anova", "factor": group, "outcome": outcome}
    raise HTTPException(
        status_code=422,
        detail=f"分组变量 {group!r} 的类别数为 {levels}，无法选择独立样本 t 检验或单因素 ANOVA",
    )


async def _read_upload(file: UploadFile) -> bytes:
    limit = _max_upload_bytes()
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(status_code=413, detail="上传文件超过 AI_ANALYSIS_MAX_BYTES 限制")
    if not data:
        raise HTTPException(status_code=422, detail="上传文件为空")
    return data


def _load(file: UploadFile, data: bytes, options: Dict[str, Any]):
    # 延迟 import：避免仅 import router 时拉起 numpy/pandas
    from .data_loader import DataLoadError, load_bytes

    try:
        return load_bytes(
            data,
            file.filename or "upload.csv",
            sheet=options.get("sheet"),
            missing_tokens=options.get("missing_values"),
        )
    except DataLoadError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


# ---------------------------------------------------------------------------
# 端点
# ---------------------------------------------------------------------------
@router.get("/methods")
def list_methods() -> Dict[str, Any]:
    """可用分析方法清单（method/label/description），便于 Spring/前端渲染。"""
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

    options_dict = _normalize_options(_parse_options(options))
    data = await _read_upload(file)
    loaded = _load(file, data, options_dict)
    _apply_variables(loaded, options_dict, allow_analyses=False)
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
    """执行完整分析，直接返回 POC result 文档（schema 同 out/sample-result.json）。"""
    options_dict = _normalize_options(_parse_options(options))
    data = await _read_upload(file)
    loaded = _load(file, data, options_dict)
    _apply_variables(loaded, options_dict, allow_analyses=True)
    if str(options_dict.get("mode") or "") == "explicit" and not options_dict.get("analyses"):
        raise HTTPException(
            status_code=422,
            detail="mode=explicit 需要提供 plan/analyses 或可通过 variables 角色映射得到的分析",
        )
    try:
        from .engine import run_analysis

        document = run_analysis(
            loaded.frame,
            options_dict,
            source={**loaded.source, "warnings": loaded.warnings},
        )
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001 - 统一转换为 422，避免泄露堆栈
        raise HTTPException(status_code=422, detail=f"分析失败：{exc}") from exc

    # 批 B §1.1：统计完成后追加 AI 解读；解读失败/关闭只降级这三个顶层字段，
    # 绝不影响统计结果与 HTTP 200。narrative 自身也会吞掉异常，这里再保一层。
    try:
        from .narrative import append_interpretation

        return append_interpretation(document)
    except Exception:  # noqa: BLE001 - 防御：AI 解读绝不能破坏 /run 响应
        document["interpretation"] = None
        document["interpretation_error"] = "interpretation_failed"
        document["model"] = None
        return document


@router.post("/report")
def report_endpoint(payload: Dict[str, Any] = Body(...)) -> Response:
    """把 POC result 文档渲染为 Word 报告字节（三线表、表题表注、附录）。"""
    from .report import build_report_bytes

    document = payload.get("document") if isinstance(payload, dict) else None
    if not isinstance(document, dict) or not document:
        raise HTTPException(status_code=422, detail="document 必须是 POC result 文档对象")
    try:
        content = build_report_bytes(document)
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001 - 报告生成失败统一 422
        raise HTTPException(status_code=422, detail=f"报告生成失败：{exc}") from exc
    return Response(
        content=content,
        media_type=DOCX_MEDIA_TYPE,
        headers={"Content-Disposition": f'attachment; filename="{DOCX_FILENAME}"'},
    )
