#!/usr/bin/env python3
"""Diff the figures printed in prose against the figures the data actually yields.

This study's most frequent defect is not a wrong analysis. It is **a number that was correct when
it was typed and stopped being correct afterwards.** The deviation count alone has been wrong, at
different moments, inside the freeze stamp, the limitations register's heading, four places in the
paper, the press kit, and the export manifest's own description string — and every single instance
was caught by re-deriving it, never by reading it. Three were caught only because a grep happened
to be phrased widely enough, which is not a control.

So this checks prose against the tools. For each concept it knows, it computes the true value from
the dataset and then finds every place the prose states that value, in every phrasing the study
actually uses, and compares.

**A concept whose patterns match nothing anywhere is a FAILURE, not a pass.** That rule exists
because `validate_records.py` once exited 0 having examined zero records: a checker that silently
finds nothing to check is worse than no checker, since it reports success.

    python3 tools/check_published_figures.py
    python3 tools/check_published_figures.py --extra /path/to/press-kit.html
"""

import collections
import csv
import glob
import os
import re
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# This map was typed by hand and stopped at 85, so the day the log reached 87 the checker read
# "Eighty-seven" as an unknown word rather than as a wrong figure. A hand-maintained list that
# has to grow is the same defect this file exists to catch, so it is generated.
_ONES = ["Zero", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten",
         "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen", "Seventeen",
         "Eighteen", "Nineteen"]
_TENS = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]


def _word(n):
    if n < 20:
        return _ONES[n]
    tens, ones = divmod(n, 10)
    return _TENS[tens] + ("-" + _ONES[ones].lower() if ones else "")


# Stops at 99 on purpose: above that the study writes digits. An unknown word yields None
# from as_int and is reported as a mismatch, which is the safe direction to fail.
WORDS = {n: _word(n) for n in range(0, 100)}

# Files whose prose makes numeric claims a reader can check. Paths are relative to the study root.
SURFACES = [
    "paper-draft.md",
    "orchestrator/freeze-stamp.md",
    "limitations-register.md",
    "analysis-first-findings.md",
    "../../../../site/content/research/pricing-transparency-audit.md",
    # The site states figures in COMPONENT SOURCE too, not only in the markdown. That is how five
    # of these went stale unnoticed: the sweep read the paper, the paper was clean, and a hardcoded
    # count in a React component kept serving the old number to every reader of the live page.
    "../../../../site/components/research/DataAvailability.tsx",
    # Machine-read files. Zenodo builds the archived record's metadata from CITATION.cff at
    # release time, so a stale figure here does not merely sit in prose — it is published under a
    # DOI. Both were outside this list until D-086, which is how v1.2 shipped a wrong count.
    "CITATION.cff",
    "README.md",
]


def truth():
    """Every figure computed from the files, never carried."""
    out = {}
    for folder in ("pass1", "pass2", "adjudicated", "for-cause"):
        out[folder] = len(glob.glob(os.path.join(HERE, "records", folder, "*.yaml")))

    log = open(os.path.join(HERE, "orchestrator", "deviations-log.md"), encoding="utf-8").read()
    ids = [int(x) for x in re.findall(r"^## D-(\d+)", log, re.M)]
    out["deviations"] = len(ids)
    out["max_deviation_id"] = max(ids)

    rows = list(csv.DictReader(open(os.path.join(HERE, "dataset", "coded-long.csv"))))
    out["coded_rows"] = len(rows)

    v = collections.Counter(r["status"] for r in csv.DictReader(
        open(os.path.join(HERE, "orchestrator", "archive-verification.csv"))))
    out["citations"] = sum(v.values())
    out["citations_resolving"] = v["ok"] + v["ok_nearest"]

    # The failure-mode register grows. Its count was carried as prose in five places and went
    # stale in all five (D-085) while this checker passed clean, because the concept was never
    # declared here. A concept list is itself a figure that goes stale.
    modes = open(os.path.join(HERE, "methods-tooling-failure-modes.md"), encoding="utf-8").read()
    out["failure_modes"] = len(re.findall(r"^\*\*\d+\.", modes, re.M))
    return out


def patterns(t):
    """(concept, expected, [regexes]) — each regex must capture the figure in group 1."""
    dev, mx = t["deviations"], t["max_deviation_id"]
    return [
        ("deviation count", dev, [
            r"(\d+) dated deviations",
            r"carries \*\*(\d+) numbered entries\*\*",
            r"(\d+) deviations say otherwise",
            r"\|\s*Deviations logged\s*\|\s*\*\*(\d+)\*\*",
            r"deviations logged \| \*\*(\d+)\*\*",
            r"^### 3\.9 ([A-Z][a-z]+(?:-[a-z]+)?) deviations",
            r"^\*\*10\. ([A-Z][a-z]+(?:-[a-z]+)?) deviations",
            r"This is not a claim that the dataset is free of error\. (\d+) deviations",
            # D-091: the reconciliation row narrates the count in prose and concludes with it.
            # Every pattern above matches a *label* next to the number ("dated deviations",
            # "numbered entries"). This one has no label, so the row could disagree with its own
            # header, and did: the header read 89 while the cell still ended "The count is 85.
            # This paper prints 85." The checker passed 44 figures over it.
            r"The count is (\d+)\.",
            r"This paper prints (\d+),",
        ]),
        ("highest deviation id", mx, [r"D-001 to D-0*(\d+)"]),
        ("failure modes", t["failure_modes"], [r"(\d+) ways a documents-only",
                                               (r"(\d+) failure modes",)]),   # retired: prose says "N ways a documents-only audit ..."
        ("cited captures", t["citations"], [r"\d+ of (\d+) citations resolve",
                                            (r"(\d+) archive citations",),   # retired: prose says "N of M citations resolve"
                                            r"\*\*total cited captures\*\* \| \*\*(\d+)\*\*"]),
        ("resolving captures", t["citations_resolving"], [r"(\d+) of \d+ citations resolve",
                                                          (r"of which (\d+) resolve",)]),   # retired: carried by the sentence above
        # Phrasings that live only in the press kit. They are checked when it is passed with
        # --extra and reported as skipped when it is not — never silently dropped.
        ("blind pass-2 records", t["pass2"], [r"(\d+) blind second codings"], False),
        ("adjudicated records", t["adjudicated"], [r"(\d+) third readings"], False),
    ]


