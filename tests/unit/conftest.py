"""
Fixtures for all unit tests.
"""

import os

import pytest


@pytest.fixture(autouse=True)
def no_runner_workspace(restore_environ_after_test: None) -> None:
    """
    Unsets the runner's GITHUB_WORKSPACE, so a run in a test does not read the checkout the tests themselves run from.

    A test that needs a built commit sets it to a workspace of its own. restore_environ_after_test puts the variable
    back. Not done with monkeypatch: requesting it here changes the order in which a test's own patches are undone.
    """
    os.environ.pop("GITHUB_WORKSPACE", None)
