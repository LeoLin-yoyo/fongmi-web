"""聚合目录/列表核心逻辑测试：分类归桶、mode 过滤、资源合并与 API 契约。

只测纯逻辑与目录构建，不发真实网络请求；聚合运行时的真实链路由 e2e 覆盖。
"""
import asyncio

import pytest

from aggregator import catalog as cat
from aggregator.aggregate import Aggregator, _norm_name, _type_ok
from aggregator.aggregate import aggregator


@pytest.fixture
def agg_db(tmp_path, monkeypatch):
    """把运行期缓存（catalog/classes/play_probe）隔离到临时目录。"""
    monkeypatch.setattr(cat, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(cat, "AGG_DB", str(tmp_path / "agg.db"))
    return tmp_path


@pytest.fixture
def resources(monkeypatch):
    """拦截静态资源读取，测试内按需注入。"""
    data: dict = {}

    def fake_read(name, default=None):
        return data.get(name, default)

    monkeypatch.setattr(cat, "_read_resource", fake_read)
    return data


def _order_rules():
    return cat.load_category_rules()


class TestNormalize:
    def test_norm_api_strips_query_slash_and_case(self):
        assert (cat.norm_api("https://API.Example.com/api.php/provide/vod/?ac=list")
                == "https://api.example.com/api.php/provide/vod")

    def test_norm_name_ignores_symbols_and_case(self):
        assert _norm_name("凡人修仙传 第二季!") == _norm_name("凡人修仙传第二季")


class TestBucketOf:
    def test_common_categories(self):
        order, rules = _order_rules()
        assert cat.bucket_of("电影片", order, rules) == "电影"
        assert cat.bucket_of("动作片", order, rules) == "电影"
        assert cat.bucket_of("连续剧", order, rules) == "电视剧"
        assert cat.bucket_of("国产动漫", order, rules) == "动漫"
        assert cat.bucket_of("体育", order, rules) == "其它"

    def test_adult_category_excluded(self):
        order, rules = _order_rules()
        assert cat.bucket_of("福利视频", order, rules) == ""
        assert cat.bucket_of("三级片", order, rules) == ""


class TestTypeFilter:
    BUCKET = {"kws": ["电影", "片"], "xkws": ["动漫"]}

    def test_all_mode_requires_positive_match(self):
        assert _type_ok({"type_name": "电影"}, self.BUCKET) is True
        assert _type_ok({"type_name": "动作片"}, self.BUCKET) is True
        # 全量列表里「动作」这种细分名不属于电影桶
        assert _type_ok({"type_name": "动作"}, self.BUCKET) is False

    def test_exclude_only_mode_keeps_subtypes(self):
        # 源已按 t=<tid> 返回该分类，细分名不能再被正向关键词误杀
        assert _type_ok({"type_name": "动作"}, self.BUCKET, exclude_only=True) is True
        assert _type_ok({"type_name": "动漫电影"}, self.BUCKET, exclude_only=True) is False

    def test_missing_type_name_kept(self):
        assert _type_ok({"type_name": ""}, self.BUCKET) is True

    def test_other_inherited_kws_override_excludes(self):
        # 删除「短剧」后关键词并入「其它」：命中继承词时不被「剧」排除
        other = {"name": cat.OTHER_BUCKET, "kws": ["短剧"],
                 "xkws": ["电影", "剧", "动漫"]}
        assert _type_ok({"type_name": "微短剧"}, other) is True
        assert _type_ok({"type_name": "连续剧"}, other) is False


class TestSourceMerge:
    def test_agg_srcs_mode_and_query(self, resources):
        resources["agg_srcs"] = {"other": {"buckets": [
            {"name": "电影", "srcs": [
                {"api": "https://a.com/api.php/provide/vod/", "name": "A", "type": 1,
                 "tid": "1", "cname": "电影", "q": "ac=videolist&t=1&pg={pg}"},
                {"api": "https://b.com/api.php/provide/vod/", "name": "B", "type": 1,
                 "tid": "2", "cname": "电影", "q": "ac=videolist&pg={pg}"},
            ]},
        ]}}
        order, _ = _order_rules()
        sources = cat._merge_agg_sources(order, {})
        a = sources["https://a.com/api.php/provide/vod"]
        b = sources["https://b.com/api.php/provide/vod"]
        assert a["buckets"]["电影"]["mode"] == "t"
        assert a["buckets"]["电影"]["tid"] == "1"
        assert b["buckets"]["电影"]["mode"] == "all"

    def test_kinds_pool_adds_clean_and_skips_existing(self, resources):
        resources["kinds"] = [
            {"api": "https://b.com/api.php/provide/vod/", "name": "B", "type": 1,
             "_kind": "clean", "_classes": ["电影", "连续剧", "综艺"], "_total": 100},
            {"api": "https://adult.com/api.php/provide/vod/", "name": "X", "type": 1,
             "_kind": "adult", "_classes": ["福利"], "_total": 10},
            {"api": "https://a.com/api.php/provide/vod/", "name": "A", "type": 1,
             "_kind": "clean", "_classes": ["电影"], "_total": 50},
        ]
        order, rules = _order_rules()
        sources = {"https://a.com/api.php/provide/vod": {"origin": "agg", "buckets": {}}}
        added = cat._merge_kinds_pool(order, rules, sources)
        assert added == 1
        b = sources["https://b.com/api.php/provide/vod"]
        assert b["origin"] == "agg_pool"
        assert {"电影", "电视剧", "综艺"} <= set(b["buckets"])
        assert "https://adult.com/api.php/provide/vod" not in sources

    def test_build_catalog_merges_agg_pool_and_db(self, agg_db, resources, monkeypatch):
        resources["agg_srcs"] = {"other": {"buckets": [
            {"name": "电影", "srcs": [
                {"api": "https://a.com/api.php/provide/vod/", "name": "A", "type": 1,
                 "tid": "1", "cname": "电影", "q": "ac=videolist&t=1&pg={pg}"},
            ]},
        ]}}
        resources["kinds"] = [
            {"api": "https://b.com/api.php/provide/vod/", "name": "B", "type": 1,
             "_kind": "clean", "_classes": ["电影"], "_total": 100},
        ]
        monkeypatch.setattr(cat, "load_class_cache", lambda: {})
        monkeypatch.setattr(cat, "load_play_probe",
                            lambda: {"https://a.com/api.php/provide/vod": {"rate": 1.0, "n": 2}})
        db_sites = [
            {"key": "k_a", "name": "A站", "type": 1,
             "api": "https://a.com/api.php/provide/vod/", "config_priority": 1},
            {"key": "k_c", "name": "C站", "type": 1,
             "api": "https://c.com/api.php/provide/vod/", "config_priority": 1},
        ]
        catalog = cat.build_catalog(db_sites, fetch_missing_classes=False)
        sources = catalog["sources"]
        a = sources["https://a.com/api.php/provide/vod"]
        assert a["origin"] == "agg"
        assert a["site_key"] == "k_a"          # 参考项目的源补上本项目站点 key
        assert a["play_rate"] == 1.0
        assert catalog["counts"] == {
            "total": 3, "agg": 1, "agg_pool": 1, "db": 1,
            "classified_extra": 1, "pool_added": 1,
        }
        assert "电影" in [b["name"] for b in catalog["buckets"]]

    def test_build_catalog_skips_adult_db_site(self, agg_db, resources, monkeypatch):
        resources["agg_srcs"] = {"other": {"buckets": []}}
        resources["kinds"] = []
        monkeypatch.setattr(cat, "load_class_cache", lambda: {})
        monkeypatch.setattr(cat, "load_play_probe", lambda: {})
        db_sites = [
            {"key": "k_x", "name": "杏吧影院", "type": 1,
             "api": "https://x.com/api.php/provide/vod/", "config_priority": 1},
        ]
        catalog = cat.build_catalog(db_sites, fetch_missing_classes=False)
        assert catalog["counts"]["total"] == 0


class TestListBucket:
    def _catalog(self):
        return {
            "buckets": [{"name": "电影", "kws": ["电影", "片"], "xkws": ["动漫"],
                         "srcs": ["https://a.com/api.php/provide/vod",
                                  "https://b.com/api.php/provide/vod"]}],
            "all_srcs": ["https://a.com/api.php/provide/vod",
                         "https://b.com/api.php/provide/vod"],
            "sources": {
                "https://a.com/api.php/provide/vod": {
                    "api": "https://a.com/api.php/provide/vod", "name": "A",
                    "type": 1, "site_key": "k_a", "play_rate": 1.0,
                    "buckets": {"电影": {"tid": "1", "q": "ac=videolist&t=1&pg={pg}", "mode": "t"}},
                },
                "https://b.com/api.php/provide/vod": {
                    "api": "https://b.com/api.php/provide/vod", "name": "B",
                    "type": 1, "site_key": "k_b", "play_rate": 0.0,
                    "buckets": {"电影": {"tid": "", "q": "ac=videolist&pg={pg}", "mode": "all"}},
                },
            },
        }

    def test_interleave_dedup_and_mode_filter(self, agg_db, monkeypatch):
        agg = Aggregator()
        catalog = self._catalog()

        async def fake_catalog(refresh=False):
            return catalog

        async def fake_pull(src, query, timeout=6.0):
            if src["name"] == "A":
                return ([
                    {"vod_id": "1", "vod_name": "同名片", "type_name": "动作"},
                    {"vod_id": "2", "vod_name": "甲", "type_name": "电影"},
                ], 1)
            return ([
                {"vod_id": "9", "vod_name": "同名片", "type_name": "电影"},
                {"vod_id": "10", "vod_name": "乙", "type_name": "动作"},
            ], 1)

        monkeypatch.setattr(agg, "get_catalog", fake_catalog)
        monkeypatch.setattr(agg, "_pull", fake_pull)
        body = asyncio.run(agg.list_bucket("电影", 1))
        names = [x["vod_name"] for x in body["list"]]
        # 同名去重（A 优先，因为 mode=t + play_rate 高）
        assert names.count("同名片") == 1
        assert body["list"][0]["_site_key"] == "k_a"
        # A 是 mode=t：type_name=动作 不被误杀；B 是 mode=all：动作 被过滤
        assert "甲" in names
        assert "乙" not in names


    def test_no_site_key_returns_empty_body(self, agg_db, monkeypatch):
        """还没导入订阅时（参考源都拿不到 site_key），应返回空列表而不是 500。"""
        agg = Aggregator()
        api = "https://a.com/api.php/provide/vod"
        catalog = {
            "sources": {
                api: {"api": api, "name": "A", "type": 1, "site_key": "",
                      "play_rate": 0.0,
                      "buckets": {"电影": {"tid": "1",
                                        "q": "ac=videolist&t=1&pg={pg}",
                                        "mode": "t"}}},
            },
            "buckets": [{"name": "电影", "srcs": [api]}],
            "all_srcs": [api],
        }

        async def fake_catalog(refresh=False):
            return catalog

        monkeypatch.setattr(agg, "get_catalog", fake_catalog)
        for bucket in ("电影", "全部"):
            body = asyncio.run(agg.list_bucket(bucket, 1))
            assert body["list"] == []
            assert body["pagecount"] == 0
            assert body["sources"] == 0


class TestCategoryRules:
    """分类桶自定义：增删改、关键词规则、其它兜底保护。"""

    @pytest.fixture
    def rules_db(self, agg_db, monkeypatch):
        # 不依赖静态 resources/categories.json，走内置 DEFAULT_BUCKETS 兜底
        monkeypatch.setattr(cat, "_read_resource", lambda name, default=None: default)
        return agg_db

    def test_add_update_delete(self, rules_db):
        order = cat.add_category("短剧", ["短剧", " 短剧 "], [])
        assert order[-1] == cat.OTHER_BUCKET
        assert "短剧" in order

        order, rules = cat.load_category_rules()
        assert rules["短剧"]["kws"] == ["短剧"]          # 去重去空
        assert cat.bucket_of("爽文短剧", order, rules) == "短剧"

        cat.update_category("短剧", "微短剧", ["微短剧"], ["动漫"])
        order, rules = cat.load_category_rules()
        assert "微短剧" in order and "短剧" not in rules
        assert rules["微短剧"]["kws"] == ["微短剧"]
        assert rules["微短剧"]["xkws"] == ["动漫"]
        # 排除词作用于列表条目过滤（bucket_of 只做正向归桶）
        assert _type_ok({"type_name": "动漫微短剧"},
                        {"kws": ["微短剧"], "xkws": ["动漫"]}) is False
        assert _type_ok({"type_name": "爽文微短剧"},
                        {"kws": ["微短剧"], "xkws": ["动漫"]}) is True

        cat.delete_category("微短剧")
        order, rules = cat.load_category_rules()
        assert "微短剧" not in rules
        # 删除后该分类内容归入「其它」
        assert cat.bucket_of("微短剧", order, rules) == cat.OTHER_BUCKET

    def test_other_is_protected(self, rules_db):
        with pytest.raises(ValueError):
            cat.add_category(cat.OTHER_BUCKET, ["其它"], [])
        with pytest.raises(ValueError):
            cat.delete_category(cat.OTHER_BUCKET)
        with pytest.raises(ValueError):
            cat.update_category(cat.OTHER_BUCKET, "别的", [], [])

    def test_duplicate_name_rejected(self, rules_db):
        cat.add_category("短剧", ["短剧"], [])
        with pytest.raises(ValueError):
            cat.add_category("短剧", ["短剧"], [])

    def test_empty_kws_rejected(self, rules_db):
        with pytest.raises(ValueError):
            cat.add_category("空分类", [], [])

    def test_delete_removes_kws_from_other_xkws(self, rules_db):
        # 模拟「其它」排除词里包含待删分类的关键词
        cat.update_category(cat.OTHER_BUCKET, cat.OTHER_BUCKET, [], ["短剧", "其它词"])
        cat.add_category("短剧", ["短剧"], [])
        cat.delete_category("短剧")
        _, rules = cat.load_category_rules()
        assert rules[cat.OTHER_BUCKET]["xkws"] == ["其它词"]

    def test_recreate_category_takes_kws_back(self, rules_db):
        cat.add_category("短剧", ["短剧"], [])
        cat.delete_category("短剧")
        order, rules = cat.load_category_rules()
        assert cat.bucket_of("短剧", order, rules) == cat.OTHER_BUCKET
        assert "短剧" in rules[cat.OTHER_BUCKET]["kws"]

        cat.add_category("短剧", ["短剧"], [])
        order, rules = cat.load_category_rules()
        assert cat.bucket_of("短剧", order, rules) == "短剧"
        assert "短剧" not in rules[cat.OTHER_BUCKET]["kws"]

    def test_replace_rules_restores_snapshot(self, rules_db):
        cat.add_category("短剧", ["短剧"], [])
        order, rules = cat.load_category_rules()
        snapshot = [{"name": n, "kws": rules[n]["kws"], "xkws": rules[n]["xkws"]}
                    for n in order]
        cat.delete_category("短剧")
        cat.replace_category_rules([b["name"] for b in snapshot], snapshot)
        order2, rules2 = cat.load_category_rules()
        assert "短剧" in order2
        assert rules2["短剧"]["kws"] == ["短剧"]


class TestAggApi:
    def test_status_and_classes(self, client, monkeypatch):
        async def fake_catalog(refresh=False):
            return {"counts": {"total": 3}, "built_at": "2026-11-29 20:00:00",
                    "buckets": [{"name": "电影", "srcs": ["a", "b"]}]}

        monkeypatch.setattr(aggregator, "get_catalog", fake_catalog)
        monkeypatch.setattr(cat, "load_play_probe",
                            lambda: {"a": {"rate": 1.0}, "b": {"rate": 0.0}})

        status = client.get("/api/agg/status")
        assert status.status_code == 200
        payload = status.json()
        assert payload["counts"]["total"] == 3
        assert payload["probe"] == {"tested": 2, "playable": 1}

        classes = client.get("/api/agg/classes")
        assert classes.status_code == 200
        assert classes.json()["class"][0] == {"type_id": "全部", "type_name": "全部"}
        assert classes.json()["class"][1]["type_name"] == "电影"

    def test_list_and_search(self, client, monkeypatch):
        async def fake_list(bucket, pg=1):
            return {"list": [{"vod_name": "x"}], "page": pg, "pagecount": 2}

        async def fake_search(wd, pg=1):
            return {"list": [{"vod_name": wd}], "page": pg, "pagecount": 1}

        monkeypatch.setattr(aggregator, "list_bucket", fake_list)
        monkeypatch.setattr(aggregator, "search", fake_search)

        listed = client.get("/api/agg/list", params={"bucket": "电影", "pg": 2})
        assert listed.status_code == 200
        assert listed.json()["page"] == 2

        searched = client.get("/api/agg/search", params={"wd": "凡人修仙传"})
        assert searched.status_code == 200
        assert searched.json()["list"][0]["vod_name"] == "凡人修仙传"

    def test_search_requires_keyword(self, client):
        assert client.get("/api/agg/search", params={"wd": "  "}).status_code == 400

    def test_categories_crud(self, client, monkeypatch, agg_db):
        async def fake_catalog(refresh=False):
            return {"counts": {"total": 1},
                    "buckets": [{"name": cat.OTHER_BUCKET, "srcs": ["a"]}]}

        async def fake_rebuild():
            return {"counts": {"total": 1}}

        monkeypatch.setattr(aggregator, "get_catalog", fake_catalog)
        monkeypatch.setattr(aggregator, "rebuild_catalog", fake_rebuild)
        # 不依赖静态分类资源，走内置默认桶
        monkeypatch.setattr(cat, "_read_resource", lambda name, default=None: default)

        got = client.get("/api/agg/categories")
        assert got.status_code == 200
        data = got.json()
        assert data["buckets"][-1]["name"] == cat.OTHER_BUCKET
        assert data["buckets"][-1]["deletable"] is False

        added = client.post("/api/agg/categories",
                            json={"name": "短剧", "kws": ["短剧"]})
        assert added.status_code == 200
        assert "短剧" in added.json()["order"]

        updated = client.put("/api/agg/categories/短剧",
                             json={"name": "微短剧", "kws": ["微短剧"]})
        assert updated.status_code == 200
        assert "微短剧" in updated.json()["order"]

        deleted = client.delete("/api/agg/categories/微短剧")
        assert deleted.status_code == 200

        protected = client.delete(f"/api/agg/categories/{cat.OTHER_BUCKET}")
        assert protected.status_code == 400

    def test_catalog_endpoint(self, client, monkeypatch):
        async def fake_catalog(refresh=False):
            return {
                "built_at": "2026-11-29 20:00:00",
                "counts": {"total": 1},
                "order": ["电影"],
                "buckets": [{"name": "电影", "kws": ["电影"], "xkws": ["动漫"],
                             "srcs": ["https://a.com/api.php/provide/vod"]}],
                "sources": {
                    "https://a.com/api.php/provide/vod": {
                        "api": "https://a.com/api.php/provide/vod", "name": "A",
                        "origin": "agg", "site_key": "k_a", "type": 1,
                        "total": 100, "play_rate": 1.0, "play_samples": 2,
                        "buckets": {"电影": {"mode": "t", "tid": "1", "cname": "电影"}},
                    },
                },
            }

        monkeypatch.setattr(aggregator, "get_catalog", fake_catalog)
        monkeypatch.setattr(cat, "load_play_probe",
                            lambda: {"https://a.com/api.php/provide/vod": {"rate": 1.0}})

        res = client.get("/api/agg/catalog")
        assert res.status_code == 200
        payload = res.json()
        assert payload["buckets"][0]["sources"][0]["mode"] == "t"
        assert payload["sources"][0]["bucket_names"] == ["电影"]
        assert payload["probe"] == {"tested": 1, "playable": 1}