def as_int(raw):
    if raw.isdigit():
        return int(raw)
    for value, word in WORDS.items():
        if word.lower() == raw.lower():
            return value
    return None


class unwrap(str):
    """A file's text with every whitespace run collapsed to one space, remembering where each
    character came from.

    A carried figure does not care where the line breaks fall, but a regex does. CITATION.cff
    wraps its abstract as folded YAML, so `82 dated\n  deviations` did not match
    `(\\d+) dated deviations` and the surface read as clean while carrying a stale number into a
    published DOI record (D-086). Matching on collapsed text closes that gap; the index map keeps
    the failure message pointing at a real line in the real file.
    """

    def __new__(cls, raw):
        parts, index, i = [], [], 0
        for m in re.finditer(r"\S+", raw):
            if parts:
                parts.append(" "); index.append(m.start())
            parts.append(m.group(0)); index.extend(range(m.start(), m.end()))
        self = str.__new__(cls, "".join(parts))
        self.raw, self.index = raw, index
        return self

    def line_of(self, pos):
        return self.raw[:self.index[pos]].count("\n") + 1 if self.index else 1


def main(argv):
    t = truth()
    surfaces = list(SURFACES) + [a for a in argv if not a.startswith("--")]

    texts = {}
    for rel in surfaces:
        path = rel if os.path.isabs(rel) else os.path.join(HERE, rel)
        if os.path.exists(path):
            raw = open(path, encoding="utf-8", errors="replace").read()
            texts[os.path.normpath(rel)] = unwrap(raw)
        else:
            print(f"note: surface not present, skipped — {rel}")
    if not texts:
        print("FAIL check_published_figures read ZERO surfaces.")
        return 2

    bad, dead, checked, skipped = [], [], 0, []
    for entry in patterns(t):
        concept, expected, regexes = entry[0], entry[1], entry[2]
        required = entry[3] if len(entry) > 3 else True
        hits = 0
        for rx in regexes:
            # A pattern may be declared retired by wrapping it in a tuple: the prose has stopped
            # using that phrasing. Declaring it is the difference between a known gap and a blind
            # one, and a pattern that dies WITHOUT being declared still fails the run.
            retired = isinstance(rx, tuple)
            if retired:
                rx = rx[0]
            rx_hits, seen = 0, set()
            for name, text in texts.items():
                # Collapsed text catches figures split by a line wrap (D-086). Raw text catches
                # patterns anchored with ^, which collapsing destroys: two of the patterns below
                # had been dead since collapsing was introduced, and the concept still passed
                # because its other patterns matched. Search both and de-duplicate.
                for source, is_raw in ((text, False), (text.raw, True)):
                    for m in re.finditer(rx, source, re.M):
                        line = (source[:m.start()].count("\n") + 1) if is_raw \
                            else text.line_of(m.start())
                        key = (name, line, m.group(1))
                        if key in seen:
                            continue
                        seen.add(key)
                        rx_hits += 1
                        hits += 1
                        checked += 1
                        if as_int(m.group(1)) != expected:
                            bad.append(f"  {name}:{line}  {concept}: prose says "
                                       f"{m.group(1)!r}, data says {expected}")
            if rx_hits == 0 and required and not retired:
                # A pattern that matches nothing is not harmless just because a sibling pattern
                # matched. It is a phrasing this checker can no longer see. Two patterns here were
                # dead for weeks because collapsing the text broke their ^ anchor, and the concept
                # kept passing on its other patterns while the paper carried a stale figure.
                dead.append(f"  {concept}: pattern matched nothing anywhere -- {rx}")
        if hits == 0:
            if required:
                bad.append(f"  (nowhere)  {concept}: matched NOTHING — the phrasing changed and "
                           f"this check went blind. Expected {expected}.")
            else:
                skipped.append(f"{concept} (expected {expected})")

    if bad:
        print(f"FAIL check_published_figures {len(bad)} problem(s):")
        print("\n".join(bad))
        if dead:
            print("also, patterns that matched nothing:")
            print("\n".join(dead))
        return 1
    if dead:
        print(f"FAIL check_published_figures {len(dead)} pattern(s) matched nothing:")
        print("\n".join(dead))
        return 1
    if skipped:
        print("skipped, no surface here states them: " + "; ".join(skipped))
    print(f"OK check_published_figures {checked} stated figures across {len(texts)} surfaces "
          f"match the data.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
