import io
import json
import logging
import os
import ssl

import pytest
import requests
from pytest_mock import MockerFixture
from urllib3.connectionpool import HTTPConnectionPool
from urllib3.exceptions import ConnectTimeoutError, ProtocolError, ReadTimeoutError
from urllib3.response import HTTPResponse

from jacoco_report.model.pull_request_files import BuiltCommit
from jacoco_report.utils.github import PR_FILES_CAP, GitHub, get_api_url, get_server_url

# get_api_url / get_server_url (GitHub Enterprise Server: runner default variables, not action inputs)


def test_get_api_url_returns_runner_value(monkeypatch):
    monkeypatch.setenv("GITHUB_API_URL", "https://ghes.example.com/api/v3")
    assert get_api_url() == "https://ghes.example.com/api/v3"


def test_get_server_url_returns_runner_value(monkeypatch):
    monkeypatch.setenv("GITHUB_SERVER_URL", "https://ghes.example.com")
    assert get_server_url() == "https://ghes.example.com"


@pytest.mark.parametrize("env_value", [None, ""])
def test_get_api_url_falls_back_to_github_com(env_value, monkeypatch):
    if env_value is None:
        monkeypatch.delenv("GITHUB_API_URL", raising=False)
    else:
        monkeypatch.setenv("GITHUB_API_URL", env_value)
    assert get_api_url() == "https://api.github.com"


@pytest.mark.parametrize("env_value", [None, ""])
def test_get_server_url_falls_back_to_github_com(env_value, monkeypatch):
    if env_value is None:
        monkeypatch.delenv("GITHUB_SERVER_URL", raising=False)
    else:
        monkeypatch.setenv("GITHUB_SERVER_URL", env_value)
    assert get_server_url() == "https://github.com"


# custom API base (GitHub Enterprise Server)


def test_get_pr_files_uses_custom_api_url(mocker: MockerFixture, monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "fake_repo")
    mock_send = mocker.patch.object(GitHub, "send_request", return_value=None)
    github = GitHub("fake_token", api_url="https://ghes.example.com/api/v3")

    github.get_pr_files(1)

    assert mock_send.call_args.args[1] == "https://ghes.example.com/api/v3/repos/fake_repo/pulls/1/files"


def test_add_comment_uses_custom_api_url(mocker: MockerFixture, monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "fake_repo")
    mock_send = mocker.patch.object(GitHub, "send_request", return_value=None)
    github = GitHub("fake_token", api_url="https://ghes.example.com/api/v3")

    github.add_comment(1, "Test comment")

    assert mock_send.call_args.args[1] == "https://ghes.example.com/api/v3/repos/fake_repo/issues/1/comments"


def _capture_request_headers(mocker: MockerFixture):
    """Patch the transport so the real requests session runs and the headers of the prepared request are recorded."""
    seen = []

    def fake_send(request, **kwargs):
        seen.append(dict(request.headers))
        response = requests.Response()
        response.status_code = 200
        response.raw = io.BytesIO(b"[]")
        return response

    mocker.patch("requests.adapters.HTTPAdapter.send", side_effect=fake_send)
    return seen


def test_session_sends_no_host_header_and_keeps_authorization(mocker: MockerFixture):
    seen = _capture_request_headers(mocker)

    GitHub("fake_token", api_url="https://ghes.example.com/api/v3").send_request("GET", "https://ghes.example.com/x")

    assert "Host" not in seen[0]
    assert seen[0]["Authorization"] == "Bearer fake_token"


# send_request


def testsend_request_get(mocker: MockerFixture):
    mock_session = mocker.Mock()
    mock_response = mocker.Mock()
    mock_response.raise_for_status = mocker.Mock()
    mock_session.get.return_value = mock_response
    mocker.patch("requests.Session", return_value=mock_session)
    github = GitHub("fake_token")

    response = github.send_request("GET", "https://api.github.com/test")

    mock_session.get.assert_called_once_with("https://api.github.com/test", params=None, timeout=(10, 60))
    mock_response.raise_for_status.assert_called_once()
    assert response == mock_response


def testsend_request_post(mocker: MockerFixture):
    mock_session = mocker.Mock()
    mock_response = mocker.Mock()
    mock_response.raise_for_status = mocker.Mock()
    mock_session.post.return_value = mock_response
    mocker.patch("requests.Session", return_value=mock_session)
    github = GitHub("fake_token")

    response = github.send_request("POST", "https://api.github.com/test", data={"key": "value"})

    mock_session.post.assert_called_once_with(
        "https://api.github.com/test", json={"key": "value"}, params=None, timeout=(10, 60)
    )
    mock_response.raise_for_status.assert_called_once()
    assert response == mock_response


def testsend_request_patch(mocker: MockerFixture):
    mock_session = mocker.Mock()
    mock_response = mocker.Mock()
    mock_response.raise_for_status = mocker.Mock()
    mock_session.patch.return_value = mock_response
    mocker.patch("requests.Session", return_value=mock_session)
    github = GitHub("fake_token")

    response = github.send_request("PATCH", "https://api.github.com/test", data={"key": "value"})

    mock_session.patch.assert_called_once_with(
        "https://api.github.com/test", json={"key": "value"}, params=None, timeout=(10, 60)
    )
    mock_response.raise_for_status.assert_called_once()
    assert response == mock_response


def testsend_request_delete(mocker: MockerFixture):
    mock_session = mocker.Mock()
    mock_response = mocker.Mock()
    mock_response.raise_for_status = mocker.Mock()
    mock_session.delete.return_value = mock_response
    mocker.patch("requests.Session", return_value=mock_session)
    github = GitHub("fake_token")

    response = github.send_request("DELETE", "https://api.github.com/test", data={"key": "value"})

    mock_session.delete.assert_called_once_with(
        "https://api.github.com/test", json={"key": "value"}, params=None, timeout=(10, 60)
    )
    mock_response.raise_for_status.assert_called_once()
    assert response == mock_response


