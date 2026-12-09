"""Deterministic self-check for the visualise-document figure renumberer.

The numbering and the rewrite run over small synthetic pages,
and main over a temporary copy of a page written with the line endings each case varies.
Each check has cases that must fire and cases that must stay quiet, built one variation at a time.

Pure stdlib, ASCII-only source and output (Windows cp1252 console).
Exits non-zero on any failure. Run from anywhere:
    python tests/renumber_figures_tests.py
"""

import contextlib
import io
import os
import sys
import tempfile

# import the module under test from the sibling scripts/ dir without installing
_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(_HERE, "..", "scripts")))
import renumber_figures  # noqa: E402

# every check records (group, name, ok, detail),
# so a manual run can list the greens, not only the reds.
# the group is the test function currently running.
_results = []
_group = ""


def check(name, got, want):
    ok = got == want
    _results.append((_group, name, ok, "" if ok else "got %r, want %r" % (got, want)))


# ----- synthetic pages ---------------------------------------------------------

# a CJK comma spelt as an escape, so the source stays ASCII
COMMA = "\u3001"


def _fig(ident=None, inner=""):
    attr = ' id="%s"' % ident if ident else ""
    return "<figure%s>%s</figure>" % (attr, inner)


def _page(*parts):
    return "<html><body><main>\n%s\n</main></body></html>\n" % "\n".join(parts)


def _ids(*parts):
    return renumber_figures.figure_ids(_page(*parts))


def _rich(a, b):
    """Two figures numbered a then b, each carrying every kind of fig-N the page can hold.
    The expected page after renumbering is this template with the numbers it should end with,
    so the oracle is the template, not the renumberer."""
    def one(n, other, title):
        return _fig("fig-%d" % n,
                    '<div class="fig-label">fig-%d</div>'
                    '<svg><defs><marker id="fig-%d-arrow"></marker></defs>'
                    '<path marker-end="url(#fig-%d-arrow)"></path></svg>'
                    '<figcaption>fig-%d %s%s see <a href="#fig-%d">fig-%d</a></figcaption>'
                    % (n, n, n, n, title, COMMA, other, other))
    return _page('<nav><a href="#fig-%d">fig-%d</a> <a href="#fig-%d">fig-%d</a></nav>' % (a, a, b, b),
                 one(a, b, "First"),
                 "<p>The split in fig-%d feeds the total in fig-%d.</p>" % (a, b),
                 one(b, a, "Second"))


def _gappy(*numbers):
    """Figures labelled by these numbers in page order, each referenced once in the text after it."""
    return _page(*[_fig("fig-%d" % n, "<figcaption>fig-%d</figcaption>" % n) + "<p>as fig-%d shows</p>" % n
                   for n in numbers])


# ----- main on a temporary copy -------------------------------------------------

# a fixed time in the past, so a rewrite of the file moves its mtime off it
_OLD = 1000000000


def _main(page_text, newline="\n"):
    """main run on a temporary copy written with this newline.
    Returns (exit status, printed lines, the file's bytes after, whether its mtime was left alone)."""
    with tempfile.TemporaryDirectory() as tmp:
        page = os.path.join(tmp, "page.html")
        with open(page, "w", encoding="utf-8", newline=newline) as f:
            f.write(page_text)
        os.utime(page, (_OLD, _OLD))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            status = renumber_figures.main([page])
        with open(page, "rb") as f:
            after = f.read()
        return status, out.getvalue().splitlines(), after, os.stat(page).st_mtime == _OLD


def _bytes(text, newline="\n"):
    return text.replace("\n", newline).encode("utf-8")


# ----- tests -----------------------------------------------------------------------


def test_figure_ids_fires():
    check("figures read in the order the page opens them",
          _ids(_fig("fig-2"), _fig("fig-1"), _fig("fig-16")), ([2, 1, 16], []))
    check("no id attribute, so the fig-N inside", _ids(_fig(None, "<figcaption>fig-4 A title</figcaption>")), ([4], []))
    check("the first fig-N inside, not a later one", _ids(_fig(None, "<span>fig-4</span> see fig-9")), ([4], []))
    check("the id attribute over a fig-N inside", _ids(_fig("fig-5", "<span>fig-2</span>")), ([5], []))
    check("a single-quoted id attribute", _ids("<figure id='fig-6'></figure>"), ([6], []))
    check("an id attribute after another attribute", _ids('<figure class="wide" id="fig-7"></figure>'), ([7], []))
    check("an upper-case figure element", _ids('<FIGURE id="fig-3"></FIGURE>'), ([3], []))
    check("an id that is not fig-N, so the fig-N inside", _ids(_fig("intro", "<span>fig-8</span>")), ([8], []))


