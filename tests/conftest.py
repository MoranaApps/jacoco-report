import logging
import os
import sys
import threading
import warnings

import pytest
from typing import Callable, Optional

from pytest_mock import MockerFixture

from jacoco_report.jacoco_report import JaCoCoReport
from jacoco_report.model.counter import Counter
from jacoco_report.model.coverage import Coverage
from jacoco_report.model.evaluated_report_coverage import EvaluatedReportCoverage, ReportThresholds
from jacoco_report.model.file_coverage import FileCoverage
from jacoco_report.model.pull_request_files import PullRequestFiles
from jacoco_report.model.report_file_coverage import ReportFileCoverage
from jacoco_report.utils.github import GitHub

# The changed lines of a test file that is measured as a whole: every line of the file is changed (the PR adds the
# whole file). An empty set means a diff that changes no line, which is not measured.
ALL_LINES: frozenset[int] = frozenset(range(1, 10_001))


def pr_files(names: list[str], lines: Optional[dict[str, Optional[frozenset[int]]]] = None) -> PullRequestFiles:
    """
    Builds the PullRequestFiles that a mocked GitHub.get_pr_files returns.

    Parameters:
        names: The pull request's file names.
        lines: Per file name, its changed lines (None: unknown). Without it every file's changed lines are unknown.
    """
    return PullRequestFiles(
        filenames=list(names),
        changed_lines=dict.fromkeys(names) if lines is None else dict(lines),
    )


def snapshot_environ() -> dict[str, str]:
    return dict(os.environ)


def restore_environ(snapshot: dict[str, str]) -> None:
    """Keys added since the snapshot are removed; changed or deleted ones are set back to their snapshot value."""
    for key in set(os.environ) - set(snapshot):
        del os.environ[key]
    for key, value in snapshot.items():
        if os.environ.get(key) != value:
            os.environ[key] = value


def snapshot_root_logger() -> tuple[list[logging.Handler], int]:
    root = logging.getLogger()
    return root.handlers[:], root.level


def restore_root_logger(snapshot: tuple[list[logging.Handler], int]) -> None:
    """Handlers added since the snapshot are closed, so a StreamHandler left behind does not keep its stream."""
    handlers, level = snapshot
    root = logging.getLogger()
    added = [handler for handler in root.handlers if handler not in handlers]
    root.handlers[:] = handlers
    root.setLevel(level)
    for handler in added:
        handler.close()


@pytest.fixture(autouse=True)
def restore_environ_after_test():
    """A test that writes os.environ (e.g. INPUT_DEBUG) must not leak it into later tests.

    Session and module fixtures run before this snapshot, so what they set stays.
    """
    snapshot = snapshot_environ()
    yield
    restore_environ(snapshot)


@pytest.fixture(autouse=True)
def restore_process_hooks_after_test():
    """setup_logging replaces the process-wide excepthooks and warnings output; put them back after every test."""
    excepthook = sys.excepthook
    thread_excepthook = threading.excepthook
    showwarning = warnings.showwarning
    yield
    logging.captureWarnings(False)
    sys.excepthook = excepthook
    threading.excepthook = thread_excepthook
    warnings.showwarning = showwarning


@pytest.fixture(autouse=True)
def restore_root_logger_after_test():
    """setup_logging's basicConfig(force=True) replaces the root handlers and level; put them back after every test."""
    snapshot = snapshot_root_logger()
    yield
    restore_root_logger(snapshot)


@pytest.fixture
def mock_logging_setup(mocker: MockerFixture):
    mock_log_config = mocker.patch("logging.basicConfig")
    yield mock_log_config


@pytest.fixture
def github(mocker: MockerFixture) -> GitHub:
    mocker.patch("os.getenv", return_value="fake_repo")
    return GitHub("fake_token")


@pytest.fixture
def jacoco_report() -> JaCoCoReport:
    return JaCoCoReport()


@pytest.fixture
def make_counter() -> Callable[..., Counter]:
    def factory(missed: int = 0, covered: int = 10) -> Counter:
        return Counter(missed=missed, covered=covered)

    return factory


