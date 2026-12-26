"""
This module provides a class to interact with the GitHub API.
"""

import json
import logging
import os

from types import TracebackType
from typing import Any, Optional, Self
import requests
from requests import Session
from requests.adapters import HTTPAdapter
from urllib3.connectionpool import ConnectionPool
from urllib3.response import BaseHTTPResponse
from urllib3.util.retry import Retry

from jacoco_report.model.pull_request_files import BuiltCommit, PullRequestFiles
from jacoco_report.utils.constants import (
    DEFAULT_GITHUB_API_URL,
    DEFAULT_GITHUB_SERVER_URL,
    GITHUB_API_URL,
    GITHUB_SERVER_URL,
)
from jacoco_report.utils.patch_parser import changed_lines_from_patch

logger = logging.getLogger(__name__)

# (connect, read) seconds for every GitHub API call
REQUEST_TIMEOUT = (10, 60)

# The pull request files endpoint lists at most this many files
PR_FILES_CAP = 3000

# Static hints logged after "HTTP error occurred" for the statuses that usually mean a token problem
HINT_TOKEN_INVALID = "Hint: the GitHub token is invalid or expired. Check the `token` input."
HINT_RATE_LIMITED = (
    "Hint: the GitHub API rate limit is exhausted (X-RateLimit-Remaining: 0). Re-run the job after the limit resets."
)
HINT_FORBIDDEN = (
    "Hint: the token lacks a permission. The job needs `contents: read`, `pull-requests: read` and `issues: write`. "
    "`report-target: summary` shows the report without write permission."
)
HINT_NOT_FOUND = (
    "Hint: the token can't access this repository or pull request, e.g. a private repository it can't see, "
    "or GITHUB_API_URL points to the wrong server on GitHub Enterprise Server."
)


def _changed_lines_of(file_info: dict[str, Any]) -> Optional[frozenset[int]]:
    """
    Gets the changed lines of one file from its entry in the pull request files list.

    Parameters:
        file_info (dict[str, Any]): The file entry as GitHub returns it.

    Returns:
        Optional[frozenset[int]]: The added or modified line numbers, an empty set when the file has no
            content change (a pure rename or mode change), or None when GitHub sent no patch for a changed file.
    """
    patch = file_info.get("patch")
    if isinstance(patch, str):
        return changed_lines_from_patch(patch)
    if file_info.get("changes") == 0:
        return frozenset()
    return None


def _parent_shas_of(commit: dict[str, Any]) -> Optional[tuple[str, ...]]:
    """Gets the parent SHAs of a commit as GitHub lists them, or None when the list is missing or malformed."""
    parents = commit.get("parents")
    if not isinstance(parents, list):
        return None
    shas: list[str] = []
    for parent in parents:
        sha = parent.get("sha") if isinstance(parent, dict) else None
        if not isinstance(sha, str):
            return None
        shas.append(sha)
    return tuple(shas)


def _hint_for_http_error(http_err: requests.HTTPError) -> Optional[str]:
    """Returns the static hint for a 401, 403 or 404 response, or None (no response, or any other status)."""
    response = http_err.response
    if response is None:
        return None
    if response.status_code == 401:
        return HINT_TOKEN_INVALID
    if response.status_code == 403:
        return HINT_RATE_LIMITED if response.headers.get("X-RateLimit-Remaining") == "0" else HINT_FORBIDDEN
    if response.status_code == 404:
        return HINT_NOT_FOUND
    return None


def get_api_url() -> str:
    """REST API base URL from the runner's GITHUB_API_URL (not an action input); github.com's when unset."""
    return os.getenv(GITHUB_API_URL) or DEFAULT_GITHUB_API_URL


def get_server_url() -> str:
    """Server base URL from the runner's GITHUB_SERVER_URL (not an action input); github.com's when unset."""
    return os.getenv(GITHUB_SERVER_URL) or DEFAULT_GITHUB_SERVER_URL


