"""The public pages must not promise more than a reader gets.

What is checked, and where:

- no hard-coded test totals (README.md, the two package/repro pages, the Makefile), and the stated
  e-value test counts are true;
- no install line that PyPI cannot serve (every published page, the Makefile, anchor.py);
- a stated limit beside each command that the PyPI version lacks (every published page except the
  logs and drafts in ``NOT_FOR_READERS``), and the README table of what PyPI has;
- relative links, their text, and their ``#fragments`` (every published page).

Nothing here asks PyPI: ``PYPI_VERSION`` and ``PYPI_TABLE`` record what was found by installing it.
"""
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

# The newest version on PyPI. After publishing a newer one that has these commands, remove the
# "not in PyPI" notes and the table from the pages, and delete the tests that use this constant.
PYPI_VERSION = "0.1.2"
# README.md, "What PyPI has and what needs `main`": first cell -> (on PyPI, in main).
PYPI_TABLE = {
    "`register`, `update`, `close`, `show`, `verify`": ("✅", "✅"),
    "`anchor`, `verify-anchor` (local manifest)": ("✅", "✅"),
    "Stricter write checks: an id is used once; `update` and `close` need one open entry": ("❌", "✅"),
    "`anchor external`, `verify-external`, the `anchor` extra": ("❌", "✅"),
    "`evalue`, including `--expected-head`": ("❌", "✅"),
}
# A dated version log and a working draft mention the commands but do not tell a reader to run them.
NOT_FOR_READERS = {"research/paper/SUBMISSION.md", "research/docs/OAR_BENCHMARK_DESIGN_WORKING.md"}

# "103 passed", "98 tests collected", "27 ledger/anchor + 5 schema tests", "25 e-value module tests"
TEST_COUNT = re.compile(r"\b\d+ (?:passed|skipped|failed|(?:[\w./+-]+ ){0,6}tests?)\b")
# README.md states how many tests cover the e-value rule; the paper gives the same two numbers.
EVALUE_COUNTS = re.compile(r"\((\d+) e-process \+ (\d+) ledger-integration tests\)")

# The `anchor` extra exists in the repository but not in the package on PyPI. Options may precede it.
PYPI_ANCHOR_EXTRA = re.compile(r"pip3? install\s+(?:[^\n`]*?\s)?[\"'`]?forward-qpop\[anchor\](?!\s*@)")
REPOSITORY_INSTALL = re.compile(r"^pip install .*git\+https://github\.com/yixingz3/qpop", flags=re.M)
# Commands that were added after the version on PyPI.
ADDED_AFTER_PYPI = re.compile(r"forward-qpop\s+(?:evalue|anchor\s+external|verify-external)")
PYPI_NOTE = re.compile(r"not\s+in\s+PyPI\s+\d+\.\d+\.\d+")
STATED_PYPI_VERSION = re.compile(r"(?:PyPI(?:\s+is)?|`pip install forward-qpop` installs)\s+(\d+\.\d+\.\d+)")

RELATIVE_LINK = re.compile(r"\[([^\]]*)\]\(([^)\s#]*)(?:#([^)\s]*))?\)")
FILE_NAME = re.compile(r"^`([\w./-]+\.(?:py|md|json|toml|yml|jsonl))`$")


def _published_pages():
    """The Markdown files that git tracks; outside a checkout, those not in a hidden or build folder."""
    try:
        run = subprocess.run(["git", "ls-files", "-z", "--", "*.md"], cwd=ROOT, capture_output=True)
        names = [n for n in run.stdout.decode("utf-8").split("\0") if n and (ROOT / n).is_file()]
    except OSError:
        names = []
    if "README.md" in names:
        return sorted(names)
    skip = {"venv", "site-packages", "tmp", "build", "dist"}
    found = (p.relative_to(ROOT) for p in ROOT.rglob("*.md"))
    return sorted(
        p.as_posix() for p in found
        if not skip & set(p.parts) and not any(d.startswith(".") and d != ".github" for d in p.parts)
    )


PAGES = _published_pages()


def _read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def _repository_version():
    return re.search(r'^version = "([^"]+)"', _read("pyproject.toml"), flags=re.M).group(1)


def _test_functions(name):
    return len(re.findall(r"^def test_", _read(name), flags=re.M))


@pytest.mark.parametrize("name", ["README.md", "repro/README.md", "src/forward_qpop/README.md", "Makefile"])
def test_no_hard_coded_test_totals(name):
    text = EVALUE_COUNTS.sub("", _read(name).replace("*", ""))
    assert TEST_COUNT.findall(text) == [], f"{name}: name the command that runs the tests instead"


def test_stated_evalue_test_counts_are_true():
    actual = (_test_functions("tests/test_evalue.py"), _test_functions("tests/test_evalue_ledger.py"))
    stated = EVALUE_COUNTS.search(_read("README.md"))
    assert stated, "README.md no longer states these counts; drop them from this test"
    assert tuple(map(int, stated.groups())) == actual
    note = " ".join(_read("research/docs/EVALUE_METHODS.md").split())
    stated = re.search(r"the standalone e-process, (\d+) tests\).*?the ledger wiring, (\d+) tests", note)
    assert stated, "EVALUE_METHODS.md no longer states these counts; drop them from this test"
    assert tuple(map(int, stated.groups())) == actual


