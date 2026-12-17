"""Dynamic builder for all 7 Analytics category screens."""

from config import PAGE_BY_KEY
from components.analytics_components import build_query_workspace
from database.analytics_queries import get_queries_for_page


def build_analytics_page(page_key, user):
    """Build the interactive analytics workspace for ``page_key`` and ``user``."""
    page_meta = PAGE_BY_KEY[page_key]
    role = (user or {}).get("role", "viewer")
    queries_for_page = get_queries_for_page(page_key, role)
    return build_query_workspace(page_meta, queries_for_page, user)
