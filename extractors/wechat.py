from .base import article

PROBE = "https://mp.weixin.qq.com/"


async def extract(target, network):
    response = await network.fetch("wechat", target.url, allowed=lambda host: host == "mp.weixin.qq.com")
    return article(
        target,
        response,
        selectors="#js_content",
        title_selectors="#activity-name",
        author_selectors="#js_name, #js_author_name",
        og=False,
    )