def test_figure_ids_quiet():
    check("a page with no figures", _ids("<p>fig-1</p>"), ([], []))
    check("a fig-N outside every figure is not a figure", _ids("<p>fig-9</p>", _fig("fig-1")), ([1], []))
    check("fig-12 inside is not read as fig-1", _ids(_fig(None, "<span>fig-12</span>")), ([12], []))
    check("config-1 inside is not an id", _ids(_fig(None, "<span>config-1</span><span>fig-3</span>")), ([3], []))
    check("a fig-label class is not an id", _ids(_fig(None, '<div class="fig-label">fig-3</div>')), ([3], []))


def test_figure_ids_problems_fires():
    check("a figure with neither an id attribute nor a fig-N inside",
          _ids(_fig("fig-1"), _fig(None, "<svg></svg>"))[1], ["figure 2 in page order has no fig-N id or label"])
    check("a figure holding only a fig-label class and config-1",
          _ids(_fig(None, '<div class="fig-label">config-1</div>'))[1], ["figure 1 in page order has no fig-N id or label"])
    check("an id that is not fig-N and nothing inside",
          _ids(_fig("intro"))[1], ["figure 1 in page order has no fig-N id or label"])
    check("two figures with one id attribute", _ids(_fig("fig-3"), _fig("fig-3"))[1], ["fig-3 is the id of 2 figures"])
    check("one id from an attribute and the same from a label inside",
          _ids(_fig("fig-3"), _fig(None, "<figcaption>fig-3</figcaption>"))[1], ["fig-3 is the id of 2 figures"])
    check("three figures with one id",
          _ids(_fig("fig-2"), _fig("fig-2"), _fig("fig-2"))[1], ["fig-2 is the id of 3 figures"])
    check("a missing id and a shared one are both named",
          _ids(_fig("fig-4"), _fig(None), _fig("fig-4"))[1],
          ["figure 2 in page order has no fig-N id or label", "fig-4 is the id of 2 figures"])


def test_figure_ids_problems_quiet():
    check("distinct ids", _ids(_fig("fig-1"), _fig("fig-2"))[1], [])
    check("fig-1 and fig-12 are not one id", _ids(_fig("fig-1"), _fig("fig-12"))[1], [])
    check("a figure's id referenced in the text is not a second figure",
          _ids(_fig("fig-1"), "<p>see fig-1</p>", _fig("fig-2", "<span>fig-1</span>"))[1], [])


def test_renumber_fires():
    new_text, moved, problems = renumber_figures.renumber(_rich(2, 1))
    check("ids, labels, links, text and drawing ids follow their figure", new_text, _rich(1, 2))
    check("the swap is named in the new order", (moved, problems), ([(2, 1), (1, 2)], []))
    new_text, moved, _ = renumber_figures.renumber(_gappy(1, 2, 16, 3))
    check("a gap closed in reading order", new_text, _gappy(1, 2, 3, 4))
    check("only the figures that moved are named", moved, [(16, 3), (3, 4)])
    labelled = _page(_fig(None, "<figcaption>fig-5 A</figcaption>"), _fig(None, "<figcaption>fig-2 B</figcaption>"))
    new_text, moved, _ = renumber_figures.renumber(labelled)
    check("figures with no id attribute, numbered by their labels", new_text,
          _page(_fig(None, "<figcaption>fig-1 A</figcaption>"), _fig(None, "<figcaption>fig-2 B</figcaption>")))
    check("fig-2 already second is not named", moved, [(5, 1)])
    new_text, moved, _ = renumber_figures.renumber(_gappy(12, 1))
    check("fig-12 moves as one token, not as fig-1 and a 2", new_text, _gappy(1, 2))
    check("fig-12 and fig-1 are both named", moved, [(12, 1), (1, 2)])


