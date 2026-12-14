import json
from types import SimpleNamespace
from unittest.mock import AsyncMock
from urllib.parse import quote

import pytest
from deep_extract.cache_store import CacheStore
from deep_extract.config_models import Config
from deep_extract.detection import detect_links, weibo_mid
from deep_extract.extractors import bilibili, external, generic, github, web_platforms, weibo, x_twitter
from deep_extract.network import Payload, SourceError, public_url
from deep_extract.plugin import Plugin
from deep_extract.processors.language import language
from deep_extract.service import ExtractionService, is_short


def test_weibo_bid_and_languages():
    desktop = "https://weibo.com/123/AbC12"
    mobile = f"https://m.weibo.cn/status/{weibo_mid(desktop)}"
    assert detect_links(desktop)[0].doc_id == detect_links(mobile)[0].doc_id
    assert weibo_mid("https://m.weibo.cn/status/123") == "123"
    assert language("これは日本語です") == "ja"
    assert language("한국어 테스트") == "ko"
    assert language("plain English text") == "foreign"


@pytest.mark.asyncio
async def test_weibo_mobile_article_uses_public_desktop_article():
    mobile = "https://card.weibo.com/article/m/show/id/2309405021671357546753"
    desktop = "https://weibo.com/ttarticle/p/show?id=2309405021671357546753"
    config = Config()
    payload = Payload(
        desktop,
        b'<div class="WB_artical"><div class="title">Title</div><span class="author1">Author</span>'
        b'<div class="WB_editor_iframe_new"><p>Article body</p><img src="https://example.org/pic.jpg">'
        b"</div></div>",
        "text/html",
    )
    network = SimpleNamespace(fetch=AsyncMock(return_value=payload))
    service = ExtractionService(config.sources, config.limits, None, network, None)
    target = service.matches(mobile)[0]
    assert target.doc_id == service.matches(desktop)[0].doc_id
    assert target.doc_id != service.matches(mobile + "#comment-42")[0].doc_id
    assert not service.matches("https://card.weibo.com/article/m/show/id/not-an-id")
    doc = await weibo.extract(target, network)
    assert network.fetch.await_args.args == ("weibo", desktop)
    assert doc.url == mobile
    assert (doc.title, doc.author, doc.text) == ("Title", "Author", "Article body")
    assert doc.media[0].url == "https://example.org/pic.jpg"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "short_url,destination",
    [
        ("https://bili2233.cn/av2", "https://www.bilibili.com/video/av2"),
        ("https://xhslink.cn/o/example", "https://www.xiaohongshu.com/explore/abc?xsec_token=fixture"),
    ],
)
async def test_verified_short_domains_resolve_to_same_platform(tmp_path, short_url, destination):
    config = Config()
    network = SimpleNamespace(fetch=AsyncMock(return_value=Payload(destination, b"", "")))
    service = ExtractionService(config.sources, config.limits, None, network, CacheStore(tmp_path))
    target = service.matches(short_url)[0]
    assert is_short(target)
    resolved = await service.resolve(target)
    assert resolved == service.matches(destination)[0]
    allowed = network.fetch.await_args.kwargs["allowed"]
    assert allowed("www.bilibili.com" if target.platform == "bilibili" else "www.xiaohongshu.com")
    assert not allowed("unrelated.example")


def test_token_is_preserved_in_fetch_target_but_redacted_publicly():
    target = detect_links("https://www.xiaohongshu.com/explore/a?xsec_token=keep&xsec_source=pc")[0]
    assert "xsec_token=keep" in target.url
    assert public_url(target.url) == "https://www.xiaohongshu.com/explore/a"


@pytest.mark.asyncio
async def test_xiaohongshu_state_preserves_upstream_token():
    target = detect_links("https://www.xiaohongshu.com/explore/abc?xsec_token=sample")[0]
    note = {"noteId": "abc", "title": "A note", "desc": "Public content"}
    note["imageList"] = [{"urlPre": "https://media.example/preview.png"}]
    state = json.dumps({"note": note})
    network = SimpleNamespace(
        fetch=AsyncMock(
            return_value=Payload(
                target.url, f"<script>window.__INITIAL_STATE__={state};</script>".encode(), "text/html"
            )
        )
    )
    doc = await web_platforms.xiaohongshu(target, network)
    assert network.fetch.call_args.args[1].endswith("xsec_token=sample")
    assert doc.text == "Public content"
    assert [item.url for item in doc.media] == ["https://media.example/preview.png"]
    assert "xsec_token" not in doc.url


