"""
A module that contains the ReachedThresholds class.
"""

from dataclasses import dataclass, fields


@dataclass
class ReachedThresholds:
    """
    The pass or fail result of each threshold check of one run. True means the check passed.

    Attributes:
        overall (bool): The overall coverage threshold of every report and group.
        changed_files_average (bool): The average changed-files coverage threshold.
        per_changed_file (bool): The threshold of each changed file.
        fail_unchanged (bool): The fail-unchanged check.
        no_decrease (bool): The no-decrease gate against the baseline.
        changed_lines (bool): The changed-lines coverage threshold.
    """

    overall: bool = True
    changed_files_average: bool = True
    per_changed_file: bool = True
    fail_unchanged: bool = True
    no_decrease: bool = True
    changed_lines: bool = True

    @classmethod
    def none_reached(cls) -> "ReachedThresholds":
        """Returns a result where every check failed, for a run that could not be evaluated."""
        return cls(**{field.name: False for field in fields(cls)})
