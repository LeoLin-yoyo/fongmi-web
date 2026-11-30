"""直播聚合测试：频道归并、分类、订阅解析、测活优选与使用端过滤。"""
import pytest

from livehub import catalog as lc


@pytest.fixture
def live_db(tmp_path, monkeypatch):
    monkeypatch.setattr(lc, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(lc, "LIVE_DB", str(tmp_path / "live.db"))
    return tmp_path


class TestCanon:
    def test_cctv_variants(self):
        for name in ("CCTV-1", "CCTV1", "CCTV-1综合", "CCTV-1HD", "cctv 1"):
            assert lc.canon(name) == "cctv1"
        assert lc.canon("CCTV-5+") == "cctv5+"

    def test_traditional_and_quality(self):
        assert lc.canon("鳳凰衛視資訊台") == lc.canon("凤凰卫视资讯台")
        assert lc.canon("湖南卫视高清") == lc.canon("湖南卫视")


class TestClassify:
    def test_groups(self):
        assert lc.classify("CCTV-1") == "央视"
        assert lc.classify("湖南卫视") == "卫视"
        assert lc.classify("凤凰卫视资讯台") == "港澳台"
        assert lc.classify("中天新闻") == "港澳台"
        assert lc.classify("美国之音") == "国际"
        assert lc.classify("某地方台") == "其他"

    def test_hk_deny_noise(self):
        # 「凤凰传奇」不是港澳台频道（HK_TW_DENY 排除）
        assert lc.classify("凤凰传奇") != "港澳台"


class TestMerge:
    def test_merge_same_channel_routes(self):
        rows = [
            {"name": "CCTV-1", "url": "http://a/1.m3u8"},
            {"name": "CCTV1综合", "url": "http://b/1.m3u8"},
            {"name": "CCTV-1", "url": "http://a/1.m3u8"},  # 重复线路
        ]
        merged = lc.merge_channels(rows)
        ch = merged["cctv1"]
        assert len(ch["routes"]) == 2
        assert lc.display_name("cctv1", ch["names"]) == "CCTV-1"

    def test_non_http_filtered(self):
        merged = lc.merge_channels([
            {"name": "CCTV-1", "url": "rtmp://x/1"},
            {"name": "CCTV-2", "url": "http://x/2.m3u8"},
        ])
        assert "cctv1" not in merged
        assert "cctv2" in merged


class TestBuildCatalog:
    def test_groups_and_limits(self, live_db):
        rows = [{"name": "CCTV-1", "url": "http://a/1.m3u8"},
                {"name": "湖南卫视", "url": "http://b/1.m3u8"}]
        cat = lc.build_catalog(rows)
        assert cat["counts"]["channels"] == 2
        names = [c["name"] for c in cat["channels"]]
        assert "CCTV-1" in names and "湖南卫视" in names

    def test_route_host_diversity(self, live_db):
        # 同域名最多 2 条候选，避免候选被单一死域名占满
        rows = [{"name": "CCTV-1", "url": f"http://same.com/{i}.m3u8"} for i in range(8)]
        cat = lc.build_catalog(rows)
        ch = next(c for c in cat["channels"] if c["key"] == "cctv1")
        assert len(ch["routes"]) == 2


class TestParse:
    def test_m3u_relative(self):
        text = '#EXTM3U\n#EXTINF:-1 group-title="央视",CCTV-1\nlive/cctv1.m3u8\n'
        rows = lc.parse_live_text(text, base_url="http://example.com/tv/list.m3u")
        assert rows == [{"name": "CCTV-1", "url": "http://example.com/tv/live/cctv1.m3u8",
                         "grp": "央视"}]

    def test_txt(self):
        text = "央视,#genre#\nCCTV-1,http://a/1.m3u8\nCCTV-2,http://a/2.m3u8#http://b/2.m3u8\n"
        rows = lc.parse_live_text(text)
        assert [r["name"] for r in rows] == ["CCTV-1", "CCTV-2", "CCTV-2"]
        assert len(rows) == 3


class TestProbeAndPlayable:
    def test_probe_filters_unplayable(self, live_db, monkeypatch):
        rows = [
            {"name": "CCTV-1", "url": "http://ok/1.m3u8"},
            {"name": "CCTV-2", "url": "http://bad/2.m3u8"},
        ]
        cat = lc.build_catalog(rows)

        async def fake_probe(client, url):
            return (url.startswith("http://ok/"), 50)

        monkeypatch.setattr(lc, "_probe_route", fake_probe)
        import asyncio
        out = asyncio.run(lc.probe_channels(cat, limit=10, routes_per_channel=8))
        assert out["tested"] == 2
        assert out["ok"] == 1

        playable = lc.playable_catalog(cat)
        names = [c["name"] for g in playable["groups"] for c in g["channels"]]
        assert names == ["CCTV-1"]
        assert playable["counts"]["channels"] == 1

    def test_untested_not_exposed(self, live_db):
        rows = [{"name": "CCTV-1", "url": "http://ok/1.m3u8"}]
        cat = lc.build_catalog(rows)
        playable = lc.playable_catalog(cat)
        # 未测活的线路不进入使用端
        assert playable["counts"]["channels"] == 0