@pytest.mark.asyncio
async def test_xiaoheihe_partial_share_uses_structured_content():
    target = detect_links("https://www.xiaoheihe.cn/app/bbs/link/12")[0]
    page = Payload(target.url, b'<meta property="og:description" content="partial">', "text/html")
    link = {
        "title": "Post",
        "user": {"username": "Author"},
        "content": [{"text": "Full body"}, {"text": None, "image_url": "https://media.example/photo.png"}],
    }
    data = Payload(target.url, json.dumps({"result": {"link": link}}).encode(), "application/json")
    network = SimpleNamespace(fetch=AsyncMock(side_effect=[page, data]))
    doc = await generic.xiaoheihe(target, network)
    assert (doc.title, doc.author, doc.text) == ("Post", "Author", "Full body")
    assert doc.metadata["content_kind"] == "gallery"
    assert doc.media[0].url == "https://media.example/photo.png"


@pytest.mark.asyncio
async def test_douyin_encoded_state_selects_target_and_keeps_zero_counts():
    target = detect_links("https://www.douyin.com/?modal_id=42")[0]
    item = {
        "aweme_id": 42,
        "desc": "Requested video",
        "video": {
            "cover": {"urlList": ["https://media.example/cover.jpg"]},
            "playAddr": {"url_list": ["https://media.example/video.mp4"]},
        },
        "statistics": {"digg_count": 0, "commentCount": 3, "collect_count": 0, "share_count": 0},
    }
    encoded = quote(json.dumps([item, {"aweme_id": 43, "desc": "Other video"}]))
    payload = Payload(target.url, f'<script id="RENDER_DATA">{encoded}</script>'.encode(), "text/html")
    doc = await web_platforms.douyin(target, SimpleNamespace(fetch=AsyncMock(return_value=payload)))
    assert doc.text == "Requested video"
    assert [media.kind for media in doc.media] == ["image", "video"]
    assert [doc.metadata[key] for key in ("likes", "replies", "favorite", "shares")] == [0, 3, 0, 0]


@pytest.mark.asyncio
async def test_zhihu_column_uses_mirror_and_keeps_original_link():
    target = detect_links("https://zhuanlan.zhihu.com/p/123")[0]
    mirror = "https://zhuanlan.fxzhihu.com/p/123?redirect=false"
    body = b'<span class="AuthorInfo-badgeText">Bio</span><div class="Post-RichTextContainer">Body</div>'
    network = SimpleNamespace(fetch=AsyncMock(return_value=Payload(mirror, body, "text/html")))
    doc = await web_platforms.zhihu(target, network, "fxzhihu")
    assert network.fetch.await_args.args == ("zhihu", mirror)
    assert (doc.url, doc.text) == (target.url, "Body")
    assert (doc.metadata["zhihu_kind"], doc.metadata["author_bio"]) == ("column", "Bio")


