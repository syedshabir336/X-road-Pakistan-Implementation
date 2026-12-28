#!/usr/bin/env python3
"""Create a page-preserving, non-semantic XML extraction of the official PPC PDF.

This is an ingest staging format, not CLML and not the Pakistan metadata profile.
It intentionally preserves page/line order and makes no legal interpretation.
Requires Poppler's pdftotext executable.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

NS = "urn:pakistan-code:source-extraction:0.1"
ET.register_namespace("src", NS)
TAG = lambda name: f"{{{NS}}}{name}"
OFFICIAL_URL = "https://pakistancode.gov.pk/pdffiles/administratord5622ea3f15bfa00b17d2cf7770a8434.pdf"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path, help="locally obtained official source PDF")
    parser.add_argument("-o", "--output", type=Path, required=True, help="output XML path")
    parser.add_argument("--source-uri", default=OFFICIAL_URL)
    args = parser.parse_args()
    if not args.pdf.is_file():
        parser.error(f"PDF not found: {args.pdf}")
    try:
        result = subprocess.run(
            ["pdftotext", "-layout", "-enc", "UTF-8", str(args.pdf), "-"],
            check=True, capture_output=True, text=True, encoding="utf-8",
        )
    except FileNotFoundError:
        parser.error("pdftotext is required (install Poppler utils)")
    except subprocess.CalledProcessError as exc:
        sys.stderr.write(exc.stderr or "pdftotext failed\n")
        return 2

    pages = result.stdout.split("\f")
    if pages and not pages[-1].strip():
        pages.pop()
    root = ET.Element(TAG("sourceDocument"), {
        "title": "Pakistan Penal Code, 1860",
        "source-uri": args.source_uri,
        "source-file": args.pdf.name,
        "page-count": str(len(pages)),
        "extraction-status": "machine-extracted-unreviewed",
        "semantic-conversion": "not-performed",
    })
    notice = ET.SubElement(root, TAG("notice"))
    notice.text = (
        "Raw page-preserving text extraction only. Not CLML, not a legal consolidation, "
        "not proof of current law, and not reviewed for OCR or extraction errors. "
        "Retain the original PDF and verify every page and section against authoritative "
        "Gazette sources before any semantic conversion or publication."
    )
    for number, page_text in enumerate(pages, start=1):
        page = ET.SubElement(root, TAG("page"), {"number": str(number)})
        for line_number, line_text in enumerate(page_text.splitlines(), start=1):
            line = ET.SubElement(page, TAG("line"), {"number": str(line_number)})
            line.text = line_text
    tree = ET.ElementTree(root)
    ET.indent(tree, space="  ")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    tree.write(args.output, encoding="utf-8", xml_declaration=True)
    print(f"Wrote {len(pages)} page(s) to {args.output}; semantic conversion remains pending.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
