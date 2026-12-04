"""Small helpers shared by the service modules: cursors, transactions, paging and MySQL error codes."""
import re
from contextlib import contextmanager

# MySQL error numbers the services turn into friendly API errors.
DUPLICATE_ENTRY = 1062      # a UNIQUE or PRIMARY KEY value already exists
ROW_IS_REFERENCED = 1451    # can't delete a row because another table's foreign key points at it
PARENT_ROW_MISSING = 1452   # a foreign key points at a row that doesn't exist


@contextmanager
def cursor(db, dictionary=False):
    """Open a cursor and always close it. With dictionary=True, rows come back as dicts."""
    cur = db.cursor(dictionary=dictionary)
    try:
        yield cur
    finally:
        cur.close()


@contextmanager
def transaction(db):
    """Commit if the block finishes, roll back if it raises.

    Relies on autocommit being off (mysql-connector's default).
    """
    try:
        yield
        db.commit()
    except Exception:
        db.rollback()
        raise


def offset(page, per_page):
    """Row offset for a 1-based page number."""
    return (page - 1) * per_page


def escape_like(text):
    """Escape LIKE wildcards so user search text is matched literally."""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


_DUPLICATE_KEY = re.compile(r"for key '(?:[^'.]+\.)?([^']+)'")


def duplicate_column(error):
    """The unique key named in a duplicate-entry error, e.g. 'email', or None.

    MySQL 8 reports "Duplicate entry 'x' for key 'users.email'"; older versions omit the table.
    A UNIQUE column's index has the column's name, so the key name is the column name.
    """
    match = _DUPLICATE_KEY.search(str(getattr(error, "msg", "") or error))
    return match.group(1) if match else None
