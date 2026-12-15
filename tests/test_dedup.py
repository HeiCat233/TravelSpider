"""去重测试：SimHash 稳定性、汉明距离、Jaccard 边界。"""

from __future__ import annotations

from collector.models import Review
from processing.dedup import dedup_reviews, hamming, normalize_poi_name, simhash
from processing.text import char_bigrams, jaccard


def _review(rid: str, text: str) -> Review:
    return Review(
        review_id=rid,
        poi_id="p1",
        poi_name="滇池",
        city="昆明",
        district="西山区",
        category="景点",
        rating=4.5,
        text=text,
        date="2024-05-01",
        source="test",
        crawl_ts="",
        url="",
    )


def test_simhash_identical_text_is_zero_distance():
    text = "滇池的风景非常漂亮，冬天有很多红嘴鸥，值得一去。"
    assert hamming(simhash(text), simhash(text)) == 0


def test_simhash_small_edit_within_threshold():
    base = "滇池的风景非常漂亮，冬天有很多红嘴鸥，值得一去。"
    edited = "滇池的风景非常漂亮，冬天有很多红嘴鸥，很值得一去。"
    assert hamming(simhash(base), simhash(edited)) <= 6


def test_simhash_unrelated_text_far_apart():
    a = "石林是世界自然遗产，喀斯特地貌很壮观。"
    b = "这家酒店前台服务态度差，房间隔音也不好。"
    assert hamming(simhash(a), simhash(b)) > 10


def test_jaccard_bounds():
    a = char_bigrams("滇池风景很好")
    assert jaccard(a, a) == 1.0
    assert jaccard(a, char_bigrams("完全不同的内容")) < 0.2
    assert jaccard(set(), a) == 0.0


def test_dedup_removes_exact_and_near_duplicates():
    text = "滇池的风景非常漂亮，冬天有很多红嘴鸥，值得一去。"
    reviews = [
        _review("a", text),
        _review("b", text),  # 完全重复
        _review("c", text.replace("值得一去", "值得去一趟")),  # 近似重复
        _review("d", "石林喀斯特地貌很壮观，适合拍照。"),
    ]
    kept, stats = dedup_reviews(reviews, threshold=3, jaccard_threshold=0.6)
    assert stats["input"] == 4
    assert stats["kept"] <= 2
    assert len(kept) == stats["kept"]


def test_normalize_poi_name_uses_alias_dict():
    assert normalize_poi_name("昆明滇池海埂公园") == "滇池"
    assert normalize_poi_name("云南石林风景区") == "石林"
    assert normalize_poi_name("云南陆军讲武堂旧址") == "讲武堂"


def test_normalize_poi_name_keeps_business_venues_separate():
    """「翠湖宾馆」含「翠湖」但不能被吞进景点；同店不同写法要归并。"""
    assert normalize_poi_name("翠湖宾馆") == "翠湖宾馆"
    assert normalize_poi_name("亚朵酒店(昆明翠湖店)") == "亚朵酒店(昆明翠湖店)"
    assert normalize_poi_name("昆明翠湖公园") == "翠湖"


def test_normalize_poi_name_merges_commercial_variants():
    assert normalize_poi_name("建新园") == "建新园过桥米线(宝善街店)"
    assert normalize_poi_name("建新园过桥米线") == "建新园过桥米线(宝善街店)"
    assert normalize_poi_name("全季南屏街店") == "全季酒店(昆明南屏街店)"
