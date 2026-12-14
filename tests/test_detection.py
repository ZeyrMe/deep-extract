import pytest
from deep_extract.config_models import Config
from deep_extract.detection import detect_links, identify_platform, video_aid
from deep_extract.service import supported


def test_equivalent_bilibili_links_keep_bv_case():
    rows = detect_links("中文BV1xx411c7mD，https://m.bilibili.com/video/av2?p=1 和 https://b23.tv/abc")
    assert video_aid("BV1xx411c7mD") == 2
    assert len(rows) == 2
    assert detect_links("BV1xx411c7mD")[0].canonical_url.endswith("BV1xx411c7mD")


def test_preserves_security_query_and_floor_identity():
    rows = detect_links(
        "https://www.xiaohongshu.com/explore/a?xsec_token=fixture https://github.com/a/b/issues/1#issuecomment-2"
    )
    assert "xsec_token=fixture" in rows[0].canonical_url
    assert rows[1].floor_target == "issuecomment-2"
    assert identify_platform("https://fakecoolapk.com/feed/3") == "generic"
    assert not detect_links("https://person@github.com/a/b")


def test_single_digit_codec_names_are_not_bare_links():
    assert not detect_links("AV1 与 CV1")
    assert len(detect_links("av12 cv12")) == 2
    assert detect_links("https://www.bilibili.com/video/av1")[0].platform == "bilibili"
    assert detect_links("https://www.bilibili.com/read/cv1")[0].platform == "bilibili"


def test_web_content_keys_keep_meaningful_parameters_but_drop_secrets_and_fragments():
    urls = [
        "https://docs.example/item/?source=alpha&from=archive",
        "https://docs.example/item/?source=beta&from=archive",
        "https://docs.example/item/?source=alpha&from=live",
        "https://docs.example/item?source=alpha&from=archive",
        "http://docs.example/item/?source=alpha&from=archive",
        "https://docs.example/item/?feature=one&feature=two",
        "https://docs.example/item/?feature=two&feature=one",
        "https://docs.example/item/?feature=",
    ]
    targets = detect_links(" ".join([*urls, urls[0] + "&token=fixture#reply-2"]))
    assert [target.url for target in targets] == urls
    assert len({target.doc_id for target in targets}) == len(urls)


def test_split_forum_platforms_and_bilibili_part_identity():
    rows = detect_links(
        "https://bbs.nga.cn/read.php?tid=1&pid=22 https://tieba.baidu.com/p/33?pid=44 "
        "https://movie.douban.com/subject/55"
    )
    assert [row.platform for row in rows] == ["nga", "tieba", "douban"]
    assert rows[0].floor_target == "pid22"
    assert rows[1].floor_target == "pid44"

    p1 = detect_links("https://www.bilibili.com/video/av2?p=1")[0]
    p2 = detect_links("https://www.bilibili.com/video/BV1xx411c7mD?p=2")[0]
    assert p1.doc_id != p2.doc_id


def test_bare_id_and_floor_detection_flags():
    text = "BV1xx411c7mD av12 cv12 https://github.com/a/b/issues/1#issuecomment-2"
    assert [t.platform for t in detect_links(text, allow_bare_bv=False)] == ["github", "bilibili", "bilibili"]
    assert len(detect_links(text, allow_bare_bv=False, allow_bare_av=False, allow_cv=False)) == 1
    no_floor = detect_links("https://github.com/a/b/issues/1#issuecomment-2", allow_floor=False)[0]
    assert no_floor.floor_target == ""


def test_mirror_urls_canonicalize_to_same_doc_id():
    pairs = [
        ("https://fxtwitter.com/jack/status/20", "https://x.com/jack/status/20"),
        ("https://www.vxtwitter.com/jack/status/20", "https://x.com/jack/status/20"),
        ("https://www.coolapk1s.com/feed/75300004", "https://www.coolapk.com/feed/75300004"),
        ("https://vxbilibili.com/video/BV1xx411c7mD", "https://www.bilibili.com/video/BV1xx411c7mD"),
        ("https://www.fxzhihu.com/question/1/answer/2", "https://www.zhihu.com/question/1/answer/2"),
    ]
    for mirror_url, upstream_url in pairs:
        m = detect_links(mirror_url)[0]
        u = detect_links(upstream_url)[0]
        assert m.doc_id == u.doc_id
        assert m.canonical_url == u.canonical_url


@pytest.mark.parametrize(
    "text",
    [
        "BV1xx411c7mD",
        "https://m.bilibili.com/video/av2?p=3",
        "https://www.bilibili.com/read/mobile?id=123",
        "https://t.bilibili.com/42",
        "https://www.bilibili.com/bangumi/play/ep42",
        "https://github.com/owner/project.git",
        "https://github.com/owner/project/issues/42#issuecomment-10",
        "https://www.fixupx.com/i/web/status/20",
        "https://x.com/author/status/42/photo/1",
        "https://x.com/author/status/42/video/1",
        "https://www.iesdouyin.com/share/note/42",
        "https://www.douyin.com/?modal_id=42",
        "https://mp.weixin.qq.com/s?__biz=account&mid=123&idx=1",
        "https://mp.weixin.qq.com/s/article",
        "https://weibo.com/123/AbC12",
        "https://www.zhihu.com/question/1/answer/2",
        "https://tieba.baidu.com/p/42?pid=123",
        "https://bbs.nga.cn/read.php?tid=42",
        "https://www.douban.com/group/topic/123",
    ],
)
def test_platform_routes_preserve_supported_share_formats(text):
    assert supported(detect_links(text)[0], Config().kinds)


def test_github_blob_code_urls_and_line_anchors():
    t1 = detect_links("https://github.com/owner/repo/blob/main/src/app.py#L10-L25")[0]
    t2 = detect_links("https://github.com/owner/repo/blob/main/src/app.py#L25-L10")[0]
    t3 = detect_links("https://github.com/owner/repo/blob/main/src/app.py#L10")[0]
    assert t1.platform == "github"
    assert t1.doc_id == t2.doc_id
    assert t1.doc_id != t3.doc_id
    assert supported(t1)
    assert supported(t3)
