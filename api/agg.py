"""聚合浏览 API：分类桶、合并列表、聚合搜索、同名多源优选。"""
from fastapi import APIRouter, Query, HTTPException
from loguru import logger
from pydantic import BaseModel, Field

from aggregator import catalog as cat
from aggregator.aggregate import aggregator

router = APIRouter(prefix="/agg", tags=["agg"])


class CategoryPayload(BaseModel):
    name: str
    kws: list[str] = Field(default_factory=list)
    xkws: list[str] = Field(default_factory=list)


class CategoriesReplacePayload(BaseModel):
    order: list[str] = Field(default_factory=list)
    buckets: list[dict] = Field(default_factory=list)


@router.get("/classes")
async def agg_classes():
    """聚合分类表：全部 + 影视分类桶。"""
    try:
        catalog = await aggregator.get_catalog()
        classes = [{"type_id": "全部", "type_name": "全部"}]
        classes += [{"type_id": b["name"], "type_name": b["name"]}
                    for b in catalog.get("buckets") or []]
        return {
            "code": 0,
            "class": classes,
            "buckets": catalog.get("buckets") or [],
            "counts": catalog.get("counts") or {},
            "built_at": catalog.get("built_at") or "",
        }
    except Exception as e:
        logger.error(f"agg_classes error: {e}")
        raise HTTPException(500, "聚合分类加载失败")


@router.get("/list")
async def agg_list(
    bucket: str = Query(default="全部"),
    pg: int = Query(default=1, ge=1, le=500),
):
    """某个分类桶的合并列表（各源轮询交错 + 去重）。"""
    try:
        return await aggregator.list_bucket(bucket, pg)
    except Exception as e:
        logger.error(f"agg_list error: {e}")
        raise HTTPException(500, "聚合列表加载失败")


@router.get("/search")
async def agg_search(
    wd: str = Query(...),
    pg: int = Query(default=1, ge=1, le=50),
):
    if not wd.strip():
        raise HTTPException(400, "wd required")
    try:
        return await aggregator.search(wd.strip(), pg)
    except Exception as e:
        logger.error(f"agg_search error: {e}")
        raise HTTPException(500, "聚合搜索失败")


@router.get("/sources")
async def agg_sources(
    name: str = Query(...),
    exclude: str = Query(default=""),
    limit: int = Query(default=8, ge=1, le=20),
):
    """同名多源候选：按播放线路是否探活成功排序。"""
    if not name.strip():
        raise HTTPException(400, "name required")
    try:
        return {"code": 0, "list": await aggregator.sources_for(name.strip(), exclude, limit)}
    except Exception as e:
        logger.error(f"agg_sources error: {e}")
        raise HTTPException(500, "多源搜索失败")


@router.post("/refresh")
async def agg_refresh(fetch_classes: bool = Query(default=True)):
    """重建源目录；fetch_classes=true 时对没有分类缓存的站点在线补测（较慢）。"""
    try:
        catalog = await aggregator.refresh_catalog(fetch_classes)
        return {
            "code": 0,
            "counts": catalog.get("counts") or {},
            "buckets": [{"name": b["name"], "sources": len(b.get("srcs") or [])}
                        for b in catalog.get("buckets") or []],
            "built_at": catalog.get("built_at") or "",
        }
    except Exception as e:
        logger.error(f"agg_refresh error: {e}")
        raise HTTPException(500, "聚合目录刷新失败")


@router.get("/status")
async def agg_status():
    catalog = await aggregator.get_catalog()
    probe = cat.load_play_probe()
    return {
        "code": 0,
        "counts": catalog.get("counts") or {},
        "built_at": catalog.get("built_at") or "",
        "buckets": [{"name": b["name"], "sources": len(b.get("srcs") or [])}
                    for b in catalog.get("buckets") or []],
        "probe": {
            "tested": len(probe),
            "playable": sum(1 for v in probe.values()
                            if float(v.get("rate") or 0) >= 0.5),
        },
    }


@router.post("/probe")
async def agg_probe(
    limit: int = Query(default=12, ge=1, le=40),
    samples: int = Query(default=2, ge=1, le=4),
):
    """对未实测的源抽样验证「列表 → 详情 → 首集地址」，写回优选缓存。

    新增资源后多调用几次即可逐步补齐可播率；已测过的源不会重复测。
    """
    try:
        result = await aggregator.probe_sources(limit, samples)
        return {"code": 0, **result}
    except Exception as e:
        logger.error(f"agg_probe error: {e}")
        raise HTTPException(500, "播放实测失败")


