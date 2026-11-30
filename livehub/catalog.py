"""直播聚合：频道归并、分类、线路测活优选。

与点播聚合同一套流程：
    导入订阅 → 合并频道（聚合）→ 线路测活（优选）→ 分组分类 → 只把可播线路交给使用端。

频道池来源：
- 参考项目 FongMi-Agg 的 `state/manual_live.json`（同步到 resources/live_pool.json）；
- 参考项目的直播订阅清单（resources/live_sources.json），refresh 时可在线拉取；
- 本项目已导入的直播源（由 API 层拉取后并入）。

测活按三级校验：主 m3u8 → 子列表 → 首个分片。未通过测活的线路不会进入使用端。
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import sqlite3
import time
from importlib.resources import files as res_files
from typing import Any
from urllib.parse import urljoin, urlparse

import httpx
from loguru import logger

from spider.http_sync import _tls_ctx
from spider.proxy_config import get_proxy

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE, "data", "livehub")
LIVE_DB = os.path.join(DATA_DIR, "live.db")

GROUPS = ["央视", "卫视", "港澳台", "国际", "其他"]
MAX_ROUTES = 12         # 每频道保留候选线路数（测活后只留可播）
MAX_OTHER_CHANNELS = 150  # 「其他」分组上限，避免几千个冷门台淹没使用端
MAX_INTL_CHANNELS = 120   # 「国际」分组上限
UA = "Mozilla/5.0 (Linux; Android 12)"
PROBE_TIMEOUT = 4.0
PROBE_CONCURRENCY = 24

# 域名级失败冷却：池里大量线路指向同一批已失效域名，逐个超时会拖死测活。
# 连续 2 次连接异常后，该域名 10 分钟内直接判失败（404/非 m3u8 不冷却，域名仍可达）。
_HOST_FAILS: dict[str, int] = {}
_BAD_HOSTS: dict[str, float] = {}
HOST_FAIL_COOLDOWN = 600.0

# ---------------- 运行时缓存（sqlite kv，与点播聚合同机制） ----------------


def _conn() -> sqlite3.Connection:
    os.makedirs(DATA_DIR, exist_ok=True)
    con = sqlite3.connect(LIVE_DB)
    con.execute("CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT, t REAL)")
    return con


def load_runtime(key: str, default: Any = None) -> Any:
    try:
        con = _conn()
        try:
            row = con.execute("SELECT v FROM kv WHERE k = ?", (key,)).fetchone()
        finally:
            con.close()
        return json.loads(row[0]) if row else default
    except (sqlite3.Error, json.JSONDecodeError):
        return default


def save_runtime(key: str, value: Any) -> None:
    try:
        con = _conn()
        try:
            con.execute(
                "INSERT OR REPLACE INTO kv (k, v, t) VALUES (?, ?, ?)",
                (key, json.dumps(value, ensure_ascii=False), time.time()),
            )
            con.commit()
        finally:
            con.close()
    except sqlite3.Error as e:
        logger.warning(f"直播缓存写入失败: {e}")


# ---------------- 频道名归一与分类 ----------------

TRAD = str.maketrans({
    "鳳": "凤", "衛": "卫", "視": "视", "資": "资", "訊": "讯", "綫": "线",
    "線": "线", "亞": "亚", "臺": "台", "灣": "湾", "無": "无", "聞": "闻",
    "東": "东", "華": "华", "龍": "龙", "來": "来", "劇": "剧", "綜": "综",
    "藝": "艺", "體": "体", "樂": "乐", "電": "电", "戲": "戏",
})

CCTV_RE = re.compile(r"cctv[\s\-_]*(\d+)\s*(\+|plus)?", re.I)
QUALITY_RE = re.compile(
    r"\s*(?:\[(?:BD|HD|4K|8K)\]|[（(](?:720p|1080p|2160p|4k|8k|hd|sd)[）)])",
    re.I,
)
NOISE_RE = re.compile(r"频标|测试|高清|超清|蓝光|标清|4K|8K|1080[pi]|720p|576[pi]|2160p", re.I)

WEISHI = [
    "湖南卫视", "浙江卫视", "江苏卫视", "东方卫视", "北京卫视", "广东卫视", "深圳卫视",
    "安徽卫视", "山东卫视", "天津卫视", "湖北卫视", "河南卫视", "四川卫视", "重庆卫视",
    "辽宁卫视", "黑龙江卫视", "江西卫视", "福建东南卫视", "东南卫视", "河北卫视",
    "山西卫视", "陕西卫视", "云南卫视", "贵州卫视", "广西卫视", "甘肃卫视",
    "新疆卫视", "西藏卫视", "内蒙古卫视", "宁夏卫视", "青海卫视", "海南卫视",
    "吉林卫视", "厦门卫视", "南方卫视", "康巴卫视", "延边卫视", "兵团卫视",
]

HK_TW_ALLOW = re.compile(
    r"(?:凤凰|鳳凰)(?:资讯|中文|卫视|香港|衛視|美洲)|"
    r"^(?:无线|無綫)(?:新闻|星河|翡翠|明珠|华丽|功夫|娱乐|综艺|亚剧|粤片|戏曲|千禧|J1)|"
    r"翡翠台|^翡翠$|明珠台|^明珠$|无线明珠|"
    r"^TVB|TVBPlus|TVB Plus|ViuTV|^Viutv$|香港卫视|澳视澳门|澳门卫视|有线新闻|有线综合|"
    r"HOY|靖天(?:映画|戏剧|资讯)|"
    r"中天新闻|三立(?:新闻|台湾|戏剧)|TVBS(?:亚洲|新闻|News)|东森(?:超视|电影|洋片|综合)|"
    r"纬来(?:体育|育乐|电影|精采)|"
    r"^(?:民視|民视|公視|公视|台視|台视)|寰宇新闻|八大(?:戏剧|综合)|星空卫视|星空衛視"
)
HK_TW_DENY = re.compile(
    r"凤凰传奇|星空传媒|香港三级|火凤凰|黑凤凰|翡翠湾|凤凰古城|学生妹|"
    r"杭州明珠|明珠台测试|石景山|房山|四川|星空购物|仰望星空|星空茶茶|"
    r"易中天|非凡|梁非凡|华视[-－]|"
    r"TVB港剧|香港刑侦|香港院线|香港经典|香港贺岁|TVB悬疑|TVB追剧|TVBaby|iTVB|TVB练习生|"
    r"澳门风云|1930年代"
)

INTL_WORDS = (
    "美国", "美國", "英国", "英國", "法国", "法國", "德国", "德國", "俄罗斯", "俄羅斯",
    "日本", "韩国", "韓國", "意大利", "西班牙", "葡萄牙", "荷兰", "荷蘭", "加拿大",
    "澳大利亚", "澳洲", "印度", "泰国", "泰國", "越南", "新加坡", "马来西亚", "馬來西亞",
    "印尼", "菲律宾", "菲律賓", "土耳其", "巴西", "阿根廷", "墨西哥", "欧洲", "歐洲",
    "国际", "國際", "America", "Europe", "Japan", "Korea", "Italy", "France",
    "Germany", "Russia", "India", "Thai", "Canada", "Australia", "Spain",
)


def cctv_key(name: str) -> str | None:
    m = CCTV_RE.search(str(name or ""))
    if not m:
        return None
    return "cctv" + m.group(1) + ("+" if m.group(2) else "")


def canon(name: str) -> str:
    """频道归并键：CCTV-1综合 / CCTV1 / CCTV-1HD → cctv1。"""
    n = str(name or "").strip()
    ck = cctv_key(n)
    if ck:
        return ck
    n = n.translate(TRAD)
    n = re.sub(r"[（(][^）)]*[）)]", "", n)
    n = re.sub(r"\[[^\]]*\]", "", n)
    n = QUALITY_RE.sub("", n)
    n = NOISE_RE.sub("", n)
    n = re.sub(r"^(?:无线|無綫)", "", n).strip()
    n = re.sub(r"[\s\-_·・]+", "", n)
    return n.lower()


def classify(name: str, cc: str = "") -> str:
    """按频道名 + 来源地区分到 央视/卫视/港澳台/国际/其他。

    港澳台白名单要先于「卫视」泛匹配：凤凰卫视/星空卫视属于港澳台，
    而湖南卫视等大陆卫视在 WEISHI 精确列表里先被认领。
    """
    n = str(name or "")
    if cctv_key(n):
        return "央视"
    if any(w in n for w in WEISHI):
        return "卫视"
    if str(cc or "").lower() in ("hk", "tw", "mo"):
        return "港澳台"
    if HK_TW_ALLOW.search(n) and not HK_TW_DENY.search(n):
        return "港澳台"
    if "卫视" in n or "衛視" in n:
        return "卫视"
    if cc or any(w in n for w in INTL_WORDS):
        return "国际"
    return "其他"


def display_name(key: str, names: list[str]) -> str:
    """展示名：CCTV 统一成 CCTV-N；卫视优先带「卫视」；其余取最短的干净名。"""
    if key.startswith("cctv"):
        return "CCTV-" + key[4:].upper().replace("+", " Plus")
    clean = []
    for n in names:
        s = QUALITY_RE.sub("", NOISE_RE.sub("", str(n or ""))).strip()
        s = re.sub(r"[（(][^）)]*[）)]", "", s).strip()
        if s:
            clean.append(s)
    if not clean:
        return key
    weishi = [s for s in clean if "卫视" in s or "衛視" in s]
    pool = weishi or clean
    return sorted(pool, key=len)[0]


# ---------------- 聚合（合并频道与线路） ----------------


def _route_rows(rows) -> list[dict]:
    out = []
    for r in rows or []:
        if not isinstance(r, dict):
            continue
        name = str(r.get("name") or "").strip()
        url = str(r.get("url") or "").strip()
        if not name or not url.startswith(("http://", "https://")):
            continue
        out.append({
            "name": name, "url": url,
            "src": str(r.get("src") or ""), "grp": str(r.get("grp") or ""),
            "cc": str(r.get("cc") or ""),
            # 0=在线订阅刚拉到的线路（优先），1=静态池旧线路（兜底）
            "prio": int(r.get("prio") or 0),
        })
    return out


def merge_channels(rows) -> dict[str, dict]:
    """按 canon 归并频道；每频道去重挂多线路。"""
    merged: dict[str, dict] = {}
    for r in _route_rows(rows):
        key = canon(r["name"])
        if not key:
            continue
        ch = merged.setdefault(key, {
            "key": key, "names": [], "routes": [], "cc": "", "grp": "",
        })
        ch["names"].append(r["name"])
        if not ch["cc"] and r["cc"]:
            ch["cc"] = r["cc"]
        if not ch["grp"] and r["grp"]:
            ch["grp"] = r["grp"]
        if r["url"] not in {x["url"] for x in ch["routes"]}:
            ch["routes"].append(r)
    return merged


def build_catalog(rows, *, save: bool = True) -> dict:
    """构建直播目录：归并 → 分类 → 排序，保存到运行期缓存。"""
    merged = merge_channels(rows)
    channels = []
    for ch in merged.values():
        group = classify(display_name(ch["key"], ch["names"]), ch["cc"])
        # 在线订阅线路优先，静态池旧线路排后；同域名最多 2 条，避免候选
        # 被同一个已失效的域名占满（实测订阅池里大量线路指向同一批死 IP）
        routes = sorted(ch["routes"], key=lambda r: (r.get("prio", 0), len(r["name"])))
        picked, host_count = [], {}
        for r in routes:
            host = urlparse(r["url"]).netloc
            if host_count.get(host, 0) >= 2:
                continue
            host_count[host] = host_count.get(host, 0) + 1
            picked.append(r)
            if len(picked) >= MAX_ROUTES:
                break
        channels.append({
            "key": ch["key"],
            "name": display_name(ch["key"], ch["names"]),
            "group": group,
            "cc": ch["cc"],
            "routes": picked,
        })
    order = {g: i for i, g in enumerate(GROUPS)}
    primary = [c for c in channels if c["group"] not in ("其他", "国际")]
    intl = [c for c in channels if c["group"] == "国际"]
    others = [c for c in channels if c["group"] == "其他"]
    # 国际/其他按线路数降序截断：几千个冷门台对使用端没有意义
    intl.sort(key=lambda c: (-len(c["routes"]), c["name"]))
    others.sort(key=lambda c: (-len(c["routes"]), c["name"]))
    channels = primary + intl[:MAX_INTL_CHANNELS] + others[:MAX_OTHER_CHANNELS]
    channels.sort(key=lambda c: (order.get(c["group"], 9), c["name"]))
    catalog = {
        "built_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "channels": channels,
        "counts": {
            "channels": len(channels),
            "routes": sum(len(c["routes"]) for c in channels),
        },
    }
    if save:
        save_runtime("live_catalog", catalog)
    logger.info("直播目录已生成：{} 个频道 / {} 条线路",
                catalog["counts"]["channels"], catalog["counts"]["routes"])
    return catalog


# ---------------- 资源读取 / 订阅拉取 ----------------


def load_static_pool() -> list[dict]:
    try:
        text = res_files("livehub.resources").joinpath("live_pool.json").read_text(encoding="utf-8")
        return json.loads(text) if text else []
    except (OSError, json.JSONDecodeError) as e:
        logger.warning(f"直播池读取失败: {e}")
        return []


# 内置补充订阅：参考项目清单里缺的高质量源（iptv-org 中国列表实测有可用央视线路）。
# 与 resources/live_sources.json 合并使用，重新同步参考项目资源时不会丢。
EXTRA_SOURCES = [
    {"name": "iptv-org-cn", "url": "https://iptv-org.github.io/iptv/countries/cn.m3u"},
]


def load_source_list() -> list[dict]:
    rows: list[dict] = []
    try:
        text = res_files("livehub.resources").joinpath("live_sources.json").read_text(encoding="utf-8")
        rows = json.loads(text) if text else []
    except (OSError, json.JSONDecodeError):
        rows = []
    known = {str(x.get("url") or "") for x in rows}
    for s in EXTRA_SOURCES:
        if s["url"] not in known:
            rows.append(s)
    return rows


def parse_live_text(text: str, base_url: str = "") -> list[dict]:
    """解析 m3u / txt 直播源为 [{name,url,grp}]；相对地址按 base_url 拼接。"""
    out: list[dict] = []
    if not text:
        return out
    if "#EXTINF" in text:
        cur_name, cur_grp = None, ""
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            if line.startswith("#EXTINF"):
                m = re.search(r'group-title="([^"]*)"', line)
                cur_grp = m.group(1) if m else ""
                cur_name = line.split(",")[-1].strip()
            elif line.startswith("#"):
                continue
            elif cur_name and line:
                # 相对路径（live/cctv1.m3u8）也要先拼 base 再判断
                url = line.split("$")[0].strip()
                if base_url:
                    url = urljoin(base_url, url)
                if url.startswith(("http://", "https://")):
                    out.append({"name": cur_name, "url": url, "grp": cur_grp})
                cur_name = None
    else:
        grp = ""
        for line in text.splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "#genre#" in line:
                grp = line.split(",")[0].strip()
                continue
            parts = line.split(",", 1)
            if len(parts) < 2:
                continue
            name = parts[0].strip()
            for u in parts[1].split("#"):
                u = u.split("$")[0].strip()
                if base_url:
                    u = urljoin(base_url, u)
                if u.startswith(("http://", "https://")):
                    out.append({"name": name, "url": u, "grp": grp})
    return out


def _client() -> httpx.AsyncClient:
    proxy = get_proxy()
    kwargs: dict[str, Any] = dict(
        timeout=15.0, follow_redirects=True, verify=_tls_ctx(),
        headers={"User-Agent": UA},
        limits=httpx.Limits(max_connections=30, max_keepalive_connections=10),
    )
    if proxy:
        kwargs["proxy"] = proxy
    return httpx.AsyncClient(**kwargs)


async def fetch_subscription(client: httpx.AsyncClient, url: str) -> list[dict]:
    try:
        resp = await client.get(url)
        if resp.status_code >= 400:
            return []
        return parse_live_text(resp.text, base_url=url)
    except Exception as e:
        logger.debug(f"直播订阅拉取失败 {url}: {e}")
        return []


async def fetch_online_rows() -> tuple[list[dict], int]:
    """拉取参考项目直播订阅清单，返回 (频道行, 成功源数)。"""
    sources = load_source_list()
    extra_urls = {s["url"] for s in EXTRA_SOURCES}
    rows: list[dict] = []
    fetched = 0
    async with _client() as client:
        results = await asyncio.gather(
            *(fetch_subscription(client, s.get("url") or "") for s in sources),
            return_exceptions=True,
        )
    for s, res in zip(sources, results):
        if isinstance(res, list) and res:
            # 内置补充源（iptv-org）实测可用率更高，排最前
            p = -1 if s.get("url") in extra_urls else 0
            for r in res:
                r["prio"] = p
            rows.extend(res)
            fetched += 1
    return rows, fetched


async def refresh_pool(fetch_sources: bool = True, extra_rows: list[dict] | None = None) -> dict:
    """在线订阅（优先）+ 本项目导入源 + 静态池（兜底）→ 合并后的频道目录。"""
    rows: list[dict] = []
    fetched = 0
    if fetch_sources:
        rows, fetched = await fetch_online_rows()
    if extra_rows:
        for r in extra_rows:
            r["prio"] = 0
        rows.extend(extra_rows)
    static = load_static_pool()
    for r in static:
        r["prio"] = 1
    rows.extend(static)
    catalog = build_catalog(rows)
    catalog["counts"]["pool_rows"] = len(rows)
    catalog["counts"]["fetched_sources"] = fetched
    save_runtime("live_catalog", catalog)
    return catalog


# ---------------- 线路测活（三级校验） ----------------


async def _probe_route(client: httpx.AsyncClient, url: str) -> tuple[bool, int]:
    host = urlparse(url).netloc
    if _BAD_HOSTS.get(host, 0) > time.time():
        return False, 0
    started = time.time()
    try:
        resp = await client.get(url, headers={"Range": "bytes=0-4095"}, timeout=PROBE_TIMEOUT)
        if resp.status_code >= 400:
            return False, 0
        text = (resp.text or "").lstrip()
        if not text.startswith("#EXTM3U"):
            return False, 0
        base = url
        # master playlist → 取第一个子列表继续校验
        if "#EXT-X-STREAM-INF" in text:
            sub = next((ln.strip() for ln in text.splitlines()
                        if ln.strip() and not ln.startswith("#")), "")
            if not sub:
                return False, 0
            base = urljoin(url, sub)
            resp2 = await client.get(base, timeout=PROBE_TIMEOUT)
            if resp2.status_code >= 400 or not (resp2.text or "").lstrip().startswith("#EXTM3U"):
                return False, 0
            text = resp2.text
        # 首个分片：2xx 且不是 HTML/JSON 落地页
        seg = next((ln.strip() for ln in text.splitlines()
                    if ln.strip() and not ln.startswith("#")), "")
        if seg:
            seg_url = urljoin(base, seg)
            resp3 = await client.get(seg_url, headers={"Range": "bytes=0-1023"},
                                     timeout=PROBE_TIMEOUT)
            if resp3.status_code >= 400:
                return False, 0
            head = (resp3.text or "")[:64].lstrip()
            if head.startswith(("<", "{", "[")):
                return False, 0
        _HOST_FAILS.pop(host, None)
        return True, int((time.time() - started) * 1000)
    except Exception:
        fails = _HOST_FAILS.get(host, 0) + 1
        _HOST_FAILS[host] = fails
        if fails >= 2:
            _BAD_HOSTS[host] = time.time() + HOST_FAIL_COOLDOWN
        return False, 0


async def probe_channels(catalog: dict, limit: int = 20, routes_per_channel: int = 3) -> dict:
    """对未测线路分批测活，结果写回 live_probe 缓存。"""
    probe = load_runtime("live_probe", {}) or {}
    todo: list[dict] = []
    for ch in catalog.get("channels") or []:
        for r in (ch.get("routes") or [])[:routes_per_channel]:
            if r["url"] not in probe:
                todo.append(r)
    todo = todo[:max(1, min(limit * routes_per_channel, 120))]
    if not todo:
        return {"tested": 0, "ok": 0, "skipped": True,
                "message": "所有频道线路都已有测活记录"}

    sem = asyncio.Semaphore(PROBE_CONCURRENCY)

    async def one(client: httpx.AsyncClient, route: dict) -> dict:
        async with sem:
            try:
                ok, ms = await asyncio.wait_for(
                    _probe_route(client, route["url"]),
                    timeout=PROBE_TIMEOUT * 3 + 2,
                )
            except Exception:
                ok, ms = False, 0
        return {"url": route["url"], "ok": ok, "ms": ms, "t": time.time()}

    async with _client() as client:
        results = await asyncio.gather(*(one(client, r) for r in todo), return_exceptions=True)
    rows = [r for r in results if isinstance(r, dict)]
    for r in rows:
        probe[r["url"]] = {"ok": r["ok"], "ms": r["ms"], "t": r["t"]}
    save_runtime("live_probe", probe)
    return {
        "tested": len(rows),
        "ok": sum(1 for r in rows if r["ok"]),
        "remaining": sum(1 for ch in catalog.get("channels") or []
                         for r in (ch.get("routes") or [])[:routes_per_channel]
                         if r["url"] not in probe),
    }


# ---------------- 使用端视图 ----------------


def playable_catalog(catalog: dict | None = None) -> dict:
    """只返回实测可播的频道与线路；未测/不可播的一律不交给使用端。"""
    catalog = catalog or load_runtime("live_catalog", None) or {}
    probe = load_runtime("live_probe", {}) or {}
    groups = {g: [] for g in GROUPS}
    for ch in catalog.get("channels") or []:
        routes = [r for r in (ch.get("routes") or [])
                  if (probe.get(r["url"]) or {}).get("ok")][:3]
        if not routes:
            continue
        item = {**ch, "routes": routes}
        groups.setdefault(ch.get("group") or "其他", []).append(item)
    counts = {g: len(items) for g, items in groups.items()}
    return {
        "built_at": catalog.get("built_at") or "",
        "groups": [{"name": g, "channels": groups.get(g) or [], "count": counts.get(g, 0)}
                   for g in GROUPS],
        "counts": {
            "channels": sum(counts.values()),
            "groups": counts,
            "probe": {
                "tested": len(probe),
                "ok": sum(1 for v in probe.values() if v.get("ok")),
            },
        },
    }
