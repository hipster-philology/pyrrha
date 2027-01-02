""" Markdown written by users (notes and bibliography of control lists), as HTML safe to display """
import markdown
import nh3
from markupsafe import Markup


def render_markdown(text) -> Markup:
    """ Convert Markdown to HTML without scripts, event handlers or unsafe links

    Python-Markdown lets raw HTML through: the result is cleaned with an allow-list.
    """
    return Markup(nh3.clean(markdown.markdown(text or "")))
