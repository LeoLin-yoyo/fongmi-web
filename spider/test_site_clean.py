"""站点 api/ext 首尾空格归一化。

订阅配置里常见 ``"api": "https://x/api.php/provide/vod "``（末尾多一个空格），
不清理会拼出 ``.../vod%20?ac=detail`` 这种 URL，上游直接 404，详情页永远空。
"""
from model.bean import Site
from spider.engine import _SpiderInstance
from spider.http_spider import HttpSpider


def test_site_strips_api_and_ext():
    s = Site(key="k", api="  https://x/api.php/provide/vod  ", ext="  {}  ")
    assert s.api == "https://x/api.php/provide/vod"
    assert s.ext == "{}"


def test_site_keeps_dict_ext():
    s = Site(key="k", api=" https://x/vod ", ext={"a": 1})
    assert s.api == "https://x/vod"
    assert s.ext == {"a": 1}


def test_http_spider_builds_clean_url():
    sp = HttpSpider("https://x/api.php/provide/vod ")
    url = sp._build_url({"ac": "detail", "ids": "1"})
    assert "%20" not in url
    assert url == "https://x/api.php/provide/vod?ac=detail&ids=1"


def test_spider_instance_strips():
    inst = _SpiderInstance(1, " https://x/vod ", " {} ", "")
    assert inst.api == "https://x/vod"
    assert inst.ext == "{}"
