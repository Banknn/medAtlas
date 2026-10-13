"""The guard that lets code which must not run inside a transaction find out that it is in one."""

import threading

import pytest

from medatlas.platform.db import Database, TransactionOpenError, assert_no_transaction_open


def test_outside_a_transaction_the_guard_allows_the_action() -> None:
    assert_no_transaction_open("a model call")


def test_inside_a_transaction_the_guard_refuses_and_names_the_action(db: Database) -> None:
    with db.transaction(), pytest.raises(TransactionOpenError, match="a model call must not run"):
        assert_no_transaction_open("a model call")


def test_the_guard_is_open_again_after_the_transaction_ends(db: Database) -> None:
    with db.transaction():
        pass
    assert_no_transaction_open("a model call")


def test_the_guard_is_open_again_after_a_transaction_fails(db: Database) -> None:
    with pytest.raises(RuntimeError), db.transaction():
        raise RuntimeError("the work failed")
    assert_no_transaction_open("a model call")


def test_nested_transactions_are_counted(db: Database) -> None:
    with db.transaction():
        with db.transaction(), pytest.raises(TransactionOpenError):
            assert_no_transaction_open("x")
        with pytest.raises(TransactionOpenError):
            assert_no_transaction_open("x")  # the outer one is still open
    assert_no_transaction_open("x")


def test_a_transaction_in_one_thread_does_not_block_another_thread(db: Database) -> None:
    allowed: list[bool] = []
    release = threading.Event()
    opened = threading.Event()

    def hold_a_transaction() -> None:
        with db.transaction():
            opened.set()
            release.wait(timeout=10)

    holder = threading.Thread(target=hold_a_transaction)
    holder.start()
    opened.wait(timeout=10)
    try:
        assert_no_transaction_open("a model call")  # this thread has none open
        allowed.append(True)
    finally:
        release.set()
        holder.join()
    assert allowed == [True]


def test_the_error_message_holds_only_the_action_not_data(db: Database) -> None:
    with db.transaction(), pytest.raises(TransactionOpenError) as error:
        assert_no_transaction_open("a model call")
    assert str(error.value) == "a model call must not run while a database transaction is open"
