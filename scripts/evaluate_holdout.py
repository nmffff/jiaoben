"""离线场景生成和独立留出评估。检测器仅接收图像与参考模板。"""

import json
from dataclasses import asdict
from math import dist

import cv2
import numpy as np

from gva.vision import Atlas, Calibration, detect


def texture(rng: np.random.Generator) -> np.ndarray:
    image = rng.integers(0, 256, (180, 240), dtype=np.uint8)
    return cv2.resize(image, (480, 360), interpolation=cv2.INTER_CUBIC)


def symbol() -> np.ndarray:
    icon = np.full((24, 32), 30, np.uint8)
    cv2.rectangle(icon, (3, 5), (28, 21), 210, 2)
    cv2.line(icon, (3, 12), (28, 12), 180, 2)
    cv2.circle(icon, (15, 13), 3, 255, -1)
    return icon


def scenes(seed: int, count: int):
    rng = np.random.default_rng(seed)
    maps = {
        (f"{seed}-A", "1"): texture(rng),
        (f"{seed}-A", "2"): texture(rng),
        (f"{seed}-B", "1"): texture(rng),
    }
    repeat = np.tile(rng.integers(0, 255, (30, 40), dtype=np.uint8), (12, 12))
    maps[(f"{seed}-C", "1")] = repeat
    atlas = Atlas(maps)
    for i in range(count):
        area = list(maps)[i % 3]
        kind = (
            "wrong",
            "periodic",
            "dark",
            "occluded",
            "bright",
            "scale",
            "rotation",
            "blur",
        )[i % 8]
        src = maps[area]
        if kind == "wrong":
            src = texture(rng)
        if kind == "periodic":
            src = repeat
        center = tuple(int(v) for v in rng.integers([160, 138], [320, 222]))
        angle = float(rng.uniform(-32, 32))
        scale = float(rng.uniform(0.76, 1.4))
        matrix = cv2.getRotationMatrix2D(center, angle, scale)
        matrix[:, 2] += np.subtract([112, 80], center)
        crop = cv2.warpAffine(src, matrix, (224, 160))
        if kind == "blur":
            crop = cv2.GaussianBlur(crop, (7, 7), 1.4)
        if kind == "occluded":
            crop[:82, :134] = 45
        if kind in ("dark", "bright"):
            crop = cv2.convertScaleAbs(
                crop, alpha=0.53 if kind == "dark" else 1.26, beta=8
            )
        truth = []
        for j, (x, y) in enumerate(
            [(36, 38), (170, 50), (122, 120)][: (i + i // 8) % 4]
        ):
            k = float(rng.choice([0.79, 1.04, 1.22, 1.46]))
            icon = cv2.resize(symbol(), None, fx=k, fy=k)
            h, w = icon.shape
            m = cv2.getRotationMatrix2D((w / 2, h / 2), float(rng.uniform(-18, 18)), 1)
            icon = cv2.warpAffine(icon, m, (w, h), borderMode=cv2.BORDER_REPLICATE)
            if kind == "occluded" and j == 0:
                icon[:, : w // 4] = 50
            crop[y - h // 2 : y - h // 2 + h, x - w // 2 : x - w // 2 + w] = icon
            truth.append((x, y))
        cv2.rectangle(crop, (68, 94), (84, 109), 215, 2)
        crop = np.clip(
            crop.astype(float) + rng.normal(0, 5, crop.shape), 0, 255
        ).astype(np.uint8)
        valid = kind not in ("wrong", "periodic")
        yield (
            atlas,
            crop,
            kind,
            area if valid else None,
            center,
            -angle,
            1 / scale,
            truth,
        )


def partial_views(seed: int, count: int):
    """已知面积、中心真值的稀疏局部纹理。按种子与留出集隔离。"""
    rng = np.random.default_rng(seed)
    reference = texture(rng)
    area = (str(seed), "partial")
    atlas = Atlas({area: reference})
    for i in range(count):
        x, y = int(rng.integers(10, 300)), int(rng.integers(10, 220))
        img = reference[y : y + 112, x : x + 144].copy()
        visible = (4, 6, 9, 12, 18, 24)[i % 6]
        # 保留四个分散角落，避免退化成一个紧密特征簇。
        mask = np.zeros(img.shape, np.uint8)
        for yy in (24, 88):
            for xx in (30, 114):
                mask[yy - visible : yy + visible, xx - visible : xx + visible] = 1
        img[mask == 0] = 127
        yield atlas, img, area, (x + 72, y + 56)


def similar_floors(seed: int, count: int):
    rng = np.random.default_rng(seed)
    a = texture(rng)
    b = a.copy()
    b[:, :100] = texture(rng)[:, :100]
    atlas = Atlas({("same", "1"): a, ("same", "2"): b})
    for _ in range(count):
        x, y = int(rng.integers(130, 300)), int(rng.integers(0, 200))
        yield atlas, a[y : y + 128, x : x + 160]


def evaluate(
    calibration_seed: int = 40061, holdout_seed: int = 83192, count: int = 96
) -> dict:
    if calibration_seed == holdout_seed:
        raise ValueError("校准和留出来源必须分离")
    rows = []
    for atlas, crop, _, area, center, *_ in scenes(calibration_seed, count):
        p = atlas.search(crop)
        rows.append(
            (
                p.score if p else 0,
                bool(p and p.area == area and dist(p.center, center) <= 4),
            )
        )
    extra = count
    for atlas, crop, area, center in partial_views(calibration_seed, extra):
        p = atlas.search(crop)
        rows.append(
            (
                p.score if p else 0,
                bool(p and p.area == area and dist(p.center, center) <= 4),
            )
        )
    cal = Calibration.fit(rows)
    similar = list(similar_floors(holdout_seed, count // 8))
    similar_accepts = sum(
        1 for a, c in similar if (p := a.search(c)) and cal.accepts(p.score)
    )

    cases = {}
    by_kind = {}
    errors = []
    angles = []
    scales = []
    losses = []
    raw_losses = []
    for atlas, crop, kind, area, center, angle, scale, truth in scenes(
        holdout_seed, count
    ):
        m = cases.setdefault(
            kind, dict(n=0, correct=0, rejected=0, wrong=0, tp=0, fp=0, fn=0)
        )
        m["n"] += 1
        p = atlas.search(crop)
        score = p.score if p else 0
        prob = cal.probability(score) if p else 0.0
        correct = bool(p and p.area == area and dist(p.center, center) <= 4)
        losses.append((prob - int(correct)) ** 2)
        raw_losses.append((score - int(correct)) ** 2)
        observations = by_kind.setdefault(kind, [])
        accepted = bool(p and cal.accepts(score))
        observations.append(
            (
                accepted,
                correct,
                prob,
                score,
                (
                    dist(p.center, center),
                    abs((p.angle - angle + 180) % 360 - 180),
                    abs(p.scale - scale),
                )
                if accepted and area == p.area
                else None,
            )
        )
        if accepted:
            if correct:
                m["correct"] += 1
                errors.append(dist(p.center, center))
                angles.append(abs(p.angle - angle))
                scales.append(abs(p.scale - scale))
            else:
                m["wrong"] += 1
        else:
            m["rejected"] += 1
        remaining = truth.copy()
        for hit in detect(crop, symbol()):
            nearest = min(remaining, key=lambda x: dist(x, hit.center), default=None)
            if nearest and dist(nearest, hit.center) <= 4:
                remaining.remove(nearest)
                m["tp"] += 1
            else:
                m["fp"] += 1
        m["fn"] += len(remaining)
    total = {k: sum(m[k] for m in cases.values()) for k in next(iter(cases.values()))}
    for kind, m in [*cases.items(), ("all", total)]:
        entries = (
            by_kind[kind]
            if kind != "all"
            else [row for group in by_kind.values() for row in group]
        )
        accepted = m["correct"] + m["wrong"]
        geometry = [row[-1] for row in entries if row[-1] is not None]
        m.update(
            coverage=accepted / m["n"],
            selective_risk=m["wrong"] / accepted if accepted else None,
            calibrated_brier=float(
                np.mean([(p - ok) ** 2 for _, ok, p, _, _ in entries])
            ),
            raw_brier=float(
                np.mean([(score - ok) ** 2 for _, ok, _, score, _ in entries])
            ),
            p95_px_deg_scale=np.percentile(geometry, 95, axis=0).tolist()
            if geometry
            else None,
            miss_rate=m["fn"] / (m["fn"] + m["tp"]) if m["fn"] + m["tp"] else None,
        )
    return dict(
        calibration_seed=calibration_seed,
        partial_samples=extra,
        similar_floors=dict(n=len(similar), accepted=similar_accepts),
        holdout_seed=holdout_seed,
        calibration=asdict(cal),
        cases=cases,
        total=total,
        raw_brier=float(np.mean(raw_losses)),
        brier=float(np.mean(losses)),
        p95_px=float(np.percentile(errors, 95)) if errors else None,
        p95_deg=float(np.percentile(angles, 95)) if angles else None,
        p95_scale=float(np.percentile(scales, 95)) if scales else None,
    )


if __name__ == "__main__":
    cv2.setNumThreads(1)
    print(json.dumps(evaluate(), indent=2))
