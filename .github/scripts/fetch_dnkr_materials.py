"""Read only the public DNKR course links supplied in the task."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import urllib.parse

import requests

SHARES = {
    "module1-important": "5UAL/8s3QqisNT",
    "module1-normative": "ErZZ/QjsYAnJAS",
    "module1-textbooks": "ig7y/4gw2ahBLt",
    "module2-lectures": "uxe1/Km72KnTS9",
    "module2-heroes": "Vhre/Dct65c5Mh",
    "module3-psychology": "i4nr/JoFY1H3aL",
    "module3-methods": "pwqe/PoGQee7UY",
    "module3-structure": "8gpB/in8fe2kuu",
    "module3-assessment": "sxs2/9LQum5dFv",
}
DOC_EXTENSIONS = {".pdf", ".doc", ".docx", ".ppt", ".pptx", ".xls", ".xlsx", ".txt", ".rtf", ".odt", ".zip"}
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png"}
OUT = Path("fetched-materials")
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"

session = requests.Session()
session.headers.update({"User-Agent": UA, "Accept": "*/*"})


def get_cdn(share: str, html: str) -> str:
    match = re.search(r'"weblink_get"\s*:\s*\[\s*\{\s*"url"\s*:\s*"(.*?)"', html)
    if not match:
        match = re.search(r'dispatcher.*?weblink_get.*?"url"\s*:\s*"(.*?)"', html, re.S)
    if not match:
        raise RuntimeError("CDN address was not found on the public page")
    return match.group(1).replace("\\/", "/")


def get_token() -> str | None:
    try:
        response = session.get(
            "https://cloud.mail.ru/api/v2/tokens/download",
            headers={"Referer": "https://cloud.mail.ru/"},
            timeout=45,
        )
        if response.status_code == 200:
            return response.json()["body"]["token"]
    except Exception as exc:
        print(f"Token was not issued: {exc}")
    return None


def list_folder(weblink: str) -> list[dict]:
    items: list[dict] = []
    offset = 0
    limit = 500
    while True:
        response = session.get(
            "https://cloud.mail.ru/api/v2/folder",
            params={"weblink": weblink, "offset": offset, "limit": limit, "api": "2"},
            timeout=45,
        )
        response.raise_for_status()
        payload = response.json()
        body = payload["body"]
        items.extend(body.get("list", []))
        count = body.get("count", {})
        total = count.get("folders", 0) + count.get("files", 0)
        offset += limit
        if offset >= total or not body.get("list"):
            return items


def item_name(item: dict) -> str:
    return item.get("name") or item.get("weblink", "unnamed").rstrip("/").split("/")[-1]


def full_weblink(item: dict) -> str:
    link = item["weblink"].rstrip("/")
    name = item_name(item)
    if name and not link.endswith("/" + name):
        link += "/" + name
    return link


def safe_relative(link: str, root: str) -> Path:
    parts = link.rstrip("/").split("/")
    try:
        start = parts.index(root.split("/")[0])
        relative = parts[start + 2 :]
    except (ValueError, IndexError):
        relative = parts[-1:]
    cleaned = [re.sub(r"[^A-Za-z0-9А-Яа-яЁё_.() -]", "_", part) for part in relative if part not in {"", ".", ".."}]
    return Path(*cleaned) if cleaned else Path("unnamed")


def collect_listings(share: str, weblink: str, entries: list[dict], depth: int = 0) -> None:
    if depth > 8:
        raise RuntimeError("Folder nesting is too deep")
    for item in list_folder(weblink):
        link = full_weblink(item)
        entry = {
            "name": item_name(item),
            "type": item.get("type"),
            "size": item.get("size"),
            "weblink": link,
        }
        entries.append(entry)
        print(f"  {entry['type']}: {entry['name']} ({entry['size'] or 0} bytes)")
        if item.get("type") == "folder":
            collect_listings(share, link, entries, depth + 1)


def download_file(item: dict, cdn: str, token: str | None, root: str, share_out: Path) -> None:
    link = full_weblink(item)
    name = item_name(item)
    extension = Path(name).suffix.lower()
    if extension not in DOC_EXTENSIONS | IMAGE_EXTENSIONS:
        print(f"  SKIP non-document: {name}")
        return
    size = int(item.get("size") or 0)
    if extension in IMAGE_EXTENSIONS and size > 25_000_000:
        print(f"  SKIP large image: {name} ({size} bytes)")
        return
    if size > 150_000_000:
        print(f"  SKIP document over 150 MB: {name} ({size} bytes)")
        return
    relative = safe_relative(link, root)
    target = share_out / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    url = f"{cdn}/{urllib.parse.quote(link)}"
    if token:
        url += "?key=" + urllib.parse.quote(token)
    print(f"  DOWNLOAD: {name} -> {target}")
    with session.get(url, stream=True, timeout=(30, 180), headers={"Referer": f"https://cloud.mail.ru/public/{root}"}) as response:
        response.raise_for_status()
        content_type = response.headers.get("Content-Type", "")
        first = next(response.iter_content(8192), b"")
        if first.lstrip().lower().startswith((b"<!doctype html", b"<html")):
            raise RuntimeError(f"Received an HTML page instead of {name}")
        with target.open("wb") as handle:
            handle.write(first)
            for chunk in response.iter_content(1 << 16):
                handle.write(chunk)
    print(f"  SAVED: {target} ({target.stat().st_size} bytes; {content_type})")


def process_share(label: str, share: str, mode: str, token: str | None) -> dict:
    print(f"\n=== {label}: {share} ===")
    result = {"label": label, "share": share, "files": [], "errors": []}
    share_out = OUT / label
    share_out.mkdir(parents=True, exist_ok=True)
    try:
        public_url = f"https://cloud.mail.ru/public/{share}"
        response = session.get(public_url, timeout=60)
        response.raise_for_status()
        cdn = get_cdn(share, response.text)
        title = re.search(r"<title>(.*?)</title>", response.text, re.S | re.I)
        result["page_title"] = title.group(1).strip() if title else ""
        collect_listings(share, share, result["files"])
        (share_out / "listing.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        if mode == "download":
            for item in result["files"]:
                if item.get("type") == "folder":
                    continue
                try:
                    download_file(item, cdn, token, share, share_out)
                except Exception as exc:
                    message = f"{item.get('name')}: {exc}"
                    result["errors"].append(message)
                    print(f"  ERROR: {message}")
    except Exception as exc:
        result["errors"].append(str(exc))
        print(f"ERROR: {exc}")
    (share_out / "result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return result


def main() -> None:
    mode = os.environ.get("FETCH_MODE", "list")
    OUT.mkdir(parents=True, exist_ok=True)
    token = get_token() if mode == "download" else None
    results = [process_share(label, share, mode, token) for label, share in SHARES.items()]
    (OUT / "summary.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("\n=== SUMMARY ===")
    for result in results:
        print(f"{result['label']}: {len(result['files'])} entries; {len(result['errors'])} errors")


if __name__ == "__main__":
    main()
