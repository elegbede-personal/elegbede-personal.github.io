"""Check the static site's HTML and local references without making requests."""

import argparse
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, unquote, urljoin, urlsplit

SITE_HOST = "elegbede-personal.github.io"
HREF_TAGS = {"a", "area", "link"}
SRC_TAGS = {"img", "script", "source"}


def image_candidates(srcset):
    while srcset := srcset.lstrip(" ,\t\n\r\f"):
        # A URL can contain commas (for example, a data URL). Trailing commas
        # separate bare URLs. With a descriptor, the comma follows it instead.
        url, *rest = srcset.split(maxsplit=1)
        yield url.rstrip(",")
        remainder = rest[0] if rest else ""
        srcset = remainder if url.endswith(",") else remainder.partition(",")[2]


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.ids = set()
        self.anchors = set()
        self.references = []
        self.errors = []
        self.has_title = False
        self.title = None
        self.svg_depth = 0
        self.feed(path.read_text(encoding="utf-8"))
        self.close()
        if not self.has_title:
            self.errors.append((1, "missing <title>"))

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        line, _ = self.getpos()
        if tag == "svg":
            self.svg_depth += 1
        if tag == "title" and self.svg_depth == 0:
            self.title = []
        if (element_id := attrs.get("id")) is not None:
            if element_id in self.ids:
                self.errors.append((line, f"duplicate id {element_id!r}"))
            self.ids.add(element_id)
        if tag == "a" and (name := attrs.get("name")):
            self.anchors.add(name)
        if tag == "img" and "alt" not in attrs:
            self.errors.append((line, "<img> missing alt"))

        if tag in HREF_TAGS and attrs.get("href") is not None:
            self.references.append((line, attrs["href"]))
        if tag in SRC_TAGS and attrs.get("src") is not None:
            self.references.append((line, attrs["src"]))
        if tag in {"img", "source"} and (srcset := attrs.get("srcset")):
            self.references.extend((line, url) for url in image_candidates(srcset))
        if tag == "meta" and (content := attrs.get("content")):
            if attrs.get("property") == "og:image":
                self.references.append((line, content))
            if (attrs.get("http-equiv") or "").lower() == "refresh":
                match = re.search(r";\s*url\s*=\s*(.+)", content, re.IGNORECASE)
                if match:
                    self.references.append((line, match[1].strip().strip("'\"")))

    def handle_data(self, data):
        if self.title is not None:
            self.title.append(data)

    def handle_endtag(self, tag):
        if tag == "svg" and self.svg_depth:
            self.svg_depth -= 1
        if tag == "title" and self.title is not None:
            if "".join(self.title).strip():
                self.has_title = True
            self.title = None


def local_target(root, path):
    target = (root / unquote(path).lstrip("/")).resolve()
    if not target.is_relative_to(root):
        return None
    if path.endswith("/") or target.is_dir():
        target /= "index.html"
    if target.is_file():
        return target
    if not path.endswith("/") and not target.suffix:
        html = target.with_suffix(".html")
        if html.is_file():
            return html
    return None


def check_site(root):
    pages = {
        path: Page(path)
        for path in sorted(root.rglob("*.html"))
        if ".git" not in path.relative_to(root).parts
    }
    if not pages:
        yield "no HTML pages found"
    for path, page in pages.items():
        relative = path.relative_to(root)
        for line, error in page.errors:
            yield f"{relative}:{line}: {error}"
        origin = f"https://{SITE_HOST}/{quote(relative.as_posix())}"
        for line, reference in page.references:
            try:
                url = urlsplit(urljoin(origin, reference.strip()))
            except ValueError:
                yield f"{relative}:{line}: invalid URL {reference!r}"
                continue
            if url.scheme not in {"http", "https"} or url.hostname != SITE_HOST:
                continue
            target = local_target(root, url.path or "/")
            if target is None:
                yield f"{relative}:{line}: missing file for {reference!r}"
                continue
            fragment = unquote(url.fragment.split(":~:", 1)[0])
            destination = pages.get(target)
            if (
                fragment and fragment.lower() != "top" and destination
                and fragment not in destination.ids and fragment not in destination.anchors
            ):
                yield f"{relative}:{line}: missing fragment for {reference!r}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", type=Path, default=Path(__file__).resolve().parents[1])
    errors = list(check_site(parser.parse_args().root.resolve()))
    for error in errors:
        print(error)
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
