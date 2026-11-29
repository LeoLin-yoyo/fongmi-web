"""从 FongMi-Agg 参考项目同步聚合构建产物。

用法（在项目根执行）：
    python -m aggregator.sync_resources [FongMi-Agg 路径]

默认读环境变量 FONGMI_AGG_DIR，否则 X:/agent-projects/FongMi-Agg。
同步完成后调用 POST /api/agg/refresh 重建源目录即可把新资源并进聚合。

同步的是参考项目的「构建产物」，不是源码：
    dist2/agg_srcs.json     每桶精选源 + 每源分类 tid/查询模板
    dist2/classes_cache.json 各源分类表缓存
    config/categories.json  分类桶规则（可被本项目覆盖）
    state/kinds2.json       全量测活池（分类表 + 片库量）
    state/ok_api_final.json 测活快照（延迟/片库量）
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

RES_DIR = Path(__file__).resolve().parent / "resources"

# 目标文件名 → 参考项目内的相对路径（白名单，不接受外部拼装）
FILES = {
    "agg_srcs.json": "dist2/agg_srcs.json",
    "classes_cache.json": "dist2/classes_cache.json",
    "categories.json": "config/categories.json",
    "kinds2.json": "state/kinds2.json",
    "ok_api_final.json": "state/ok_api_final.json",
}


def _resolve_inside(root: Path, rel: str) -> Path | None:
    """只允许读取 root 目录内的白名单文件，阻断 ../ 与绝对路径逃逸。"""
    if Path(rel).is_absolute() or ".." in Path(rel).parts:
        return None
    target = (root / rel).resolve()
    if target != root and root not in target.parents:
        return None
    return target


def _validate(name: str, data) -> str:
    if name == "agg_srcs.json":
        buckets = ((data or {}).get("other") or {}).get("buckets") or []
        if not buckets:
            return "缺少 other.buckets"
        return f"{len(buckets)} 个分类桶 / {len({s.get('api') for b in buckets for s in b.get('srcs') or []})} 个源"
    if name == "categories.json":
        groups = (data or {}).get("groups") or {}
        if not groups:
            return "缺少 groups"
        return f"{len(groups)} 个分组"
    if name == "kinds2.json":
        rows = data if isinstance(data, list) else []
        clean = sum(1 for r in rows if r.get("_kind") == "clean")
        return f"{len(rows)} 个源（clean {clean}）"
    if name == "ok_api_final.json":
        rows = data if isinstance(data, list) else []
        return f"{len(rows)} 个测活源"
    if name == "classes_cache.json":
        return f"{len(data or {})} 个分类表"
    return ""


def main() -> int:
    src_root = Path(sys.argv[1] if len(sys.argv) > 1
                    else os.environ.get("FONGMI_AGG_DIR", "X:/agent-projects/FongMi-Agg"))
    src_root = src_root.expanduser().resolve()
    if not src_root.is_dir():
        print(f"参考项目目录不存在：{src_root}")
        return 2

    RES_DIR.mkdir(parents=True, exist_ok=True)
    failed = 0
    for dst_name, rel in FILES.items():
        src = _resolve_inside(src_root, rel)
        if src is None:
            print(f"  !! 非法路径 {rel}")
            failed += 1
            continue
        if not src.is_file():
            print(f"  !! 缺少 {rel}")
            failed += 1
            continue
        try:
            text = src.read_text(encoding="utf-8")
            data = json.loads(text)
        except (OSError, json.JSONDecodeError) as e:
            print(f"  !! {rel} 解析失败：{e}")
            failed += 1
            continue
        detail = _validate(dst_name, data)
        if dst_name == "agg_srcs.json" and detail.startswith("缺少"):
            print(f"  !! {rel} 内容异常：{detail}")
            failed += 1
            continue
        dest = RES_DIR.joinpath(dst_name)
        if dest.parent.resolve() != RES_DIR.resolve():
            print(f"  !! 目标路径异常 {dst_name}")
            failed += 1
            continue
        dest.write_text(text, encoding="utf-8")
        print(f"  ok {dst_name:<20} {detail}")

    if failed:
        print(f"同步未全部成功（{failed} 个文件失败），保留原有资源")
        return 1
    print(f"已同步到 {RES_DIR}；下一步：POST /api/agg/refresh 重建聚合目录")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
