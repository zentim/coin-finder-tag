"""Search datasheet PDFs by regular expression and print matching lines with page numbers.

  python tools/pdf_grep.py docs/datasheet/CH592DS1.PDF "dBm|灵敏度"
  python tools/pdf_grep.py docs/datasheet/CH592DS1.PDF --page 122      # dump one page
  python tools/pdf_grep.py "docs/datasheet/*.pdf" "2450|keep.?out" -i

Text extraction quality depends on the PDF; drawings and tables may come out jumbled.
On Windows run Python with -X utf8 (or set PYTHONIOENCODING=utf-8) for Chinese output.
"""
import argparse
import glob
import re

from pypdf import PdfReader


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pdf", help="file or glob pattern")
    ap.add_argument("pattern", nargs="?", help="regular expression")
    ap.add_argument("-i", action="store_true", help="ignore case")
    ap.add_argument("--page", type=int, help="print the full text of this page (1-based)")
    a = ap.parse_args()

    for path in sorted(glob.glob(a.pdf)) or [a.pdf]:
        r = PdfReader(path)
        print(f"# {path} ({len(r.pages)} pages)")
        if a.page:
            print(r.pages[a.page - 1].extract_text())
            continue
        if not a.pattern:
            continue
        rx = re.compile(a.pattern, re.I if a.i else 0)
        for n, page in enumerate(r.pages, 1):
            for line in (page.extract_text() or "").splitlines():
                if rx.search(line):
                    print(f"p{n:>4}: {line.strip()}")


if __name__ == "__main__":
    main()