def testsend_request_unsupported_method(mocker: MockerFixture):
    mock_logger = mocker.patch("jacoco_report.utils.github.logger")
    github = GitHub("fake_token")

    response = github.send_request("PUT", "https://api.github.com/test")

    mock_logger.error.assert_called_once_with("Unsupported HTTP method: %s.", "PUT")
    assert response is None


def testsend_request_get_http_error(mocker: MockerFixture):
    mock_session = mocker.Mock()
    mock_response = mocker.Mock()
    mock_response.raise_for_status.side_effect = requests.HTTPError("HTTP Error")
    mock_session.get.return_value = mock_response
    mocker.patch("requests.Session", return_value=mock_session)
    github = GitHub("fake_token")

    response = github.send_request("GET", "https://api.github.com/test")

    mock_session.get.assert_called_once_with("https://api.github.com/test", params=None, timeout=(10, 60))
    mock_response.raise_for_status.assert_called_once()
    assert response is None


def testsend_request_get_timeout(mocker: MockerFixture):
    mock_session = mocker.Mock()
    mock_session.get.side_effect = requests.Timeout("Read timed out")
    mocker.patch("requests.Session", return_value=mock_session)
    mock_logger = mocker.patch("jacoco_report.utils.github.logger")
    github = GitHub("fake_token")

    response = github.send_request("GET", "https://api.github.com/test")

    mock_session.get.assert_called_once_with("https://api.github.com/test", params=None, timeout=(10, 60))
    mock_logger.error.assert_called_once()
    assert response is None


def testsend_request_post_request_exception(mocker: MockerFixture):
    mock_session = mocker.Mock()
    mock_session.post.side_effect = requests.RequestException("Request Exception")
    mocker.patch("requests.Session", return_value=mock_session)
    github = GitHub("fake_token")

    response = github.send_request("POST", "https://api.github.com/test", data={"key": "value"})

    mock_session.post.assert_called_once_with(
        "https://api.github.com/test", json={"key": "value"}, params=None, timeout=(10, 60)
    )
    assert response is None


# get_pr_number


def test_get_pr_number(mocker: MockerFixture):
    mocker.patch("os.getenv", return_value="fake_event_path")
    mock_open = mocker.patch("builtins.open", mocker.mock_open(read_data='{"pull_request": {"number": 123}}'))
    github = GitHub("fake_token")

    pr_number = github.get_pr_number()

    mock_open.assert_called_once_with("fake_event_path", "r", encoding="utf-8")
    assert pr_number == 123


def test_get_pr_number_no_pr(mocker: MockerFixture):
    mocker.patch("os.getenv", return_value="fake_event_path")
    mock_open = mocker.patch("builtins.open", mocker.mock_open(read_data='{"not_a_pull_request": {}}'))
    github = GitHub("fake_token")

    pr_number = github.get_pr_number()

    mock_open.assert_called_once_with("fake_event_path", "r", encoding="utf-8")
    assert pr_number is None


# add_comment


def test_add_comment(mocker: MockerFixture):
    mocker.patch("os.getenv", return_value="fake_repo")
    mock_response = mocker.Mock()
    mock_send_req = mocker.patch.object(GitHub, "send_request", return_value=mock_response)
    github = GitHub("fake_token")

    github.add_comment(1, "Test comment")

    mock_send_req.assert_called_once_with(
        "POST", "https://api.github.com/repos/fake_repo/issues/1/comments", data={"body": "Test comment"}
    )


def test_add_comment_failed_request(mocker: MockerFixture):
    mocker.patch("os.getenv", return_value="fake_repo")
    mock_send_req = mocker.patch.object(GitHub, "send_request", return_value=None)
    github = GitHub("fake_token")

    github.add_comment(1, "Test comment")

    mock_send_req.assert_called_once_with(
        "POST", "https://api.github.com/repos/fake_repo/issues/1/comments", data={"body": "Test comment"}
    )


# get_comments


def test_get_comments(mocker: MockerFixture):
    mocker.patch("os.getenv", return_value="fake_repo")
    mock_response = mocker.Mock()
    mock_response.json.return_value = [{"body": "comment1"}, {"body": "comment2"}]
    mock_send_req = mocker.patch.object(GitHub, "send_request", return_value=mock_response)
    github = GitHub("fake_token")

    comments = github.get_comments(1)

    mock_send_req.assert_called_once_with(
        "GET", "https://api.github.com/repos/fake_repo/issues/1/comments?per_page=100&page=1"
    )
    assert comments == [{"body": "comment1"}, {"body": "comment2"}]


def test_get_comments_pagination(mocker: MockerFixture):
    # Arrange
    comments_page_1 = [{"id": i, "body": f"comment {i}"} for i in range(100)]
    comments_page_2 = [{"id": 100, "body": "comment 100"}]

    mock_response_1 = mocker.Mock()
    mock_response_1.json.return_value = comments_page_1
    mock_response_2 = mocker.Mock()
    mock_response_2.json.return_value = comments_page_2

    mocker.patch("jacoco_report.utils.github.GitHub.send_request", side_effect=[mock_response_1, mock_response_2])

    mocker.patch("os.getenv", return_value="owner/repo")

    from jacoco_report.utils.github import GitHub

    gh = GitHub("token")

    # Act
    all_comments = gh.get_comments(pr_number=1, per_page=100)

    # Assert
    assert all_comments is not None
    assert len(all_comments) == 101
    assert all_comments[0]["id"] == 0
    assert all_comments[-1]["id"] == 100


def test_get_comments_unexpected_format(mocker: MockerFixture):
    mock_logger = mocker.patch("jacoco_report.utils.github.logger")
    mocker.patch("os.getenv", return_value="fake_repo")
    mock_response = mocker.Mock()
    mock_response.json.return_value = {"body": "comment1"}
    mock_send_req = mocker.patch.object(GitHub, "send_request", return_value=mock_response)
    github = GitHub("fake_token")

    comments = github.get_comments(1)

    assert comments is None
    mock_send_req.assert_called_once_with(
        "GET", "https://api.github.com/repos/fake_repo/issues/1/comments?per_page=100&page=1"
    )

    mock_logger.error.assert_called_once()
    call_args = mock_logger.error.call_args
    assert call_args[0][0] == "Unexpected response format (page %d): %s"


