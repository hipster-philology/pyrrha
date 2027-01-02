from datetime import datetime, timezone


def utcnow() -> datetime:
    """ Current UTC time without a timezone, as the database columns store it

    ``datetime.utcnow`` is deprecated.
    """
    return datetime.now(timezone.utc).replace(tzinfo=None)
