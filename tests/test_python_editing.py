from __future__ import annotations

import pytest

from myvscode.editor import python_editing as pe
from myvscode.editor.python_editing import Edit


def apply(edit: Edit | None, before: str, after: str, char: str = "") -> tuple[str, str]:
    """Apply ``edit`` to a line split at the cursor; returns (before, after) again."""
    if edit is None:
        return before + char, after
    kept_before = before[: len(before) - edit.delete_before]
    line = kept_before + edit.text + after[edit.delete_after :]
    cursor = len(kept_before) + edit.cursor_offset
    return line[:cursor], line[cursor:]


# --- Enter ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("line", "indent"),
    [
        ("x = 1", ""),
        ("    x = 1", "    "),
        ("def f():", "    "),
        ("    if x:  # comment", "        "),
        ("items = [", "    "),
        ("call(", "    "),
        ("        return x", "    "),
        ("    pass", ""),
        ("    raise ValueError()", ""),
        ("      break", "    "),
        ("returned = 5", ""),
        ("x = '#:'", ""),
        ("    ", "    "),
    ],
)
def test_indent_for_new_line(line: str, indent: str) -> None:
    assert pe.indent_for_new_line(line) == indent


def test_enter_adds_indent_after_colon() -> None:
    edit = pe.on_enter("if x:", "")
    assert edit == Edit("\n    ", 5)


def test_enter_strips_leading_space_of_moved_text() -> None:
    before, after = apply(pe.on_enter("x = 1", "   y"), "x = 1", "   y")
    assert (before, after) == ("x = 1\n", "y")


def test_enter_between_brackets_puts_closer_on_own_line() -> None:
    before, after = apply(pe.on_enter("    foo(", ")"), "    foo(", ")")
    assert before == "    foo(\n        "
    assert after == "\n    )"


def test_enter_on_whitespace_only_line_clears_it() -> None:
    before, after = apply(pe.on_enter("        ", ""), "        ", "")
    assert before == "\n        "
    assert after == ""


# --- Tab / Shift+Tab / Backspace --------------------------------------------------------


@pytest.mark.parametrize(("column", "spaces"), [(0, 4), (1, 3), (3, 1), (4, 4), (6, 2)])
def test_spaces_for_tab(column: int, spaces: int) -> None:
    assert pe.spaces_for_tab(column) == " " * spaces


def test_indent_and_dedent_lines() -> None:
    lines = ["a = 1", "", "    b = 2"]
    assert pe.indent_lines(lines) == ["    a = 1", "", "        b = 2"]
    assert pe.dedent_lines(["    a", "      b", "c", "\tdef"]) == ["a", "    b", "c", "def"]


def test_backspace_in_indentation_removes_one_level() -> None:
    assert pe.on_backspace("        ", "x") == Edit(delete_before=4)
    assert pe.on_backspace("      ", "x") == Edit(delete_before=2)


def test_backspace_deletes_empty_pair() -> None:
    assert pe.on_backspace("print(", ")") == Edit(delete_before=1, delete_after=1)
    assert pe.on_backspace("x = '", "'") == Edit(delete_before=1, delete_after=1)


def test_backspace_default_elsewhere() -> None:
    assert pe.on_backspace("abc", "") is None
    assert pe.on_backspace("", "") is None


# --- Auto pairs -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("char", "before", "after", "expected"),
    [
        ("(", "print", "", ("print(", ")")),
        ("[", "x = ", "", ("x = [", "]")),
        ("{", "d = ", ")", ("d = {", "})")),
        ("(", "", "abc", ("(", "abc")),  # no pairing in front of a word
        (")", "print(x", ")", ("print(x)", "")),  # step over
        ('"', "x = ", "", ('x = "', '"')),
        ('"', 'x = "abc', '"', ('x = "abc"', "")),  # step over closing quote
        ("'", "don", "", ("don'", "")),  # apostrophe after a letter
        ('"', "f", "", ('f"', '"')),  # string prefix
        ('"', "print(rb", ")", ('print(rb"', '")')),
        ('"', 'x = ""', "", ('x = """', '"""')),  # triple quote
        (")", "x", "", ("x)", "")),  # plain closing bracket
    ],
)
def test_on_character(char: str, before: str, after: str, expected: tuple[str, str]) -> None:
    assert apply(pe.on_character(char, before, after), before, after, char) == expected


def test_wrap_selection() -> None:
    assert pe.wrap_selection("(", "a + b") == "(a + b)"
    assert pe.wrap_selection('"', "text") == '"text"'


# --- Comments ---------------------------------------------------------------------------


def test_toggle_comment_adds_at_minimum_indent() -> None:
    lines = ["    if x:", "        y()", "", "    z()"]
    assert pe.toggle_comment(lines) == ["    # if x:", "    #     y()", "", "    # z()"]


def test_toggle_comment_removes_when_all_commented() -> None:
    lines = ["    # if x:", "    #     y()", "", "    #z()"]
    assert pe.toggle_comment(lines) == ["    if x:", "        y()", "", "    z()"]


def test_toggle_comment_mixed_lines_comments_all() -> None:
    assert pe.toggle_comment(["# a", "b"]) == ["# # a", "# b"]


def test_toggle_comment_on_empty_line() -> None:
    assert pe.toggle_comment([""]) == ["# "]
    assert pe.toggle_comment(["# "]) == [""]


# --- Helpers ----------------------------------------------------------------------------


def test_strip_comment_ignores_hash_in_strings() -> None:
    assert pe.strip_comment("x = '#' # c") == "x = '#' "
    assert pe.strip_comment('s = "a\\"#"') == 's = "a\\"#"'


def test_utf16_helpers() -> None:
    text = "a😀b"
    assert pe.utf16_len(text) == 4
    assert pe.split_at_utf16(text, 3) == ("a😀", "b")
    assert pe.split_at_utf16("abc", 1) == ("a", "bc")
