"""聚合浏览与多源优选。

对应 FongMi-Agg 的 deploy/_worker.js：
- 分类列表：每个源用自己站点里该类目的 tid 拉取（不是拉首页再本地过滤）；
- 轮询交错：各源轮流各出一条，避免被片库最大的站整页淹没；
- 详情多线路：同片去其它源搜索同名，合并播放线路，探活后死线路丢弃；
- 全部按片名归一 + 年份去重。

与参考实现的差异：
- 直接在本项目后端进程内并发，不受 Cloudflare 子请求上限约束；
- 只使用配置了 site_key 的源（点开卡片要能走本项目详情页）；
- 结果带 _site_key/_site_name，前端无需解析 s<idx> 前缀。
"""
from __future__ import annotations

import asyncio
import json
import re
import time
from typing import Any

import httpx
from loguru import logger

from aggregator import catalog as cat
from spider.net import ensure_http_url
from spider.proxy_config import get_proxy

UA = "Mozilla/5.0 (Linux; Android 12)"
LIST_TIMEOUT = 6.0
SEARCH_TIMEOUT = 5.0
PROBE_TIMEOUT = 4.0
PAGE_SIZE = 60
MAX_BUCKET_SRCS = 18
MAX_ALL_SRCS = 16
MAX_SEARCH_SRCS = 15
LIST_DEADLINE = 7.0

# 查询失败后的短期冷却，避免同一批源被反复打
_FAIL_UNTIL: dict[str, float] = {}
_FAIL_COOLDOWN = 60.0

# 进程内共享连接池：每个请求新建 AsyncClient 会让 18 个源各开一个连接池，
# 经代理时 TCP/TLS 握手排队，实测 7s 内一个都回不来。共享后连接复用。
_SHARED_CLIENT: httpx.AsyncClient | None = None
_SHARED_LOOP: Any = None


def _client(timeout: float | None = None) -> httpx.AsyncClient:
    global _SHARED_CLIENT, _SHARED_LOOP
    loop = asyncio.get_running_loop()
    if _SHARED_CLIENT is None or _SHARED_LOOP is not loop or _SHARED_CLIENT.is_closed:
        proxy = get_proxy()
        kwargs: dict[str, Any] = dict(
            timeout=timeout or LIST_TIMEOUT, follow_redirects=True,
            headers={"User-Agent": UA, "Accept": "*/*"},
            limits=httpx.Limits(max_connections=100, max_keepalive_connections=50),
        )
        if proxy:
            kwargs["proxy"] = proxy
        _SHARED_CLIENT = httpx.AsyncClient(**kwargs)
        _SHARED_LOOP = loop
    return _SHARED_CLIENT


def _join_api(api: str, query: str) -> str:
    """去掉 api 自带的 query 再拼，避免 ac 参数重复。"""
    base = (api or "").split("?")[0]
    return base + ("&" if "?" in base else "?") + query


def _txt(value: Any) -> str:
    if value is None:
        return ""
    s = str(value)
    s = re.sub(r"<!\[CDATA\[(.*?)\]\]>", r"\1", s, flags=re.S)
    return re.sub(r"<[^>]+>", "", s).strip()


def _parse_xml_videos(body: str) -> list[dict]:
    out: list[dict] = []
    for seg in re.findall(r"<video>([\s\S]*?)</video>", body):
        def get(tag: str) -> str:
            m = re.search(rf"<{tag}[^>]*>([\s\S]*?)</{tag}>", seg)
            return _txt(m.group(1)) if m else ""

        play_from = ""
        play_url = ""
        dl = re.search(r"<dl>([\s\S]*?)</dl>", seg)
        if dl:
            flags, urls = [], []
            dds = re.findall(r"<dd([^>]*)>([\s\S]*?)</dd>", dl.group(1))
            for i, (attrs, content) in enumerate(dds, 1):
                text = _txt(content)
                if not text:
                    continue
                fm = re.search(r'flag="([^"]*)"', attrs)
                flags.append((fm.group(1).strip() if fm else f"线路{i}"))
                urls.append(text)
            play_from = "$$$".join(flags)
            play_url = "$$$".join(urls)
        out.append({
            "vod_id": get("id"),
            "vod_name": get("name"),
            "vod_pic": get("pic"),
            "vod_remarks": get("note") or get("last"),
            "vod_year": get("year"),
            "vod_area": get("area"),
            "vod_actor": get("actor"),
            "vod_director": get("director"),
            "type_name": get("type"),
            "vod_content": get("des"),
            "vod_play_from": play_from,
            "vod_play_url": play_url,
        })
    return out


