"""Turn the plain text of a posting into safe HTML like a job site shows it.

The API keeps a posting as the text it was given. A job site shows it with
headings, lists and paragraphs, so this module reads the shape of the text
(a short line ending with a colon is a heading, a line that starts with a
dash, a star or a bullet is a list item, a blank line ends a paragraph) and
writes HTML. Every piece of text is escaped first: a posting is data, and a
script in it must stay text.

What it does not do: read markdown or keep any other style of the text.
"""

import html
import re

BULLET = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+(.*\S)\s*$")
HEADING_CHARS = 60


def is_heading(line: str) -> bool:
    """Tell whether a line is a short title ending with a colon."""
    text = line.strip()
    return text.endswith(":") and 1 < len(text) <= HEADING_CHARS


class Builder:
    """Collect the HTML of a posting line by line."""

    def __init__(self) -> None:
        """Start with nothing open."""
        self.parts: list[str] = []
        self.paragraph: list[str] = []
        self.items: list[str] = []

    def close(self) -> None:
        """Write out the paragraph or the list that is open."""
        if self.paragraph:
            self.parts.append(paragraph_html(self.paragraph))
            self.paragraph = []
        if self.items:
            self.parts.append(list_html(self.items))
            self.items = []

    def add(self, line: str) -> None:
        """Take one line of the posting."""
        bullet = BULLET.match(line)
        if bullet:
            if self.paragraph:
                self.close()
            self.items.append(html.escape(bullet.group(1)))
        elif not line.strip():
            self.close()
        elif is_heading(line):
            self.close()
            heading = html.escape(line.strip().rstrip(":"))
            self.parts.append(f"<h3>{heading}</h3>")
        else:
            if self.items:
                self.close()
            self.paragraph.append(line.strip())


def posting_html(text: str, title: str | None = None) -> str:
    """Write the posting as HTML; a first line like the title is dropped."""
    lines = text.replace("\r\n", "\n").split("\n")
    while lines and not lines[0].strip():
        lines.pop(0)
    if title and lines and lines[0].strip() == title.strip():
        lines.pop(0)
    builder = Builder()
    for line in lines:
        builder.add(line)
    builder.close()
    return "\n".join(builder.parts)


def paragraph_html(lines: list[str]) -> str:
    """Write the lines of one paragraph, kept apart by line breaks."""
    return "<p>" + "<br>".join(html.escape(line) for line in lines) + "</p>"


def list_html(items: list[str]) -> str:
    """Write a list; the items are already escaped."""
    return "<ul>" + "".join(f"<li>{item}</li>" for item in items) + "</ul>"


def excerpt(text: str, title: str | None, limit: int = 180) -> str:
    """Return the first words of a posting body as plain text, cut short."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if title and lines and lines[0] == title.strip():
        lines = lines[1:]
    body = " ".join(
        BULLET.sub(r"\1", line) if BULLET.match(line) else line
        for line in lines
        if not is_heading(line)
    )
    return body if len(body) <= limit else body[: limit - 1].rstrip() + "…"