def test_no_page_installs_the_anchor_extra_from_pypi():
    names = PAGES + ["Makefile", "src/forward_qpop/anchor.py"]
    assert "README.md" in names
    bad = [name for name in names if PYPI_ANCHOR_EXTRA.search(_read(name))]
    assert bad == [], "PyPI has no `anchor` extra: install from the repository, or opentimestamps-client"


def _unnoted_commands(text):
    """Blocks that show a command PyPI lacks without a note.

    A block is a table row or a run of lines between blank lines. A block that opens a code fence may
    carry the note in the block just before it.
    """
    blocks = re.split(r"\n\s*\n|\n(?=\|)", text.replace("*", ""))
    return [
        block for before, block in zip([""] + blocks, blocks)
        if ADDED_AFTER_PYPI.search(block)
        and not PYPI_NOTE.search(block)
        and not (block.startswith("```") and PYPI_NOTE.search(before))
    ]


def test_every_command_that_pypi_lacks_has_a_note():
    shown = {name for name in PAGES if ADDED_AFTER_PYPI.search(_read(name))}
    assert {"README.md", "src/forward_qpop/README.md"} <= shown, "the pattern no longer finds the commands"
    bad = {name: _unnoted_commands(_read(name)) for name in shown - NOT_FOR_READERS}
    assert {name: blocks for name, blocks in bad.items() if blocks} == {}


def test_readme_table_states_what_pypi_has():
    section = _read("README.md").split("### What PyPI has and what needs `main`\n")[1].split("\n## ")[0]
    rows = [
        tuple(cell.strip() for cell in line.strip("|").split("|"))
        for line in section.splitlines() if line.startswith("|")
    ]
    assert rows[0] == ("Command or check", f"PyPI {PYPI_VERSION}", "`main`")
    assert {row[0]: row[1:] for row in rows[2:]} == PYPI_TABLE


def test_package_readme_lists_what_pypi_lacks():
    text = " ".join(_read("src/forward_qpop/README.md").replace("*", "").split())
    has, lacks = re.search(
        rf"PyPI {re.escape(PYPI_VERSION)} \([^)]*\) has (.*?)\. .*?not in PyPI [\d.]+: (.*?)\. To get", text
    ).groups()
    ticked = re.compile(r"`([^`]+)`")
    assert set(ticked.findall(has)) == {
        "register", "update", "close", "show", "verify", "anchor", "verify-anchor"}
    assert set(ticked.findall(lacks.split("stricter write checks")[0])) == {
        "evalue", "anchor external", "verify-external", "anchor"}
    assert "stricter write checks" in lacks


def test_pages_agree_on_the_pypi_version():
    stated = {name: set(STATED_PYPI_VERSION.findall(_read(name).replace("*", ""))) for name in PAGES}
    stated = {name: versions for name, versions in stated.items() if versions}
    assert {"README.md", "src/forward_qpop/README.md"} <= set(stated)
    assert {name: v for name, v in stated.items() if v != {PYPI_VERSION}} == {}


@pytest.mark.parametrize("name", ["README.md", "src/forward_qpop/README.md"])
def test_repository_install_warns_while_the_version_numbers_are_equal(name):
    """pip keeps the PyPI copy only while the repository carries the same version number."""
    text = _read(name)
    install = REPOSITORY_INSTALL.search(text)
    assert install, f"{name} has no repository install line; drop it from this test"
    carried = re.findall(r"still carries the version number (\d+\.\d+\.\d+)", " ".join(text.split()))
    if _repository_version() == PYPI_VERSION:
        assert carried == [PYPI_VERSION]
        assert re.search(r"^pip uninstall forward-qpop\b", text[:install.start()], flags=re.M)
    else:
        assert carried == [], "the repository has a new version number: this sentence is no longer true"


def _heading_anchors(text):
    """The fragments GitHub gives the headings of a page."""
    anchors, seen = set(), {}
    text = re.sub(r"^```.*?^```", "", text, flags=re.M | re.S)
    for title in re.findall(r"^#{1,6}\s+(.+?)\s*#*$", text, flags=re.M):
        title = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", title)
        slug = re.sub(r"[^\w\- ]", "", title.lower()).replace(" ", "-")
        count = seen.get(slug, 0)
        seen[slug] = count + 1
        anchors.add(f"{slug}-{count}" if count else slug)
    return anchors


def test_relative_links_point_to_the_file_they_name():
    problems, checked = [], 0
    for name in PAGES:
        for label, target, fragment in RELATIVE_LINK.findall(_read(name)):
            if re.match(r"[a-z]+:", target) or not (target or fragment):
                continue
            checked += 1
            path = ((ROOT / name).parent / target).resolve() if target else ROOT / name
            if not path.exists():
                problems.append(f"{name}: {target} does not exist")
                continue
            shown = FILE_NAME.match(label)
            if shown and Path(shown.group(1)).name != path.name:
                problems.append(f"{name}: text {label} links to {target}")
            if fragment and path.suffix == ".md":
                if fragment not in _heading_anchors(path.read_text(encoding="utf-8")):
                    problems.append(f"{name}: {target}#{fragment} names no heading")
    assert checked > 20, "too few links found; the pattern is wrong"
    assert problems == []