class _GetOnlyRetry(Retry):
    """
    Retries GET requests only, and logs each retry.

    allowed_methods alone isn't enough: urllib3 checks it for read errors and statuses only, and repeats connect and
    other errors (e.g. an SSL error after the request was sent) for any method. A repeated POST can post the comment
    twice, so any other method fails as with requests' default Retry(0, read=False).
    """

    def increment(
        self,
        method: Optional[str] = None,
        url: Optional[str] = None,
        response: Optional[BaseHTTPResponse] = None,
        error: Optional[Exception] = None,
        _pool: Optional[ConnectionPool] = None,
        _stacktrace: Optional[TracebackType] = None,
    ) -> Self:
        if method is None or not self._is_method_retryable(method):
            # Always raises: total=0 is exhausted on the first failure
            return Retry.increment(self.new(total=0, read=False), method, url, response, error, _pool, _stacktrace)

        new_retry = super().increment(method, url, response, error, _pool, _stacktrace)
        logger.warning(
            "GitHub API %s %s failed: %s. Retrying, %d retries left.",
            method,
            url,
            response.status if response else error,
            new_retry.total,
        )
        return new_retry


class GitHub:
    """
    A class representing the GitHub API.
    """

    def __init__(self, token: str, ca_bundle: str = "", api_url: str = DEFAULT_GITHUB_API_URL):
        """
        Initializes the GitHub API object.

        Parameters:
            token (str): The GitHub token.
            ca_bundle (str): Path to a PEM CA bundle for TLS verification. Empty means the requests default.
            api_url (str): Base URL of the REST API, e.g. "https://ghes.example.com/api/v3".

        Returns:
            None
        """
        self.__token = token
        self.__session: Optional[Session] = None
        self.__gh_url = api_url
        # Passed per request, not as session.verify: requests lets REQUESTS_CA_BUNDLE/CURL_CA_BUNDLE override
        # session.verify, and the action input must win.
        self.__request_kwargs: dict[str, Any] = {"verify": ca_bundle} if ca_bundle else {}

    def __initialize_request_session(self) -> requests.Session:
        """
        Initializes the request Session and updates the headers.

        Returns:
            requests.Session: The initialized request Session.
        """

        self.__session = requests.Session()
        headers = {
            "Authorization": f"Bearer {self.__token}",
        }
        self.__session.headers.update(headers)

        # Transient failures on reads; worst-case duration is in CONTEXT.md
        retry = _GetOnlyRetry(
            total=3,
            backoff_factor=1,
            status_forcelist=(429, 500, 502, 503, 504),
            allowed_methods={"GET"},
            raise_on_status=False,
            retry_after_max=60,
        )
        adapter = HTTPAdapter(max_retries=retry)
        self.__session.mount("https://", adapter)
        self.__session.mount("http://", adapter)

        return self.__session

    def get_pr_files(self, pr_number: int) -> Optional[PullRequestFiles]:
        """
        Gets the files changed in the pull request, with the line numbers each file adds or modifies.

        Parameters:
            pr_number (int): The PR number.

        Returns:
            Optional[PullRequestFiles]: The changed files and their changed lines, or None if they could not be read.
        """
        repo = os.getenv("GITHUB_REPOSITORY")
        logger.debug("GitHub - Repository: %s", repo)

        per_page = 100  # Maximum GitHub allows
        page = 1
        filenames: list[str] = []
        changed_lines: dict[str, Optional[frozenset[int]]] = {}

        while True:
            api_url = f"{self.__gh_url}/repos/{repo}/pulls/{pr_number}/files"
            params = {"per_page": per_page, "page": page}
            logger.debug("GitHub - URL: %s, Page: %d", api_url, page)

            response = self.send_request("GET", api_url, params=params)
            if response is None:
                logger.error("Failed to get the list of changed files.")
                return None

            page_files = response.json()
            if not page_files:
                break

            for file_info in page_files:
                filename = file_info.get("filename")
                if not filename:
                    continue
                filenames.append(filename)
                if file_info.get("status") != "removed":
                    changed_lines[filename] = _changed_lines_of(file_info)

            if len(page_files) < per_page:
                break  # No more pages
            page += 1

        unknown_lines = [name for name, lines in changed_lines.items() if lines is None]
        logger.info("List of changed files in PR: %s", filenames)
        if unknown_lines:
            logger.info("Changed lines unknown (GitHub sent no patch) for files: %s", unknown_lines)
        if len(filenames) >= PR_FILES_CAP:
            logger.warning(
                "GitHub lists at most %d files per pull request, so the list may be truncated "
                "and changed files beyond it are not evaluated.",
                PR_FILES_CAP,
            )
        return PullRequestFiles(filenames=filenames, changed_lines=changed_lines)

    def get_commit(self, sha: str) -> Optional[BuiltCommit]:
        """
        Gets a commit with its parents and the lines its files change against the first parent.

        Parameters:
            sha (str): The full commit SHA.

        Returns:
            Optional[BuiltCommit]: The parents and changed lines, or None if any page could not be read or the
            response has an unexpected shape. The file list stops at PR_FILES_CAP files, so a larger commit lacks
            the files beyond it.
        """
        repo = os.getenv("GITHUB_REPOSITORY")
        api_url = f"{self.__gh_url}/repos/{repo}/commits/{sha}"
        logger.debug("GitHub - URL: %s", api_url)

        per_page = 100  # Maximum GitHub allows
        page = 1
        parents: Optional[tuple[str, ...]] = None
        changed_lines: dict[str, Optional[frozenset[int]]] = {}
        files_read = 0

        while True:
            response = self.send_request("GET", api_url, params={"per_page": per_page, "page": page})
            if response is None:
                logger.error("Failed to get the commit %s.", sha)
                return None
            try:
                commit = response.json()
            except ValueError:
                logger.error("Unexpected response format for the commit %s: body is not JSON.", sha)
                return None
            page_files = commit.get("files") if isinstance(commit, dict) else None
            if not isinstance(page_files, list):
                logger.error("Unexpected response format for the commit %s: no file list.", sha)
                return None
            if parents is None:
                parents = _parent_shas_of(commit)
                if parents is None:
                    logger.error("Unexpected response format for the commit %s: no parent list.", sha)
                    return None

            for file_info in page_files:
                if not isinstance(file_info, dict):
                    logger.error("Unexpected response format for the commit %s: file entry is not an object.", sha)
                    return None
                filename = file_info.get("filename")
                if not isinstance(filename, str) or not filename or file_info.get("status") == "removed":
                    continue
                changed_lines[filename] = _changed_lines_of(file_info)
            files_read += len(page_files)

            if not page_files or files_read >= PR_FILES_CAP or "next" not in response.links:
                break
            page += 1

        return BuiltCommit(parents=parents, changed_lines=changed_lines)

    def _get_pull_request(self, pr_number: int) -> dict[str, Any]:
        """Gets the pull request from the API; empty when it could not be read or is not a JSON object."""
        repo = os.getenv("GITHUB_REPOSITORY")
        api_url = f"{self.__gh_url}/repos/{repo}/pulls/{pr_number}"
        logger.debug("GitHub - URL: %s", api_url)

        response = self.send_request("GET", api_url)
        if response is None:
            logger.debug("Failed to get the pull request %s.", pr_number)
            return {}
        try:
            pull_request = response.json()
        except ValueError:
            logger.debug("The pull request %s response is not JSON.", pr_number)
            return {}
        return pull_request if isinstance(pull_request, dict) else {}

    def get_pull_request_head_sha(self, pr_number: int) -> Optional[str]:
        """
        Gets the head commit SHA of the pull request from the API (pull_request.head.sha).

        Parameters:
            pr_number (int): The PR number.

        Returns:
            Optional[str]: The head SHA as sent by GitHub (not validated), or None if it could not be read.
        """
        head = self._get_pull_request(pr_number).get("head")
        sha = head.get("sha") if isinstance(head, dict) else None
        return sha if isinstance(sha, str) else None

    def get_pull_request_merge_sha(self, pr_number: int) -> Optional[str]:
        """
        Gets the merge commit SHA GitHub currently has for the pull request (merge_commit_sha).

        Parameters:
            pr_number (int): The PR number.

        Returns:
            Optional[str]: The SHA as sent by GitHub (not validated), or None when it has none or it could not be read.
        """
        sha = self._get_pull_request(pr_number).get("merge_commit_sha")
        return sha if isinstance(sha, str) else None

    @staticmethod
    def _get_pull_request_from_event() -> dict[str, Any]:
        """Gets the pull request of the event payload; empty when the event file is unreadable or has none."""
        event_path = os.getenv("GITHUB_EVENT_PATH")
        if not event_path:
            return {}
        try:
            with open(event_path, "r", encoding="utf-8") as f:
                event_data = json.load(f)
        except (OSError, ValueError):
            logger.debug("Failed to read the event payload at GITHUB_EVENT_PATH.")
            return {}
        pull_request = event_data.get("pull_request") if isinstance(event_data, dict) else None
        return pull_request if isinstance(pull_request, dict) else {}

    def get_head_sha_from_event(self) -> Optional[str]:
        """
        Gets the head commit SHA of the pull request from the event payload (pull_request.head.sha).

        Returns:
            Optional[str]: The head SHA as sent by GitHub (not validated), or None when the event file is missing,
            unreadable, or has no string SHA.
        """
        head = self._get_pull_request_from_event().get("head")
        sha = head.get("sha") if isinstance(head, dict) else None
        return sha if isinstance(sha, str) else None

    def is_event_for_pr(self, pr_number: int) -> bool:
        """Whether the event payload is for this pull request (the pr-number input can select another one)."""
        return self._get_pull_request_from_event().get("number") == pr_number

    def send_request(
        self, method: str, url: str, data: Optional[dict] = None, params: Optional[dict] = None
    ) -> Optional[requests.Response]:
        """
        Sends a request to the GitHub API.

        Parameters:
            method (str): The HTTP method to use.
            url (str): The URL of the API endpoint.
            data (dict): The data to send in the request (as json).
            params (dict): The parameters to send in the request.

        Returns:
            Optional[requests.Response]: The response from the API.
        """
        try:
            if self.__session is None:
                self.__session = self.__initialize_request_session()

            session = self.__session
            response = None
            # Fetch the response from the API
            if method == "GET":
                response = session.get(url, params=params, timeout=REQUEST_TIMEOUT, **self.__request_kwargs)
                response.raise_for_status()
            elif method == "POST":
                response = session.post(url, params=params, json=data, timeout=REQUEST_TIMEOUT, **self.__request_kwargs)
                response.raise_for_status()
            elif method == "PATCH":
                response = session.patch(
                    url, params=params, json=data, timeout=REQUEST_TIMEOUT, **self.__request_kwargs
                )
                response.raise_for_status()
            elif method == "DELETE":
                response = session.delete(
                    url, params=params, json=data, timeout=REQUEST_TIMEOUT, **self.__request_kwargs
                )
                response.raise_for_status()
            else:
                logger.error("Unsupported HTTP method: %s.", method)

            return response

        # Specific error handling for HTTP errors
        except requests.HTTPError as http_err:
            logger.error("HTTP error occurred: %s.", http_err, exc_info=True)
            hint = _hint_for_http_error(http_err)
            if hint:
                logger.error(hint)

        except requests.RequestException as req_err:
            logger.error("An error occurred: %s.", req_err, exc_info=True)

        return None

    def get_pr_number(self) -> Optional[int]:
        """
        Gets the PR number from the environment variables.

        Returns:
            Optional[int]: The PR number.
        """
        # try to detect pr number from local variable
        res = self._get_pr_number_from_gh_event_path_variable()
        if res:
            return res

        logger.error("Failed to get the PR number.")
        return None

    def _get_pr_number_from_gh_event_path_variable(self) -> Optional[int]:
        """
        Gets the PR number from the GitHub event payload file.

        Returns:
            Optional[int]: The PR number
        """
        # Path to the event payload file
        event_path = os.getenv("GITHUB_EVENT_PATH")
        if event_path is None:
            logger.error("GITHUB_EVENT_PATH environment variable is not set.")
            return None

        # Read and parse the event payload
        with open(event_path, "r", encoding="utf-8") as f:
            event_data = json.load(f)

        # Check if the event is a pull request and get the PR number
        if "pull_request" in event_data:
            pr_number = event_data["pull_request"]["number"]
            return int(pr_number)

        logger.error("This event is not a pull request.")
        return None

    def add_comment(self, pr_number: int, body: str) -> bool:
        """
        Adds a comment to the pull request.

        Parameters:
            pr_number (int): The PR number.
            body (str): The comment body.

        Returns:
            None
        """
        repo = os.getenv("GITHUB_REPOSITORY")

        # GitHub API endpoint for PR comments
        api_url = f"{self.__gh_url}/repos/{repo}/issues/{pr_number}/comments"
        logger.debug("GitHub - URL: %s", api_url)

        # Prepare the comment data
        comment_data = {"body": body}

        response = self.send_request("POST", api_url, data=comment_data)
        if response is None:
            logger.error("Failed to add a comment to the PR.")
            return False

        logger.info("Comment added to the PR.")
        return True

    def get_comments(self, pr_number: int, per_page: int = 100) -> Optional[list[dict]]:
        """
        Retrieves all comments from the pull request.

        Parameters:
            pr_number (int): The PR number.
            per_page (int): The number of comments to retrieve per page.

        Returns:
            Optional[list]: All comments from the PR, or None if any page could not be read
            (request failed or unexpected format). None means the read is incomplete, not empty.
        """
        repo = os.getenv("GITHUB_REPOSITORY")
        all_comments = []
        page = 1

        while True:

            # GitHub API endpoint for PR comments
            api_url = f"{self.__gh_url}/repos/{repo}/issues/{pr_number}/comments" f"?per_page={per_page}&page={page}"
            logger.debug("GitHub - URL (page %d): %s", page, api_url)

            response = self.send_request("GET", api_url)
            if response is None:
                logger.error("Failed to get PR comments.")
                return None

            try:
                comments = response.json()
            except ValueError:
                logger.error("Unexpected response format (page %d): body is not JSON.", page)
                return None
            if not isinstance(comments, list):
                logger.error("Unexpected response format (page %d): %s", page, response)
                return None

            logger.info("Retrieved %d comments from page %d.", len(comments), page)
            all_comments.extend(comments)

            if len(comments) < per_page:
                # No more pages
                break
            page += 1

        logger.info("Retrieved %d comments from the PR.", len(all_comments))
        return all_comments

    def update_comment(self, comment_id: int, pr_body: str) -> bool:
        """
        Updates an existing comment on the pull request.

        Parameters:
            comment_id (int): The ID of the comment.
            pr_body (str): The updated comment body.

        Returns:
            bool: True if the comment was updated successfully, False otherwise.
        """
        repo = os.getenv("GITHUB_REPOSITORY")

        # GitHub API endpoint for updating a comment
        api_url = f"{self.__gh_url}/repos/{repo}/issues/comments/{comment_id}"
        logger.debug("GitHub - Update Comment URL: %s", api_url)

        payload = {"body": pr_body}

        response = self.send_request("PATCH", api_url, data=payload)

        if response is None:
            logger.error("Failed to update the comment with ID %d.", comment_id)
            return False

        try:
            updated_body = response.json()["body"]
        except (ValueError, KeyError, TypeError):
            logger.error(
                "Unexpected response format when updating comment %d: body is not a JSON object with body.",
                comment_id,
            )
            return False

        if updated_body == pr_body:
            logger.info("Successfully updated the comment with ID %d.", comment_id)
            return True

        logger.error("Unexpected response format when updating comment: %s", response)
        return False

    def delete_comment(self, comment_id: int) -> bool:
        """
        Deletes a comment from the pull request.

        Parameters:
            comment_id (int): The ID of the comment.

        Returns:
            bool: True if the comment was deleted successfully, False otherwise.
        """
        repo = os.getenv("GITHUB_REPOSITORY")

        # GitHub API endpoint for deleting a comment
        api_url = f"{self.__gh_url}/repos/{repo}/issues/comments/{comment_id}"
        logger.debug("GitHub - Delete Comment URL: %s", api_url)

        response = self.send_request("DELETE", api_url)

        if response is None or response.status_code != 204:
            logger.error("Failed to delete the comment with ID %d.", comment_id)
            return False

        logger.info("Successfully deleted the comment with ID %d.", comment_id)
        return True