@pytest.mark.asyncio
async def test_nga_selects_exact_reply_from_wrapped_json():
    url = "https://bbs.nga.cn/read.php?tid=1&pid="
    replies = {"0": {"pid": 1, "content": "Opening"}, "1": {"pid": 42, "content": "<b>Reply</b>", "lou": 1}}
    data = {"__T": {"subject": "Topic"}, "__R": replies}
    body = ("window.data=" + json.dumps({"data": data}) + ";").encode()
    network = SimpleNamespace(fetch=AsyncMock(return_value=Payload(url + "42", body, "text/javascript")))
    doc = await web_platforms.nga(detect_links(url + "42")[0], network)
    assert "__output=11" in network.fetch.await_args.args[1]
    assert (doc.title, doc.text, doc.metadata["floor"]) == ("Topic", "Reply", "1")
    with pytest.raises(SourceError, match="floor_unavailable"):
        await web_platforms.nga(detect_links(url + "43")[0], network)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "extract,url,attribute,content_class",
    [
        (web_platforms.tieba, "https://tieba.baidu.com/p/12?pid=", "data-pid", "d_post_content"),
        (
            web_platforms.douban,
            "https://www.douban.com/group/topic/12?comment_id=",
            "data-comment-id",
            "rich-content",
        ),
    ],
)
async def test_forum_reply_scopes_text_and_attribution_to_requested_floor(
    extract, url, attribute, content_class
):
    body = (
        '<meta name="author" content="Original"><main>Opening</main>'
        '<time datetime="yesterday"></time><div class="avatar"><img src="/original.png"></div>'
        f'<div {attribute}="42"><span class="author">Responder</span>'
        f'<div class="{content_class}">Reply</div></div>'
    ).encode()
    network = SimpleNamespace(fetch=AsyncMock(return_value=Payload(url + "42", body, "text/html")))
    doc = await extract(detect_links(url + "42")[0], network)
    assert (doc.author, doc.text, doc.published_at) == ("Responder", "Reply", "")
    assert "author_avatar" not in doc.metadata
    with pytest.raises(SourceError, match="floor_unavailable"):
        await extract(detect_links(url + "43")[0], network)


@pytest.mark.asyncio
async def test_sidecar_rejects_mismatched_floor():
    target = detect_links("https://tieba.baidu.com/p/42#post-123")[0]
    response = Payload(
        "https://relay.example/",
        b'{"schema_version":1,"success":true,"data":{"text":"wrong floor"}}',
        "application/json",
    )
    network = SimpleNamespace(fetch=AsyncMock(return_value=response))
    with pytest.raises(SourceError, match="floor_unavailable"):
        await external.extract(target, network, "https://relay.example/", "")
    assert network.fetch.call_args.kwargs["payload"]["floor_target"] == "post-123"


@pytest.mark.asyncio
async def test_blacklist_and_user_scope_follow_ecosystem():
    plugin = Plugin()
    plugin._plugin_config_instance = Config(scope={"mode": "blacklist", "users": ["456"]})
    assert not await plugin.in_scope(platform="qq", group_id="123", user_id="456")
    assert await plugin.in_scope(platform="qq", group_id="123", user_id="789")


def test_legacy_forum_platform_expands_into_separate_platforms():
    cfg = Config(sources={"enabled_platforms": ["bilibili", "forum"]}, bot={"enabled_platforms": ["forum"]})
    assert cfg.sources.enabled_platforms == ["bilibili", "nga", "tieba", "douban"]
    assert cfg.bot.enabled_platforms == ["nga", "tieba", "douban"]


def test_content_kind_toggles_filter_links_and_operations():
    cfg = Config(
        sources={
            "allow_cv": False,
            "kinds": {
                "bilibili_bare_bv": False,
                "github_list": False,
                "github_floor": False,
                "comments": False,
                "quote_repost": False,
            },
        }
    )
    assert cfg.kinds.bilibili_cv is False
    service = ExtractionService(cfg.sources, cfg.limits, None, SimpleNamespace(), None, kinds=cfg.kinds)
    assert not service.matches("BV1xx411c7mD")
    assert not service.matches("https://www.bilibili.com/read/cv12")
    assert len(service.matches("av12")) == 1
    assert not service.matches("https://github.com/a/b/issues")
    assert not service.matches("https://github.com/a/b/issues/1#issuecomment-2")
    assert len(service.matches("https://github.com/a/b/issues/1")) == 1

    nga_target = service.matches("https://bbs.nga.cn/read.php?tid=1")[0]
    ops = dict(service.operations(nga_target))
    assert ops["official"].func is web_platforms.nga

    x_target = service.matches("https://x.com/user/status/42")[0]
    x_ops = dict(service.operations(x_target))
    assert x_ops["fxtwitter"].keywords["include_quote"] is False


def test_wbi_signed_query_strips_special_chars():
    keys = {
        "img_url": "https://i0.hdslb.com/bfs/wbi/7cd084941338484aae1ad9425b84077c.png",
        "sub_url": "https://i0.hdslb.com/bfs/wbi/4932caff0ff746eab6f01bf08b70ac45.png",
    }
    params = bilibili.signed_query(keys, q="a!b'c(d)e*")
    assert params["q"] == "abcde"
    assert len(params["w_rid"]) == 32


