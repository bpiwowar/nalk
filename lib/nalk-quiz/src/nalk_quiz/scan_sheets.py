#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = [
#     "opencv-python-headless>=4.8",
#     "zxing-cpp>=2.2",
#     "pymupdf>=1.24",
#     "numpy>=1.24",
# ]
# ///
# ruff: noqa: T201
"""Reading scanned answer sheets (nalk-quiz): run by `nalk quiz exam scan`
in an environment of its own (uv: the dependencies above), so that OpenCV
stays out of the course's.

    scan_sheets.py read LAYOUT OUT SCAN...

LAYOUT: the exam's layout.json (exam build); SCAN: PDF files or images
(PNG, JPEG, TIFF), in any order, pages in any orientation. Writes
OUT/readings.json: for each scanned page, its copy and sheet page (QR code),
and how much of each box is filled (0 to 1); OUT/pages/: each page
straightened (JPEG, for the review); OUT/crops/: the name and student
number areas of each copy.

    scan_sheets.py annotate LAYOUT OUT MARKS

MARKS (JSON, from the grading): for each page read, the boxes to circle
(right: green, wrong: red, missed: orange); writes OUT/annotated/copy-<n>.pdf.

How a page is read: the four ArUco markers (4x4_50, ids 0 to 3, one per
corner: the orientation does not matter) give the homography from the
layout's coordinates (pt) to the scan; the page is warped to SCALE px/pt;
a box's fill is the share of dark pixels inside it, its border left out.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import cv2
import numpy as np

SCALE = 3.0  # px per pt of the straightened page (216 dpi)
DPI = 200  # PDF pages are rendered at this resolution
INNER = 0.22  # the share of a box's side left out on each side (its border)


def images(paths: list[Path]):
    """(source, index, grey image) of every page."""
    for p in paths:
        if p.suffix.lower() == ".pdf":
            import pymupdf

            with pymupdf.open(p) as doc:
                for i, page in enumerate(doc):
                    pix = page.get_pixmap(dpi=DPI, colorspace=pymupdf.csGRAY)
                    img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(
                        pix.height, pix.width
                    )
                    yield str(p), i, img.copy()
        else:
            img = cv2.imread(str(p), cv2.IMREAD_GRAYSCALE)
            if img is None:
                print(f"{p}: not an image", file=sys.stderr)
                continue
            yield str(p), 0, img


def detect_markers(img):
    d = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    params = cv2.aruco.DetectorParameters()
    det = cv2.aruco.ArucoDetector(d, params)
    corners, ids, _ = det.detectMarkers(img)
    found = {}
    if ids is not None:
        for c, i in zip(corners, ids.flatten()):
            if 0 <= int(i) <= 3:
                found[int(i)] = c.reshape(4, 2)  # tl, tr, br, bl of the marker
    return found


def read_qr(img):
    import zxingcpp

    for r in zxingcpp.read_barcodes(img):
        t = r.text
        if t.startswith("nalkquiz|"):
            parts = t.split("|")
            if len(parts) == 4:
                return {"exam": parts[1], "copy": int(parts[2]), "sheet": int(parts[3])}
    return None


def homography(markers: dict, layout_markers: list[dict]):
    """layout (pt) -> scan (px), from the markers' corners."""
    src, dst = [], []
    for m in layout_markers:
        if m["id"] in markers:
            x, y, w, h = m["x"], m["y"], m["w"], m["h"]
            src += [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
            dst += list(map(tuple, markers[m["id"]]))
    if len(src) < 12:  # three markers at least
        return None
    H, _ = cv2.findHomography(np.float32(src), np.float32(dst), cv2.RANSAC, 6.0)
    return H


def straighten(img, H, page: dict):
    """The page in the layout's frame, SCALE px per pt."""
    S = np.diag([SCALE, SCALE, 1.0])
    M = S @ np.linalg.inv(H)  # scan -> straightened
    size = (int(page["width"] * SCALE), int(page["height"] * SCALE))
    return cv2.warpPerspective(img, M, size, flags=cv2.INTER_AREA, borderValue=255)


def fill(flat, b: dict, threshold: int) -> float:
    x0 = b["x"] + b["w"] * INNER
    y0 = b["y"] + b["h"] * INNER
    x1 = b["x"] + b["w"] * (1 - INNER)
    y1 = b["y"] + b["h"] * (1 - INNER)
    roi = flat[int(y0 * SCALE) : int(y1 * SCALE), int(x0 * SCALE) : int(x1 * SCALE)]
    if roi.size == 0:
        return 0.0
    return float((roi < threshold).mean())


def crop(flat, boxes: list[dict], margin: float = 4.0):
    xs = [b["x"] for b in boxes] + [b["x"] + b["w"] for b in boxes]
    ys = [b["y"] for b in boxes] + [b["y"] + b["h"] for b in boxes]
    x0, y0 = max(0, (min(xs) - margin) * SCALE), max(0, (min(ys) - margin) * SCALE)
    x1, y1 = (max(xs) + margin) * SCALE, (max(ys) + margin) * SCALE
    return flat[int(y0) : int(y1), int(x0) : int(x1)]


def read(layout_path: Path, out: Path, scans: list[Path]) -> int:
    layout = json.loads(layout_path.read_text())
    pages = {(p["copy"], p["sheet"]): p for p in layout["pages"]}
    (out / "pages").mkdir(parents=True, exist_ok=True)
    (out / "crops").mkdir(parents=True, exist_ok=True)
    readings = []
    for source, index, img in images(scans):
        r = {"source": source, "index": index}
        markers = detect_markers(img)
        qr = read_qr(img)
        if qr is None:
            # a straightened page reads better (blur, small QR codes)
            any_page = layout["pages"][0]
            H = homography(markers, any_page["markers"])
            if H is not None:
                qr = read_qr(straighten(img, H, any_page))
        r["qr"] = qr
        r["markers"] = sorted(markers)
        if qr is None:
            r["error"] = "no QR code: not an answer sheet, or unreadable"
        elif qr["exam"] != layout["exam"]:
            r["error"] = f"a sheet of another exam ({qr['exam']})"
        elif (qr["copy"], qr["sheet"]) not in pages:
            r["error"] = f"copy {qr['copy']} has no sheet page {qr['sheet']}"
        if "error" in r:
            readings.append(r)
            print(f"{source}#{index + 1}: {r['error']}", file=sys.stderr)
            continue
        page = pages[(qr["copy"], qr["sheet"])]
        H = homography(markers, page["markers"])
        if H is None:
            r["error"] = f"only {len(markers)} corner marker(s) found"
            readings.append(r)
            print(f"{source}#{index + 1}: {r['error']}", file=sys.stderr)
            continue
        flat = straighten(img, H, page)
        # the threshold between paper and ink: Otsu's, on the boxes' insides
        # and the page (bounded: an empty sheet has no ink to separate)
        t, _ = cv2.threshold(flat, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        t = int(min(max(t, 90), 170))
        r["threshold"] = t
        boxes = []
        for b in page["boxes"]:
            if b["kind"] in ("answer", "id"):
                boxes.append(
                    {
                        **{k: v for k, v in b.items() if k not in ("x", "y", "w", "h")},
                        "fill": round(fill(flat, b, t), 3),
                    }
                )
        r["boxes"] = boxes
        name = f"copy-{qr['copy']}-{qr['sheet']}"
        cv2.imwrite(
            str(out / "pages" / f"{name}.jpg"), flat, [cv2.IMWRITE_JPEG_QUALITY, 80]
        )
        r["image"] = f"pages/{name}.jpg"
        r["crops"] = {}
        for kind, kinds in (("name", ("name",)), ("id", ("idwrite", "id"))):
            bs = [b for b in page["boxes"] if b["kind"] in kinds]
            if bs:
                f = f"crops/{name}-{kind}.png"
                cv2.imwrite(str(out / f), crop(flat, bs))
                r["crops"][kind] = f
        r["copy"], r["sheet"] = qr["copy"], qr["sheet"]
        readings.append(r)
        print(
            f"{source}#{index + 1}: copy {qr['copy']}, sheet {qr['sheet']}",
            file=sys.stderr,
        )
    (out / "readings.json").write_text(
        json.dumps({"exam": layout["exam"], "pages": readings}, indent=1)
    )
    return 0


COLOURS = {"right": (40, 150, 40), "wrong": (30, 30, 200), "missed": (0, 140, 255)}


def annotate(layout_path: Path, out: Path, marks_path: Path) -> int:
    """Each copy's straightened pages, with its boxes circled, as one PDF."""
    import pymupdf

    layout = json.loads(layout_path.read_text())
    pages = {(p["copy"], p["sheet"]): p for p in layout["pages"]}
    marks = json.loads(marks_path.read_text())
    (out / "annotated").mkdir(parents=True, exist_ok=True)
    for copy, info in marks["copies"].items():
        doc = pymupdf.open()
        for sheet in sorted(info["pages"], key=int):
            pm = info["pages"][sheet]
            page = pages[(int(copy), int(sheet))]
            img = cv2.cvtColor(
                cv2.imread(str(out / pm["image"]), cv2.IMREAD_GRAYSCALE),
                cv2.COLOR_GRAY2BGR,
            )
            by_key = {
                (b.get("q"), b.get("a")): b
                for b in page["boxes"]
                if b["kind"] == "answer"
            }
            for m in pm["marks"]:
                b = by_key.get((m["q"], m["a"]))
                if not b:
                    continue
                c = (
                    int((b["x"] + b["w"] / 2) * SCALE),
                    int((b["y"] + b["h"] / 2) * SCALE),
                )
                cv2.circle(img, c, int(b["w"] * SCALE * 0.95), COLOURS[m["status"]], 3)
            for t in pm.get("texts", []):
                b = next(
                    (
                        x
                        for x in page["boxes"]
                        if x["kind"] == "answer" and x.get("q") == t["q"]
                    ),
                    None,
                )
                if b:
                    pos = (int((b["x"] - 26) * SCALE), int((b["y"] + b["h"]) * SCALE))
                    cv2.putText(
                        img,
                        t["text"],
                        pos,
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.9,
                        (30, 30, 200),
                        2,
                    )
            if pm.get("header"):
                cv2.putText(
                    img,
                    pm["header"],
                    (int(200 * SCALE), int(118 * SCALE)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    1.4,
                    (30, 30, 200),
                    3,
                )
            ok, jpg = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 80])
            p = doc.new_page(width=page["width"], height=page["height"])
            p.insert_image(p.rect, stream=jpg.tobytes())
        doc.save(out / "annotated" / f"copy-{copy}.pdf")
        doc.close()
    return 0


def main(argv: list[str]) -> int:
    if len(argv) >= 4 and argv[0] == "read":
        return read(Path(argv[1]), Path(argv[2]), [Path(a) for a in argv[3:]])
    if len(argv) == 4 and argv[0] == "annotate":
        return annotate(Path(argv[1]), Path(argv[2]), Path(argv[3]))
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