def test_get_comments_page_1_request_fails_returns_none(mocker: MockerFixture):
    mocker.patch("os.getenv", return_value="fake_repo")
    mocker.patch.object(GitHub, "send_request", return_value=None)
    github = GitHub("fake_token")

    assert github.get_comments(1) is None


def test_get_comments_page_2_request_fails_returns_none(mocker: MockerFixture):
    mocker.patch("os.getenv", return_value="fake_repo")
    full_page = mocker.Mock()
    full_page.json.return_value = [{"id": i, "body": f"comment {i}"} for i in range(100)]
    mock_send_req = mocker.patch.object(GitHub, "send_request", side_effect=[full_page, None])
    github = GitHub("fake_token")

    assert github.get_comments(1) is None
    assert mock_send_req.call_count == 2


def test_get_comments_non_json_body_returns_none(mocker: MockerFixture):
    mock_logger = mocker.patch("jacoco_report.utils.github.logger")
    mocker.patch("os.getenv", return_value="fake_repo")
    mock_response = mocker.Mock()
    mock_response.json.side_effect = ValueError("Expecting value: line 1 column 1 (char 0)")
    mocker.patch.object(GitHub, "send_request", return_value=mock_response)
    github = GitHub("fake_token")

    assert github.get_comments(1) is None
    mock_logger.error.assert_called_once()


@pytest.mark.parametrize("body", [b"<html><body>Service unavailable</body></html>", b""], ids=["html", "empty"])
def test_get_comments_real_non_json_response_returns_none(mocker: MockerFixture, body):
    """A real 200 response whose body is not JSON makes get_comments return None instead of raising."""
    mocker.patch("os.getenv", return_value="fake_repo")
    response = requests.Response()
    response.status_code = 200
    response._content = body
    mocker.patch.object(GitHub, "send_request", return_value=response)
    github = GitHub("fake_token")

    assert github.get_comments(1) is None


def test_get_comments_empty_list_returns_empty_list(mocker: MockerFixture):
    mocker.patch("os.getenv", return_value="fake_repo")
    mock_response = mocker.Mock()
    mock_response.json.return_value = []
    mocker.patch.object(GitHub, "send_request", return_value=mock_response)
    github = GitHub("fake_token")

    assert github.get_comments(1) == []


# update_comment


def test_update_comment_success(mocker: MockerFixture):
    mocker.patch("os.getenv", return_value="fake_repo")
    mock_response = mocker.Mock()
    mock_response.json.return_value = {"body": "Updated comment"}
    mock_send_req = mocker.patch.object(GitHub, "send_request", return_value=mock_response)
    github = GitHub("fake_token")

    result = github.update_comment(1, "Updated comment")

    mock_send_req.assert_called_once_with(
        "PATCH", "https://api.github.com/repos/fake_repo/issues/comments/1", data={"body": "Updated comment"}
    )
    assert result is True


def test_update_comment_failed_request(mocker: MockerFixture):
    mocker.patch("os.getenv", return_value="fake_repo")
    mock_send_req = mocker.patch.object(GitHub, "send_request", return_value=None)
    github = GitHub("fake_token")

    result = github.update_comment(1, "Updated comment")

    mock_send_req.assert_called_once_with(
        "PATCH", "https://api.github.com/repos/fake_repo/issues/comments/1", data={"body": "Updated comment"}
    )
    assert result is False


def test_update_comment_unexpected_response_format(mocker: MockerFixture):
    mocker.patch("os.getenv", return_value="fake_repo")
    mock_response = mocker.Mock()
    mock_response.json.return_value = {"body": "unexpected_value"}
    mock_send_req = mocker.patch.object(GitHub, "send_request", return_value=mock_response)
    github = GitHub("fake_token")

    result = github.update_comment(1, "Updated comment")

    mock_send_req.assert_called_once_with(
        "PATCH", "https://api.github.com/repos/fake_repo/issues/comments/1", data={"body": "Updated comment"}
    )
    assert result is False


@pytest.mark.parametrize(
    ("json_return", "json_error"),
    [
        pytest.param(None, ValueError("Expecting value: line 1 column 1 (char 0)"), id="non-json-body"),
        pytest.param({"id": 1}, None, id="json-without-body"),
        pytest.param(["body"], None, id="json-list"),
        pytest.param(None, None, id="json-null"),
    ],
)
def test_update_comment_unusable_2xx_response_returns_false(mocker: MockerFixture, caplog, json_return, json_error):
    mocker.patch("os.getenv", return_value="fake_repo")
    mock_response = mocker.Mock()
    mock_response.json.return_value = json_return
    mock_response.json.side_effect = json_error
    mocker.patch.object(GitHub, "send_request", return_value=mock_response)
    github = GitHub("fake_token")

    with caplog.at_level(logging.ERROR, logger="jacoco_report.utils.github"):
        result = github.update_comment(1, "Updated comment")

    assert result is False
    assert "Unexpected response format when updating comment" in caplog.text


# delete pr comment


def test_delete_pr_comment_success(mocker: MockerFixture, github):
    mock_response = mocker.Mock()
    mock_response.status_code = 204  # HTTP 204 No Content
    mocker.patch.object(github, "send_request", return_value=mock_response)

    result = github.delete_comment(123)

    github.send_request.assert_called_once_with("DELETE", "https://api.github.com/repos/fake_repo/issues/comments/123")
    assert result is True


def test_delete_pr_comment_failed_request(mocker: MockerFixture, github):
    mocker.patch.object(github, "send_request", return_value=None)

    result = github.delete_comment(123)

    github.send_request.assert_called_once_with("DELETE", "https://api.github.com/repos/fake_repo/issues/comments/123")
    assert result is False


