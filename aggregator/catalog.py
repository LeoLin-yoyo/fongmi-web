"""FongMi-Agg 聚合数据适配层。

把 FongMi-Agg 的构建产物（分类桶 + 每源分类 tid + 测活/优选结果）与本项目
订阅库里的站点合并成一份统一源目录，供 /api/agg/* 使用。

设计原则（照抄参考项目的关键结论）：
- 分类按「源站自己的分类名」映射到标准桶，不按首页内容猜；
- 每个桶记住该源自己的 tid 与查询模板，运行时零试错；
- 去重以 api 的 host+path 为准（同一站常有 /?ac=list 等多个入口）；
- 正经/成人用分类名白名单判定，成人站不进影视聚合；
- 排序优先级 = 播放实测通过率 > 参考项目精选顺序 > 片库量。
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from importlib.resources import files as res_files
from typing import Any

from loguru import logger

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE, "data", "aggregator")
AGG_DB = os.path.join(DATA_DIR, "agg.db")
# 运行时分类配置（管理页可编辑，存 agg.db 的 kv 表）；存在时覆盖静态 resources/categories.json
OTHER_BUCKET = "其它"

# 静态资源用白名单键名读取（不接受外部路径）
_RES_NAMES = {
    "agg_srcs": "agg_srcs.json",
    "categories": "categories.json",
    "classes": "classes_cache.json",
    "kinds": "kinds2.json",
    "alive": "ok_api_final.json",
}

UA = "Mozilla/5.0 (Linux; Android 12)"

# 参考项目内置规则（categories.json 缺失时的兜底）
DEFAULT_ORDER = ["电影", "电视剧", "综艺", "动漫", "纪录片", "其它"]
DEFAULT_BUCKETS = {
    "电影": (["电影", "片"], ["动漫"]),
    "电视剧": (["电视剧", "连续剧", "剧集", "剧"], ["片", "动漫"]),
    "综艺": (["综艺"], []),
    "动漫": (["动漫", "动画"], []),
    "纪录片": (["纪录"], []),
    "其它": (
        [],
        ["电影", "片", "电视剧", "连续剧", "剧集", "剧", "综艺", "动漫", "动画", "纪录",
         "都市", "古装", "仙侠", "言情", "悬疑", "武侠", "历史", "战争", "犯罪", "科幻",
         "恐怖", "动作", "冒险", "灾难", "剧情", "喜剧", "爱情", "家庭", "青春", "校园",
         "职场", "军旅", "农村", "年代"],
    ),
}

ADULT_KWS = ("福利", "情色", "伦理", "写真", "无码", "三级", "自拍", "主播",
             "抖阴", "偷拍", "人妻", "激情", "约炮", "里番", "丝袜", "成人")
ADULT_NAME_HINTS = ("番号", "奶", "搜av", "杏吧", "仓库", "美少女", "香奶",
                    "黄av", "淫", "白嫖", "玉兔", "桃花", "滴滴")

# 参考项目 judge.py 的正规分类白名单：命中 >=3 个视为正经影视站
LEGIT = {
    "电影", "电影片", "电视剧", "连续剧", "剧集", "综艺", "综艺片", "动漫", "动漫片",
    "纪录片", "动作", "动作片", "喜剧", "喜剧片", "爱情", "爱情片", "科幻", "科幻片",
    "恐怖片", "剧情片", "战争片", "伦理片", "港台剧", "日韩剧", "欧美剧", "国产剧",
    "香港剧", "韩国剧", "日本剧", "台湾剧", "泰国剧", "马泰剧", "国产动漫", "日韩动漫",
    "欧美动漫", "港台动漫", "动漫电影", "短剧", "爽文短剧", "解说", "体育", "少儿",
    "资讯", "预告片", "专题片", "微电影", "经典片", "动画片",
}


def _conn() -> sqlite3.Connection:
    os.makedirs(DATA_DIR, exist_ok=True)
    con = sqlite3.connect(AGG_DB)
    con.execute("CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT, t REAL)")
    return con


def load_runtime(key: str, default: Any = None) -> Any:
    """读取运行期缓存（catalog / classes / play_probe），统一存 SQLite。"""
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
        logger.warning(f"聚合缓存写入失败: {e}")


def runtime_age(key: str) -> float:
    try:
        con = _conn()
        try:
            row = con.execute("SELECT t FROM kv WHERE k = ?", (key,)).fetchone()
        finally:
            con.close()
        return time.time() - float(row[0]) if row else 1e9
    except (sqlite3.Error, TypeError, ValueError):
        return 1e9


def _read_resource(name: str, default: Any = None) -> Any:
    """读取 aggregator/resources 下的静态 JSON（按白名单键名）。"""
    fn = _RES_NAMES.get(name)
    if not fn:
        return default
    try:
        text = res_files("aggregator.resources").joinpath(fn).read_text(encoding="utf-8")
        return json.loads(text)
    except (OSError, json.JSONDecodeError):
        return default


def norm_api(api: str) -> str:
    """归一化 API：丢弃 query、统一 host 大小写、去掉末尾斜杠。"""
    try:
        p = urllib.parse.urlsplit((api or "").strip())
        if not p.hostname:
            return (api or "").strip().rstrip("/")
        path = p.path.rstrip("/")
        return f"{p.scheme.lower()}://{p.netloc.lower()}{path}"
    except ValueError:
        return (api or "").strip().rstrip("/")


def host_of(api: str) -> str:
    try:
        return (urllib.parse.urlsplit(api or "").hostname or "").lower()
    except ValueError:
        return ""


def _load_runtime_categories() -> dict | None:
    """读取管理页保存的分类配置；不存在或损坏返回 None（回退静态资源）。"""
    data = load_runtime("categories", None)
    if not isinstance(data, dict) or not data.get("buckets"):
        return None
    return data


def _clean_kws(values) -> list[str]:
    """关键词列表去空、去重、去首尾空白，保持输入顺序。"""
    out: list[str] = []
    for v in values or []:
        k = str(v or "").strip()
        if k and k not in out:
            out.append(k)
    return out


def save_category_rules(order: list[str], rules: dict[str, dict]) -> None:
    """把分类顺序与规则写入运行时配置（管理页编辑后持久化）。"""
    payload = {
        "version": 1,
        "order": list(order),
        "buckets": [
            {
                "name": name,
                "kws": _clean_kws((rules.get(name) or {}).get("kws")),
                "xkws": _clean_kws((rules.get(name) or {}).get("xkws")),
            }
            for name in order
        ],
    }
    save_runtime("categories", payload)


def _normalize_rules(order: list[str], rules: dict[str, dict]) -> tuple[list[str], dict[str, dict]]:
    """保证「其它」存在、order 与 rules 完全对齐；保留「其它」继承的关键词。"""
    order = [str(n).strip() for n in order if str(n).strip()]
    if OTHER_BUCKET not in order:
        order.append(OTHER_BUCKET)
    clean: dict[str, dict] = {}
    for name in order:
        rule = rules.get(name) or {}
        clean[name] = {
            "kws": _clean_kws(rule.get("kws")),
            "xkws": _clean_kws(rule.get("xkws")),
        }
    return order, clean


def add_category(name: str, kws, xkws) -> list[str]:
    """新增分类；必须带正向关键词，「其它」为保留名不可重复创建。"""
    name = str(name or "").strip()
    if not name:
        raise ValueError("分类名称不能为空")
    if name == OTHER_BUCKET:
        raise ValueError(f"「{OTHER_BUCKET}」是兜底分类，不能重复创建")
    order, rules = load_category_rules()
    if name in rules:
        raise ValueError(f"分类「{name}」已存在")
    cleaned = _clean_kws(kws)
    if not cleaned:
        raise ValueError("至少填写一个正向关键词，否则该分类永远匹配不到内容")
    rules[name] = {"kws": cleaned, "xkws": _clean_kws(xkws)}
    # 若这些关键词曾被删除分类继承到「其它」，重建同名分类时归还给它
    other = rules.get(OTHER_BUCKET) or {"kws": [], "xkws": []}
    other["kws"] = [k for k in (other.get("kws") or []) if k not in cleaned]
    rules[OTHER_BUCKET] = other
    # 新分类插到最前：分类按 order 顺序匹配，越靠前优先级越高。
    # 否则「短剧」会被前面的「电视剧」的「剧」关键词抢走，新增分类形同虚设。
    order.insert(0, name)
    save_category_rules(order, rules)
    return order


def update_category(name: str, new_name: str | None, kws, xkws) -> list[str]:
    """修改分类名称/关键词；「其它」不可改名、不可设置正向关键词。"""
    name = str(name or "").strip()
    order, rules = load_category_rules()
    if name not in rules:
        raise ValueError(f"分类「{name}」不存在")

    target = str(new_name or name).strip() or name
    if name == OTHER_BUCKET and target != OTHER_BUCKET:
        raise ValueError(f"「{OTHER_BUCKET}」是兜底分类，不能改名")
    if target != name and target in rules:
        raise ValueError(f"分类「{target}」已存在")

    if target == OTHER_BUCKET:
        # 「其它」的正向关键词由删除分类时继承，不允许手改
        cleaned_kws = list((rules.get(OTHER_BUCKET) or {}).get("kws") or [])
    else:
        cleaned_kws = _clean_kws(kws)
        if not cleaned_kws:
            raise ValueError("至少填写一个正向关键词")
        # 这些关键词若曾被「其它」继承，改到当前分类后不再归其它
        other = rules.get(OTHER_BUCKET) or {"kws": [], "xkws": []}
        other["kws"] = [k for k in (other.get("kws") or []) if k not in cleaned_kws]
        rules[OTHER_BUCKET] = other

    rules[target] = {"kws": cleaned_kws, "xkws": _clean_kws(xkws)}
    if target != name:
        del rules[name]
        order = [target if n == name else n for n in order]
    save_category_rules(order, rules)
    return order


def delete_category(name: str) -> list[str]:
    """删除分类；该分类的关键词从「其它」排除词中移除，内容自然归入「其它」。"""
    name = str(name or "").strip()
    if name == OTHER_BUCKET:
        raise ValueError(f"「{OTHER_BUCKET}」是兜底分类，不能删除")
    order, rules = load_category_rules()
    if name not in rules:
        raise ValueError(f"分类「{name}」不存在")

    deleted_kws = (rules.get(name) or {}).get("kws") or []
    order = [n for n in order if n != name]
    del rules[name]
    other = rules.get(OTHER_BUCKET) or {"kws": [], "xkws": []}
    # 被删分类的关键词并入「其它」正向关键词：内容自然归入其它；
    # 同时从「其它」排除词中移除，避免又被排除掉。
    other["kws"] = list(dict.fromkeys([*(other.get("kws") or []), *deleted_kws]))
    other["xkws"] = [k for k in (other.get("xkws") or []) if k not in deleted_kws]
    rules[OTHER_BUCKET] = other
    save_category_rules(order, rules)
    return order


def replace_category_rules(order, buckets) -> list[str]:
    """全量替换分类配置（e2e 快照恢复用）；结构与 load_category_rules 对齐。"""
    rules: dict[str, dict] = {}
    for b in buckets or []:
        if not isinstance(b, dict):
            continue
        n = str(b.get("name") or "").strip()
        if n:
            rules[n] = {"kws": b.get("kws") or [], "xkws": b.get("xkws") or []}
    if OTHER_BUCKET not in rules:
        rules[OTHER_BUCKET] = {"kws": [], "xkws": []}
    order, rules = _normalize_rules(list(order or []), rules)
    save_category_rules(order, rules)
    return order


def load_category_rules() -> tuple[list[str], dict[str, dict]]:
    """读取分类桶规则，返回 (顺序, {桶名: {kws, xkws}})。

    优先级：运行时配置（管理页编辑）→ 参考项目静态资源 → 内置默认。
    """
    data = _load_runtime_categories()
    if data:
        order = [str(n).strip() for n in (data.get("order") or []) if str(n).strip()]
        rules: dict[str, dict] = {}
        for b in data.get("buckets") or []:
            name = str((b or {}).get("name") or "").strip()
            if not name:
                continue
            rules[name] = {
                "kws": [str(k) for k in ((b or {}).get("kws") or [])],
                "xkws": [str(k) for k in ((b or {}).get("xkws") or [])],
            }
        if order and rules:
            order, rules = _normalize_rules(order, rules)
            return order, rules

    cfg = _read_resource("categories", {}) or {}
    spec = ((cfg.get("groups") or {}).get("other") or {})
    order = list(spec.get("order") or DEFAULT_ORDER)
    rules: dict[str, dict] = {}
    for b in spec.get("buckets") or []:
        name = str(b.get("name") or "").strip()
        if not name:
            continue
        rules[name] = {
            "kws": [str(k) for k in (b.get("kws") or [])],
            "xkws": [str(k) for k in (b.get("xkws") or [])],
        }
    if not rules:
        # 必须返回副本：调用方会 insert/删除分类，直接改全局 DEFAULT_ORDER
        # 会污染后续所有加载（测试与运行期都会踩）
        returned = {name: {"kws": list(v[0]), "xkws": list(v[1])}
                    for name, v in DEFAULT_BUCKETS.items()}
        return list(DEFAULT_ORDER), returned
    # 补齐 order 里漏定义的兜底桶
    for name in order:
        rules.setdefault(name, {"kws": [], "xkws": []})
    return order, rules


def bucket_of(name: str, order: list[str], rules: dict[str, dict]) -> str:
    """按分类名归桶；先做成人词排除，再按规则顺序匹配。

    被删除分类的关键词会并入「其它」的 kws，这里优先判定，避免被更靠前的
    宽泛分类（如「电视剧」的「剧」）抢走，保证「删了分类就归其它」。
    """
    n = str(name or "")
    if any(k in n for k in ADULT_KWS):
        return ""
    other_kws = (rules.get(OTHER_BUCKET) or {}).get("kws") or []
    if any(k in n for k in other_kws):
        return OTHER_BUCKET
    for b in order:
        if b == OTHER_BUCKET:
            continue
        rule = rules.get(b) or {}
        kws = rule.get("kws") or []
        if not kws:
            continue
        if any(k in n for k in kws):
            return b
    return OTHER_BUCKET


def is_adult_name(name: str) -> bool:
    nm = str(name or "").lower()
    return any(w in nm for w in ADULT_NAME_HINTS)


def judge_kind(classes: list[tuple[str, str]], site_name: str) -> str:
    """正经/成人判定：分类白名单命中数 >=3，否则看站名兜底。"""
    names = [str(c[1]) for c in classes if c and len(c) > 1]
    hits = sum(1 for n in names if any(w in n for w in LEGIT))
    if hits >= 3:
        return "clean"
    if names:
        return "adult"
    return "adult" if is_adult_name(site_name) else "clean"


def _parse_classes(body: str, typ: int) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    if not body:
        return pairs
    if typ == 0 or body.lstrip().startswith("<"):
        seg = re.search(r"<class>(.*?)</class>", body, re.S)
        text = seg.group(1) if seg else body
        for m in re.finditer(r'<ty\s+id="([^"]+)"\s*>([^<]*)</ty>', text):
            pairs.append((m.group(1).strip(), m.group(2).strip()))
        return pairs
    try:
        data = json.loads(body)
    except json.JSONDecodeError:
        return pairs
    for c in data.get("class") or []:
        if isinstance(c, dict):
            pairs.append((str(c.get("type_id")), str(c.get("type_name") or "")))
    return pairs


def load_class_cache() -> dict[str, list[list[str]]]:
    """合并内置缓存与运行期补测缓存。"""
    merged: dict[str, list[list[str]]] = {}
    for data in (
        _read_resource("classes", {}) or {},
        load_runtime("classes", {}) or {},
    ):
        for api, ent in data.items():
            classes = (ent or {}).get("c") if isinstance(ent, dict) else None
            if classes:
                merged[norm_api(api)] = [[str(a), str(b)] for a, b in classes]
    return merged


def _classes_from_kinds() -> dict[str, list[list[str]]]:
    out: dict[str, list[list[str]]] = {}
    for row in _read_resource("kinds", []) or []:
        api = norm_api(row.get("api") or "")
        classes = row.get("_classes") or []
        if api and classes:
            out[api] = [[str(i), str(n)] for i, n in enumerate(classes)]
    return out


def load_play_probe() -> dict[str, dict]:
    """播放实测结果，支持 {api: {...}} 或 [{api,name,rate,...}] 两种形态。"""
    data = load_runtime("play_probe", None)
    if not data:
        return {}
    out: dict[str, dict] = {}
    if isinstance(data, dict):
        for api, ent in data.items():
            if isinstance(ent, dict):
                out[norm_api(api)] = ent
    elif isinstance(data, list):
        for ent in data:
            if not isinstance(ent, dict):
                continue
            api = norm_api(ent.get("api") or "")
            if api:
                out[api] = ent
    return out


def _merge_agg_sources(order: list[str], rules: dict[str, dict]) -> dict[str, dict]:
    """把参考项目 agg_srcs.json 的「桶 → 源 + tid」展开成按 api 索引的源。"""
    agg = _read_resource("agg_srcs", {}) or {}
    group = (agg.get("other") or {})
    sources: dict[str, dict] = {}
    for bi, bucket in enumerate(group.get("buckets") or []):
        bname = str(bucket.get("name") or "").strip()
        if bname not in order:
            continue
        for si, src in enumerate(bucket.get("srcs") or []):
            api = str(src.get("api") or "").strip()
            if not api:
                continue
            key = norm_api(api)
            s = sources.get(key)
            if not s:
                s = {
                    "api": api,
                    "norm": key,
                    "host": host_of(api),
                    "name": str(src.get("name") or key),
                    "type": int(src.get("type") or 1),
                    "site_key": "",
                    "db_id": None,
                    "total": int(src.get("total") or 0),
                    "alive_ms": 0,
                    "play_rate": 0.0,
                    "play_samples": 0,
                    "origin": "agg",
                    "curated_order": bi * 100 + si,
                    "buckets": {},
                }
                sources[key] = s
            s["buckets"][bname] = {
                "tid": str(src.get("tid") or ""),
                "cname": str(src.get("cname") or ""),
                "q": str(src.get("q") or ""),
                "mode": "t" if "t=" in str(src.get("q") or "") else "all",
            }
    return sources


def _merge_kinds_pool(order: list[str], rules: dict[str, dict],
                      sources: dict[str, dict]) -> int:
    """把参考项目全量测活池（kinds2.json）里 clean 且有分类表的源并入候选池。

    agg_srcs.json 只是参考项目「每桶 18 个精选」，kinds2 里还有 10 来个同样测活
    通过、分类表齐全但没进精选的源（飘零/非凡/淘片/电影天堂/天涯/U酷/百度…）。
    这些源没有逐 tid 探测结果，统一按 mode=all（拉全量后本地按 type_name 过滤），
    作为精选源之后的补充；已存在的源不覆盖（精选的 tid/q 更准）。
    """
    added = 0
    for row in _read_resource("kinds", []) or []:
        if not isinstance(row, dict) or str(row.get("_kind") or "") != "clean":
            continue
        api = str(row.get("api") or "").strip()
        if not api.startswith(("http://", "https://")):
            continue
        key = norm_api(api)
        if key in sources:
            continue
        classes = [str(c) for c in (row.get("_classes") or []) if str(c).strip()]
        if not classes:
            continue
        mapped: dict[str, dict] = {}
        for cname in classes:
            b = bucket_of(cname, order, rules)
            if not b or b in mapped:
                continue
            mapped[b] = {
                "tid": "",
                "cname": cname,
                "q": "ac=videolist&pg={pg}",
                "mode": "all",
            }
        if not mapped:
            continue
        sources[key] = {
            "api": api,
            "norm": key,
            "host": host_of(api),
            "name": str(row.get("name") or key),
            "type": int(row.get("type") or 1),
            "site_key": "",
            "db_id": None,
            "total": int(row.get("_total") or 0),
            "alive_ms": int(row.get("_ms") or 0),
            "play_rate": 0.0,
            "play_samples": 0,
            "origin": "agg_pool",
            "curated_order": 2000,
            "buckets": mapped,
        }
        added += 1
    return added


def _enrich_alive(sources: dict[str, dict]) -> None:
    """补片库量与延迟（ok_api_final 是参考项目的测活快照）。"""
    for row in _read_resource("alive", []) or []:
        key = norm_api(row.get("api") or "")
        s = sources.get(key)
        if not s:
            continue
        s["total"] = max(s["total"], int(row.get("_total") or 0))
        s["alive_ms"] = int(row.get("_ms") or 0)
        s["name"] = s["name"] or str(row.get("name") or "")


def _site_index(db_sites: list[dict]) -> tuple[dict[str, dict], dict[str, dict]]:
    """DB 站点索引：norm_api → 记录 / host → 记录（同 host 只留 API 最长的那条）。"""
    by_api: dict[str, dict] = {}
    by_host: dict[str, dict] = {}
    for row in db_sites:
        api = str(row.get("api") or "")
        if not api.startswith(("http://", "https://")):
            # JS 爬虫（api 是 .js 或 csp_xxx）不参与 HTTP 聚合列表
            continue
        key = norm_api(api)
        rec = {
            "key": str(row.get("key") or ""),
            "name": str(row.get("name") or ""),
            "api": api,
            "type": int(row.get("type") or 1),
            "config_priority": int(row.get("config_priority") or 0),
        }
        by_api.setdefault(key, rec)
        h = host_of(api)
        cur = by_host.get(h)
        if not cur or len(api) > len(cur["api"]):
            by_host[h] = rec
    return by_api, by_host


def build_catalog(
    db_sites: list[dict],
    *,
    fetch_missing_classes: bool = False,
    probe_tids: bool = False,
    timeout: float = 8.0,
) -> dict:
    """构建统一源目录。

    db_sites: [{key,name,type,api,config_priority}]，来自本项目 site 表。
    fetch_missing_classes: 对没有分类缓存的站点在线抓分类表（慢，刷新接口用）。
    probe_tids: 逐个测试「该源的分类 tid 是否生效」，不生效则退全量列表。
    """
    order, rules = load_category_rules()
    sources = _merge_agg_sources(order, rules)
    pool_added = _merge_kinds_pool(order, rules, sources)
    _enrich_alive(sources)

    cache = load_class_cache()
    kinds_classes = _classes_from_kinds()
    for api, classes in kinds_classes.items():
        cache.setdefault(api, classes)

    by_api, by_host = _site_index(db_sites)
    seen_hosts = {s["host"] for s in sources.values()}

    # 1) 参考项目精选源：补上本项目里的 site_key（详情页要靠它走 spider 链路）
    for s in sources.values():
        rec = by_api.get(s["norm"]) or by_host.get(s["host"])
        if rec:
            s["site_key"] = rec["key"]
            s["db_id"] = rec.get("db_id")
            s["name"] = s["name"] or rec["name"]

    # 2) 本项目多出来的 HTTP 站点：按分类表并入各桶，作为低优先级补充。
    #    分类表缺失时并发在线抓——串行抓 100+ 源会把刷新拖成几分钟。
    pending = [(key, rec) for key, rec in by_host.items()
               if key not in seen_hosts and not cache.get(norm_api(rec["api"]))]
    if fetch_missing_classes and pending:
        with ThreadPoolExecutor(max_workers=12) as ex:
            fetched = list(ex.map(
                lambda kr: _fetch_classes(kr[1]["api"], kr[1]["type"], timeout), pending))
        for (key, rec), classes in zip(pending, fetched):
            if classes:
                cache[norm_api(rec["api"])] = [[str(a), str(b)] for a, b in classes]

    extra: list[dict] = []
    for key, rec in by_host.items():
        if key in seen_hosts:
            continue
        api = rec["api"]
        classes = cache.get(norm_api(api)) or []
        if classes:
            if judge_kind(classes, rec["name"]) != "clean":
                continue
        else:
            if is_adult_name(rec["name"]):
                continue

        mapped: dict[str, dict] = {}
        tid_ok: dict[str, bool] = {}
        if probe_tids and classes:
            # 同一源的各分类并发探测；源之间仍串行（probe_tids 默认关闭）
            with ThreadPoolExecutor(max_workers=6) as ex:
                vals = list(ex.map(
                    lambda tc: _tid_works(api, rec["type"], str(tc[0]), timeout), classes))
            tid_ok = {str(tc[0]): ok for tc, ok in zip(classes, vals)}
        for tid, cname in classes:
            b = bucket_of(cname, order, rules)
            if not b or b in mapped:
                continue
            # 站点自己的 tid 未必生效（有的只认全量列表）：探一次，失败就退全量，
            # 运行时不会再为每个分类白试一次 t=。
            mode = "t" if tid_ok.get(str(tid), True) else "all"
            mapped[b] = {
                "tid": str(tid),
                "cname": str(cname),
                "q": (f"ac=videolist&t={tid}&pg={{pg}}" if mode == "t"
                      else "ac=videolist&pg={pg}"),
                "mode": mode,
            }
        src = {
            "api": api,
            "norm": norm_api(api),
            "host": host_of(api),
            "name": rec["name"] or key,
            "type": rec["type"],
            "site_key": rec["key"],
            "db_id": rec.get("db_id"),
            "total": 0,
            "alive_ms": 0,
            "play_rate": 0.0,
            "play_samples": 0,
            "origin": "db",
            "curated_order": 5000,
            "buckets": mapped,
        }
        sources[src["norm"]] = src
        extra.append(src)
        seen_hosts.add(key)

    # 3) 播放实测优选：rate>=0.5 优先，未测过的排在测过但不合格的后面
    probe = load_play_probe()
    for key, s in sources.items():
        q = probe.get(key) or {}
        s["play_rate"] = float(q.get("rate") or 0)
        s["play_samples"] = int(q.get("n") or 0)

    origin_rank = {"agg": 0, "agg_pool": 1, "db": 2}

    def score(s: dict) -> tuple:
        return (
            -(1 if s["play_rate"] >= 0.5 else 0),
            -s["play_rate"],
            origin_rank.get(s["origin"], 9),
            s["curated_order"],
            -s["total"],
        )

    all_sorted = sorted(sources.values(), key=score)

    buckets_out: list[dict] = []
    for b in order:
        srcs = [s for s in all_sorted if b in s.get("buckets", {})]
        # 「其它」没有正向关键词，只收有明确兜底映射的源；没有就留空
        if not srcs:
            continue
        buckets_out.append({
            "name": b,
            "kws": (rules.get(b) or {}).get("kws") or [],
            "xkws": (rules.get(b) or {}).get("xkws") or [],
            "srcs": [s["api"] for s in srcs],
        })

    catalog = {
        "version": 1,
        "built_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "order": order,
        "buckets": buckets_out,
        "all_srcs": [s["api"] for s in all_sorted if s.get("buckets") or s["origin"] == "agg"],
        "sources": {s["norm"]: s for s in all_sorted},
        "counts": {
            "total": len(all_sorted),
            "agg": sum(1 for s in all_sorted if s["origin"] == "agg"),
            "agg_pool": sum(1 for s in all_sorted if s["origin"] == "agg_pool"),
            "db": sum(1 for s in all_sorted if s["origin"] == "db"),
            "classified_extra": len(extra),
            "pool_added": pool_added,
        },
    }
    save_runtime("catalog", catalog)
    # 运行期补测的分类表一并落盘，下次构建直接复用
    if fetch_missing_classes:
        save_runtime("classes", {k: {"t": time.time(), "c": v} for k, v in cache.items()})
    logger.info(
        "聚合源目录已生成：{} 个源（参考精选 {} / 参考池 {} / 本项目补充 {}），{} 个分类桶",
        catalog["counts"]["total"], catalog["counts"]["agg"],
        catalog["counts"]["agg_pool"], catalog["counts"]["db"], len(buckets_out),
    )
    return catalog


def _count_items(body: str, typ: int) -> int:
    if not body:
        return 0
    if typ == 0 or body.lstrip().startswith("<"):
        return len(re.findall(r"<video>", body))
    try:
        return len(json.loads(body).get("list") or [])
    except (json.JSONDecodeError, AttributeError):
        return 0


def _tid_works(api: str, typ: int, tid: str, timeout: float) -> bool:
    """测试该源是否认 t=<tid>（返回非空列表）。"""
    from spider.http_sync import http_get_sync

    if not tid:
        return False
    sep = "&" if "?" in api else "?"
    tail = "&at=xml" if typ == 0 else ""
    url = f"{api.split('?')[0]}{sep}ac=videolist&t={tid}&pg=1{tail}"
    try:
        body = http_get_sync(url, timeout=timeout, headers={"User-Agent": UA})
    except Exception:
        return False
    return _count_items(body, typ) > 0


def _fetch_classes(api: str, typ: int, timeout: float) -> list[tuple[str, str]]:
    """抓站点分类表：先裸 api，再 ac=list；失败返回空。"""
    from spider.http_sync import http_get_sync

    sep = "&" if "?" in api else "?"
    urls = [api, api + sep + ("ac=list&at=xml" if typ == 0 else "ac=list")]
    for url in urls:
        for _ in range(2):
            try:
                body = http_get_sync(url, timeout=timeout, headers={"User-Agent": UA})
            except Exception:
                continue
            pairs = _parse_classes(body, typ)
            if pairs:
                return pairs[:80]
    return []


def load_catalog() -> dict | None:
    return load_runtime("catalog", None)


def catalog_stale(max_age: float = 3600) -> bool:
    return runtime_age("catalog") > max_age


def source_by_api(catalog: dict, api: str) -> dict | None:
    return (catalog.get("sources") or {}).get(norm_api(api))


def bucket_sources(catalog: dict, bucket: str, limit: int | None = None) -> list[dict]:
    srcs = (catalog.get("sources") or {})
    names = []
    if bucket and bucket != "全部":
        for b in catalog.get("buckets") or []:
            if b.get("name") == bucket:
                names = b.get("srcs") or []
                break
    else:
        names = catalog.get("all_srcs") or []
    # bucket.srcs 里存的是原始 api，sources 以归一化 api 为键
    out = [srcs[k] for k in (norm_api(api) for api in names) if k in srcs]
    return out[:limit] if limit else out
