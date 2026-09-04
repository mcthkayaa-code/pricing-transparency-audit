#!/usr/bin/env python3
"""Render the paper to a PDF that ships with the release, and refuse to if a figure is stale.

A PDF in a repository is a copy of a document that exists in several copies, which is the
defect D-087 is about and the one this study has now recorded more than once. The first PDF
of this paper was made by a one-off script that was then thrown away, the paper changed four
times the same day, and the PDF a reader held disagreed with the source on the study's own
deviation count.

So this build has one property that matters more than the rendering: **it runs
`check_published_figures.py` against the rendered HTML before it writes anything, and exits
non-zero if any stated figure disagrees with the data.** A PDF that cannot be built without
passing that check cannot silently carry a stale number into a DOI record.

    python3 tools/build_paper_pdf.py            # check, then write pricing-transparency-audit.pdf
    python3 tools/build_paper_pdf.py --check    # check only, write nothing

The renderer is headless Chrome, which is on this machine and needs no network. If it is
missing, that is reported as a failure rather than skipped, because a build that quietly
produces nothing is how a stale artifact survives.
"""

import os
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(HERE, "tools")
HTML = os.path.join(HERE, "paper.html")
PDF = os.path.join(HERE, "pricing-transparency-audit.pdf")

CHROME_CANDIDATES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/usr/bin/google-chrome",
    "/usr/bin/chromium",
]


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def main(argv):
    check_only = "--check" in argv

    r = run([sys.executable, os.path.join(TOOLS, "build_paper_html.py")])
    if r.returncode != 0:
        print("FAIL build_paper_html:\n" + (r.stderr or r.stdout).strip())
        return 1
    print(r.stdout.strip())

    # The whole point. The rendered HTML is a surface like any other, so it is checked like
    # any other, and the figures it carries are the figures that reach the PDF.
    r = run([sys.executable, os.path.join(TOOLS, "check_published_figures.py"), HTML])
    print(r.stdout.strip())
    if r.returncode != 0:
        print("\nFAIL the rendered paper states a figure the data does not support. "
              "No PDF written.")
        return 1

    if check_only:
        print("check only, nothing written")
        return 0

    chrome = next((c for c in CHROME_CANDIDATES if os.path.exists(c)), None)
    if not chrome:
        print("FAIL no headless browser found; tried:\n  " + "\n  ".join(CHROME_CANDIDATES))
        return 1

    r = run([chrome, "--headless", "--disable-gpu", "--no-pdf-header-footer",
             f"--print-to-pdf={PDF}", "file://" + HTML])
    if not os.path.exists(PDF) or os.path.getsize(PDF) < 50_000:
        print("FAIL the renderer produced no usable PDF:\n" + (r.stderr or "").strip()[:400])
        return 1

    print(f"wrote {PDF} · {os.path.getsize(PDF) // 1024} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