def test_delete_pr_comment_unexpected_response(mocker: MockerFixture, github):
    mock_response = mocker.Mock()
    mock_response.status_code = 400  # HTTP 400 Bad Request
    mocker.patch.object(github, "send_request", return_value=mock_response)

    result = github.delete_comment(123)

    github.send_request.assert_called_once_with("DELETE", "https://api.github.com/repos/fake_repo/issues/comments/123")
    assert result is False


# ca_bundle

CA_PATH = "/etc/ssl/corp-ca.pem"


@pytest.mark.parametrize("method", ["GET", "POST", "PATCH", "DELETE"])
def test_send_request_passes_ca_bundle_as_verify(method, mocker: MockerFixture):
    mock_session = mocker.Mock()
    mocker.patch("requests.Session", return_value=mock_session)
    github = GitHub("fake_token", CA_PATH)

    github.send_request(method, "https://api.github.com/test")

    call = getattr(mock_session, method.lower()).call_args
    assert call.args == ("https://api.github.com/test",)
    assert call.kwargs["verify"] == CA_PATH


def _capture_verify_sent_to_adapter(mocker: MockerFixture):
    """Patch the transport so the real requests merge logic runs and the verify value that reaches it is recorded."""
    seen = []

    def fake_send(request, **kwargs):
        seen.append(kwargs["verify"])
        response = requests.Response()
        response.status_code = 200
        response.raw = io.BytesIO(b"[]")
        return response

    mocker.patch("requests.adapters.HTTPAdapter.send", side_effect=fake_send)
    return seen


@pytest.mark.parametrize("env_name", ["REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE"])
def test_ca_bundle_input_wins_over_env_bundle(env_name, mocker: MockerFixture):
    seen = _capture_verify_sent_to_adapter(mocker)
    mocker.patch.dict(os.environ, {env_name: "/env/other.pem"})

    GitHub("fake_token", CA_PATH).send_request("GET", "https://api.github.com/test")

    assert seen == [CA_PATH]


def test_unset_ca_bundle_keeps_requests_ca_bundle_env(mocker: MockerFixture):
    seen = _capture_verify_sent_to_adapter(mocker)
    mocker.patch.dict(os.environ, {"REQUESTS_CA_BUNDLE": "/env/corp.pem"})

    GitHub("fake_token").send_request("GET", "https://api.github.com/test")

    assert seen == ["/env/corp.pem"]


# retry of transient failures: GET only (#256)

TRANSIENT_FAILURES = [
    pytest.param(429, id="429"),
    pytest.param(500, id="500"),
    pytest.param(502, id="502"),
    pytest.param(503, id="503"),
    pytest.param(504, id="504"),
    pytest.param(ProtocolError("Connection aborted.", ConnectionResetError(54, "reset")), id="connection-reset"),
    pytest.param(ReadTimeoutError(HTTPConnectionPool("api.github.com"), "/test", "Read timed out."), id="read-timeout"),
    pytest.param(ConnectTimeoutError("Connect timed out."), id="connect-timeout"),
]


def _fake_transport(mocker: MockerFixture, outcomes):
    """
    Patch urllib3 below its retry loop: attempt n gets outcomes[n], a status code, a (status, headers) pair or an
    exception. Returns the methods of the attempts made and the mocked sleep.
    """
    methods: list[str] = []

    def fake_make_request(conn, method, url, **kwargs):
        outcome = outcomes[len(methods)]
        methods.append(method)
        if isinstance(outcome, Exception):
            raise outcome
        status, headers = outcome if isinstance(outcome, tuple) else (outcome, {})
        return HTTPResponse(
            body=io.BytesIO(b"[]"), status=status, headers=headers, preload_content=False, request_method=method
        )

    mocker.patch("urllib3.connectionpool.HTTPConnectionPool._make_request", side_effect=fake_make_request)
    mocker.patch.dict(os.environ, {"NO_PROXY": "*"})
    return methods, mocker.patch("time.sleep")


@pytest.mark.parametrize("failure", TRANSIENT_FAILURES)
def test_get_retries_transient_failure(failure, mocker: MockerFixture):
    methods, _ = _fake_transport(mocker, [failure, 200])

    response = GitHub("fake_token").send_request("GET", "https://api.github.com/test")

    assert response is not None
    assert response.status_code == 200
    assert methods == ["GET", "GET"]


def test_get_gives_up_after_three_retries_with_exponential_backoff(mocker: MockerFixture):
    methods, sleep = _fake_transport(mocker, [502, 502, 502, 502, 200])

    response = GitHub("fake_token").send_request("GET", "https://api.github.com/test")

    assert response is None
    assert methods == ["GET"] * 4
    assert [call.args[0] for call in sleep.call_args_list] == [2, 4]


@pytest.mark.parametrize(
    "retry_after, expected_wait", [pytest.param("7", 7, id="honoured"), pytest.param("3600", 60, id="capped")]
)
def test_get_waits_for_retry_after(retry_after, expected_wait, mocker: MockerFixture):
    methods, sleep = _fake_transport(mocker, [(429, {"Retry-After": retry_after}), 200])

    response = GitHub("fake_token").send_request("GET", "https://api.github.com/test")

    assert response is not None
    assert response.status_code == 200
    assert methods == ["GET", "GET"]
    sleep.assert_called_once_with(expected_wait)


@pytest.mark.parametrize("method", ["POST", "PATCH", "DELETE"])
@pytest.mark.parametrize(
    "failure", TRANSIENT_FAILURES + [pytest.param(ssl.SSLError("bad record mac"), id="ssl-error-after-send")]
)
def test_write_is_sent_once_on_failure(method, failure, mocker: MockerFixture):
    methods, _ = _fake_transport(mocker, [failure, 200])

    response = GitHub("fake_token").send_request(method, "https://api.github.com/test", data={"body": "x"})

    assert response is None
    assert methods == [method]


