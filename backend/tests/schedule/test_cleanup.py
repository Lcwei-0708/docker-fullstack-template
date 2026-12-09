from unittest.mock import patch

import pytest

from schedule import register_schedules
from schedule.cleanup_tasks import CleanupTasks


class _Result:
    rowcount = 3


class _Session:
    def __init__(self, fail=False):
        self.fail = fail
        self.committed = False
        self.rolled_back = False

    async def execute(self, *args, **kwargs):
        if self.fail:
            raise RuntimeError("db down")
        return _Result()

    async def commit(self):
        self.committed = True

    async def rollback(self):
        self.rolled_back = True


class _SessionLocal:
    def __init__(self, session):
        self.session = session

    def __call__(self):
        session = self.session

        class _Context:
            async def __aenter__(self):
                return session

            async def __aexit__(self, *args):
                return False

        return _Context()


def test_register_schedules_adds_cleanup_jobs():
    with patch("schedule.scheduler.add_job") as add_job:
        register_schedules()

    assert add_job.call_count == 2
    assert [call.kwargs["id"] for call in add_job.call_args_list] == [
        "cleanup_expired_sessions",
        "cleanup_expired_email_verifications",
    ]
    assert add_job.call_args_list[0].kwargs["hour"] == 0
    assert add_job.call_args_list[1].kwargs["hour"] == "*/1"


@pytest.mark.asyncio
async def test_cleanup_expired_sessions_commits():
    session = _Session()
    with patch("schedule.cleanup_tasks.AsyncSessionLocal", _SessionLocal(session)):
        await CleanupTasks().cleanup_expired_sessions()

    assert session.committed is True
    assert session.rolled_back is False


@pytest.mark.asyncio
async def test_cleanup_expired_sessions_rolls_back():
    session = _Session(fail=True)
    with patch("schedule.cleanup_tasks.AsyncSessionLocal", _SessionLocal(session)):
        await CleanupTasks().cleanup_expired_sessions()

    assert session.committed is False
    assert session.rolled_back is True


@pytest.mark.asyncio
async def test_cleanup_expired_email_verifications_commits():
    session = _Session()
    with patch("schedule.cleanup_tasks.AsyncSessionLocal", _SessionLocal(session)):
        await CleanupTasks().cleanup_expired_email_verifications()

    assert session.committed is True
    assert session.rolled_back is False


@pytest.mark.asyncio
async def test_cleanup_expired_email_verifications_rolls_back():
    session = _Session(fail=True)
    with patch("schedule.cleanup_tasks.AsyncSessionLocal", _SessionLocal(session)):
        await CleanupTasks().cleanup_expired_email_verifications()

    assert session.committed is False
    assert session.rolled_back is True