@pytest.mark.asyncio
async def test_bilibili_tier1_ai_summary_and_part_cid():
    target = detect_links("https://www.bilibili.com/video/BV1xx411c7mD?p=2")[0]
    calls = []

    async def fake_fetch(platform, url, **kwargs):
        calls.append((url, kwargs.get("headers") or {}))
        if "/x/web-interface/view?" in url:
            body = {
                "code": 0,
                "data": {
                    "bvid": "BV1xx411c7mD",
                    "title": "分P测试视频",
                    "desc": "原始视频简介",
                    "tname": "科技",
                    "pubdate": 1700000000,
                    "pic": "https://i0.hdslb.com/cover.jpg",
                    "owner": {"name": "UP主", "mid": 99},
                    "duration": 300,
                    "pages": [
                        {"page": 1, "cid": 101, "part": "第一集", "duration": 100},
                        {"page": 2, "cid": 202, "part": "第二集", "duration": 200},
                    ],
                    "stat": {"view": 1000, "like": 50},
                },
            }
        elif "/x/frontend/finger/spi" in url:
            body = {"code": 0, "data": {"b_3": "buvid3_fixture_value"}}
        elif "/x/web-interface/nav" in url:
            body = {
                "code": 0,
                "data": {
                    "wbi_img": {
                        "img_url": "https://i0.hdslb.com/bfs/wbi/7cd084941338484aae1ad9425b84077c.png",
                        "sub_url": "https://i0.hdslb.com/bfs/wbi/4932caff0ff746eab6f01bf08b70ac45.png",
                    }
                },
            }
        elif "/x/web-interface/view/conclusion/get" in url:
            assert "cid=202" in url
            body = {
                "code": 0,
                "data": {
                    "code": 0,
                    "model_result": {
                        "summary": "官方 AI 总结内容",
                        "outline": [
                            {"title": "开篇", "part_outline": [{"timestamp": 65, "content": "核心要点"}]}
                        ],
                    },
                },
            }
        else:
            body = {"code": 0, "data": {"hot": []}}
        return Payload(url, json.dumps(body).encode(), "application/json")

    doc = await bilibili.extract(
        target, SimpleNamespace(fetch=fake_fetch), comments=1, sessdata="secret_sess"
    )
    assert doc.metadata["transcript_source"] == "bili_ai"
    assert doc.metadata["part_index"] == 2
    assert doc.metadata["part_title"] == "第二集"
    assert doc.metadata["duration"] == 200
    assert doc.metadata["video_ai_summary"]["summary"] == "官方 AI 总结内容"
    assert "[01:05] 开篇 · 核心要点" in doc.text
    assert "原始视频简介" in doc.text
    assert doc.summary == "官方 AI 总结内容"
    assert any("SESSDATA=secret_sess" in h.get("Cookie", "") for _, h in calls)


