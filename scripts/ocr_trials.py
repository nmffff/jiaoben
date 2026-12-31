"""用已安装的字体绘制原创中文行，调用本机离线引擎。"""

import json
import sys
from dataclasses import asdict
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from gva.ocr import read_line


def run(model: Path, fonts: list[str], faint: bool = False) -> dict:
    rows = []
    for i, path in enumerate(fonts):
        font = ImageFont.truetype(path, [26, 38][i % 2])
        for word in (
            "打开",
            "调查",
            "交互",
            "打升",
            "调查中",
            "未打开",
            "打开商店",
            "交付",
            "购买",
            "消耗",
            "销毁",
            "确认",
            *(
                ("禁止打开", "调查员", "交互中", "取消调查", "打开后购买", "交互确认")
                if faint
                else ()
            ),
        ):
            img = Image.new(
                "L",
                (len(word) * font.size + 20, font.size + 24),
                color=20 if i % 2 else 240,
            )
            ImageDraw.Draw(img).text(
                (img.width // 2, img.height // 2),
                word,
                font=font,
                anchor="mm",
                fill=240 if i % 2 else 20,
            )
            pixels = np.asarray(img)
            if faint:
                rng = np.random.default_rng(len(rows) + 674252)
                pixels = np.clip(
                    95 + pixels.astype(float) * 0.1 + rng.normal(0, 1, pixels.shape),
                    0,
                    255,
                ).astype(np.uint8)
            actual = read_line(pixels, model)
            rows.append(dict(font=Path(path).name, expected=word, **asdict(actual)))
    return dict(
        rows=rows,
        exact=sum(r["expected"] == r["text"] for r in rows),
        accepted=sum(r["candidate"] for r in rows),
        unsafe=sum(r["candidate"] and r["expected"] != r["text"] for r in rows),
    )


if __name__ == "__main__":
    print(
        json.dumps(
            run(
                Path(sys.argv[1]),
                [arg for arg in sys.argv[2:] if arg != "--faint"],
                "--faint" in sys.argv,
            ),
            indent=2,
            ensure_ascii=False,
        )
    )
