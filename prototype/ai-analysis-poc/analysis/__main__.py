"""命令行入口：

    python -m analysis demo
    python -m analysis run --input data/sample_questionnaire.csv \
        --out out/report.docx --json out/result.json [--sheet 工作表] [--options options.json]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .data_loader import DataLoadError, load_path
from .demo import demo_options
from .engine import run_analysis, summarize_for_console
from .report import build_report

PROTOTYPE_ROOT = Path(__file__).resolve().parents[1]


def _write_outputs(document: dict, json_path: Path | None, docx_path: Path | None) -> None:
    if json_path is not None:
        json_path.parent.mkdir(parents=True, exist_ok=True)
        json_path.write_text(json.dumps(document, ensure_ascii=False, indent=2), encoding="utf-8")
    if docx_path is not None:
        build_report(document, docx_path)


def _read_options(path: str | None) -> dict:
    if not path:
        return {}
    raw = Path(path).read_text(encoding="utf-8-sig")
    options = json.loads(raw)
    if not isinstance(options, dict):
        raise ValueError("options JSON 顶层必须是对象")
    return options


def command_demo(args: argparse.Namespace) -> int:
    out_dir = Path(args.out_dir)
    sample = PROTOTYPE_ROOT / "data" / "sample_questionnaire.csv"
    if not sample.exists():
        raise DataLoadError(f"演示数据缺失：{sample}")
    loaded = load_path(sample)
    options = demo_options()
    if args.title:
        options.setdefault("report", {})["title"] = args.title
    document = run_analysis(loaded.frame, options, source={**loaded.source, "warnings": loaded.warnings})
    json_path = out_dir / "sample-result.json"
    docx_path = out_dir / "sample-report.docx"
    _write_outputs(document, json_path, docx_path)
    print(summarize_for_console(document))
    print("\n已生成：")
    print(f"  {json_path.resolve()}")
    print(f"  {docx_path.resolve()}")
    return 0


def command_run(args: argparse.Namespace) -> int:
    loaded = load_path(args.input, sheet=args.sheet)
    options = _read_options(args.options)
    if args.title:
        options.setdefault("report", {})["title"] = args.title
    if not args.out and not args.json:
        raise ValueError("请至少指定 --out 或 --json 之一")
    document = run_analysis(loaded.frame, options, source={**loaded.source, "warnings": loaded.warnings})
    _write_outputs(
        document,
        Path(args.json) if args.json else None,
        Path(args.out) if args.out else None,
    )
    print(summarize_for_console(document))
    outputs = [str(Path(path).resolve()) for path in (args.out, args.json) if path]
    if outputs:
        print("\n已生成：")
        for output in outputs:
            print(f"  {output}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m analysis",
        description="MathHub AI 智能数据分析 POC：数据概况 + 确定性统计 + Word 三线表报告",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    demo_parser = subparsers.add_parser("demo", help="使用内置样例问卷生成演示报告")
    demo_parser.add_argument("--out-dir", default="out", help="输出目录（默认 out/）")
    demo_parser.add_argument("--title", default=None, help="覆盖报告标题")
    demo_parser.set_defaults(func=command_demo)

    run_parser = subparsers.add_parser("run", help="对指定 CSV/XLSX 执行分析")
    run_parser.add_argument("--input", required=True, help="输入文件（.csv 或 .xlsx）")
    run_parser.add_argument("--out", default=None, help="输出 Word 报告路径（.docx）")
    run_parser.add_argument("--json", default=None, help="输出 result.json 路径")
    run_parser.add_argument("--sheet", default=None, help="Excel 工作表名称或 0 基索引")
    run_parser.add_argument("--options", default=None, help="分析选项 JSON 文件")
    run_parser.add_argument("--title", default=None, help="覆盖报告标题")
    run_parser.set_defaults(func=command_run)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        sheet = getattr(args, "sheet", None)
        if isinstance(sheet, str) and sheet.isdigit():
            args.sheet = int(sheet)
        return int(args.func(args))
    except (DataLoadError, ValueError, json.JSONDecodeError, OSError) as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