def test_each_retry_logs_a_warning(mocker: MockerFixture, caplog):
    _fake_transport(mocker, [502, ProtocolError("Connection aborted."), 200])
    caplog.set_level(logging.WARNING, logger="jacoco_report.utils.github")

    GitHub("fake_token").send_request("GET", "https://api.github.com/test")

    warnings = [
        r.getMessage()
        for r in caplog.records
        if r.name == "jacoco_report.utils.github" and r.levelno == logging.WARNING
    ]
    assert len(warnings) == 2
    assert "GET /test" in warnings[0] and "502" in warnings[0] and "2 retries left" in warnings[0]
    assert "Connection aborted." in warnings[1] and "1 retries left" in warnings[1]


@pytest.mark.parametrize("url", ["https://api.github.com/test", "http://ghes.example.com/api/v3/test"])
def test_session_pins_retry_config(url, mocker: MockerFixture):
    adapters = []

    def fake_send(adapter, request, **kwargs):
        adapters.append(adapter)
        response = requests.Response()
        response.status_code = 200
        return response

    mocker.patch("requests.adapters.HTTPAdapter.send", autospec=True, side_effect=fake_send)

    GitHub("fake_token").send_request("GET", url)

    retry = adapters[0].max_retries
    assert retry.total == 3
    assert retry.backoff_factor == 1
    assert set(retry.status_forcelist) == {429, 500, 502, 503, 504}
    assert set(retry.allowed_methods) == {"GET"}
    assert retry.respect_retry_after_header is True
    assert retry.retry_after_max == 60
    assert retry.raise_on_status is False


