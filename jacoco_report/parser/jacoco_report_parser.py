"""
A module for parsing JaCoCo XML reports and creating CoverageReport instances.
"""

import logging
import os
import xml.etree.ElementTree as ET
from typing import Optional

from jacoco_report.model.counter import Counter
from jacoco_report.model.coverage import Coverage
from jacoco_report.model.line_coverage import LineCoverage
from jacoco_report.model.report_file_coverage import ReportFileCoverage
from jacoco_report.model.file_coverage import FileCoverage

logger = logging.getLogger(__name__)


def _matches_changed_file(key: str, changed_file: str) -> bool:
    """A report path matches a changed file when it is the whole path or ends it on a directory boundary."""
    return changed_file == key or changed_file.endswith("/" + key)


_BUILD_OUTPUT_DIRS = ("target", "build")

_LINE_COUNT_ATTRIBUTES = ("mi", "ci", "mb", "cb")


def _parse_line_element(element: ET.Element) -> tuple[int, LineCoverage]:
    """
    Parses one <line nr mi ci mb cb> element.

    Raises:
        KeyError: an attribute is missing (the KeyError's argument names it).
        ValueError: an attribute is not an integer, a count is negative, or nr is below 1.
    """

    def read_count(name: str) -> int:
        value = int(element.attrib[name])
        if value < 0:
            raise ValueError(f"negative {name} {value}")
        return value

    number = int(element.attrib["nr"])
    if number < 1:
        raise ValueError(f"nr {number} is below 1")
    missed_instructions, covered_instructions, missed_branches, covered_branches = (
        read_count(name) for name in _LINE_COUNT_ATTRIBUTES
    )
    return number, LineCoverage(
        missed_instructions=missed_instructions,
        covered_instructions=covered_instructions,
        missed_branches=missed_branches,
        covered_branches=covered_branches,
    )


def _parse_line_coverage(src_file: ET.Element, file_label: str) -> Optional[dict[int, LineCoverage]]:
    """
    Reads the direct <line> children of a <sourcefile>, keyed by nr.

    Returns None when there are no <line> elements, or when any of them is malformed (a missing or non-integer
    attribute, a negative count, nr below 1, or a duplicate nr): the whole file is then unavailable, never partial,
    and one warning names the file and the reason.
    """
    line_elements = src_file.findall("line")
    if not line_elements:
        return None

    lines: dict[int, LineCoverage] = {}
    for element in line_elements:
        try:
            number, line = _parse_line_element(element)
        except KeyError as missing:
            problem = f"missing attribute {missing.args[0]}"
        except ValueError as error:
            problem = str(error)
        else:
            if number not in lines:
                lines[number] = line
                continue
            problem = f"duplicate nr {number}"
        logger.warning(
            "Line data of '%s' in JaCoCo report is malformed (%s); line coverage unavailable.", file_label, problem
        )
        return None
    return lines


def _report_module_directory(report_path: str) -> Optional[str]:
    """
    Returns the module directory of a report: its path relative to the working directory, cut at the first
    directory segment named "target" or "build" (e.g. "module-a/target/site/jacoco/jacoco.xml" gives "module-a").

    Returns "" for a report directly under a "target" or "build" directory at the workspace root, and None when the
    report has no such directory or lies outside the working directory.
    """
    relative = os.path.relpath(os.path.abspath(report_path), os.getcwd()).replace(os.sep, "/")
    if relative == ".." or relative.startswith("../"):
        return None
    directories = relative.split("/")[:-1]
    for index, segment in enumerate(directories):
        if segment in _BUILD_OUTPUT_DIRS:
            return "/".join(directories[:index])
    return None


def _narrow_to_module(matches: list[str], module_directory: Optional[str]) -> list[str]:
    """
    Keeps the matches under the module directory, so a report only claims the sources of its own module.

    Returns all matches when the module directory is None, or when no match lies under it (e.g. an aggregate report).
    """
    if module_directory is None:
        return matches
    prefix = f"{module_directory}/" if module_directory else ""
    under_module = [match for match in matches if match.startswith(prefix)]
    return under_module or matches


def _index_workspace_files(root_dir: str) -> dict[str, list[str]]:
    """
    Maps each file name under root_dir to its forward-slash paths relative to root_dir.

    The .git directory is skipped, and directory symlinks are not followed (os.walk default). The relative path is
    computed once per directory, not per file: os.path.relpath makes both paths absolute and normalizes them.
    """
    index: dict[str, list[str]] = {}
    for dirpath, dirnames, filenames in os.walk(root_dir):
        dirnames[:] = [name for name in dirnames if name != ".git"]
        relative_dir = os.path.relpath(dirpath, root_dir).replace(os.sep, "/")
        prefix = "" if relative_dir == "." else f"{relative_dir}/"
        for file_name in filenames:
            index.setdefault(file_name, []).append(prefix + file_name)
    return index


