"""A stored page reduced to its forms, scripts, links and visible text."""

from __future__ import annotations

from html.parser import HTMLParser

from shared.definitions.ask import (
    MAX_PAGE_FORMS,
    MAX_PAGE_INPUTS,
    MAX_PAGE_LINKS,
    MAX_PAGE_SCRIPTS,
    MAX_PAGE_VALUE,
    PAGE_PARSE_CHARS,
    PAGE_TEXT_CHARS,
)
from shared.utils.text import strip_control

SKIPPED = frozenset({"script", "style", "noscript", "template", "svg"})
FIELDS = frozenset({"input", "select", "textarea", "button"})
MASKED_INPUT = "password"
PASSWORD_MARKS = ('type="password"', "type='password'", "type=password")
HTML_MARKS = ("<!doctype html", "<html", "<head", "<body")


def response_text(header: str | None, body: str | None) -> str:
    """The stored exchange as the web asset sheet joins it."""
    return "\n\n".join(part for part in (header, body) if part)


def is_html(body: str | None, content_type: str | None) -> bool:
    if not body:
        return False
    if "html" in (content_type or "").lower():
        return True
    head = body[:2_000].lower()
    return any(mark in head for mark in HTML_MARKS)


def _value(text: str | None) -> str:
    return " ".join(strip_control(text or "").split())[:MAX_PAGE_VALUE]


class _Outline(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.generator = ""
        self.forms: list[dict] = []
        self.loose: list[dict] = []
        self.scripts: list[str] = []
        self.links: list[str] = []
        self.text: list[str] = []
        self.size = 0
        self._skip = 0
        self._in_title = False
        self._form: dict | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = {k: v or "" for k, v in attrs}
        if tag in SKIPPED:
            self._skip += 1
            if tag == "script" and a.get("src"):
                self.scripts.append(_value(a["src"]))
            return
        if tag == "title":
            self._in_title = True
        elif tag == "meta" and a.get("name", "").lower() == "generator":
            self.generator = _value(a.get("content"))
        elif tag == "form":
            self._form = {
                "method": (a.get("method") or "get").lower(),
                "action": _value(a.get("action")),
                "fields": [],
            }
            self.forms.append(self._form)
        elif tag in FIELDS:
            entry = {
                "name": _value(a.get("name") or a.get("id")),
                "type": (a.get("type") or tag).lower(),
            }
            target = self._form["fields"] if self._form is not None else self.loose
            if entry["name"] or entry["type"] == MASKED_INPUT:
                target.append(entry)
        elif tag == "a" and a.get("href"):
            self.links.append(_value(a["href"]))

    def handle_endtag(self, tag: str) -> None:
        if tag in SKIPPED:
            self._skip = max(0, self._skip - 1)
        elif tag == "title":
            self._in_title = False
        elif tag == "form":
            self._form = None

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title = _value(self.title + data)
            return
        if self._skip or self.size >= PAGE_TEXT_CHARS:
            return
        text = " ".join(strip_control(data).split())
        if text:
            self.text.append(text)
            self.size += len(text) + 1


def _unique(values: list[str], limit: int) -> list[str]:
    return list(dict.fromkeys(v for v in values if v))[:limit]


def outline(body: str | None, content_type: str | None) -> dict | None:
    """What the page holds, or nothing for a body that is not HTML."""
    if not is_html(body, content_type):
        return None
    parser = _Outline()
    try:
        parser.feed((body or "")[:PAGE_PARSE_CHARS])
        parser.close()
    except Exception:
        return None
    forms = [
        {**form, "fields": form["fields"][:MAX_PAGE_INPUTS]}
        for form in parser.forms[:MAX_PAGE_FORMS]
    ]
    fields = [f for form in parser.forms for f in form["fields"]] + parser.loose
    out = {
        "title": parser.title,
        "generator": parser.generator,
        "forms": forms,
        "fields_outside_forms": parser.loose[:MAX_PAGE_INPUTS],
        "password_field": any(f["type"] == MASKED_INPUT for f in fields),
        "scripts": _unique(parser.scripts, MAX_PAGE_SCRIPTS),
        "links": _unique(parser.links, MAX_PAGE_LINKS),
        "text": " ".join(parser.text)[:PAGE_TEXT_CHARS],
    }
    return {k: v for k, v in out.items() if v}