def _error_messages(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [
        r.getMessage() for r in caplog.records if r.name == "jacoco_report.utils.github" and r.levelno == logging.ERROR
    ]


RATE_LIMITED = {"X-RateLimit-Remaining": "0"}
NOT_RATE_LIMITED = {"X-RateLimit-Remaining": "4999"}


@pytest.mark.parametrize(
    "method, status, headers, hint_marker",
    [
        pytest.param("GET", 401, {}, "token is invalid or expired", id="401-get"),
        pytest.param("GET", 403, {}, "token lacks a permission", id="403-get-no-rate-header"),
        pytest.param("POST", 403, NOT_RATE_LIMITED, "token lacks a permission", id="403-post-fork-pr"),
        pytest.param("GET", 403, RATE_LIMITED, "rate limit is exhausted", id="403-rate-limited"),
        pytest.param("GET", 404, {}, "can't access this repository", id="404-get"),
    ],
)
def test_http_error_logs_hint_after_error(
    method: str,
    status: int,
    headers: dict[str, str],
    hint_marker: str,
    mocker: MockerFixture,
    caplog: pytest.LogCaptureFixture,
) -> None:
    _fake_transport(mocker, [(status, headers)])
    caplog.set_level(logging.ERROR, logger="jacoco_report.utils.github")

    response = GitHub("ghs_secret_token_value").send_request(method, "https://api.github.com/test", data={})

    assert response is None
    errors = _error_messages(caplog)
    assert len(errors) == 2
    assert errors[0].startswith("HTTP error occurred:")
    assert errors[1].startswith("Hint: ")
    assert hint_marker in errors[1]
    assert "\n" not in errors[1]
    assert "ghs_secret_token_value" not in caplog.text


@pytest.mark.parametrize("method", ["GET", "POST"])
def test_forbidden_hint_names_report_target_summary(method: str, mocker: MockerFixture, caplog) -> None:
    # Points a read-only token at the write-free target: the comment needs `issues: write`, the summary does not.
    _fake_transport(mocker, [(403, {})])
    caplog.set_level(logging.ERROR, logger="jacoco_report.utils.github")

    GitHub("ghs_secret_token_value").send_request(method, "https://api.github.com/test", data={})

    errors = _error_messages(caplog)
    assert "`report-target: summary` shows the report without write permission." in errors[1]
    assert "fork PRs" not in errors[1]
    assert "Dependabot" not in errors[1]


@pytest.mark.parametrize(
    "method, outcomes",
    [
        pytest.param("GET", [500, 500, 500, 500], id="500-retries-exhausted"),
        pytest.param("GET", [502, 502, 502, 502], id="502-retries-exhausted"),
        pytest.param("GET", [422], id="422"),
    ],
)
def test_other_statuses_log_no_hint(
    method: str, outcomes: list[int], mocker: MockerFixture, caplog: pytest.LogCaptureFixture
) -> None:
    _fake_transport(mocker, outcomes)
    caplog.set_level(logging.ERROR, logger="jacoco_report.utils.github")

    response = GitHub("ghs_secret_token_value").send_request(method, "https://api.github.com/test")

    assert response is None
    errors = _error_messages(caplog)
    assert len(errors) == 1
    assert errors[0].startswith("HTTP error occurred:")


# get_pr_files


def _files_page(mocker: MockerFixture, files: list[dict]):
    response = mocker.Mock()
    response.json.return_value = files
    return response


def test_get_pr_files_uses_passed_pr_number_not_github_ref(mocker: MockerFixture, monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "fake_repo")
    monkeypatch.setenv("GITHUB_REF", "refs/heads/main")
    mock_send = mocker.patch.object(
        GitHub, "send_request", return_value=_files_page(mocker, [{"filename": "file1.py"}])
    )
    github = GitHub("fake_token")

    result = github.get_pr_files(5)
    assert result is not None

    assert result.filenames == ["file1.py"]
    assert mock_send.call_args.args[1] == "https://api.github.com/repos/fake_repo/pulls/5/files"


def test_get_pr_files_parses_patch_into_changed_lines(mocker: MockerFixture, monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "fake_repo")
    patch = "@@ -1,2 +1,3 @@\n a\n+b\n c"
    mocker.patch.object(
        GitHub,
        "send_request",
        return_value=_files_page(mocker, [{"filename": "a.py", "status": "modified", "changes": 1, "patch": patch}]),
    )
    github = GitHub("fake_token")

    result = github.get_pr_files(1)
    assert result is not None

    assert result.filenames == ["a.py"]
    assert result.changed_lines == {"a.py": frozenset({2})}


def test_get_pr_files_without_patch_and_no_changes_has_no_changed_lines(mocker: MockerFixture, monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "fake_repo")
    mocker.patch.object(
        GitHub,
        "send_request",
        return_value=_files_page(mocker, [{"filename": "moved.py", "status": "renamed", "changes": 0}]),
    )
    github = GitHub("fake_token")

    result = github.get_pr_files(1)
    assert result is not None

    assert result.changed_lines == {"moved.py": frozenset()}


def test_get_pr_files_without_patch_with_changes_is_unknown_and_logged_once(mocker: MockerFixture, monkeypatch, caplog):
    monkeypatch.setenv("GITHUB_REPOSITORY", "fake_repo")
    mocker.patch.object(
        GitHub,
        "send_request",
        return_value=_files_page(
            mocker,
            [
                {"filename": "big.java", "status": "modified", "changes": 4000},
                {"filename": "logo.png", "status": "modified", "changes": 3},
                {"filename": "ok.py", "status": "modified", "changes": 1, "patch": "@@ -1 +1 @@\n+x"},
            ],
        ),
    )
    github = GitHub("fake_token")

    with caplog.at_level(logging.INFO, logger="jacoco_report.utils.github"):
        result = github.get_pr_files(1)
        assert result is not None

    assert result.changed_lines == {"big.java": None, "logo.png": None, "ok.py": frozenset({1})}
    unknown_records = [r for r in caplog.records if "lines unknown" in r.getMessage()]
    assert len(unknown_records) == 1
    assert unknown_records[0].levelno == logging.INFO
    assert "big.java" in unknown_records[0].getMessage()
    assert "logo.png" in unknown_records[0].getMessage()
    assert "ok.py" not in unknown_records[0].getMessage()


def test_get_pr_files_without_patch_and_changes_key_missing_is_unknown(mocker: MockerFixture, monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "fake_repo")
    mocker.patch.object(GitHub, "send_request", return_value=_files_page(mocker, [{"filename": "x.bin"}]))
    github = GitHub("fake_token")

    result = github.get_pr_files(1)
    assert result is not None

    assert result.changed_lines == {"x.bin": None}


def test_get_pr_files_keys_renamed_file_by_new_name(mocker: MockerFixture, monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "fake_repo")
    patch = "@@ -4 +4 @@\n-old\n+new"
    mocker.patch.object(
        GitHub,
        "send_request",
        return_value=_files_page(
            mocker,
            [
                {
                    "filename": "new/Name.java",
                    "previous_filename": "old/Name.java",
                    "status": "renamed",
                    "changes": 2,
                    "patch": patch,
                }
            ],
        ),
    )
    github = GitHub("fake_token")

    result = github.get_pr_files(1)
    assert result is not None

    assert result.filenames == ["new/Name.java"]
    assert result.changed_lines == {"new/Name.java": frozenset({4})}


def test_get_pr_files_keeps_removed_file_in_filenames_only(mocker: MockerFixture, monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "fake_repo")
    mocker.patch.object(
        GitHub,
        "send_request",
        return_value=_files_page(
            mocker,
            [{"filename": "gone.py", "status": "removed", "changes": 2, "patch": "@@ -1,2 +0,0 @@\n-a\n-b"}],
        ),
    )
    github = GitHub("fake_token")

    result = github.get_pr_files(1)
    assert result is not None

    assert result.filenames == ["gone.py"]
    assert "gone.py" not in result.changed_lines


def test_get_pr_files_reads_every_page(mocker: MockerFixture, monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "fake_repo")
    first_page = [{"filename": f"f{i}.py", "changes": 0} for i in range(100)]
    second_page = [{"filename": "last.py", "changes": 0}]
    mock_send = mocker.patch.object(
        GitHub,
        "send_request",
        side_effect=[_files_page(mocker, first_page), _files_page(mocker, second_page)],
    )
    github = GitHub("fake_token")

    result = github.get_pr_files(1)
    assert result is not None

    assert len(result.filenames) == 101
    assert result.filenames[-1] == "last.py"
    assert [c.kwargs["params"]["page"] for c in mock_send.call_args_list] == [1, 2]


def test_get_pr_files_none_response(mocker: MockerFixture, monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "fake_repo")
    mocker.patch.object(GitHub, "send_request", return_value=None)
    github = GitHub("fake_token")

    assert github.get_pr_files(1) is None


def _paged_files(mocker: MockerFixture, total: int):
    """Fake the files endpoint: pages of 100 entries, then an empty page."""

    def respond(method, url, params=None):
        start = (params["page"] - 1) * 100
        return _files_page(
            mocker, [{"filename": f"f{i}.py", "changes": 0} for i in range(start, min(start + 100, total))]
        )

    return respond


def test_get_pr_files_warns_once_when_read_reaches_the_file_cap(mocker: MockerFixture, monkeypatch, caplog):
    monkeypatch.setenv("GITHUB_REPOSITORY", "fake_repo")
    mocker.patch.object(GitHub, "send_request", side_effect=_paged_files(mocker, PR_FILES_CAP))
    github = GitHub("fake_token")

    with caplog.at_level(logging.WARNING, logger="jacoco_report.utils.github"):
        result = github.get_pr_files(1)
        assert result is not None

    assert len(result.filenames) == PR_FILES_CAP
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert "truncated" in warnings[0].getMessage()
    assert str(PR_FILES_CAP) in warnings[0].getMessage()


def test_get_pr_files_no_cap_warning_below_the_file_cap(mocker: MockerFixture, monkeypatch, caplog):
    monkeypatch.setenv("GITHUB_REPOSITORY", "fake_repo")
    mocker.patch.object(GitHub, "send_request", side_effect=_paged_files(mocker, PR_FILES_CAP - 1))
    github = GitHub("fake_token")

    with caplog.at_level(logging.WARNING, logger="jacoco_report.utils.github"):
        github.get_pr_files(1)

    assert [r for r in caplog.records if r.levelno == logging.WARNING] == []


# get_head_sha_from_event and get_pull_request_head_sha

_HEAD_SHA = "a" * 40


def _event_file(tmp_path, payload: str) -> str:
    path = tmp_path / "event.json"
    path.write_text(payload, encoding="utf-8")
    return str(path)


def test_head_sha_from_event_reads_pull_request_head_sha(tmp_path, monkeypatch):
    payload = json.dumps({"pull_request": {"number": 1, "head": {"sha": _HEAD_SHA}}})
    monkeypatch.setenv("GITHUB_EVENT_PATH", _event_file(tmp_path, payload))

    assert GitHub("fake_token").get_head_sha_from_event() == _HEAD_SHA


def test_head_sha_from_event_is_none_without_event_path(monkeypatch):
    monkeypatch.delenv("GITHUB_EVENT_PATH", raising=False)

    assert GitHub("fake_token").get_head_sha_from_event() is None


def test_head_sha_from_event_is_none_when_the_file_is_missing(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(tmp_path / "missing.json"))

    assert GitHub("fake_token").get_head_sha_from_event() is None


@pytest.mark.parametrize(
    "payload",
    [
        "{not json",
        '{"pull_request": {"number": 1}}',
        '{"pull_request": {"head": {"ref": "main"}}}',
        '{"pull_request": {"head": {"sha": 12345}}}',
        '{"not_a_pull_request": {}}',
        "[]",
    ],
)
def test_head_sha_from_event_is_none_when_payload_has_no_string_sha(tmp_path, monkeypatch, payload):
    monkeypatch.setenv("GITHUB_EVENT_PATH", _event_file(tmp_path, payload))

    assert GitHub("fake_token").get_head_sha_from_event() is None


def test_pull_request_head_sha_reads_the_pr_from_the_api(mocker: MockerFixture, monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "fake_repo")
    response = mocker.Mock()
    response.json.return_value = {"number": 7, "head": {"sha": _HEAD_SHA}}
    send_request = mocker.patch.object(GitHub, "send_request", return_value=response)

    assert GitHub("fake_token").get_pull_request_head_sha(7) == _HEAD_SHA

    method, url = send_request.call_args.args[:2]
    assert method == "GET"
    assert url.endswith("/repos/fake_repo/pulls/7")


def test_pull_request_head_sha_is_none_when_the_request_fails(mocker: MockerFixture, monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "fake_repo")
    mocker.patch.object(GitHub, "send_request", return_value=None)

    assert GitHub("fake_token").get_pull_request_head_sha(7) is None


def test_pull_request_head_sha_is_none_when_the_response_has_no_head(mocker: MockerFixture, monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "fake_repo")
    response = mocker.Mock()
    response.json.return_value = {"number": 7}
    mocker.patch.object(GitHub, "send_request", return_value=response)

    assert GitHub("fake_token").get_pull_request_head_sha(7) is None


def test_pull_request_head_sha_is_none_when_the_body_is_not_json(mocker: MockerFixture, monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "fake_repo")
    response = mocker.Mock()
    response.json.side_effect = ValueError("not json")
    mocker.patch.object(GitHub, "send_request", return_value=response)

    assert GitHub("fake_token").get_pull_request_head_sha(7) is None


def test_head_sha_from_event_logs_an_unreadable_payload_at_debug_level(tmp_path, monkeypatch, caplog):
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(tmp_path / "missing.json"))

    with caplog.at_level(logging.DEBUG, logger="jacoco_report.utils.github"):
        GitHub("fake_token").get_head_sha_from_event()

    levels = [r.levelno for r in caplog.records if r.name == "jacoco_report.utils.github"]
    assert logging.DEBUG in levels
    assert logging.WARNING not in levels
    assert logging.ERROR not in levels


