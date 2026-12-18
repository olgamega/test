# -*- coding: utf-8 -*-
"""Пробный скрипт: выяснить, как cloud.mail.ru отдаёт список файлов публичной ссылки."""
import json
import urllib.parse
import urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")

LINKS = [
    "5UAL/8s3QqisNT",
    "ErZZ/QjsYAnJAS",
    "ig7y/4gw2ahBLt",
    "uxe1/Km72KnTS9",
    "Vhre/Dct65c5Mh",
    "i4nr/JoFY1H3aL",
    "pwqe/PoGQee7UY",
    "8gpB/in8fe2kuu",
    "sxs2/9LQum5dFv",
]


def fetch(url):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "application/json, text/plain, */*",
        "Referer": "https://cloud.mail.ru/",
    })
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8", "replace")


if __name__ == "__main__":
    print("=== dispatcher ===")
    try:
        print(fetch("https://cloud.mail.ru/api/v2/dispatcher")[:2000])
    except Exception as e:  # noqa
        print("ERR", e)

    for wl in LINKS:
        for tpl in ("https://cloud.mail.ru/api/v2/folder?weblink={}",
                    "https://cloud.mail.ru/api/v2/folder?weblink={}&sort=name&order=asc",
                    "https://cloud.mail.ru/api/v2/batch?requests=%5B%7B%22method%22%3A%22folder%22%2C%22params%22%3A%7B%22weblink%22%3A%22{}%22%7D%7D%5D"):
            url = tpl.format(urllib.parse.quote(wl))
            print("\n===", wl, tpl.split("?")[0])
            try:
                body = fetch(url)
                print(body[:1500])
                break
            except Exception as e:  # noqa
                print("ERR", e)