@router.get("/catalog")
async def agg_catalog():
    """聚合源目录明细：分类桶 + 每源分类映射/片库量/可播率，供管理页展示。"""
    catalog = await aggregator.get_catalog()
    sources = catalog.get("sources") or {}
    probe = cat.load_play_probe()

    buckets = []
    for b in catalog.get("buckets") or []:
        rows = []
        for api in b.get("srcs") or []:
            s = sources.get(cat.norm_api(api))
            if not s:
                continue
            spec = (s.get("buckets") or {}).get(b.get("name")) or {}
            rows.append({
                "api": s.get("api") or "",
                "name": s.get("name") or "",
                "origin": s.get("origin") or "",
                "site_key": s.get("site_key") or "",
                "type": int(s.get("type") or 1),
                "total": int(s.get("total") or 0),
                "play_rate": float(s.get("play_rate") or 0),
                "play_samples": int(s.get("play_samples") or 0),
                "mode": spec.get("mode") or "all",
                "tid": spec.get("tid") or "",
                "cname": spec.get("cname") or "",
            })
        buckets.append({
            "name": b.get("name") or "",
            "kws": b.get("kws") or [],
            "xkws": b.get("xkws") or [],
            "sources": rows,
        })

    all_rows = []
    for norm, s in sources.items():
        all_rows.append({
            "api": s.get("api") or "",
            "name": s.get("name") or "",
            "origin": s.get("origin") or "",
            "site_key": s.get("site_key") or "",
            "type": int(s.get("type") or 1),
            "total": int(s.get("total") or 0),
            "play_rate": float(s.get("play_rate") or 0),
            "play_samples": int(s.get("play_samples") or 0),
            "bucket_names": list((s.get("buckets") or {}).keys()),
        })
    all_rows.sort(key=lambda x: (-x["play_rate"], -x["total"], x["name"]))

    return {
        "code": 0,
        "built_at": catalog.get("built_at") or "",
        "counts": catalog.get("counts") or {},
        "order": catalog.get("order") or [],
        "buckets": buckets,
        "sources": all_rows,
        "probe": {
            "tested": len(probe),
            "playable": sum(1 for v in probe.values()
                            if float(v.get("rate") or 0) >= 0.5),
        },
    }


@router.get("/categories")
async def agg_categories():
    """分类桶配置：顺序、关键词规则、每桶源数。"""
    order, rules = cat.load_category_rules()
    catalog = await aggregator.get_catalog()
    counts = {b.get("name"): len(b.get("srcs") or [])
              for b in catalog.get("buckets") or []}
    return {
        "code": 0,
        "order": order,
        "buckets": [
            {
                "name": name,
                "kws": rules[name].get("kws") or [],
                "xkws": rules[name].get("xkws") or [],
                "sources": counts.get(name, 0),
                "deletable": name != cat.OTHER_BUCKET,
            }
            for name in order
        ],
    }


@router.post("/categories")
async def agg_category_add(body: CategoryPayload):
    """新增分类；保存后按新规则重建源目录。"""
    try:
        order = cat.add_category(body.name, body.kws, body.xkws)
    except ValueError as e:
        raise HTTPException(400, str(e))
    catalog = await aggregator.rebuild_catalog()
    return {"code": 0, "order": order, "counts": catalog.get("counts") or {}}


@router.put("/categories")
async def agg_categories_replace(body: CategoriesReplacePayload):
    """全量替换分类配置（e2e 快照恢复用）。"""
    try:
        order = cat.replace_category_rules(body.order, body.buckets)
    except ValueError as e:
        raise HTTPException(400, str(e))
    await aggregator.rebuild_catalog()
    return {"code": 0, "order": order}


@router.put("/categories/{name}")
async def agg_category_update(name: str, body: CategoryPayload):
    """修改分类名称/关键词；改名后原分类内容按新规则归桶。"""
    try:
        order = cat.update_category(name, body.name, body.kws, body.xkws)
    except ValueError as e:
        raise HTTPException(400, str(e))
    catalog = await aggregator.rebuild_catalog()
    return {"code": 0, "order": order, "counts": catalog.get("counts") or {}}


@router.delete("/categories/{name}")
async def agg_category_delete(name: str):
    """删除分类；该分类内容归入「其它」，「其它」本身不可删除。"""
    try:
        order = cat.delete_category(name)
    except ValueError as e:
        raise HTTPException(400, str(e))
    catalog = await aggregator.rebuild_catalog()
    return {"code": 0, "order": order, "counts": catalog.get("counts") or {}}
