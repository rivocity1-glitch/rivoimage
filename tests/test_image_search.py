from app.image_search import (
    BingImageParser,
    VqdParser,
    _domain,
    _is_direct_image,
    _rank,
    _relevant_results,
)


def test_vqd_parser_extracts_token_from_script():
    parser = VqdParser()
    parser.feed("<script>var vqd='4-1234567890';</script>")
    assert parser.vqd == "4-1234567890"


def test_bing_image_parser_extracts_https_candidate():
    parser = BingImageParser()
    parser.feed(
        '<a class="iusc" m="{&quot;murl&quot;:&quot;https://amul.com/milk.png&quot;,'
        '&quot;turl&quot;:&quot;https://amul.com/thumb.png&quot;,'
        '&quot;purl&quot;:&quot;https://www.amul.com/product&quot;,'
        '&quot;t&quot;:&quot;Amul Taaza 500 ml pack&quot;,&quot;w&quot;:800,&quot;h&quot;:800}"></a>'
    )
    assert len(parser.results) == 1
    assert parser.results[0]["image_url"] == "https://amul.com/milk.png"
    assert parser.results[0]["source_domain"] == "amul.com"
    assert parser.results[0]["is_direct_image"] is True


def test_domain_and_direct_image_helpers():
    assert _domain("https://www.amul.com/products") == "amul.com"
    assert _is_direct_image("https://cdn.example.com/item.webp") is True
    assert _is_direct_image("http://cdn.example.com/item.webp") is False
    assert _is_direct_image("https://example.com/page.html") is False


def test_rank_prefers_trusted_brand_domains():
    official = {"source_domain": "shop.amul.com", "title": "Amul Taaza 500 ml pack", "image_url": "https://shop.amul.com/a.png"}
    random_site = {"source_domain": "amul.com.evil.example", "title": "Amul Taaza", "image_url": "https://evil.example/a.png"}
    assert _rank(official) > _rank(random_site)


def test_relevant_results_filters_clipart_and_unrelated_titles():
    results = [
        {"title": "Amul Taaza Toned Milk 500ml", "image_url": "https://a.example/1.png"},
        {"title": "Golden clipart numeral font", "image_url": "https://a.example/2.png"},
        {"title": "Completely unrelated chair", "image_url": "https://a.example/3.png"},
    ]
    kept = _relevant_results(results, "Amul Taaza Milk")
    assert [item["title"] for item in kept] == ["Amul Taaza Toned Milk 500ml"]
