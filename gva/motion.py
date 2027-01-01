"""稀疏画面配准。图像位移不是角色世界坐标。"""

from dataclasses import dataclass

import cv2
import numpy as np


@dataclass
class Features:
    points: np.ndarray
    descriptors: np.ndarray | None


def extract(image: np.ndarray) -> Features:
    gray = cv2.cvtColor(cv2.resize(image, (640, 360)), cv2.COLOR_BGR2GRAY)
    # 边缘 HUD 容易形成固定匹配，仅取中间区域。
    points, desc = cv2.ORB_create(nfeatures=700).detectAndCompute(
        gray[28:-28, 48:-48], None
    )
    return Features(np.float32([p.pt for p in points]), desc)


def register(before: Features, after: Features) -> dict | None:
    if before.descriptors is None or after.descriptors is None:
        return None
    pairs = cv2.BFMatcher(cv2.NORM_HAMMING).knnMatch(
        before.descriptors, after.descriptors, k=2
    )
    matches = [
        m[0] for m in pairs if len(m) == 2 and m[0].distance < 0.72 * m[1].distance
    ]
    # 周期纹理可能产生少量自洽的伪匹配，同时限制可区分特征占比。
    if len(matches) < max(12, 0.2 * len(pairs)):
        return None
    src = before.points[[m.queryIdx for m in matches]]
    dst = after.points[[m.trainIdx for m in matches]]
    matrix, mask = cv2.estimateAffinePartial2D(
        src, dst, method=cv2.RANSAC, ransacReprojThreshold=3
    )
    if matrix is None or mask.sum() < 12 or mask.mean() < 0.55:
        return None
    support = src[mask.ravel() != 0]
    if min(np.ptp(support, axis=0)) < 60:
        return None
    center = np.array([272, 152])
    dx, dy = matrix[:, :2] @ center + matrix[:, 2] - center
    # 角度采用图像中逆时针为正。误差在归一化画布中计算，不外推世界坐标。
    residual = support @ matrix[:, :2].T + matrix[:, 2] - dst[mask.ravel() != 0]
    return dict(
        rotation_deg=float(np.degrees(np.arctan2(matrix[0, 1], matrix[0, 0]))),
        scale=float(np.hypot(matrix[0, 0], matrix[0, 1])),
        median_error_px=float(np.median(np.linalg.norm(residual, axis=1))),
        dx=float(dx),
        dy=float(dy),
        inliers=int(mask.sum()),
        ratio=float(mask.mean()),
    )