@pytest.mark.asyncio
async def test_bilibili_tier2_subtitle_fallback_and_tier3_desc_only():
    target = detect_links("https://www.bilibili.com/video/BV1xx411c7mD")[0]
    cdn_headers = []

    async def fake_subtitle_fetch(platform, url, **kwargs):
        if "hdslb.com" in url:
            cdn_headers.append(kwargs.get("headers"))
            return Payload(
                url,
                json.dumps(
                    {
                        "body": [
                            {"from": 1.0, "to": 3.0, "content": "第一句字幕"},
                            {"from": 50.0, "to": 55.0, "content": "第二段字幕"},
                        ]
                    }
                ).encode(),
                "application/json",
            )
        if "/x/web-interface/view?" in url:
            body = {
                "code": 0,
                "data": {
                    "bvid": "BV1xx411c7mD",
                    "cid": 101,
                    "title": "字幕测试",
                    "desc": "简介文本",
                    "pubdate": 1700000000,
                    "owner": {"name": "UP", "mid": 99},
                    "duration": 120,
                    "stat": {},
                },
            }
        elif "/x/frontend/finger/spi" in url:
            body = {"code": 0, "data": {"b_3": "buvid3_fixture_value"}}
        elif "/x/web-interface/nav" in url:
            body = {
                "code": 0,
                "data": {
                    "wbi_img": {
                        "img_url": "https://i0.hdslb.com/bfs/wbi/7cd084941338484aae1ad9425b84077c.png",
                        "sub_url": "https://i0.hdslb.com/bfs/wbi/4932caff0ff746eab6f01bf08b70ac45.png",
                    }
                },
            }
        elif "/x/web-interface/view/conclusion/get" in url:
            body = {"code": 0, "data": {"code": 1, "model_result": {}}}
        elif "/x/player/wbi/v2" in url:
            body = {
                "code": 0,
                "data": {
                    "subtitle": {
                        "subtitles": [{"lan": "ai-zh", "subtitle_url": "//aisubtitle.hdslb.com/sub.json"}]
                    }
                },
            }
        else:
            body = {"code": 0, "data": {}}
        return Payload(url, json.dumps(body).encode(), "application/json")

    doc_sub = await bilibili.extract(
        target, SimpleNamespace(fetch=fake_subtitle_fetch), comments=0, sessdata="secret_sess"
    )
    assert doc_sub.metadata["transcript_source"] == "subtitle"
    assert "[00:01] 第一句字幕" in doc_sub.text
    assert "[00:50] 第二段字幕" in doc_sub.text
    assert cdn_headers == [None]

    doc_desc = await bilibili.extract(
        target, SimpleNamespace(fetch=fake_subtitle_fetch), comments=0, ai_summary=False, subtitle=False
    )
    assert doc_desc.metadata["transcript_source"] == "desc_only"
    assert doc_desc.text == "简介文本"


@pytest.mark.asyncio
async def test_github_pr_merged_state_and_weibo_x_structured_quote():
    pr_target = detect_links("https://github.com/owner/repo/pull/10")[0]
    net = AsyncMock()
    net.fetch.side_effect = [
        Payload(
            pr_target.url,
            json.dumps({"private": False, "topics": ["bot", "qq"], "stargazers_count": 5}).encode(),
            "application/json",
        ),
        Payload(
            pr_target.url,
            json.dumps({"title": "PR title", "merged": True, "state": "closed", "body": "fix"}).encode(),
            "application/json",
        ),
    ]
    pr_doc = await github.extract(pr_target, net, comments=0)
    assert pr_doc.metadata["kind"] == "pr"
    assert pr_doc.metadata["state"] == "merged"
    assert pr_doc.metadata["topics"] == ["bot", "qq"]

    wb_target = detect_links("https://m.weibo.cn/status/12345")[0]
    wb_net = AsyncMock()
    wb_net.fetch.return_value = Payload(
        wb_target.url,
        json.dumps(
            {
                "ok": 1,
                "data": {
                    "text": "外层转发评论",
                    "user": {"screen_name": "张三"},
                    "retweeted_status": {"text": "被转发原博", "user": {"screen_name": "李四"}},
                },
            }
        ).encode(),
        "application/json",
    )
    wb_doc = await weibo.extract(wb_target, wb_net, include_quote=True)
    assert wb_doc.metadata["main_text"] == "外层转发评论"
    assert wb_doc.metadata["quote"] == {"kind": "转发", "author": "李四", "text": "被转发原博"}
    wb_no_quote = await weibo.extract(wb_target, wb_net, include_quote=False)
    assert "quote" not in wb_no_quote.metadata
    assert wb_no_quote.text == "外层转发评论"

    x_target = detect_links("https://x.com/user/status/99")[0]
    x_net = AsyncMock()
    x_net.fetch.return_value = Payload(
        x_target.url,
        json.dumps(
            {
                "tweet": {
                    "text": "Outer tweet",
                    "author": {"name": "Alice"},
                    "quote": {"text": "Quoted text", "author": {"name": "Bob"}},
                }
            }
        ).encode(),
        "application/json",
    )
    x_doc = await x_twitter.extract(x_target, x_net, "fxtwitter", include_quote=True)
    assert x_doc.metadata["quote"] == {"kind": "引用", "author": "Bob", "text": "Quoted text"}
