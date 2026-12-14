#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = ["opencv-python-headless>=4.8", "pymupdf>=1.24", "numpy>=1.24"]
# ///
"""Fake scans of answer sheets, for testing the scan without paper.

    make_scans.py SHEETS.pdf LAYOUT.json PLAN.json OUT.pdf

PLAN: {"<copy>": {"student": "12345678", "answers": {"<q>": [0, 2]},
"light": {"<q>": [1]}, "rotate": 180, "skew": 2.0}}: the boxes filled (the
`light` ones only a quarter), then the page turned by `rotate` (0 or 180),
tilted by `skew` degrees, slightly warped, blurred and noised, at 200 dpi;
the pages shuffled into OUT.
"""

import json
import random
import sys

import cv2
import numpy as np
import pymupdf

DPI = 200
K = DPI / 72


def fill(img, b, share=1.0, rng=None):
    x0, y0 = b["x"] * K, b["y"] * K
    w, h = b["w"] * K, b["h"] * K
    m = 0.12 * w
    if share >= 1:
        cv2.rectangle(
            img, (int(x0 + m), int(y0 + m)), (int(x0 + w - m), int(y0 + h - m)), 20, -1
        )
    else:  # a light stroke: a quarter of the box
        cv2.rectangle(
            img,
            (int(x0 + m), int(y0 + m)),
            (int(x0 + w - m), int(y0 + m + (h - 2 * m) * 0.3)),
            40,
            -1,
        )


def distort(img, rotate, skew, rng):
    h, w = img.shape
    if rotate == 180:
        img = cv2.rotate(img, cv2.ROTATE_180)
    M = cv2.getRotationMatrix2D((w / 2, h / 2), skew, 0.97)
    img = cv2.warpAffine(img, M, (w, h), borderValue=255)
    d = 0.01 * w
    src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    dst = np.float32(
        [
            [rng.uniform(0, d), rng.uniform(0, d)],
            [w - rng.uniform(0, d), rng.uniform(0, d)],
            [w - rng.uniform(0, d), h - rng.uniform(0, d)],
            [rng.uniform(0, d), h - rng.uniform(0, d)],
        ]
    )
    img = cv2.warpPerspective(
        img, cv2.getPerspectiveTransform(src, dst), (w, h), borderValue=255
    )
    img = cv2.GaussianBlur(img, (3, 3), 0.8)
    noise = np.random.default_rng(rng.randint(0, 10**6)).normal(0, 8, img.shape)
    img = np.clip(img.astype(float) * 0.93 + 12 + noise, 0, 255).astype(np.uint8)
    return img


def main(sheets, layout_path, plan_path, out):
    layout = json.load(open(layout_path))
    plan = json.load(open(plan_path))
    rng = random.Random(1)
    pages = []
    with pymupdf.open(sheets) as doc:
        for lp in layout["pages"]:
            spec = plan.get(str(lp["copy"]))
            if spec is None:
                continue
            pix = doc[lp["pdfPage"] - 1].get_pixmap(dpi=DPI, colorspace=pymupdf.csGRAY)
            img = (
                np.frombuffer(pix.samples, dtype=np.uint8)
                .reshape(pix.height, pix.width)
                .copy()
            )
            for b in lp["boxes"]:
                if b["kind"] == "id" and lp["sheet"] == 1:
                    sid = spec.get("student", "")
                    if b["col"] < len(sid) and sid[b["col"]] == str(b["value"]):
                        fill(img, b)
                if b["kind"] == "answer":
                    if b["a"] in spec.get("answers", {}).get(str(b["q"]), []):
                        fill(img, b)
                    if b["a"] in spec.get("light", {}).get(str(b["q"]), []):
                        fill(img, b, 0.25)
            pages.append(
                distort(img, spec.get("rotate", 0), spec.get("skew", 0.0), rng)
            )
    rng.shuffle(pages)
    doc = pymupdf.open()
    for img in pages:
        ok, png = cv2.imencode(".png", img)
        p = doc.new_page(width=img.shape[1] / K, height=img.shape[0] / K)
        p.insert_image(p.rect, stream=png.tobytes())
    doc.save(out)


if __name__ == "__main__":
    main(*sys.argv[1:5])
