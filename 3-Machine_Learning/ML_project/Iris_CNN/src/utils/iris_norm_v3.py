from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple

import cv2
import numpy as np
import torch

from utils.iris_seg_unet import IrisUNet, generate_daugman_pseudomask


@dataclass
class IrisPolarUNetResult:
    pupil_xyr: Tuple[float, float, float]
    iris_xyr: Tuple[float, float, float]
    polar_strip: np.ndarray
    polar_mask: np.ndarray
    polar_coverage_pct: float
    used_unet: bool


class IrisUNetNormalizer:
    def __init__(
        self,
        unet_model: Optional[IrisUNet] = None,
        device: Optional[torch.device] = None,
        seg_hw: Tuple[int, int] = (240, 320),
        polar_size: Tuple[int, int] = (128, 512),
        clahe_clip: float = 1.6,
        clahe_grid: Tuple[int, int] = (8, 16),
        pupil_radial_margin: float = 1.05,
        limbus_radial_margin: float = 0.95,
    ) -> None:
        self.unet = unet_model
        self.device = device if device is not None else torch.device("cuda" if torch.cuda.is_available() else "cpu")
        if self.unet is not None:
            self.unet.to(self.device).eval()
        self.seg_h, self.seg_w = int(seg_hw[0]), int(seg_hw[1])
        self.polar_h, self.polar_w = int(polar_size[0]), int(polar_size[1])
        self.clahe = cv2.createCLAHE(clipLimit=clahe_clip, tileGridSize=clahe_grid)
        self.pupil_radial_margin = float(pupil_radial_margin)
        self.limbus_radial_margin = float(limbus_radial_margin)

    @staticmethod
    def _fit_circle_from_mask(mask_u8: np.ndarray, fallback_xyr: Tuple[float, float, float]) -> Tuple[float, float, float]:
        cnts, _ = cv2.findContours(mask_u8, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        if not cnts:
            return fallback_xyr
        cnt = max(cnts, key=cv2.contourArea)
        area = float(cv2.contourArea(cnt))
        if area < 80.0:
            return fallback_xyr
        (cx, cy), r_enc = cv2.minEnclosingCircle(cnt)
        r_eq = float(np.sqrt(area / np.pi))
        return float(cx), float(cy), 0.5 * (float(r_enc) + r_eq)

    @staticmethod
    def _fit_outer_limbus_from_union(union_u8: np.ndarray, px: float, py: float, pr: float, fallback_ir: float) -> Tuple[float, float, float]:
        cnts, _ = cv2.findContours(union_u8, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        if not cnts:
            return px, py, fallback_ir
        cnt = max(cnts, key=cv2.contourArea).reshape(-1, 2).astype(np.float32)
        dy = np.abs(cnt[:, 1] - py)
        lateral_pts = cnt[dy <= pr * 1.15]
        if len(lateral_pts) < 12:
            return px, py, fallback_ir
        ix = float(np.median(lateral_pts[:, 0]))
        iy = py
        dists = np.hypot(lateral_pts[:, 0] - ix, lateral_pts[:, 1] - iy)
        ir = float(np.percentile(dists, 75))
        if ir < pr * 1.50 or ir > pr * 4.20:
            return px, py, fallback_ir
        return ix, iy, ir

    def _predict_masks_unet(self, gray: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        h, w = gray.shape
        inp = cv2.resize(gray, (self.seg_w, self.seg_h), interpolation=cv2.INTER_AREA).astype(np.float32) / 255.0
        t_in = torch.from_numpy(inp).unsqueeze(0).unsqueeze(0).to(self.device)
        with torch.no_grad():
            probs = torch.sigmoid(self.unet(t_in))[0].cpu().numpy()
        p_prob = cv2.resize(probs[0], (w, h), interpolation=cv2.INTER_LINEAR)
        s_prob = cv2.resize(probs[1], (w, h), interpolation=cv2.INTER_LINEAR)
        pupil_u8 = (p_prob > 0.50).astype(np.uint8) * 255
        stroma_u8 = (s_prob > 0.45).astype(np.uint8) * 255
        return pupil_u8, stroma_u8

    def process_image(self, gray_img: np.ndarray) -> IrisPolarUNetResult:
        gray = cv2.cvtColor(gray_img, cv2.COLOR_BGR2GRAY) if gray_img.ndim == 3 else gray_img.copy()

        abs_glint = gray >= 210
        local_bg = cv2.GaussianBlur(gray.astype(np.float32), (25, 25), 6.0)
        rel_glint = (gray.astype(np.float32) - local_bg) >= 40.0
        glint_u8 = ((abs_glint | rel_glint).astype(np.uint8)) * 255
        if np.any(glint_u8):
            glint_u8 = cv2.dilate(glint_u8, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7)), iterations=1)
            clean_gray = cv2.inpaint(gray, glint_u8, inpaintRadius=5, flags=cv2.INPAINT_TELEA)
        else:
            clean_gray = gray

        h, w = clean_gray.shape
        fb = generate_daugman_pseudomask(clean_gray)

        if self.unet is not None:
            pupil_u8, stroma_u8 = self._predict_masks_unet(clean_gray)
            px, py, pr = self._fit_circle_from_mask(pupil_u8, fb.pupil_xyr)
            union_u8 = cv2.bitwise_or(pupil_u8, stroma_u8)
            ix, iy, ir = self._fit_outer_limbus_from_union(union_u8, px, py, pr, fb.iris_xyr[2])
            used_unet = True
        else:
            stroma_u8 = fb.stroma_mask * 255
            px, py, pr = fb.pupil_xyr
            ix, iy, ir = fb.iris_xyr
            used_unet = False

        theta = np.linspace(0.0, 2.0 * np.pi, self.polar_w, endpoint=False, dtype=np.float32)[None, :]
        r_inner = pr * self.pupil_radial_margin
        r_outer = ir * self.limbus_radial_margin
        if r_outer <= r_inner + 4.0:
            r_inner = pr * 1.02
            r_outer = max(r_inner + 6.0, ir * 0.98)

        r_norm = np.linspace(0.0, 1.0, self.polar_h, dtype=np.float32)[:, None]
        map_x = ((1.0 - r_norm) * (px + r_inner * np.cos(theta)) + r_norm * (ix + r_outer * np.cos(theta))).astype(np.float32)
        map_y = ((1.0 - r_norm) * (py + r_inner * np.sin(theta)) + r_norm * (iy + r_outer * np.sin(theta))).astype(np.float32)

        in_bounds = (map_x >= 0.0) & (map_x <= (w - 1)) & (map_y >= 0.0) & (map_y <= (h - 1))
        raw_strip = cv2.remap(clean_gray, map_x, map_y, interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        mask_strip = cv2.remap(stroma_u8, map_x, map_y, interpolation=cv2.INTER_NEAREST, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
        glint_strip = cv2.remap(glint_u8, map_x, map_y, interpolation=cv2.INTER_NEAREST, borderMode=cv2.BORDER_CONSTANT, borderValue=0)

        polar_valid = in_bounds & (mask_strip > 127) & ~((glint_strip > 0) & (raw_strip >= 180))

        clahe_in = raw_strip.copy()
        fill_v = int(round(float(np.median(raw_strip[polar_valid])))) if np.any(polar_valid) else 128
        clahe_in[~polar_valid] = fill_v
        eq = self.clahe.apply(clahe_in).astype(np.float32) / 255.0

        local_mean = cv2.GaussianBlur(eq, (0, 0), sigmaX=7.0, sigmaY=3.0)
        local_sq = cv2.GaussianBlur(eq * eq, (0, 0), sigmaX=7.0, sigmaY=3.0)
        local_std = np.sqrt(np.maximum(local_sq - local_mean * local_mean, 1e-4))
        norm_strip = np.clip(0.5 + 0.22 * ((eq - local_mean) / local_std), 0.0, 1.0).astype(np.float32)

        polar_mask = polar_valid.astype(np.float32)
        norm_strip *= polar_mask

        return IrisPolarUNetResult(
            pupil_xyr=(float(px), float(py), float(pr)),
            iris_xyr=(float(ix), float(iy), float(ir)),
            polar_strip=norm_strip,
            polar_mask=polar_mask,
            polar_coverage_pct=float(polar_mask.mean() * 100.0),
            used_unet=used_unet,
        )