class JaCoCoReportParser:
    """
    A class for parsing JaCoCo XML reports and creating CoverageReport instances.
    """

    def __init__(self, changed_files: list[str], changed_lines: Optional[dict[str, Optional[frozenset[int]]]] = None):
        """
        Parameters:
            changed_files: The PR's file names, as GitHub lists them.
            changed_lines: Per PR file name, its added or modified new-side lines (None: unknown). None when the
                lines are not known at all.
        """
        self._changed_files: list[str] = changed_files
        self._changed_lines: Optional[dict[str, Optional[frozenset[int]]]] = changed_lines
        # Built on the first source file lookup, then shared by every report this parser reads.
        self._workspace_index: Optional[dict[str, list[str]]] = None

    def parse(
        self, report_path: str, group_name: Optional[str] = None, attach_changed_lines: bool = True
    ) -> ReportFileCoverage:
        """
        Parses the JaCoCo XML report and creates a ReportFileCoverage instance.

        Parameters:
            report_path: The path to the JaCoCo XML report.
            group_name: The report group this report belongs to (None if no groups configured).
            attach_changed_lines: Whether changed files get the PR's changed lines. False for baseline reports,
                whose line numbers would be the old file's, not the PR's new side.

        Returns:
            A ReportFileCoverage instance.
        """
        logger.debug("Parsing JaCoCo XML report: %s", report_path)
        tree: ET.ElementTree[ET.Element] = ET.parse(report_path)
        root: Optional[ET.Element] = tree.getroot()

        # check name attribute exists
        if root is not None and "name" not in root.attrib:
            logger.error("Failed to find name attribute in JaCoCo report: %s", {report_path})
            name = report_path
        else:
            name = root.attrib["name"] if root is not None else report_path

        module_directory = _report_module_directory(report_path)
        logger.debug("Module directory of JaCoCo report %s: %s", report_path, module_directory)

        # Extract overall stats and changed files stats from the XML
        overall_stats: Coverage = self._extract_overall_stats(root)
        changed_files_stats: dict[str, FileCoverage] = self._extract_changed_files_stats(
            root, module_directory, attach_changed_lines
        )

        return ReportFileCoverage(report_path, name, overall_stats, changed_files_stats, group_name)

    def _extract_overall_stats(self, root: Optional[ET.Element]) -> Coverage:
        """
        Extracts overall coverage statistics from the XML root.

        Paramaters:
            root: The root of the XML tree

        Returns:
            A dictionary containing the overall coverage statistics
        """
        logger.debug("Extracting overall coverage statistics from JaCoCo report.")

        if root is None:
            logger.error("Root element is None. Cannot extract overall stats.")
            return Coverage(
                instruction=Counter(missed=0, covered=0),
                branch=Counter(missed=0, covered=0),
                line=Counter(missed=0, covered=0),
                complexity=Counter(missed=0, covered=0),
                method=Counter(missed=0, covered=0),
                clazz=Counter(missed=0, covered=0),
            )

        instruction: Counter = Counter(
            missed=self.__get_int(root, "INSTRUCTION", "missed"),
            covered=self.__get_int(root, "INSTRUCTION", "covered"),
        )
        branch: Counter = Counter(
            missed=self.__get_int(root, "BRANCH", "missed"),
            covered=self.__get_int(root, "BRANCH", "covered"),
        )
        line: Counter = Counter(
            missed=self.__get_int(root, "LINE", "missed"),
            covered=self.__get_int(root, "LINE", "covered"),
        )
        complexity: Counter = Counter(
            missed=self.__get_int(root, "COMPLEXITY", "missed"),
            covered=self.__get_int(root, "COMPLEXITY", "covered"),
        )
        method: Counter = Counter(
            missed=self.__get_int(root, "METHOD", "missed"),
            covered=self.__get_int(root, "METHOD", "covered"),
        )
        clazz: Counter = Counter(
            missed=self.__get_int(root, "CLASS", "missed"),
            covered=self.__get_int(root, "CLASS", "covered"),
        )

        overall_stats = Coverage(instruction, branch, line, complexity, method, clazz)
        return overall_stats

    def __get_int(self, root: ET.Element, counter_type: str, counter_name: str) -> int:
        try:
            elem = root.find(f"counter[@type='{counter_type}']")
            res = elem.attrib[counter_name] if elem is not None else 0
            return int(res)
        except AttributeError:
            logger.warning("Failed to find %s counter in JaCoCo report. Zero will be used.", counter_type)
            return 0
        except KeyError:
            logger.error("Failed to find %s counter in JaCoCo report.", counter_type)
            return 0
        except ValueError:
            logger.error("Failed to parse %s counter from JaCoCo report.", counter_type)
            return 0

    def _find_workspace_paths(self, file_name: str, relative_path: str) -> list[str]:
        """
        Finds the workspace paths of a source file, matched by file name and the directory-boundary rule.

        Parameters:
            file_name: The source file name from the report.
            relative_path: The report's package path plus file name (e.g. "com/example/Example.java").

        Returns:
            The matching forward-slash workspace paths, empty if none exist.
        """
        if self._workspace_index is None:
            workspace = os.getcwd()
            self._workspace_index = _index_workspace_files(workspace)
            logger.debug(
                "Indexed %d files under working directory %s",
                sum(len(paths) for paths in self._workspace_index.values()),
                workspace,
            )
        return [path for path in self._workspace_index.get(file_name, []) if _matches_changed_file(relative_path, path)]

    def _pr_file_for_key(self, key: str) -> Optional[str]:
        """
        Returns the one PR file name a report key matches, None when it matches none or several.

        A key matching several PR files (a fallback key in a monorepo) has no single PR file, so its changed
        lines are unknown: the report's line numbers cannot be scored against either file's lines.
        """
        if self._changed_lines is None:
            return None
        matches = [name for name in self._changed_files if _matches_changed_file(key, name)]
        return matches[0] if len(matches) == 1 else None

    def _pr_lines_of(self, pr_file: Optional[str]) -> Optional[frozenset[int]]:
        """Returns the changed lines of a PR file, None when there is no PR file or the changed lines are unknown."""
        if pr_file is None or self._changed_lines is None:
            return None
        return self._changed_lines.get(pr_file)

    def _extract_changed_files_stats(
        self, root: Optional[ET.Element], module_directory: Optional[str], attach_changed_lines: bool
    ) -> dict[str, FileCoverage]:
        """
        Extracts changed files coverage statistics from the XML root.

        Paramaters:
            root: The root of the XML tree
            module_directory: The report's module directory, used to narrow matches to its module (None: no narrowing)
            attach_changed_lines: Whether each changed file gets the PR's changed lines

        Returns:
            A dictionary containing the changed files coverage statistics
        """

        logger.debug("Extracting changed files coverage statistics from JaCoCo report.")
        changed_files_stats = dict[str, FileCoverage]()

        if root is None:
            logger.error("Root element is None. Cannot extract changed files stats.")
            return changed_files_stats

        # Packages sit directly under <report> or inside <group> elements nested to any depth
        # (e.g. Maven jacoco:report-aggregate wraps each module in a <group>).
        for pck in root.iter("package"):
            logger.debug("Package: %s", pck.attrib["name"])
            for src_file in pck.findall("sourcefile"):
                file_path = pck.attrib["name"]
                file_name = src_file.attrib["name"]
                # The default package has an empty name; a leading "/" would never match a changed file.
                relative_path = f"{file_path}/{file_name}" if file_path else file_name

                keys: list[str] = _narrow_to_module(
                    self._find_workspace_paths(file_name, relative_path), module_directory
                )
                if len(keys) == 0:
                    logger.debug(
                        "File '%s' not found in the repository. Working directory: %s",
                        relative_path,
                        os.getcwd(),
                    )
                    keys.append(relative_path)

                changed_keys: list[str] = [
                    key
                    for key in keys
                    if any(_matches_changed_file(key, changed_file) for changed_file in self._changed_files)
                ]
                # Line data is read once per source file, and only when one of its keys is a changed file.
                lines: Optional[dict[int, LineCoverage]] = (
                    _parse_line_coverage(src_file, relative_path) if changed_keys else None
                )
                # One XML entry shared by several changed keys cannot be scored against each key's changed lines.
                shared_source = len(changed_keys) > 1

                for key in keys:
                    if key in changed_keys:
                        logger.debug("File '%s' is in the list of changed files.", key)
                        pr_file: Optional[str] = (
                            self._pr_file_for_key(key) if attach_changed_lines and not shared_source else None
                        )
                        changed_lines: Optional[frozenset[int]] = self._pr_lines_of(pr_file)
                        file_coverage = FileCoverage(
                            file_path=file_path,
                            file_name=file_name,
                            instruction=Counter(
                                missed=self.__get_int(src_file, "INSTRUCTION", "missed"),
                                covered=self.__get_int(src_file, "INSTRUCTION", "covered"),
                            ),
                            branch=Counter(
                                missed=self.__get_int(src_file, "BRANCH", "missed"),
                                covered=self.__get_int(src_file, "BRANCH", "covered"),
                            ),
                            line=Counter(
                                missed=self.__get_int(src_file, "LINE", "missed"),
                                covered=self.__get_int(src_file, "LINE", "covered"),
                            ),
                            complexity=Counter(
                                missed=self.__get_int(src_file, "COMPLEXITY", "missed"),
                                covered=self.__get_int(src_file, "COMPLEXITY", "covered"),
                            ),
                            method=Counter(
                                missed=self.__get_int(src_file, "METHOD", "missed"),
                                covered=self.__get_int(src_file, "METHOD", "covered"),
                            ),
                            clazz=Counter(
                                missed=self.__get_int(src_file, "CLASS", "missed"),
                                covered=self.__get_int(src_file, "CLASS", "covered"),
                            ),
                            lines=lines,
                            changed_lines=changed_lines,
                            pr_path=pr_file if changed_lines is not None else None,
                        )

                        changed_files_stats[key] = file_coverage
                    else:
                        logger.debug("File '%s' is not in the list of changed files.", key)

        return changed_files_stats
