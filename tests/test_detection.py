from deep_extract.detection import detect_links, identify_platform, video_aid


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