def _parse_videos(body: str, typ: int) -> tuple[list[dict], int]:
    """返回 (列表, 页数)。"""
    if not body:
        return [], 1
    if typ == 0 or body.lstrip().startswith("<"):
        return _parse_xml_videos(body), 1
    try:
        data = json.loads(body)
    except json.JSONDecodeError:
        return [], 1
    items = data.get("list") or []
    total = int(data.get("total") or 0)
    pagecount = int(data.get("pagecount") or 0)
    if not pagecount and total:
        pagecount = max(1, (total + 19) // 20)
    return [v for v in items if isinstance(v, dict)], (pagecount or 1)


def _norm_name(name: str) -> str:
    return re.sub(r"[\s\W_]+", "", str(name or "")).lower()


# 时效性/直播类条目不适合点播聚合：赛事结束即失效，表现为「点进去播不了」
_LIVEISH_KWS = ("体育", "赛事", "直播", "足球", "篮球", "网球", "比分", "录像", "集锦")


def _liveish(item: dict) -> bool:
    tn = str(item.get("type_name") or "")
    return any(k in tn for k in _LIVEISH_KWS)


def _type_ok(item: dict, bucket: dict | None, exclude_only: bool = False) -> bool:
    """按分类名过滤；列表不返回 type_name 时无法判断，整批保留（同参考实现）。

    exclude_only=True 用于「源已按 t=<tid> 返回该分类」的场景：此时再做正向
    关键词匹配会误杀（实测闪电资源电影分类 20 条 type_name 全是「动作片/喜剧片」
    之外的细分名，被「电影/片」二次筛成 1 条），只保留排除词兜底防串类。
    """
    if not bucket:
        return True
    kws = bucket.get("kws") or []
    xkws = bucket.get("xkws") or []
    if not kws and not xkws:
        return True
    tn = str(item.get("type_name") or "").strip()
    if not tn:
        return True
    # 「其它」继承了被删除分类的关键词：命中即保留，不能被排除词再挡掉
    # （例如删除「短剧」后，「微短剧」含「剧」但应留在「其它」里）
    if bucket.get("name") == cat.OTHER_BUCKET and any(k in tn for k in kws):
        return True
    if any(k in tn for k in xkws):
        return False
    if exclude_only or not kws:
        return True
    return any(k in tn for k in kws)


class Aggregator:
    def __init__(self) -> None:
        self._catalog: dict | None = None
        self._list_cache: dict[str, tuple[float, dict]] = {}
        self._sources_cache: dict[str, tuple[float, list[dict]]] = {}

    # ---------- 目录 ----------
    async def get_catalog(self, refresh: bool = False) -> dict:
        if not refresh and self._catalog and not cat.catalog_stale(7200):
            return self._catalog
        data = None if refresh else cat.load_catalog()
        if data and not cat.catalog_stale(7200):
            self._catalog = data
            return data
        rows = await self._db_sites()
        self._catalog = cat.build_catalog(rows)
        return self._catalog

    async def refresh_catalog(self, fetch_classes: bool = True) -> dict:
        rows = await self._db_sites()
        self._catalog = await asyncio.to_thread(
            cat.build_catalog, rows, fetch_missing_classes=fetch_classes,
        )
        return self._catalog

    async def rebuild_catalog(self) -> dict:
        """按当前分类配置重建目录（不抓网络，只用已有分类表缓存）。

        分类桶增删改后调用：源桶映射按新规则重算，被删分类的内容归入「其它」。
        """
        rows = await self._db_sites()
        self._catalog = await asyncio.to_thread(
            cat.build_catalog, rows, fetch_missing_classes=False,
        )
        self._list_cache.clear()
        self._sources_cache.clear()
        return self._catalog

    async def _db_sites(self) -> list[dict]:
        from sqlalchemy import select
        from model.database import async_session, Site, Config

        async with async_session() as session:
            result = await session.execute(
                select(Site, Config.priority)
                .join(Config, Site.config_id == Config.id)
                .where(Config.enabled == 1)
                .order_by(Config.priority.desc())
            )
            out: list[dict] = []
            for site, priority in result.all():
                out.append({
                    "key": site.key,
                    "name": site.name,
                    "type": site.type,
                    "api": site.api,
                    "config_priority": priority,
                })
            return out

    # ---------- 抓取 ----------
    async def _fetch(self, api: str, query: str, src: dict, timeout: float) -> str:
        key = src.get("norm") or api
        if _FAIL_UNTIL.get(key, 0) > time.time():
            return ""
        url = _join_api(api, query)
        try:
            ensure_http_url(url)
        except ValueError as e:
            logger.debug(f"聚合拒绝非法源地址 {api}: {e}")
            return ""
        try:
            client = _client(timeout)
            resp = await client.get(url, timeout=timeout)
            if resp.status_code >= 400:
                _FAIL_UNTIL[key] = time.time() + _FAIL_COOLDOWN
                return ""
            return resp.text
        except Exception:
            _FAIL_UNTIL[key] = time.time() + _FAIL_COOLDOWN
            return ""

    async def _pull(self, src: dict, query: str, timeout: float = LIST_TIMEOUT) -> tuple[list[dict], int]:
        typ = int(src.get("type") or 1)
        q = query + ("&at=xml" if typ == 0 else "")
        body = await self._fetch(str(src.get("api") or ""), q, src, timeout)
        if not body:
            return [], 1
        return _parse_videos(body, typ)

    async def _detail(self, src: dict, vid: str, timeout: float = LIST_TIMEOUT) -> dict | None:
        """取单条详情；type=0 的 XML 源必须带 at=xml，否则拿到的是 JSON/空。"""
        from urllib.parse import quote

        typ = int(src.get("type") or 1)
        q = f"ac=detail&ids={quote(str(vid))}" + ("&at=xml" if typ == 0 else "")
        body = await self._fetch(str(src.get("api") or ""), q, src, timeout)
        if not body:
            return None
        items, _ = _parse_videos(body, typ)
        return items[0] if items else None

    # ---------- 分类列表 ----------
    def _bucket_def(self, catalog: dict, bucket: str) -> dict | None:
        for b in catalog.get("buckets") or []:
            if b.get("name") == bucket:
                return b
        return None

    async def list_bucket(self, bucket: str, pg: int = 1) -> dict:
        cache_key = f"{bucket}|{pg}"
        hit = self._list_cache.get(cache_key)
        if hit and time.time() - hit[0] < 300:
            return hit[1]

        catalog = await self.get_catalog()
        limit = MAX_ALL_SRCS if bucket in ("", "全部") else MAX_BUCKET_SRCS
        bucket_def = self._bucket_def(catalog, bucket)

        def usable(s: dict) -> bool:
            """使用阶段只用实测可播的源；未测源可补充，已测不可播的直接剔除。

            这是「不要出现播放不了」的硬约束：测过且可播率 <0.5 的源不再进列表。
            """
            rate = float(s.get("play_rate") or 0)
            samples = int(s.get("play_samples") or 0)
            return rate >= 0.5 or samples == 0

        if bucket in ("", "全部"):
            srcs = [s for s in cat.bucket_sources(catalog, bucket, limit * 2)
                    if s.get("site_key") and usable(s)][:limit]
        else:
            pool = [s for s in cat.bucket_sources(catalog, bucket, limit * 4)
                    if s.get("site_key") and usable(s)]

            def mode_of(s: dict) -> str:
                return ((s.get("buckets") or {}).get(bucket) or {}).get("mode") or "all"

            typed = [s for s in pool if mode_of(s) == "t"]
            mixed = [s for s in pool if mode_of(s) != "t"]
            # mode=t 的源按分类稳定返回 20 条/源；mode=all 的源拉的是全站最新，
            # 本地过滤后常常只剩 0-1 条（实测闪电 20 条里只有 1 条动作片）。
            # 一半名额给前者，一半留给高可播的后者，避免列表被「大而杂」的源占满。
            half = max(1, limit // 2)
            srcs = typed[:half]
            srcs += mixed[:limit - len(srcs)]
            if len(srcs) < limit:
                srcs += typed[half:][:limit - len(srcs)]
            srcs = srcs[:limit]

        if not srcs:
            # 没有可用源（最常见：还没导入订阅，参考目录里的源都拿不到 site_key）。
            # 直接返回空列表，否则 asyncio.wait([]) 会抛 "Set of Tasks/Futures is empty."
            # 被 API 层转成 500，前端只能看到「聚合源暂时没有内容」。
            body = {"list": [], "page": pg, "pagecount": 0, "limit": 0,
                    "total": 0, "bucket": bucket or "全部", "sources": 0, "debug": []}
            self._list_cache[cache_key] = (time.time(), body)
            return body

        async def one(src: dict):
            spec = (src.get("buckets") or {}).get(bucket) if bucket not in ("", "全部") else None
            # mode=t：目录构建期已实测该源认 t=<tid>，拉到的就是该分类内容
            mode_t = bool(spec) and (
                spec.get("mode") == "t"
                or str(spec.get("q") or "").startswith("ac=videolist&t=")
            )
            if bucket in ("", "全部"):
                query = f"ac=videolist&pg={pg}"
            else:
                query = (spec or {}).get("q") or f"ac=videolist&t={(spec or {}).get('tid', '')}&pg={pg}"
                query = query.replace("{pg}", str(pg))
            items, pagecount = await self._pull(src, query)
            # 该源不认 t= 时（返回空），退全量再本地按 type_name 过滤
            used_fallback = False
            if not items and mode_t and (spec or {}).get("tid"):
                items, pagecount = await self._pull(src, f"ac=videolist&pg={pg}")
                used_fallback = True
            raw_count = len(items)
            items = [it for it in items
                     if not _liveish(it)
                     and _type_ok(it, bucket_def, exclude_only=mode_t and not used_fallback)]
            return {"src": src, "items": items, "pagecount": pagecount,
                    "raw": raw_count, "sid": str(src.get("api") or "")}

        tasks = [asyncio.create_task(asyncio.wait_for(one(s), timeout=LIST_TIMEOUT + 0.5))
                 for s in srcs]
        done, pending = await asyncio.wait(tasks, timeout=LIST_DEADLINE)
        for t in pending:
            t.cancel()
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)
        # asyncio.wait 的 done 是无序集合；按选源顺序重排，保证交错结果稳定
        # （否则每次刷新首条卡片都可能换源，用户观感像列表在乱跳）
        by_api: dict[str, dict] = {}
        for t in done:
            try:
                r = t.result()
            except Exception:
                continue
            if isinstance(r, dict):
                by_api[str(r.get("sid") or "")] = r
        good = [by_api[str(s.get("api") or "")]
                for s in srcs if str(s.get("api") or "") in by_api]
        stats = [{"name": r["src"].get("name") or "", "items": len(r["items"]),
                  "raw": r["raw"]} for r in good]
        pagecounts = sorted(r["pagecount"] for r in good if r["pagecount"] > 0)
        pagecount = min(300, pagecounts[len(pagecounts) // 2] if pagecounts else 1)

        out: list[dict] = []
        seen: set[str] = set()
        cursor = [0] * len(good)
        while len(out) < PAGE_SIZE and good:
            added = False
            for i, r in enumerate(good):
                if len(out) >= PAGE_SIZE:
                    break
                items = r["items"]
                while cursor[i] < len(items):
                    it = items[cursor[i]]
                    cursor[i] += 1
                    name = str(it.get("vod_name") or "").strip()
                    if not name:
                        continue
                    key = _norm_name(name) + "|" + str(it.get("vod_year") or "")
                    if key in seen:
                        continue
                    seen.add(key)
                    src = r["src"]
                    out.append({
                        **it,
                        "_site_key": src.get("site_key") or "",
                        "_site_name": src.get("name") or "",
                        "_bucket": bucket if bucket not in ("", "全部") else "全部",
                        "_agg_api": src.get("api") or "",
                        "_play_rate": float(src.get("play_rate") or 0),
                    })
                    added = True
                    break
            if not added:
                break

        body = {
            "list": out,
            "page": pg,
            "pagecount": pagecount,
            "limit": len(out),
            "total": pagecount * max(len(out), 1),
            "bucket": bucket or "全部",
            "sources": len(good),
            "debug": stats,
        }
        self._list_cache[cache_key] = (time.time(), body)
        return body

    # ---------- 聚合搜索 ----------
    async def search(self, wd: str, pg: int = 1) -> dict:
        catalog = await self.get_catalog()
        srcs = [s for s in cat.bucket_sources(catalog, "全部", MAX_SEARCH_SRCS * 2)
                if s.get("site_key")]
        srcs = srcs[:MAX_SEARCH_SRCS]
        from urllib.parse import quote
        qwd = quote(wd)

        async def one(src: dict):
            items, _ = await self._pull(src, f"wd={qwd}&ac=videolist&pg={pg}", SEARCH_TIMEOUT)
            return src, items

        results = await asyncio.gather(*(one(s) for s in srcs), return_exceptions=True)
        out: list[dict] = []
        seen: set[str] = set()
        target = _norm_name(wd)
        for r in results:
            if not isinstance(r, tuple):
                continue
            src, items = r
            for it in items:
                name = str(it.get("vod_name") or "").strip()
                if not name:
                    continue
                # 部分源忽略 wd 直接吐全量（实测搜「凡人修仙传」混进综艺/日剧），
                # 本地按片名包含关系兜底过滤，宁可少几条也不给无关结果。
                if target not in _norm_name(name):
                    continue
                key = _norm_name(name) + "|" + str(it.get("vod_year") or "")
                if key in seen:
                    continue
                seen.add(key)
                out.append({
                    **it,
                    "_site_key": src.get("site_key") or "",
                    "_site_name": src.get("name") or "",
                    "_play_rate": float(src.get("play_rate") or 0),
                })
        return {"list": out, "page": pg, "pagecount": 1, "limit": len(out), "total": len(out)}

    # ---------- 多源优选 ----------
    async def sources_for(self, name: str, exclude_site: str = "", limit: int = 8) -> list[dict]:
        """同名多源搜索 + 播放线路探活，返回可直接点开详情页的候选源。"""
        cache_key = f"{name}|{exclude_site}|{limit}"
        hit = self._sources_cache.get(cache_key)
        if hit and time.time() - hit[0] < 600:
            return hit[1]

        catalog = await self.get_catalog()
        srcs = [s for s in cat.bucket_sources(catalog, "全部", 30)
                if s.get("site_key") and s.get("site_key") != exclude_site]
        playable = [s for s in srcs if float(s.get("play_rate") or 0) >= 0.5]
        if len(playable) >= 4:
            srcs = playable
        # 精选源优先，最多查 16 个，避免换源弹窗等太久
        srcs = srcs[:16]
        target = _norm_name(name)
        from urllib.parse import quote

        async def search_one(src: dict):
            items, _ = await self._pull(src, f"wd={quote(name)}&ac=videolist&pg=1", SEARCH_TIMEOUT)
            for it in items:
                if _norm_name(it.get("vod_name") or "") == target:
                    return src, it
            return None

        hits = await asyncio.gather(*(search_one(s) for s in srcs), return_exceptions=True)

        async def detail_one(hit):
            if not isinstance(hit, tuple):
                return None
            src, it = hit
            one = await self._detail(src, str(it.get("vod_id")))
            if not one or not one.get("vod_play_url"):
                return None
            lines = _split_lines(one)
            playable = 0
            if lines and await _line_ok(lines[0]["url"]):
                playable = 1
            return {
                "site_key": src.get("site_key") or "",
                "site_name": src.get("name") or "",
                "vod_id": str(one.get("vod_id") or it.get("vod_id") or ""),
                "vod_name": str(one.get("vod_name") or it.get("vod_name") or ""),
                "vod_pic": str(one.get("vod_pic") or it.get("vod_pic") or ""),
                "vod_remarks": str(one.get("vod_remarks") or it.get("vod_remarks") or ""),
                "playable": playable,
                "lines": len(lines),
            }

        detail_results = await asyncio.gather(*(detail_one(h) for h in hits), return_exceptions=True)
        out = [r for r in detail_results if isinstance(r, dict) and r.get("site_key")]
        out.sort(key=lambda x: (-x.get("playable", 0), -x.get("lines", 0)))
        out = out[:limit]
        self._sources_cache[cache_key] = (time.time(), out)
        return out

    # ---------- 播放实测优选 ----------
    async def _probe_one(self, src: dict, samples: int,
                         sem: asyncio.Semaphore) -> dict:
        """单源抽样：列表 → 详情 → 首集地址，返回参考项目 play_probe 同款结构。"""
        api = str(src.get("api") or "")
        out: dict[str, Any] = {
            "name": src.get("name") or api, "api": api, "n": 0,
            "detail_ok": 0, "play_ok": 0, "rate": 0.0, "ms": 0, "errs": {},
        }
        started = time.time()
        async with sem:
            items, _ = await self._pull(src, "ac=videolist&pg=1")
            ids = [str(it.get("vod_id")) for it in items if it.get("vod_id")][:samples]
            if not ids:
                out["errs"]["list"] = "empty"
                out["ms"] = int((time.time() - started) * 1000)
                return out
            for vid in ids:
                out["n"] += 1
                one = await self._detail(src, vid)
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
        out["rate"] = round(out["play_ok"] / out["n"], 2) if out["n"] else 0.0
        out["ms"] = int((time.time() - started) * 1000)
        return out

    async def probe_sources(self, limit: int = 12, samples: int = 2) -> dict:
        """对「还没有播放实测记录」的源分批抽样实测，写回 play_probe 缓存。

        参考项目的优选门槛：4 条样本至少一半能播才进聚合。这里每次只测
        limit 个未测源（并发 6），新增资源导入后多调用几次即可补齐。
        """
        catalog = await self.get_catalog()
        existing = cat.load_play_probe()
        all_srcs = sorted(
            (catalog.get("sources") or {}).values(),
            key=lambda s: -int(s.get("total") or 0),
        )
        todo = [s for s in all_srcs
                if str(s.get("api") or "").startswith(("http://", "https://"))
                and s.get("norm") not in existing]
        todo = todo[:max(1, min(limit, 40))]
        if not todo:
            return {"tested": 0, "ok": 0, "skipped": True,
                    "message": "所有源都已有播放实测记录"}

        sem = asyncio.Semaphore(6)
        results = await asyncio.gather(
            *(self._probe_one(s, samples, sem) for s in todo),
            return_exceptions=True,
        )
        rows = [r for r in results if isinstance(r, dict) and r.get("api")]
        merged = dict(existing)
        for r in rows:
            merged[cat.norm_api(r["api"])] = r
        if rows:
            cat.save_runtime("play_probe", merged)
        # 同步内存目录里的 play_rate，后续列表/优选立刻用上新数据
        sources = catalog.get("sources") or {}
        for r in rows:
            s = sources.get(cat.norm_api(r["api"]))
            if s is not None:
                s["play_rate"] = float(r.get("rate") or 0)
                s["play_samples"] = int(r.get("n") or 0)
        # 持久化目录：否则重启后 play_rate 回退到上次构建时的旧值，
        # 「只用可播源」的过滤会失效
        if rows:
            cat.save_runtime("catalog", catalog)
        return {
            "tested": len(rows),
            "ok": sum(1 for r in rows if r.get("play_ok")),
            "samples": sum(int(r.get("n") or 0) for r in rows),
            "sources": rows,
        }


def _split_lines(item: dict) -> list[dict]:
    froms = str(item.get("vod_play_from") or "").split("$$$")
    groups = str(item.get("vod_play_url") or "").split("$$$")
    lines: list[dict] = []
    for i, group in enumerate(groups):
        first = next((ep for ep in group.split("#") if ep.strip()), "")
        if not first:
            continue
        url = first.split("$")[-1].strip()
        if not url.startswith("http"):
            continue
        lines.append({
            "from": froms[i] if i < len(froms) else f"线路{i + 1}",
            "url": url,
        })
    return lines


async def _line_ok(url: str) -> bool:
    """播放线路探活：m3u8 要读到 #EXTM3U，mp4 看文件头，HTML/JSON 判死。"""
    try:
        ensure_http_url(url)
    except ValueError:
        return False
    try:
        client = _client(PROBE_TIMEOUT)
        resp = await client.get(url, headers={"Range": "bytes=0-2047"},
                                timeout=PROBE_TIMEOUT)
        if resp.status_code >= 400:
            return False
        head = (resp.text or "")[:512].lstrip()
        if head.startswith(("#EXTM3U", "#EXTINF", "#EXT-X")):
            return True
        raw = resp.content[:12]
        if raw[:4] == b"\x00\x00\x00" and b"ftyp" in raw:
            return True
        ctype = resp.headers.get("content-type", "")
        return ctype.startswith(("video/", "application/vnd.apple.mpegurl"))
    except Exception:
        return False


aggregator = Aggregator()
