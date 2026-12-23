"""Data source connectors for Deep Research."""

from kim.connectors._stubs import (
    Attachment,
    BaseConnector,
    Document,
    SyncStatus,
)
from kim.connectors.store import KnowledgeStore

__all__ = ["Attachment", "BaseConnector", "Document", "KnowledgeStore", "SyncStatus"]

# Auto-register built-in connectors
import kim.connectors.obsidian  # noqa: F401

try:
    import kim.connectors.gmail  # noqa: F401
except ImportError:
    pass

try:
    import kim.connectors.gmail_imap  # noqa: F401
except ImportError:
    pass

try:
    import kim.connectors.gdrive  # noqa: F401
except ImportError:
    pass  # httpx may not be installed

try:
    import kim.connectors.notion  # noqa: F401
except ImportError:
    pass

try:
    import kim.connectors.granola  # noqa: F401
except ImportError:
    pass

try:
    import kim.connectors.gcontacts  # noqa: F401
except ImportError:
    pass

try:
    import kim.connectors.imessage  # noqa: F401
except ImportError:
    pass

try:
    import kim.connectors.apple_notes  # noqa: F401
except ImportError:
    pass

try:
    import kim.connectors.apple_music  # noqa: F401
except ImportError:
    pass

try:
    import kim.connectors.apple_contacts  # noqa: F401
except ImportError:
    pass

try:
    import kim.connectors.apple_calendar  # noqa: F401
except ImportError:
    pass

try:
    import kim.connectors.slack_connector  # noqa: F401
except ImportError:
    pass

try:
    import kim.connectors.outlook  # noqa: F401
except ImportError:
    pass

try:
    import kim.connectors.imap  # noqa: F401
except ImportError:
    pass

try:
    import kim.connectors.gcalendar  # noqa: F401
except ImportError:
    pass

try:
    import kim.connectors.dropbox  # noqa: F401
except ImportError:
    pass  # httpx may not be installed

try:
    import kim.connectors.whatsapp  # noqa: F401
except ImportError:
    pass

try:
    import kim.connectors.oura  # noqa: F401
except ImportError:
    pass

try:
    import kim.connectors.apple_health  # noqa: F401
except ImportError:
    pass

try:
    import kim.connectors.strava  # noqa: F401
except ImportError:
    pass

try:
    import kim.connectors.spotify  # noqa: F401
except ImportError:
    pass

try:
    import kim.connectors.google_tasks  # noqa: F401
except ImportError:
    pass

try:
    import kim.connectors.weather  # noqa: F401
except ImportError:
    pass

try:
    import kim.connectors.github_notifications  # noqa: F401
except ImportError:
    pass

try:
    import kim.connectors.hackernews  # noqa: F401
except ImportError:
    pass

try:
    import kim.connectors.news_rss  # noqa: F401
except ImportError:
    pass
