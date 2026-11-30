"""直播聚合 API：频道聚合、线路测活优选、分组分类、使用端目录。

流程：导入订阅（配置 lives / 直接导入）→ refresh 聚合频道 → probe 线路测活
→ 使用端只拿 playable_catalog（实测可播的频道与线路）。
"""
from __future__ import annotations

import asyncio
from urllib.parse import urljoin

from fastapi import APIRouter, Query, HTTPException
from loguru import logger

from livehub import catalog as lc

router = APIRouter(prefix="/live/agg", tags=["live-agg"])


async def _local_rows() -> list[dict]:
    """本项目已导入的直播源（配置 lives + 直接导入）拉取解析成频道行。

    配置里的 lives 常是 `./lib/xxx.m3u` 相对地址，必须按配置 URL 拼成绝对地址，
    否则永远拉不到（这也是之前「直播源导入了却没用」的原因之一）。
    """
    rows: list[dict] = []
    targets: list[str] = []
    try:
        from sqlalchemy import select

        from api.decoder import load_config_dict
        from model.database import Config, LiveSource, async_session

        async with async_session() as session:
            configs = (await session.execute(
                select(Config).where(Config.enabled == 1))).scalars().all()
            sources = (await session.execute(
                select(LiveSource).where(LiveSource.enabled == 1))).scalars().all()
    except Exception as e:
        logger.warning(f"直播源读取失败: {e}")
        return rows

    for cfg in configs:
        try:
            data = load_config_dict(cfg.content)
            base = cfg.url or ""
            for lv in data.get("lives") or []:
                u = str(lv.get("url") or "").strip()
                if not u:
                    continue
                if base and not u.startswith(("http://", "https://")):
                    u = urljoin(base, u)
                if u.startswith(("http://", "https://")):
                    targets.append(u)
        except Exception:
            continue
    for s in sources:
        if s.url:
            targets.append(s.url)

    if not targets:
        return rows
    async with lc._client() as client:
        results = await asyncio.gather(
            *(lc.fetch_subscription(client, u) for u in targets),
            return_exceptions=True,
        )
    for res in results:
        if isinstance(res, list) and res:
            for r in res:
                r["prio"] = 0
            rows.extend(res)
    logger.info(f"本项目直播源：{len(targets)} 个，解析出 {len(rows)} 条线路")
    return rows


@router.get("/status")
async def live_status():
    catalog = lc.load_runtime("live_catalog", None) or {}
    probe = lc.load_runtime("live_probe", {}) or {}
    channels = catalog.get("channels") or []
    groups = {g: 0 for g in lc.GROUPS}
    for ch in channels:
        g = ch.get("group") or "其他"
        groups[g] = groups.get(g, 0) + 1
    playable = lc.playable_catalog(catalog)
    return {
        "code": 0,
        "built_at": catalog.get("built_at") or "",
        "counts": {
            "channels": len(channels),
            "routes": sum(len(c.get("routes") or []) for c in channels),
            "tested": len(probe),
            "ok": sum(1 for v in probe.values() if v.get("ok")),
            "playable_channels": playable["counts"]["channels"],
            "groups": groups,
        },
    }


@router.get("/channels")
async def live_channels(group: str = Query(default="")):
    """使用端目录：只返回实测可播的频道与线路。"""
    catalog = lc.playable_catalog()
    groups = catalog["groups"]
    if group:
        groups = [g for g in groups if g["name"] == group]
    return {
        "code": 0,
        "built_at": catalog["built_at"],
        "groups": groups,
        "counts": catalog["counts"],
    }


@router.get("/sources")
async def live_sources():
    """参考项目内置的直播订阅清单，供「一键导入」到本项目。"""
    return {"code": 0, "list": lc.load_source_list()}


@router.post("/refresh")
async def live_refresh(fetch_sources: bool = Query(default=True)):
    """重建直播目录：在线订阅 + 本项目导入源 + 静态池 → 聚合分类。"""
    try:
        local = await _local_rows()
        catalog = await lc.refresh_pool(fetch_sources, extra_rows=local)
        return {
            "code": 0,
            "counts": catalog.get("counts") or {},
            "groups": _group_counts(catalog),
            "built_at": catalog.get("built_at") or "",
        }
    except Exception as e:
        logger.error(f"live_refresh error: {e}")
        raise HTTPException(500, "直播目录重建失败")


@router.post("/probe")
async def live_probe(limit: int = Query(default=20, ge=1, le=100),
                     routes_per_channel: int = Query(default=8, ge=1, le=8)):
    """分批测活：三级校验（主列表 → 子列表 → 首分片），只写可用线路。"""
    catalog = lc.load_runtime("live_catalog", None) or {}
    if not catalog.get("channels"):
        raise HTTPException(400, "直播目录尚未生成，先重建目录")
    try:
        result = await lc.probe_channels(catalog, limit, routes_per_channel)
        return {"code": 0, **result, "status": _status_counts()}
    except Exception as e:
        logger.error(f"live_probe error: {e}")
        raise HTTPException(500, "直播线路测活失败")


def _group_counts(catalog: dict) -> list[dict]:
    counts = {g: 0 for g in lc.GROUPS}
    for ch in catalog.get("channels") or []:
        g = ch.get("group") or "其他"
        counts[g] = counts.get(g, 0) + 1
    return [{"name": g, "channels": counts.get(g, 0)} for g in lc.GROUPS]


def _status_counts() -> dict:
    catalog = lc.load_runtime("live_catalog", None) or {}
    probe = lc.load_runtime("live_probe", {}) or {}
    return {
        "tested": len(probe),
        "ok": sum(1 for v in probe.values() if v.get("ok")),
        "playable_channels": lc.playable_catalog(catalog)["counts"]["channels"],
    }
