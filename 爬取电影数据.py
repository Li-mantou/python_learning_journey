# -*- coding: utf-8 -*-
"""
爬取 TMDB 高分电影列表，拿到每部电影的详情页地址（并可继续抓详情页字段）。

关键 XPath（对应 2026 年的新版页面结构，每张卡片是一个 div[data-object-id]）：

    //div[@data-object-id]                                   -> 每一部电影的卡片
    .//a[@data-media-type='movie' and @data-id]             -> 卡片里指向详情页的链接
    .//span[contains(@class,'release_date')]                -> 上映日期

注意：一张卡片里有两条 /movie/ 链接（海报一条、片名一条），
所以用 @data-media-type='movie' 过滤，正好一部电影一条，不用再去重。
"""
import csv
import time

import requests
from lxml import html

BASE_URL = "https://www.themoviedb.org"
LIST_URL = BASE_URL + "/movie/top-rated"

PAGES = 2            # 要抓几页（每页 20 部，先抓 2 页试试，别一上来就抓几百页）
FETCH_DETAIL = False  # 改成 True 就会逐个打开详情页，多抓评分/类型/片长
CSV_FILE = "movies.csv"

# 如果运行时报“被浏览器验证拦住”，把浏览器 F12 -> 网络 -> 任一请求里的
# Cookie 整行复制到这里，形如 "tmdb_challenge=xxxx; ..."
COOKIE = ""

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

session = requests.Session()
session.headers.update(HEADERS)
if COOKIE:
    session.headers["Cookie"] = COOKIE


def get_html(url):
    """发请求并返回网页文本，顺便处理编码和反爬验证页。"""
    response = session.get(url, timeout=15)
    response.encoding = "utf-8"  # TMDB 是 UTF-8，不指定的话中文可能变乱码
    response.raise_for_status()

    # 被 JS 验证拦住时，拿到的是 “Checking your browser...” 页面而不是电影列表
    if "Checking your browser" in response.text or "__gateway/challenge" in response.text:
        raise RuntimeError(
            "被 TMDB 的浏览器验证拦住了。\n"
            "解决办法：用浏览器正常打开该页面，F12 -> 网络(Network) -> 随便点一个请求，\n"
            "把请求头里的 Cookie 整行复制到本文件的 COOKIE 变量里再运行。"
        )
    return response.text


def parse_movie_list(page_html):
    """解析列表页，返回 [{'title','release_date','detail_url'}, ...]"""
    document = html.fromstring(page_html)

    movies = []
    # 片名链接：带 data-media-type="movie" 和 data-id，一部电影只有这一条
    for link in document.xpath("//a[@data-media-type='movie' and @data-id]"):
        href = link.get("href")
        if not href:
            continue

        # 向上找到这张卡片，再取卡片里的上映日期
        card = link.xpath("ancestor::div[@data-object-id][1]")
        release_date = ""
        if card:
            release_date = card[0].xpath(
                "string(.//span[contains(@class,'release_date')])"
            ).strip()

        movies.append({
            "title": link.xpath("string(.//h2)").strip(),
            "release_date": release_date,
            "detail_url": BASE_URL + href,  # href 是 /movie/238-the-godfather 这种相对地址
        })
    return movies


def parse_movie_detail(url):
    """解析详情页，抓片名、年份、评分、类型、片长。"""
    document = html.fromstring(get_html(url))
    return {
        "title": document.xpath("string(//meta[@property='og:title']/@content)").strip(),
        "year": document.xpath("string(//span[contains(@class,'release_date')])").strip("() "),
        "score": document.xpath(
            "string(//div[contains(@class,'user_score_chart')]/@data-percent)"
        ).strip(),
        "genres": "/".join(
            t.strip() for t in document.xpath("//span[@class='genres']/a/text()")
        ),
        "runtime": document.xpath("string(//span[@class='runtime'])").strip(),
        "detail_url": url,
    }


def save_csv(movies):
    """保存成 CSV，utf-8-sig 是为了 Excel 打开中文不乱码。"""
    if not movies:
        print("没有数据可保存")
        return
    with open(CSV_FILE, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(movies[0].keys()))
        writer.writeheader()
        writer.writerows(movies)


def main():
    all_movies = []

    for page in range(1, PAGES + 1):
        url = LIST_URL if page == 1 else f"{LIST_URL}?page={page}"
        print(f"正在抓第 {page} 页：{url}")

        movies = parse_movie_list(get_html(url))
        print(f"  解析到 {len(movies)} 部电影")
        for movie in movies:
            print(f"  {movie['title']}  {movie['release_date']}")
            print(f"    -> {movie['detail_url']}")

        all_movies.extend(movies)
        time.sleep(1)  # 每页之间歇一下，别把人家服务器打崩

    if FETCH_DETAIL:
        print(f"\n开始抓详情页（共 {len(all_movies)} 部）...")
        for movie in all_movies:
            movie.update(parse_movie_detail(movie["detail_url"]))
            print(f"  {movie['title']} 评分 {movie['score']}  {movie['genres']}")
            time.sleep(1)

    save_csv(all_movies)
    print(f"\n共 {len(all_movies)} 部电影，已保存到 {CSV_FILE}")


if __name__ == "__main__":
    main()
