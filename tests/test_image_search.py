from app.image_search import SearchResultParser, ImageMetaParser, _is_official_domain


def test_search_result_parser_extracts_result_link():
    parser = SearchResultParser()
    parser.feed('<a class="result__a" href="https://amul.com/product">Amul Taaza</a>')
    assert parser.results == [{"url": "https://amul.com/product", "title": "Amul Taaza"}]


def test_image_meta_parser_extracts_open_graph_and_img_urls():
    parser = ImageMetaParser()
    parser.feed('<meta property="og:image" content="/media/pack.png"><img src="/media/other.png">')
    assert parser.images == ["/media/pack.png", "/media/other.png"]


def test_official_domain_match_is_subdomain_safe():
    assert _is_official_domain("www.amul.com")
    assert _is_official_domain("shop.amul.com")
    assert not _is_official_domain("amul.com.evil.example")
