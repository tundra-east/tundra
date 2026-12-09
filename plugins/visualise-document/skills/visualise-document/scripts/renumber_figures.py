"""Number a visualise-document page's figures again in reading order, and change every reference to them to match.

A rerun redraws figures in place and gives a new claim a new figure,
so after a few runs the ids a reader sees run out of order and with gaps (fig-1, fig-2, fig-16, fig-3, ...).
This script reads the figures in the order the page opens them,
takes each one's id from its <figure id="fig-N">, or from the first fig-N inside it when the element carries none,
and rewrites every fig-N on the page by that order: ids, labels, links, references in the text,
and ids inside a drawing that start with their figure's id, such as fig-3-arrow.

A fig-N naming no figure on the page stops the renumbering, and the page is left untouched:
it points at nothing now, and after renumbering it could point at whichever figure received its number.

Usage:
    python renumber_figures.py <page.html>

Prints each moved figure as "fig-OLD -> fig-NEW", for the run's report.
Exit status 0 when the page was renumbered or was already in order,
1 when it cannot be renumbered safely (two figures with one id, a figure with no id, a fig-N naming no figure),
and the page is then left untouched.
"""

import argparse
import pathlib
import re
import sys

FIGURE = re.compile(r"<figure\b([^>]*)>(.*?)</figure>", re.S | re.I)
ID_ATTR = re.compile(r"""\bid\s*=\s*["']fig-([0-9]+)["']""")
# the greedy digits read fig-12 whole, so fig-1 never matches inside it,
# the lookbehind keeps out a word such as config-1,
# and fig-3-arrow is figure 3's own marker, so it moves with it
TOKEN = re.compile(r"(?<![\w-])fig-([0-9]+)")


def figure_ids(text):
    """The figures' numbers in the order the page opens them, and a problem for each figure that has none."""
    ids, problems = [], []
    for i, m in enumerate(FIGURE.finditer(text), 1):
        attr = ID_ATTR.search(m.group(1))
        first = TOKEN.search(m.group(2))
        if attr:
            ids.append(int(attr.group(1)))
        elif first:
            ids.append(int(first.group(1)))
        else:
            problems.append("figure %d in page order has no fig-N id or label" % i)
    for n in sorted({n for n in ids if ids.count(n) > 1}):
        problems.append("fig-%d is the id of %d figures" % (n, ids.count(n)))
    return ids, problems


def renumber(text):
    """Returns (new text, [(old, new) for each figure that moved], [problems]); the text is unchanged when there are problems."""
    ids, problems = figure_ids(text)
    dangling = sorted({int(m.group(1)) for m in TOKEN.finditer(text)} - set(ids))
    problems += ["fig-%d names no figure on the page" % n for n in dangling]
    if problems:
        return text, [], problems
    mapping = {old: new for new, old in enumerate(ids, 1)}

    def swap(m):
        return "fig-%d" % mapping[int(m.group(1))]

    moved = [(old, new) for old, new in mapping.items() if old != new]
    return TOKEN.sub(swap, text) if moved else text, moved, []


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("page")
    args = parser.parse_args(argv)
    path = pathlib.Path(args.page)
    # newline="" keeps the page's own line endings on the way in and out
    with open(path, encoding="utf-8", newline="") as f:
        text = f.read()
    new_text, moved, problems = renumber(text)
    for p in problems:
        print(p)
    if problems:
        print("not renumbered; the page is unchanged")
        return 1
    if not moved:
        print("the figures are already numbered in reading order")
        return 0
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(new_text)
    for old, new in moved:
        print("fig-%d -> fig-%d" % (old, new))
    return 0


if __name__ == "__main__":
    sys.exit(main())
