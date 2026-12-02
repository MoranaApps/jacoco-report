"""
A module that contains the LineCoverage class
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class LineCoverage:
    """
    The counters of one JaCoCo <line nr mi ci mb cb> element.

    Fields, in order: missed_instructions, covered_instructions, missed_branches, covered_branches.
    """

    missed_instructions: int
    covered_instructions: int
    missed_branches: int
    covered_branches: int
