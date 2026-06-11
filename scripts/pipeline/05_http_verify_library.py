#!/usr/bin/env python3
from __future__ import annotations

import argparse
from html.parser import HTMLParser
import json
from pathlib import Path
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen


class PageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.tags = {"img": [], "video": [], "script": [], "link": []}
        self.bad_absolute = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        data = dict(attrs)
        if tag in self.tags:
            self.tags[tag].append(data)
        for key in ("src", "href"):
            value = data.get(key)
            if value and ("/Volumes/" in value or value.startswith("file:")):
                self.bad_absolute.append({"tag": tag, "attr": key, "value": value})


def main() -> None:
    parser = argparse.ArgumentParser(description="HTTP-verify the formal action-library page and sample media.")
    parser.add_argument("--url", required=True)
    parser.add_argument("--samples", type=int, default=36)
    args = parser.parse_args()
    with urlopen(Request(args.url, headers={"User-Agent": "PTKRActionLibraryVerifier/1.0"}), timeout=20) as response:
        body = response.read()
        html_status = response.status
        content_type = response.headers.get("content-type")
    page = PageParser()
    page.feed(body.decode("utf-8", "replace"))
    failures = []
    checked = []
    media = [("img", item.get("src")) for item in page.tags["img"][: args.samples]]
    media += [("video", item.get("src")) for item in page.tags["video"][: args.samples]]
    for tag, src in media:
        if not src:
            failures.append({"tag": tag, "src": src, "error": "empty"})
            continue
        if urlparse(src).scheme or src.startswith("/"):
            failures.append({"tag": tag, "src": src, "error": "not_relative"})
        try:
            with urlopen(Request(urljoin(args.url, src), headers={"User-Agent": "PTKRActionLibraryVerifier/1.0"}), timeout=20) as response:
                item = {"tag": tag, "src": src, "status": response.status, "content_type": response.headers.get("content-type")}
                checked.append(item)
                if response.status != 200 or not (item["content_type"] or "").lower().startswith(("image/", "video/")):
                    failures.append({**item, "error": "bad_media"})
        except Exception as exc:  # noqa: BLE001
            failures.append({"tag": tag, "src": src, "error": repr(exc)})
    report = {
        "ok": html_status == 200 and not failures and not page.bad_absolute,
        "html": {"status": html_status, "content_type": content_type, "bytes": len(body)},
        "counts": {key: len(value) for key, value in page.tags.items()},
        "bad_absolute_paths": page.bad_absolute,
        "sample_checked": len(checked),
        "sample_failures": failures,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    raise SystemExit(0 if report["ok"] else 2)


if __name__ == "__main__":
    main()
