"""可选 Tesseract 简体中文单行 OCR。离线运行，未知词和低置信度一律拒绝。"""

import csv
import subprocess
from dataclasses import dataclass
from io import StringIO
from pathlib import Path

import cv2
import numpy as np


@dataclass(frozen=True)
class Reading:
    text: str
    confidence: float
    candidate: bool


def stretch(gray: np.ndarray) -> np.ndarray:
    """拉伸窄动态范围，保留原始极性并拒绝放大近乎纯色的噪声。"""
    low, high = np.percentile(gray, (2, 98))
    if 14 <= high - low < 80:
        return np.clip(
            (gray.astype(np.float32) - low) * (255 / (high - low)), 0, 255
        ).astype(np.uint8)
    return gray


def read_line(
    image: np.ndarray, model_dir: Path, executable: str = "tesseract"
) -> Reading:
    if not (model_dir / "chi_sim.traineddata").is_file():
        raise FileNotFoundError("未安装本地简体中文模型")
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
    h, w = gray.shape
    if not h or not w or w > 32 * h or gray.std() < 5:
        return Reading("", 0, False)
    gray = cv2.resize(
        stretch(gray), (max(1, round(w * 80 / h)), 80), interpolation=cv2.INTER_CUBIC
    )
    if np.median(gray) < 128:
        gray = 255 - gray
    gray = cv2.copyMakeBorder(gray, 12, 12, 12, 12, cv2.BORDER_CONSTANT, value=255)
    data = cv2.imencode(".png", gray)[1].tobytes()
    result = subprocess.run(
        [
            executable,
            "stdin",
            "stdout",
            "--tessdata-dir",
            str(model_dir),
            "-l",
            "chi_sim",
            "--psm",
            "7",
            "-c",
            "tessedit_create_tsv=1",
        ],
        input=data,
        capture_output=True,
        check=True,
        timeout=8,
    )
    words = [
        r
        for r in csv.DictReader(StringIO(result.stdout.decode("utf8")), delimiter="\t")
        if r["level"] == "5" and r["text"].strip()
    ]
    text = "".join(r["text"].strip() for r in words)
    confidence = min((float(r["conf"]) for r in words), default=0.0)
    return Reading(
        text, confidence, confidence >= 85 and text in {"打开", "调查", "交互"}
    )