def test_renumber_quiet():
    words = '<p class="fig-label">config-1 and fig-label stay</p>'
    new_text, _, problems = renumber_figures.renumber(_gappy(2, 1) + words)
    check("config-1 and a fig-label class are left alone", new_text, _gappy(1, 2) + words)
    check("and neither is reported as a problem", problems, [])
    hyphenated = "<p>sub-fig-1 stays</p>"
    new_text, _, problems = renumber_figures.renumber(_gappy(2, 1) + hyphenated)
    check("a hyphenated word such as sub-fig-1 is left alone", (new_text, problems), (_gappy(1, 2) + hyphenated, []))
    ordered = _rich(1, 2)
    check("a page already in order", renumber_figures.renumber(ordered), (ordered, [], []))
    duplicated = _page(_fig("fig-3"), _fig("fig-3"), _fig("fig-1"))
    check("two figures with one id: nothing changed and the problem reported",
          renumber_figures.renumber(duplicated), (duplicated, [], ["fig-3 is the id of 2 figures"]))
    missing = _page(_fig("fig-2"), _fig(None), _fig("fig-1"))
    check("a figure with no id: nothing changed and the problem reported",
          renumber_figures.renumber(missing), (missing, [], ["figure 2 in page order has no fig-N id or label"]))


def test_dangling_fires():
    page = _gappy(2, 1) + "<p>fig-9</p>"
    check("a fig-N naming no figure blocks the move, and the text is unchanged",
          renumber_figures.renumber(page), (page, [], ["fig-9 names no figure on the page"]))
    collision = _page(_fig("fig-3"), _fig("fig-1"), "<p>see fig-2</p>")
    check("a dangling fig-N that renumbering would make name a figure",
          renumber_figures.renumber(collision), (collision, [], ["fig-2 names no figure on the page"]))
    in_order = _gappy(1, 2) + "<p>fig-9</p>"
    check("a page in order with a dangling fig-N",
          renumber_figures.renumber(in_order), (in_order, [], ["fig-9 names no figure on the page"]))
    _, _, problems = renumber_figures.renumber(_gappy(2, 1) + "<p>fig-9 fig-7 fig-9</p>")
    check("reported once each, in number order",
          problems, ["fig-7 names no figure on the page", "fig-9 names no figure on the page"])
    _, _, problems = renumber_figures.renumber(_gappy(1) + "<p>fig-12</p>")
    check("fig-12 with only a fig-1 on the page", problems, ["fig-12 names no figure on the page"])
    _, _, problems = renumber_figures.renumber(_gappy(1) + '<path marker-end="url(#fig-9-arrow)"></path>')
    check("a drawing id of no figure", problems, ["fig-9 names no figure on the page"])
    duplicated = _page(_fig("fig-3"), _fig("fig-3"), _fig("fig-1"), "<p>fig-9</p>")
    check("a shared id and a dangling fig-N are both named, the figures first",
          renumber_figures.renumber(duplicated),
          (duplicated, [], ["fig-3 is the id of 2 figures", "fig-9 names no figure on the page"]))


def test_dangling_quiet():
    check("every fig-N names a figure", renumber_figures.renumber(_rich(2, 1))[2], [])
    check("config-1 with no fig-1 on the page", renumber_figures.renumber(_gappy(2) + "<p>config-1</p>")[2], [])
    check("a fig-label class", renumber_figures.renumber(_gappy(2) + '<p class="fig-label"></p>')[2], [])
    check("sub-fig-9 with no fig-9 on the page", renumber_figures.renumber(_gappy(2) + "<p>sub-fig-9</p>")[2], [])


def test_main_renumbers():
    status, lines, after, untouched = _main(_gappy(1, 2, 16, 3))
    check("exit 0", status, 0)
    check("each moved figure printed as fig-OLD -> fig-NEW", lines, ["fig-16 -> fig-3", "fig-3 -> fig-4"])
    check("the page is rewritten", (after, untouched), (_bytes(_gappy(1, 2, 3, 4)), False))
    status, lines, after, _ = _main(_rich(2, 1))
    check("a non-ASCII caption survives the rewrite", (status, after), (0, _bytes(_rich(1, 2))))


