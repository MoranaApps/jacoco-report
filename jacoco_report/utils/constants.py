"""
Constants used in the action
"""

# Action inputs environment variables
TOKEN = "token"

PATHS = "paths"
DEFAULT_PATHS = "**/jacoco.xml"
EXCLUDE_PATHS = "exclude-paths"

GLOBAL_THRESHOLDS = "global-thresholds"
DEFAULT_GLOBAL_THRESHOLDS = "0.0*0.0"

REPORT_THRESHOLDS_DEFAULT = "report-thresholds-default"
DEFAULT_REPORT_THRESHOLDS_DEFAULT = "0.0*0.0*0.0"

TITLE = "title"
PR_NUMBER = "pr-number"
METRIC = "metric"

COMMENT_LEVEL = "comment-level"
REPORT_TARGET = "report-target"
REPORT_GROUPS = "report-groups"

SKIP_UNCHANGED = "skip-unchanged"
EVALUATE_UNCHANGED = "evaluate-unchanged"
GLOBAL_OVERALL_SCOPE = "global-overall-scope"
GLOBAL_OVERALL_SCOPE_ALL = "all"
GLOBAL_OVERALL_SCOPE_GROUPS_ONLY = "groups-only"
DEFAULT_GLOBAL_OVERALL_SCOPE = GLOBAL_OVERALL_SCOPE_ALL
UPDATE_COMMENT = "update-comment"
PASS_SYMBOL = "pass-symbol"
FAIL_SYMBOL = "fail-symbol"
FAIL_ON_THRESHOLD = "fail-on-threshold"
MAX_DECREASE = "max-decrease"
CHANGED_LINES_THRESHOLD = "changed-lines-threshold"
DEBUG = "debug"

BASELINE_PATHS = "baseline-paths"
# A full commit SHA: 40 hex characters (SHA-1) or 64 (SHA-256 repositories).
COMMIT_SHA_REGEX = r"[0-9a-fA-F]{40}(?:[0-9a-fA-F]{24})?"
BASELINE_SHA = "baseline-sha"
BASELINE_METADATA_PATH = "baseline-metadata-path"

CA_BUNDLE = "ca-bundle"

# fail-on-threshold values
OVERALL = "overall"
CHANGED_FILES_AVERAGE = "changed-files-average"
CHANGED_FILE = "changed-file"

# Metrics with per-line counters, so a changed-lines coverage exists for them
CHANGED_LINES_METRICS = frozenset({"instruction", "branch", "line"})

# GitHub-injected metadata environment variables (no INPUT_ prefix)
GITHUB_RUN_ID = "GITHUB_RUN_ID"
# The checkout root of the run (the reports and the .git directory of the built commit are read from it)
GITHUB_WORKSPACE = "GITHUB_WORKSPACE"
# On pull_request events the merge commit GitHub made for the PR, whatever commit the job checked out
GITHUB_SHA = "GITHUB_SHA"
# GITHUB_ACTION_REF is empty in composite action steps (actions/runner#2473), so the ref is parsed from this path
GITHUB_ACTION_PATH = "GITHUB_ACTION_PATH"
# GitHub Enterprise Server: runner default variables (not action inputs); the defaults are local-run/test fallbacks
GITHUB_API_URL = "GITHUB_API_URL"
GITHUB_SERVER_URL = "GITHUB_SERVER_URL"
DEFAULT_GITHUB_API_URL = "https://api.github.com"
DEFAULT_GITHUB_SERVER_URL = "https://github.com"

# PR comment footer: where the action lives
ACTION_REPOSITORY = "MoranaApps/jacoco-report"
ACTION_REPOSITORY_URL = f"https://github.com/{ACTION_REPOSITORY}"
