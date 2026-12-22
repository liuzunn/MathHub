"""MathHub AI 智能数据分析包（确定性统计计算，移植自 POC）。

典型用法（惰性重导出；数值依赖在首次访问时才加载）：
    from app.analysis import load_path, run_analysis
    data = load_path("tests/data/sample_questionnaire.csv")
    document = run_analysis(data.frame, options, source=data.source)

注意：本文件顶层不得 import numpy/pandas 或 engine/profiling/report，
否则 ai-service 的 parser-only 环境（requirements-parser.txt）在
import app.main 时会因为缺少数值依赖而失败。重导出通过 PEP 562
的模块 __getattr__ 惰性完成。
"""
__version__ = "0.1.0"

__all__ = ["__version__", "DataLoadError", "load_bytes", "load_path", "run_analysis", "build_profile"]


def __getattr__(name: str):
    if name in {"DataLoadError", "load_bytes", "load_path"}:
        from . import data_loader
        return getattr(data_loader, name)
    if name == "run_analysis":
        from .engine import run_analysis
        return run_analysis
    if name == "build_profile":
        from .profiling import build_profile
        return build_profile
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
