"""MkDocs hook: send links that leave docs/ (examples/, vocab/, LICENSE) to GitHub."""

import re

REPO = "https://github.com/cafelabai/cairn-map/blob/main/"


def on_page_markdown(markdown, **kwargs):
    # ponytail: assumes every page sits directly in docs/, so only one "../" level occurs
    return re.sub(r'(\]\(|src="|href=")\.\./', rf"\1{REPO}", markdown)
