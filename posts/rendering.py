import markdown
import nh3

ALLOWED_ATTRIBUTES = {tag: set(attrs) for tag, attrs in nh3.ALLOWED_ATTRIBUTES.items()}
ALLOWED_ATTRIBUTES.setdefault("*", set()).add("class")


def render_markdown(text: str) -> str:
    html = markdown.markdown(text, extensions=["fenced_code", "codehilite", "tables"])
    return nh3.clean(html, attributes=ALLOWED_ATTRIBUTES)