def test_main_line_endings():
    _, _, after, _ = _main(_gappy(2, 1), newline="\n")
    check("LF stays LF", after, _bytes(_gappy(1, 2), "\n"))
    _, _, after, _ = _main(_gappy(2, 1), newline="\r\n")
    check("CRLF stays CRLF", after, _bytes(_gappy(1, 2), "\r\n"))


def test_main_already_in_order():
    status, lines, after, untouched = _main(_rich(1, 2))
    check("exit 0", status, 0)
    check("says so and names no move", lines, ["the figures are already numbered in reading order"])
    check("the file is not rewritten", (after, untouched), (_bytes(_rich(1, 2)), True))
    status, lines, after, untouched = _main(_rich(1, 2), newline="\r\n")
    check("a CRLF page in order is not rewritten either", (status, after, untouched), (0, _bytes(_rich(1, 2), "\r\n"), True))


def test_main_refuses():
    duplicated = _page(_fig("fig-3"), _fig("fig-3"), _fig("fig-1"))
    status, lines, after, untouched = _main(duplicated)
    check("two figures with one id: exit 1", status, 1)
    check("two figures with one id: the problem and the refusal printed",
          lines, ["fig-3 is the id of 2 figures", "not renumbered; the page is unchanged"])
    check("two figures with one id: the file is byte-identical and not rewritten", (after, untouched), (_bytes(duplicated), True))
    missing = _page(_fig("fig-2"), _fig(None, "<svg></svg>"), _fig("fig-1"))
    status, lines, after, untouched = _main(missing, newline="\r\n")
    check("a figure with no id: exit 1", status, 1)
    check("a figure with no id: the problem and the refusal printed",
          lines, ["figure 2 in page order has no fig-N id or label", "not renumbered; the page is unchanged"])
    check("a figure with no id: the CRLF file is byte-identical and not rewritten",
          (after, untouched), (_bytes(missing, "\r\n"), True))
    dangling = _gappy(2, 1) + "<p>fig-9 fig-7</p>"
    status, lines, after, untouched = _main(dangling)
    check("a dangling fig-N: exit 1", status, 1)
    check("a dangling fig-N: each one and the refusal printed",
          lines, ["fig-7 names no figure on the page", "fig-9 names no figure on the page",
                  "not renumbered; the page is unchanged"])
    check("a dangling fig-N: the file is byte-identical and not rewritten", (after, untouched), (_bytes(dangling), True))
    in_order = _gappy(1, 2) + "<p>fig-9</p>"
    status, lines, after, untouched = _main(in_order, newline="\r\n")
    check("in order with a dangling fig-N: refused, not reported as in order",
          (status, lines), (1, ["fig-9 names no figure on the page", "not renumbered; the page is unchanged"]))
    check("in order with a dangling fig-N: the CRLF file is byte-identical and not rewritten",
          (after, untouched), (_bytes(in_order, "\r\n"), True))
    collision = _page(_fig("fig-3"), _fig("fig-1"), "<p>see fig-2</p>")
    status, _, after, untouched = _main(collision)
    check("the collision case: exit 1 and the file untouched", (status, after, untouched), (1, _bytes(collision), True))


def _run_all():
    global _group
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            _group = name
            fn()
    return _results


def main():
    """Print a per-check PASS/FAIL breakdown grouped by test, then a summary.
    Exits non-zero if any check fails."""
    _run_all()
    order, groups = [], {}
    for g, name, ok, detail in _results:
        if g not in groups:
            groups[g] = []
            order.append(g)
        groups[g].append((name, ok, detail))
    for g in order:
        print(g)
        for name, ok, detail in groups[g]:
            line = "  [%s] %s" % ("PASS" if ok else "FAIL", name)
            if not ok:
                line += " -- " + detail
            # the detail can quote a non-ASCII value, and the console may be cp1252
            print(line.encode("ascii", "backslashreplace").decode("ascii"))
    npass = sum(1 for r in _results if r[2])
    nfail = len(_results) - npass
    print("")
    print("%d passed, %d failed" % (npass, nfail))
    return 0 if nfail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
