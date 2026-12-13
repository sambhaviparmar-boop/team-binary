"""Hold workflow ownership on the same PostgreSQL session that performs writes."""

from contextlib import contextmanager

import psycopg


WORKFLOW_LOCK = (7615156, 132002)


class SyncError(ValueError):
    pass


class SyncBusy(SyncError):
    pass


class OwnershipLost(psycopg.OperationalError):
    pass


@contextmanager
def workflow_connection(open_connection):
    """Close the physical session on exit, releasing any session advisory lock."""
    with open_connection() as connection:
        if not connection.execute("SELECT pg_try_advisory_lock(%s, %s)", WORKFLOW_LOCK).fetchone()[0]:
            raise SyncBusy("Another research synchronization owns the workflow lock.")
        yield connection


def manual_write(open_connection, capture, write):
    """The manual commands retain one retry and the same captured snapshot."""
    snapshot = None
    for attempt in range(2):
        try:
            with workflow_connection(open_connection) as connection:
                if snapshot is None:
                    snapshot = capture()
                return write(snapshot, connection)
        except psycopg.Error as error:
            if attempt or not is_transient(error):
                raise


def workflow_lock_held(connection, *, own_session=False):
    """Observe the current database's workflow lock without acquiring it."""
    return connection.execute("""
        SELECT EXISTS (
            SELECT FROM pg_catalog.pg_locks
            WHERE locktype = 'advisory'
              AND database = (SELECT oid FROM pg_database WHERE datname = current_database())
              AND classid = %s::oid AND objid = %s::oid AND objsubid = 2
              AND mode = 'ExclusiveLock' AND granted
              AND (NOT %s OR pid = pg_backend_pid())
        )
    """, (*WORKFLOW_LOCK, own_session)).fetchone()[0]


def require_ownership(connection):
    # The ownership check and writes share the physical session and transaction.
    if not workflow_lock_held(connection, own_session=True):
        raise OwnershipLost("Research synchronization lost workflow ownership.")


def is_transient(error):
    state = error.sqlstate
    if state is not None:
        return state in {"40001", "40P01", "55P03", "57P01", "57P02", "57P03", "53300",
                         "08000", "08001", "08003", "08006", "08007"}
    return isinstance(error, psycopg.OperationalError)
