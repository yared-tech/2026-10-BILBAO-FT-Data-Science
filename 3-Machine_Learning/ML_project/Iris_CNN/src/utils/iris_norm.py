from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple

import cv2
import numpy as np


@dataclass
class IrisSegmentationResult:
    pupil_xyr: Tuple[float, float, float]
    iris_xyr: Tuple[float, float, float]
    ring_crop: np.ndarray          # (out_size, out_size) float32 en [0, 1] con anillo enmascarado
    ring_mask: np.ndarray          # (out_size, out_size) uint8 {0, 255} (255 = tejido válido)
    polar_strip: np.ndarray        # (polar_h, polar_w) float32 en [0, 1] (0.0 fuera de máscara válida)
    polar_mask: np.ndarray         # (polar_h, polar_w) float32 en {0.0, 1.0} (1.0 = tejido válido)
    used_fallback: bool
    ring_coverage_pct: float
    polar_coverage_pct: float


class IrisRingNormalizer:
    """
    Normalizador biométrico del iris para imágenes IR (CASIA-Iris-Thousand) orientado
    a desenrollado polar limpio (Daugman rubber-sheet) con exclusión estricta de párpados,
    pestañas, piel, reflejos especulares, halos de inpainting y bordes mediante máscara de tejido válido.
    """

    def __init__(
        self,
        out_size: int = 224,
        polar_size: Tuple[int, int] = (128, 512),
        margin_ratio: float = 1.06,
        clahe_clip: float = 1.8,
        clahe_grid: Tuple[int, int] = (8, 8),
        glint_thresh: int = 205,
        glint_rel_delta: float = 38.0,
        max_glint_area_frac: float = 0.08,
        min_valid_iris_frac: float = 0.35,
        pupil_radial_margin: float = 1.07,
        limbus_radial_margin: float = 0.94,
    ) -> None:
        self.out_size = int(out_size)
        self.polar_h, self.polar_w = int(polar_size[0]), int(polar_size[1])
        self.margin_ratio = float(margin_ratio)
        self.clahe = cv2.createCLAHE(clipLimit=clahe_clip, tileGridSize=clahe_grid)
        self.glint_thresh = int(glint_thresh)
        self.glint_rel_delta = float(glint_rel_delta)
        self.max_glint_area_frac = float(max_glint_area_frac)
        self.min_valid_iris_frac = float(min_valid_iris_frac)
        self.pupil_radial_margin = float(pupil_radial_margin)
        self.limbus_radial_margin = float(limbus_radial_margin)

        angles_deg = np.concatenate([
            np.linspace(-35.0, 35.0, 36),
            np.linspace(145.0, 215.0, 36),
        ])
        self._theta_rad = np.deg2rad(angles_deg).astype(np.float32)
        self._cos_t = np.cos(self._theta_rad)
        self._sin_t = np.sin(self._theta_rad)

    def _detect_specular_glints(self, gray: np.ndarray) -> np.ndarray:
        abs_glint = gray >= self.glint_thresh
        local_bg = cv2.GaussianBlur(gray.astype(np.float32), (25, 25), 6.0)
        rel_glint = (gray.astype(np.float32) - local_bg) >= self.glint_rel_delta
        glint_mask = (abs_glint | rel_glint).astype(np.uint8) * 255
        if np.any(glint_mask):
            k_dil = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
            glint_mask = cv2.dilate(glint_mask, k_dil, iterations=1)
        return glint_mask

    def _inpaint_specular_glints(self, gray: np.ndarray, glint_mask: np.ndarray) -> np.ndarray:
        if np.any(glint_mask) and (glint_mask > 0).mean() < self.max_glint_area_frac:
            return cv2.inpaint(gray, glint_mask, inpaintRadius=6, flags=cv2.INPAINT_TELEA)
        return gray

    def _detect_pupil(self, clean_gray: np.ndarray) -> Tuple[float, float, float, bool]:
        h, w = clean_gray.shape
        x0, x1 = int(w * 0.16), int(w * 0.84)
        y0, y1 = int(h * 0.16), int(h * 0.84)
        roi = clean_gray[y0:y1, x0:x1]
        blur = cv2.GaussianBlur(roi, (9, 9), 2.0)

        min_r = max(14.0, min(h, w) * 0.032)
        max_r = min(h, w) * 0.19
        min_area = np.pi * (min_r ** 2)
        max_area = np.pi * (max_r ** 2)

        best_score = -1.0
        best_pupil = None
        roi_cx, roi_cy = (x1 - x0) / 2.0, (y1 - y0) / 2.0
        max_dist = np.hypot(roi_cx, roi_cy) + 1e-6

        for pct in (4.5, 7.0, 10.0, 14.0):
            thresh_val = min(float(np.percentile(blur, pct)), 85.0)
            binary = (blur <= thresh_val).astype(np.uint8) * 255
            k_close = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
            k_open = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
            binary = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, k_close)
            binary = cv2.morphologyEx(binary, cv2.MORPH_OPEN, k_open)

            num_labels, labels, stats, centroids = cv2.connectedComponentsWithStats(binary)
            for lbl in range(1, num_labels):
                area = float(stats[lbl, cv2.CC_STAT_AREA])
                if area < min_area or area > max_area:
                    continue
                bw = float(stats[lbl, cv2.CC_STAT_WIDTH])
                bh = float(stats[lbl, cv2.CC_STAT_HEIGHT])
                aspect = min(bw, bh) / (max(bw, bh) + 1e-6)
                if aspect < 0.62:
                    continue

                comp_mask = labels == lbl
                comp_u8 = comp_mask.astype(np.uint8) * 255
                contours, _ = cv2.findContours(comp_u8, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
                if not contours:
                    continue
                cnt = max(contours, key=cv2.contourArea)
                perim = float(cv2.arcLength(cnt, True)) + 1e-6
                circularity = 4.0 * np.pi * area / (perim ** 2)
                if circularity < 0.52:
                    continue

                cx_roi, cy_roi = float(centroids[lbl][0]), float(centroids[lbl][1])
                center_prior = 1.0 - 0.45 * (np.hypot(cx_roi - roi_cx, cy_roi - roi_cy) / max_dist)
                mean_intensity = float(blur[comp_mask].mean())
                darkness_prior = max(0.1, (100.0 - mean_intensity) / 100.0)
                score = (circularity ** 1.5) * aspect * center_prior * darkness_prior

                if score > best_score:
                    (fcx, fcy), fr = cv2.minEnclosingCircle(cnt)
                    r_eq = np.sqrt(area / np.pi)
                    r_est = 0.5 * (float(fr) + float(r_eq))
                    best_score = score
                    best_pupil = (float(fcx) + x0, float(fcy) + y0, r_est)

        if best_pupil is not None:
            px, py, pr = best_pupil
            if min_r <= pr <= max_r:
                return px, py, pr, True

        return w * 0.5, h * 0.5, min(h, w) * 0.085, False

    def _detect_limbus(
        self, clean_gray: np.ndarray, px: float, py: float, pr: float
    ) -> Tuple[float, float, float, bool]:
        h, w = clean_gray.shape
        blur = cv2.GaussianBlur(clean_gray, (7, 7), 1.6).astype(np.float32)

        r_min = int(max(pr * 1.65, pr + 22.0))
        r_max = int(min(pr * 4.30, min(h, w) * 0.44))
        if r_max <= r_min + 6:
            return px, py, min(min(h, w) * 0.26, pr * 2.6), False

        radii = np.arange(r_min, r_max, 1.0, dtype=np.float32)
        best_grad = -1e9
        best_iris = None

        shifts = (-6.0, -3.0, 0.0, 3.0, 6.0)
        for dy in shifts:
            for dx in shifts:
                cx = px + dx
                cy = py + dy
                xs = cx + radii[:, None] * self._cos_t[None, :]
                ys = cy + radii[:, None] * self._sin_t[None, :]

                valid = (xs >= 2) & (xs < w - 2) & (ys >= 2) & (ys < h - 2)
                if valid.mean() < 0.75:
                    continue

                xi = np.clip(np.round(xs).astype(np.int32), 0, w - 1)
                yi = np.clip(np.round(ys).astype(np.int32), 0, h - 1)
                samples = blur[yi, xi]
                arc_means = samples.mean(axis=1)
                arc_smooth = cv2.GaussianBlur(arc_means[:, None], (1, 9), 1.8).ravel()
                radial_grad = np.diff(arc_smooth)
                idx_peak = int(np.argmax(radial_grad))
                peak_val = float(radial_grad[idx_peak])

                shift_penalty = 1.0 - 0.015 * np.hypot(dx, dy)
                score = peak_val * shift_penalty
                if score > best_grad:
                    best_grad = score
                    best_iris = (cx, cy, float(radii[idx_peak]))

        if best_iris is not None and best_grad > 0.35:
            ix, iy, ir = best_iris
            if ir > pr * 1.45:
                return ix, iy, ir, True

        return px, py, min(min(h, w) * 0.27, pr * 2.65), False

    def _build_valid_stroma_mask(
        self,
        img_u8: np.ndarray,
        base_ring: np.ndarray,
        glint_mask: np.ndarray,
        center_x: float,
        center_y: float,
        radius: float,
        pupil_x: float,
        pupil_y: float,
        pupil_r: float,
    ) -> np.ndarray:
        """
        Construye máscara booleana estricta del tejido iridiano sano excluyendo
        reflejos especulares, párpados/pestañas, bordes de oclusión y piel.
        """
        h, w = img_u8.shape
        valid = base_ring.copy()
        if not np.any(valid):
            return valid

        yy, xx = np.ogrid[:h, :w]

        if glint_mask is not None and glint_mask.shape == (h, w):
            glint_bad = (glint_mask > 0) & (img_u8 >= 175)
            valid = valid & (~glint_bad)

        lateral = base_ring & (np.abs(yy - center_y) <= radius * 0.35)
        if np.any(lateral):
            stroma_med = float(np.median(img_u8[lateral].astype(np.float32)))
        elif np.any(valid):
            stroma_med = float(np.median(img_u8[valid].astype(np.float32)))
        else:
            stroma_med = 80.0

        smooth = cv2.GaussianBlur(img_u8, (5, 5), 1.2).astype(np.float32)
        dark_thresh = min(42.0, stroma_med * 0.65)
        dark_mask = (smooth < dark_thresh) & valid

        grad_y = np.abs(cv2.Sobel(smooth, cv2.CV_32F, 0, 1, ksize=3))
        edge_thresh = max(12.0, float(np.percentile(grad_y[base_ring], 75)) if np.any(base_ring) else 16.0)
        lid_edge = (grad_y >= edge_thresh) & base_ring

        upper_zone = base_ring & (yy < center_y - 0.20 * radius)
        if np.any(upper_zone):
            upper_bad = dark_mask[upper_zone] | lid_edge[upper_zone]
            if float(upper_bad.mean()) > 0.18:
                upper_cut_y = min(center_y - 0.18 * radius, pupil_y - 1.06 * pupil_r)
                valid = valid & (~((yy <= upper_cut_y) & (yy < center_y)))

        lower_zone = base_ring & (yy > center_y + 0.25 * radius)
        if np.any(lower_zone):
            lower_bad = dark_mask[lower_zone] | lid_edge[lower_zone]
            if float(lower_bad.mean()) > 0.20:
                lower_cut_y = max(center_y + 0.28 * radius, pupil_y + 1.10 * pupil_r)
                valid = valid & (~((yy >= lower_cut_y) & (yy > center_y)))

        valid = valid & (~dark_mask)

        excluded = base_ring & (~valid)
        if np.any(excluded):
            excl_dil = cv2.dilate(
                excluded.astype(np.uint8) * 255,
                cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7)),
                iterations=1,
            ) > 0
            cand = valid & (~excl_dil)
            if cand.sum() >= int(base_ring.sum() * self.min_valid_iris_frac):
                valid = cand

        return valid

    def _unwrap_polar_clean(
        self,
        clean_gray: np.ndarray,
        glint_full: np.ndarray,
        px: float,
        py: float,
        pr: float,
        ix: float,
        iy: float,
        ir: float,
    ) -> Tuple[np.ndarray, np.ndarray]:
        """
        Desenrolla el anillo iridiano a coordenadas polares (polar_h, polar_w) y genera
        polar_mask en {0.0, 1.0}. Todo píxel de párpado, pestaña, piel, reflejo,
        halo de inpainting o borde queda exactamente en 0.0 tanto en polar_strip como en polar_mask.
        """
        h, w = clean_gray.shape
        theta = np.linspace(0.0, 2.0 * np.pi, self.polar_w, endpoint=False, dtype=np.float32)[None, :]
        r_inner = pr * self.pupil_radial_margin
        r_outer = ir * self.limbus_radial_margin
        if r_outer <= r_inner + 2.0:
            r_inner = pr * 1.02
            r_outer = max(r_inner + 4.0, ir * 0.98)

        r_norm = np.linspace(0.0, 1.0, self.polar_h, dtype=np.float32)[:, None]

        xp = px + r_inner * np.cos(theta)
        yp = py + r_inner * np.sin(theta)
        xi = ix + r_outer * np.cos(theta)
        yi = iy + r_outer * np.sin(theta)

        map_x = ((1.0 - r_norm) * xp + r_norm * xi).astype(np.float32)
        map_y = ((1.0 - r_norm) * yp + r_norm * yi).astype(np.float32)

        in_bounds = (map_x >= 0.0) & (map_x <= (w - 1)) & (map_y >= 0.0) & (map_y <= (h - 1))

        yy_full, xx_full = np.ogrid[:h, :w]
        dist_i_full = np.sqrt((xx_full - ix) ** 2 + (yy_full - iy) ** 2)
        dist_p_full = np.sqrt((xx_full - px) ** 2 + (yy_full - py) ** 2)
        base_ring_full = (dist_i_full <= r_outer * 1.02) & (dist_p_full >= r_inner * 0.98)

        valid_eye_mask = self._build_valid_stroma_mask(
            img_u8=clean_gray,
            base_ring=base_ring_full,
            glint_mask=glint_full,
            center_x=ix,
            center_y=iy,
            radius=ir,
            pupil_x=px,
            pupil_y=py,
            pupil_r=pr,
        ).astype(np.uint8) * 255

        raw_strip = cv2.remap(
            clean_gray, map_x, map_y, interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE
        )
        mask_strip_u8 = cv2.remap(
            valid_eye_mask, map_x, map_y, interpolation=cv2.INTER_NEAREST, borderMode=cv2.BORDER_CONSTANT, borderValue=0
        )
        glint_strip = cv2.remap(
            glint_full, map_x, map_y, interpolation=cv2.INTER_NEAREST, borderMode=cv2.BORDER_CONSTANT, borderValue=0
        )

        polar_valid = in_bounds & (mask_strip_u8 > 127)
        glint_artifact = (glint_strip > 0) & (raw_strip.astype(np.float32) >= 165.0)
        polar_valid &= ~glint_artifact

        smooth_strip = cv2.GaussianBlur(raw_strip, (5, 5), 1.0).astype(np.float32)
        if np.any(polar_valid):
            med_ref = float(np.median(smooth_strip[polar_valid]))
            mad_ref = float(np.median(np.abs(smooth_strip[polar_valid] - med_ref))) + 1e-6
            dark_cut = min(42.0, med_ref * 0.65)
            bright_skin_cut = min(200.0, med_ref + max(35.0, 3.2 * mad_ref))
            polar_valid &= (smooth_strip >= dark_cut) & (smooth_strip <= bright_skin_cut)
            polar_valid &= (raw_strip.astype(np.float32) <= min(210.0, med_ref + max(42.0, 4.0 * mad_ref)))

        if np.any(polar_valid):
            pv_u8 = cv2.morphologyEx(
                polar_valid.astype(np.uint8) * 255,
                cv2.MORPH_OPEN,
                cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)),
            )
            if (pv_u8 > 0).mean() >= 0.25:
                polar_valid = pv_u8 > 0

        clahe_input = raw_strip.copy()
        fill_val = int(round(float(np.median(raw_strip[polar_valid])))) if np.any(polar_valid) else 128
        clahe_input[~polar_valid] = fill_val
        strip_eq = self.clahe.apply(clahe_input).astype(np.float32)

        polar_strip = np.zeros((self.polar_h, self.polar_w), dtype=np.float32)
        polar_mask = polar_valid.astype(np.float32)

        if np.any(polar_valid):
            vals = strip_eq[polar_valid]
            p2, p98 = np.percentile(vals, [2.0, 98.0])
            norm_vals = np.clip((vals - p2) / (p98 - p2 + 1e-6), 0.0, 1.0)
            polar_strip[polar_valid] = norm_vals

        polar_strip[~polar_valid] = 0.0
        return polar_strip, polar_mask

    def process_image(self, gray_img: np.ndarray) -> IrisSegmentationResult:
        if gray_img.ndim == 3:
            gray_img = cv2.cvtColor(gray_img, cv2.COLOR_BGR2GRAY)
        if gray_img.dtype != np.uint8:
            g_min, g_max = float(gray_img.min()), float(gray_img.max())
            gray_u8 = ((gray_img - g_min) / (g_max - g_min + 1e-8) * 255.0).astype(np.uint8)
        else:
            gray_u8 = gray_img.copy()

        glint_full = self._detect_specular_glints(gray_u8)
        clean_gray = self._inpaint_specular_glints(gray_u8, glint_full)
        px, py, pr, ok_pupil = self._detect_pupil(clean_gray)
        ix, iy, ir, ok_iris = self._detect_limbus(clean_gray, px, py, pr)
        used_fallback = not (ok_pupil and ok_iris)

        h, w = clean_gray.shape
        half_box = max(int(round(ir * self.margin_ratio)), 32)

        cx_int, cy_int = int(round(ix)), int(round(iy))
        pad_l = max(0, half_box - cx_int)
        pad_t = max(0, half_box - cy_int)
        pad_r = max(0, (cx_int + half_box) - w)
        pad_b = max(0, (cy_int + half_box) - h)

        padded = cv2.copyMakeBorder(clean_gray, pad_t, pad_b, pad_l, pad_r, borderType=cv2.BORDER_REFLECT_101)
        glint_padded = cv2.copyMakeBorder(glint_full, pad_t, pad_b, pad_l, pad_r, borderType=cv2.BORDER_CONSTANT, value=0)

        cx_pad = cx_int + pad_l
        cy_pad = cy_int + pad_t
        crop = padded[cy_pad - half_box : cy_pad + half_box, cx_pad - half_box : cx_pad + half_box]
        glint_crop_raw = glint_padded[cy_pad - half_box : cy_pad + half_box, cx_pad - half_box : cx_pad + half_box]

        scale = self.out_size / float(crop.shape[0])
        interp_mode = cv2.INTER_AREA if scale < 1.0 else cv2.INTER_CUBIC
        crop_resized = cv2.resize(crop, (self.out_size, self.out_size), interpolation=interp_mode)
        glint_resized = cv2.resize(glint_crop_raw, (self.out_size, self.out_size), interpolation=cv2.INTER_NEAREST)

        ix_s = (ix - (cx_int - half_box)) * scale
        iy_s = (iy - (cy_int - half_box)) * scale
        ir_s = ir * scale
        px_s = (px - (cx_int - half_box)) * scale
        py_s = (py - (cy_int - half_box)) * scale
        pr_s = pr * scale

        yy, xx = np.ogrid[:self.out_size, :self.out_size]
        dist_iris = np.sqrt((xx - ix_s) ** 2 + (yy - iy_s) ** 2)
        dist_pupil = np.sqrt((xx - px_s) ** 2 + (yy - py_s) ** 2)

        base_ring = (dist_iris <= ir_s * self.limbus_radial_margin) & (
            dist_pupil >= pr_s * self.pupil_radial_margin
        )
        annulus = self._build_valid_stroma_mask(
            img_u8=crop_resized,
            base_ring=base_ring,
            glint_mask=glint_resized,
            center_x=ix_s,
            center_y=iy_s,
            radius=ir_s,
            pupil_x=px_s,
            pupil_y=py_s,
            pupil_r=pr_s,
        )

        ring_mask = (annulus.astype(np.uint8)) * 255
        crop_clahe = self.clahe.apply(crop_resized)
        ring_float = np.zeros((self.out_size, self.out_size), dtype=np.float32)
        if np.any(annulus):
            vals = crop_clahe[annulus].astype(np.float32)
            p2, p98 = np.percentile(vals, [2.0, 98.0])
            ring_float[annulus] = np.clip((vals - p2) / (p98 - p2 + 1e-6), 0.0, 1.0)

        polar_strip, polar_mask = self._unwrap_polar_clean(
            clean_gray=clean_gray,
            glint_full=glint_full,
            px=px,
            py=py,
            pr=pr,
            ix=ix,
            iy=iy,
            ir=ir,
        )

        ring_cov_pct = float(annulus.mean() * 100.0)
        polar_cov_pct = float(polar_mask.mean() * 100.0)

        return IrisSegmentationResult(
            pupil_xyr=(px, py, pr),
            iris_xyr=(ix, iy, ir),
            ring_crop=ring_float,
            ring_mask=ring_mask,
            polar_strip=polar_strip,
            polar_mask=polar_mask,
            used_fallback=used_fallback,
            ring_coverage_pct=ring_cov_pct,
            polar_coverage_pct=polar_cov_pct,
        )