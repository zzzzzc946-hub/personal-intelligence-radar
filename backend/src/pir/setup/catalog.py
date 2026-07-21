from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class FreeFeed:
    key: str
    name: str
    category: str
    url: str
    language: str
    enabled_by_default: bool = False


FREE_FEED_CATALOG = (
    FreeFeed(
        key="world",
        name="BBC World",
        category="国际新闻",
        url="https://feeds.bbci.co.uk/news/world/rss.xml",
        language="en",
    ),
    FreeFeed(
        key="technology",
        name="TechCrunch",
        category="科技",
        url="https://techcrunch.com/feed/",
        language="en",
    ),
    FreeFeed(
        key="ai-development",
        name="Hacker News",
        category="AI 与开发",
        url="https://hnrss.org/frontpage",
        language="en",
    ),
)
