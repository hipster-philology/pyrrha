"""Anonymous usage figures for the administrators: corrections are counted, never attributed to anyone."""
from datetime import date, datetime, timedelta

from app import db
from app.models import ChangeRecord, Corpus
from app.utils.dates import utcnow


def corrections_per_day(days: int, today: date = None):
    """ Number of corrections of each of the last `days` days, oldest first, days without any included

    :return: List of (date, count)
    """
    today = today or utcnow().date()
    first = today - timedelta(days=days - 1)
    day = db.func.date(ChangeRecord.created_on)
    counts = {
        str(value): count for value, count in db.session.query(day, db.func.count(ChangeRecord.id))
        .filter(ChangeRecord.created_on >= datetime.combine(first, datetime.min.time()))
        .group_by(day)
    }
    return [(current, counts.get(current.isoformat(), 0))
            for current in (first + timedelta(days=i) for i in range(days))]


def most_active_corpora(days: int = 30, limit: int = 10):
    """ :return: List of (corpus id, corpus name, number of corrections), most corrected first """
    total = db.func.count(ChangeRecord.id)
    return (
        db.session.query(Corpus.id, Corpus.name, total)
        .join(ChangeRecord, ChangeRecord.corpus == Corpus.id)
        .filter(ChangeRecord.created_on >= utcnow() - timedelta(days=days))
        .group_by(Corpus.id, Corpus.name)
        .order_by(total.desc(), Corpus.name)
        .limit(limit)
        .all()
    )


def usage_statistics():
    """ What the dashboard shows """
    year = corrections_per_day(365)
    month = year[-30:]
    # Columns of the year calendar are weeks, starting on Monday
    padding = [None] * year[0][0].weekday()
    cells = padding + year
    highest = max(count for _, count in year) or 1
    return dict(
        month=month, month_total=sum(count for _, count in month), month_max=max(count for _, count in month) or 1,
        weeks=[cells[i:i + 7] for i in range(0, len(cells), 7)], year_max=highest,
        year_total=sum(count for _, count in year), corpora=most_active_corpora()
    )
