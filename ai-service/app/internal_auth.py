"""内部服务鉴权：校验 X-MathHub-Internal-Key 与环境变量 AI_INTERNAL_KEY。

从 app/main.py 抽出（批 A / Phase 12），供既有 parse/index/retrieve/generate
路由与新增的 analysis 路由共用，保持单一实现与常量时间比较。

依赖方向固定：app.main 与 app.analysis.* 都单向 import 本模块；
本模块只依赖标准库与 FastAPI，analysis 包禁止反向 import app.main。
"""
from __future__ import annotations

import hmac
import os
from typing import Optional

from fastapi import Header, HTTPException
from typing_extensions import Annotated


def require_service_key(
    value: Annotated[Optional[str], Header(alias="X-MathHub-Internal-Key")] = None,
) -> None:
    """校验内部服务密钥；未配置密钥、缺失请求头或不匹配均返回 401。"""
    expected = os.getenv("AI_INTERNAL_KEY", "")
    if not expected or not value or not hmac.compare_digest(expected, value):
        raise HTTPException(status_code=401, detail="Unauthorized internal request")