@pytest.fixture
def make_coverage() -> Callable[..., Coverage]:
    def factory(
        instruction: Optional[Counter] = None,
        branch: Optional[Counter] = None,
        line: Optional[Counter] = None,
        complexity: Optional[Counter] = None,
        method: Optional[Counter] = None,
        clazz: Optional[Counter] = None,
    ) -> Coverage:
        return Coverage(
            instruction=instruction if instruction is not None else Counter(missed=0, covered=10),
            branch=branch if branch is not None else Counter(missed=0, covered=10),
            line=line if line is not None else Counter(missed=0, covered=10),
            complexity=complexity if complexity is not None else Counter(missed=0, covered=10),
            method=method if method is not None else Counter(missed=0, covered=10),
            clazz=clazz if clazz is not None else Counter(missed=0, covered=10),
        )

    return factory


@pytest.fixture
def make_file_coverage() -> Callable[..., FileCoverage]:
    def factory(
        file_name: str = "Example.java",
        file_path: str = "com/example",
        instruction: Optional[Counter] = None,
        branch: Optional[Counter] = None,
        line: Optional[Counter] = None,
        complexity: Optional[Counter] = None,
        method: Optional[Counter] = None,
        clazz: Optional[Counter] = None,
    ) -> FileCoverage:
        return FileCoverage(
            file_name=file_name,
            file_path=file_path,
            instruction=instruction if instruction is not None else Counter(missed=0, covered=10),
            branch=branch if branch is not None else Counter(missed=0, covered=10),
            line=line if line is not None else Counter(missed=0, covered=10),
            complexity=complexity if complexity is not None else Counter(missed=0, covered=10),
            method=method if method is not None else Counter(missed=0, covered=10),
            clazz=clazz if clazz is not None else Counter(missed=0, covered=10),
        )

    return factory


@pytest.fixture
def make_report_file_coverage() -> Callable[..., ReportFileCoverage]:
    def factory(
        path: str = "report.xml",
        name: str = "Test Report",
        overall_coverage: Optional[Coverage] = None,
        changed_files_coverage: Optional[dict[str, FileCoverage]] = None,
        group_name: Optional[str] = None,
    ) -> ReportFileCoverage:
        if overall_coverage is None:
            overall_coverage = Coverage(
                instruction=Counter(missed=0, covered=10),
                branch=Counter(missed=0, covered=10),
                line=Counter(missed=0, covered=10),
                complexity=Counter(missed=0, covered=10),
                method=Counter(missed=0, covered=10),
                clazz=Counter(missed=0, covered=10),
            )
        return ReportFileCoverage(
            path=path,
            name=name,
            overall_coverage=overall_coverage,
            changed_files_coverage=changed_files_coverage if changed_files_coverage is not None else {},
            group_name=group_name,
        )

    return factory


@pytest.fixture
def make_evaluated_report_coverage() -> Callable[..., EvaluatedReportCoverage]:
    def factory(
        name: str = "test-report",
        group_name: str = "Unknown",
        overall_passed: bool = True,
        overall_coverage_reached: float = 80.0,
        overall_coverage_threshold: float = 70.0,
        avg_changed_files_passed: bool = True,
        avg_changed_files_coverage_reached: float = 75.0,
        changed_files_threshold: float = 70.0,
        per_changed_file_threshold: float = 60.0,
        changed_files_passed: Optional[dict[str, bool]] = None,
        changed_files_coverage_reached: Optional[dict[str, float]] = None,
    ) -> EvaluatedReportCoverage:
        erc = EvaluatedReportCoverage(name=name, group_name=group_name)
        erc.overall_passed = overall_passed
        erc.overall_coverage_reached = overall_coverage_reached
        erc.thresholds = ReportThresholds(
            overall=overall_coverage_threshold,
            changed_files=changed_files_threshold,
            per_changed_file=per_changed_file_threshold,
        )
        erc.avg_changed_files_passed = avg_changed_files_passed
        erc.avg_changed_files_coverage_reached = avg_changed_files_coverage_reached
        erc.changed_files_passed = changed_files_passed if changed_files_passed is not None else {}
        erc.changed_files_coverage_reached = (
            changed_files_coverage_reached if changed_files_coverage_reached is not None else {}
        )
        return erc

    return factory
