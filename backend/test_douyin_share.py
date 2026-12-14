"""分享文案识别与解析/下载入口回归检查。"""

from douyin import DouyinParser, extract_douyin_url, is_douyin_url

SHARE = "2.53 i@P.kP :8pm tEH:/ 04/25 如果不发声，我会很难受 # 梁杰财  https://v.douyin.com/kqL0DGkeapo/ 复制此链接，打开Dou音搜索，直接观看视频！"


def test_share_text():
    url = "https://v.douyin.com/kqL0DGkeapo/"
    assert is_douyin_url(SHARE)
    assert is_douyin_url(url)
    assert extract_douyin_url(SHARE) == url
    assert extract_douyin_url("其他 https://example.com/a " + SHARE) == url
    assert extract_douyin_url(url + "。复制链接") == url
    assert not is_douyin_url("https://douyin.com.evil.example/video/123")
    assert not is_douyin_url("https://example.com/watch?v=douyin.com")
    assert not is_douyin_url("没有链接")
    parser = DouyinParser(download_dir="/tmp/douyin-share-test")
    assert parser._extract_url(SHARE) == url
    assert parser._extract_video_id("https://www.douyin.com/video/7719136338343913338") == "7719136338343913338"


if __name__ == "__main__":
    test_share_text()
    print("分享文案识别通过")