def test_pull_request_head_sha_logs_a_failed_request_at_debug_level(mocker: MockerFixture, monkeypatch, caplog):
    monkeypatch.setenv("GITHUB_REPOSITORY", "fake_repo")
    mocker.patch.object(GitHub, "send_request", return_value=None)

    with caplog.at_level(logging.DEBUG, logger="jacoco_report.utils.github"):
        GitHub("fake_token").get_pull_request_head_sha(7)

    levels = [r.levelno for r in caplog.records if r.name == "jacoco_report.utils.github"]
    assert logging.DEBUG in levels
    assert logging.WARNING not in levels
    assert logging.ERROR not in levels


def test_pull_request_head_sha_logs_a_non_json_response_at_debug_level(mocker: MockerFixture, monkeypatch, caplog):
    monkeypatch.setenv("GITHUB_REPOSITORY", "fake_repo")
    response = mocker.Mock()
    response.json.side_effect = ValueError("not json")
    mocker.patch.object(GitHub, "send_request", return_value=response)

    with caplog.at_level(logging.DEBUG, logger="jacoco_report.utils.github"):
        GitHub("fake_token").get_pull_request_head_sha(7)

    levels = [r.levelno for r in caplog.records if r.name == "jacoco_report.utils.github"]
    assert logging.DEBUG in levels
    assert logging.WARNING not in levels
    assert logging.ERROR not in levels


# get_commit


def _commit_response(mocker: MockerFixture, body, has_next: bool = False):
    response = mocker.Mock()
    response.json.return_value = body
    response.links = {"next": {"url": "next"}} if has_next else {}
    return response


def _commit_body(parents: list[str], files: list[dict]) -> dict:
    return {"sha": "c" * 40, "parents": [{"sha": sha} for sha in parents], "files": files}


PATCH_LINE_1 = "@@ -0,0 +1,1 @@\n+x\n"


def test_get_commit_reads_parents_in_order(mocker: MockerFixture, monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "fake_repo")
    body = _commit_body(["base" + "0" * 36, "head" + "0" * 36], [])
    mocker.patch.object(GitHub, "send_request", return_value=_commit_response(mocker, body))

    commit = GitHub("fake_token").get_commit("c" * 40)

    assert commit == BuiltCommit(parents=("base" + "0" * 36, "head" + "0" * 36), changed_lines={})


