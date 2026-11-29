"""播放实测：对聚合目录里的源取少量样本，验证「列表 → 详情 → 播放地址」真能播。

照参考项目 builders/play_probe.py 的判据：
- 详情为空 → 不计入可播；
- 播放地址非 2xx / 返回 HTML/JSON → 不可播；
- 200 且是 #EXTM3U / 视频流 → 可播。

结果写进聚合缓存 play_probe，供目录排序与多源优选使用。
"""
from __future__ import annotations

import asyncio
import time

from loguru import logger

from aggregator import catalog as cat
from aggregator.aggregate import aggregator, _line_ok, _parse_videos, _split_lines

SAMPLE = 3
CONCURRENCY = 6


async def _probe_one(src: dict, sample: int, sem: asyncio.Semaphore) -> dict:
    api = str(src.get("api") or "")
    out = {"name": src.get("name") or api, "api": api,
           "n": 0, "detail_ok": 0, "play_ok": 0, "rate": 0.0,
           "ms": 0, "errs": {}}
    started = time.time()
    async with sem:
        try:
            items, _ = await aggregator._pull(src, "ac=videolist&pg=1")
        except Exception as e:
            out["errs"]["list"] = type(e).__name__
            return out
        ids = [str(it.get("vod_id")) for it in items if it.get("vod_id")][:sample]
        if not ids:
            out["errs"]["list"] = "empty"
            return out

        for vid in ids:
            out["n"] += 1
            try:
                from urllib.parse import quote
                body = await aggregator._fetch(
                    api, f"ac=detail&ids={quote(vid)}", src, 8.0,
                )
                detail, _ = _parse_videos(body, int(src.get("type") or 1))
                one = detail[0] if detail else None
                if not one or not one.get("vod_play_url"):
                    out["errs"]["detail"] = out["errs"].get("detail", 0) + 1
                    continue
                out["detail_ok"] += 1
                lines = _split_lines(one)
                if not lines:
                    out["errs"]["play_url"] = out["errs"].get("play_url", 0) + 1
                    continue
                if await _line_ok(lines[0]["url"]):
                    out["play_ok"] += 1
                else:
                    out["errs"]["dead"] = out["errs"].get("dead", 0) + 1
            except Exception as e:
                out["errs"][type(e).__name__] = out["errs"].get(type(e).__name__, 0) + 1
    out["ms"] = int((time.time() - started) * 1000)
    out["rate"] = round(out["play_ok"] / out["n"], 2) if out["n"] else 0.0
    return out


async def probe_catalog(sample: int = SAMPLE, only=None) -> list[dict]:
    catalog = await aggregator.get_catalog()
    srcs = []
    for raw in catalog.get("all_srcs") or []:
        s = cat.source_by_api(catalog, raw)
        if not s or not s.get("site_key"):
            continue
        if only and not any(k in (s.get("name") or "") for k in only):
            continue
        srcs.append(s)

    sem = asyncio.Semaphore(CONCURRENCY)
    results = await asyncio.gather(*(_probe_one(s, sample, sem) for s in srcs))
    results.sort(key=lambda r: (-r.get("rate", 0), -r.get("play_ok", 0), r["name"]))
    cat.save_runtime("play_probe", {cat.norm_api(r["api"]): r for r in results})
    ok = sum(1 for r in results if r.get("play_ok", 0) > 0)
    logger.info("播放实测完成：{}/{} 个源有可播样本", ok, len(results))
    return results


if __name__ == "__main__":
    import sys

    only = sys.argv[1:] or None
    rows = asyncio.run(probe_catalog(only=only))
    for r in rows:
        print(f"rate={r['rate']:<4} play={r['play_ok']}/{r['n']} "
              f"detail={r['detail_ok']} {r['name'][:20]:<22} {r['errs'] or ''}")
