import os
import httpx

from app.db.models import Action, Concept, Lecture, Section
from app.export.markdown import render_lecture_markdown


class NotionExportError(Exception):
    """Raised when Notion configuration or API request fails."""


def export_to_notion(
    lecture: Lecture,
    sections: list[Section],
    concepts: list[Concept],
    actions: list[Action],
    *,
    notion_token: str | None = None,
    parent_page_id: str | None = None,
) -> dict:
    """Create a Notion page under parent_page_id with lecture notes."""
    token = notion_token or os.getenv("NOTION_TOKEN", "")
    parent_id = parent_page_id or os.getenv("NOTION_PARENT_PAGE_ID", "")
    if not token or not parent_id:
        raise NotionExportError("NOTION_TOKEN and NOTION_PARENT_PAGE_ID must be configured")

    md = render_lecture_markdown(lecture, sections, concepts, actions)
    # Split markdown into Notion paragraph blocks (max 2000 chars each)
    blocks = [
        {
            "object": "block",
            "type": "paragraph",
            "paragraph": {
                "rich_text": [{"type": "text", "text": {"content": line[:1900]}}]
            },
        }
        for line in md.splitlines()
        if line.strip()
    ][:100]

    payload = {
        "parent": {"page_id": parent_id},
        "properties": {
            "title": {
                "title": [{"type": "text", "text": {"content": lecture.title[:200]}}]
            }
        },
        "children": blocks,
    }
    headers = {
        "Authorization": f"Bearer {token}",
        "Notion-Version": "2022-06-28",
        "Content-Type": "application/json",
    }
    with httpx.Client(timeout=30.0) as client:
        resp = client.post("https://api.notion.com/v1/pages", json=payload, headers=headers)
        if resp.status_code >= 400:
            raise NotionExportError(f"Notion API error {resp.status_code}: {resp.text[:300]}")
        data = resp.json()

    return {"page_id": data.get("id"), "url": data.get("url")}