def test_get_commit_maps_patches_and_skips_removed_files(mocker: MockerFixture, monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "fake_repo")
    files: list[dict] = [
        {"filename": "a.py", "status": "modified", "patch": PATCH_LINE_1},
        {"filename": "gone.py", "status": "removed", "patch": "@@ -1,1 +0,0 @@\n-x\n"},
        {"filename": "b.py", "status": "modified", "changes": 3},
    ]
    mocker.patch.object(GitHub, "send_request", return_value=_commit_response(mocker, _commit_body([], files)))

    commit = GitHub("fake_token").get_commit("c" * 40)

    assert commit is not None
    assert commit.changed_lines == {"a.py": frozenset({1}), "b.py": None}


def test_get_commit_reads_every_page_and_takes_parents_from_the_first(mocker: MockerFixture, monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "fake_repo")
    first = _commit_body(["base" + "0" * 36, "head" + "0" * 36], [{"filename": "a.py", "patch": PATCH_LINE_1}])
    second = _commit_body([], [{"filename": "b.py", "patch": PATCH_LINE_1}])
    mock_send = mocker.patch.object(
        GitHub,
        "send_request",
        side_effect=[_commit_response(mocker, first, has_next=True), _commit_response(mocker, second)],
    )

    commit = GitHub("fake_token").get_commit("c" * 40)

    assert commit is not None
    assert commit.parents == ("base" + "0" * 36, "head" + "0" * 36)
    assert commit.changed_lines == {"a.py": frozenset({1}), "b.py": frozenset({1})}
    assert [c.kwargs["params"] for c in mock_send.call_args_list] == [
        {"per_page": 100, "page": 1},
        {"per_page": 100, "page": 2},
    ]


def test_get_commit_stops_reading_at_the_file_cap(mocker: MockerFixture, monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "fake_repo")

    def respond(method, url, params=None):
        start = (params["page"] - 1) * 100
        files = [{"filename": f"f{i}.py", "changes": 0} for i in range(start, start + 100)]
        return _commit_response(mocker, _commit_body([], files), has_next=True)

    mock_send = mocker.patch.object(GitHub, "send_request", side_effect=respond)

    commit = GitHub("fake_token").get_commit("c" * 40)

    assert commit is not None
    assert len(commit.changed_lines) == PR_FILES_CAP
    assert mock_send.call_count == PR_FILES_CAP // 100


def test_get_commit_failure_on_a_later_page_returns_none(mocker: MockerFixture, monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "fake_repo")
    first = _commit_body([], [{"filename": "a.py", "patch": PATCH_LINE_1}])
    mocker.patch.object(
        GitHub,
        "send_request",
        side_effect=[_commit_response(mocker, first, has_next=True), None],
    )

    assert GitHub("fake_token").get_commit("c" * 40) is None


def test_get_commit_none_response_returns_none(mocker: MockerFixture, monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "fake_repo")
    mocker.patch.object(GitHub, "send_request", return_value=None)

    assert GitHub("fake_token").get_commit("c" * 40) is None


def test_get_commit_non_json_body_returns_none(mocker: MockerFixture, monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "fake_repo")
    response = mocker.Mock()
    response.json.side_effect = ValueError("not json")
    response.links = {}
    mocker.patch.object(GitHub, "send_request", return_value=response)

    assert GitHub("fake_token").get_commit("c" * 40) is None


@pytest.mark.parametrize(
    "body",
    [
        pytest.param(["not", "an", "object"], id="not-an-object"),
        pytest.param({"parents": [{"sha": "a" * 40}]}, id="files-missing"),
        pytest.param({"parents": "a" * 40, "files": []}, id="parents-not-a-list"),
        pytest.param({"parents": [{"name": "x"}], "files": []}, id="parent-without-sha"),
        pytest.param({"parents": [], "files": ["a.py"]}, id="file-entry-not-an-object"),
    ],
)
def test_get_commit_wrong_shape_returns_none(body, mocker: MockerFixture, monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "fake_repo")
    mocker.patch.object(GitHub, "send_request", return_value=_commit_response(mocker, body))

    assert GitHub("fake_token").get_commit("c" * 40) is None


def test_get_commit_uses_custom_api_url(mocker: MockerFixture, monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "fake_repo")
    mock_send = mocker.patch.object(GitHub, "send_request", return_value=None)
    github = GitHub("fake_token", api_url="https://ghes.example.com/api/v3")

    github.get_commit("c" * 40)

    assert mock_send.call_args.args[1] == "https://ghes.example.com/api/v3/repos/fake_repo/commits/" + "c" * 40


@pytest.mark.parametrize(
    "payload, expected",
    [({"merge_commit_sha": _HEAD_SHA}, _HEAD_SHA), ({"merge_commit_sha": None}, None), ({}, None), ([], None)],
)
def test_pull_request_merge_sha_reads_the_pr_from_the_api(mocker: MockerFixture, payload, expected):
    github = GitHub("fake_token")
    response = mocker.Mock()
    response.json.return_value = payload
    send_request = mocker.patch.object(github, "send_request", return_value=response)

    assert github.get_pull_request_merge_sha(7) == expected
    assert send_request.call_args.args[1].endswith("/pulls/7")


@pytest.mark.parametrize(
    "payload, expected",
    [
        ('{"pull_request": {"number": 7}}', True),
        ('{"pull_request": {"number": 8}}', False),
        ("[]", False),
        ("{", False),
    ],
)
def test_is_event_for_pr_compares_the_event_pr_number(tmp_path, monkeypatch, payload, expected):
    event = tmp_path / "event.json"
    event.write_text(payload, encoding="utf-8")
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))

    assert GitHub("fake_token").is_event_for_pr(7) is expected


def test_is_event_for_pr_is_false_without_event_path(monkeypatch):
    monkeypatch.delenv("GITHUB_EVENT_PATH", raising=False)

    assert GitHub("fake_token").is_event_for_pr(7) is False


def test_pull_request_merge_sha_is_none_when_the_request_fails(mocker: MockerFixture):
    github = GitHub("fake_token")
    mocker.patch.object(github, "send_request", return_value=None)

    assert github.get_pull_request_merge_sha(7) is None
