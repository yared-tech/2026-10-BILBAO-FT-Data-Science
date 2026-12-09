from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np
import pandas as pd
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.utils.data import DataLoader, Dataset


@dataclass
class PseudoMaskResult:
    pupil_xyr: Tuple[float, float, float]
    iris_xyr: Tuple[float, float, float]
    stroma_mask: np.ndarray
    pupil_mask: np.ndarray
    confidence: float


def generate_daugman_pseudomask(gray: np.ndarray) -> PseudoMaskResult:
    h, w = gray.shape
    abs_glint = gray >= 210
    local_bg = cv2.GaussianBlur(gray.astype(np.float32), (25, 25), 6.0)
    rel_glint = (gray.astype(np.float32) - local_bg) >= 40.0
    glint_u8 = ((abs_glint | rel_glint).astype(np.uint8)) * 255
    if np.any(glint_u8):
        glint_u8 = cv2.dilate(glint_u8, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7)), iterations=1)
        clean = cv2.inpaint(gray, glint_u8, inpaintRadius=5, flags=cv2.INPAINT_TELEA)
    else:
        clean = gray.copy()

    blur = cv2.GaussianBlur(clean, (7, 7), 1.5).astype(np.float32)

    x0, x1 = int(w * 0.18), int(w * 0.82)
    y0, y1 = int(h * 0.18), int(h * 0.82)
    roi = blur[y0:y1, x0:x1]

    min_pr = max(14.0, min(h, w) * 0.035)
    max_pr = min(h, w) * 0.18
    best_p_score = -1.0
    px, py, pr = w * 0.5, h * 0.5, min(h, w) * 0.085
    found_pupil = False

    for pct in (4.0, 6.5, 9.5, 13.0):
        th = min(float(np.percentile(roi, pct)), 82.0)
        bw_img = (roi <= th).astype(np.uint8) * 255
        bw_img = cv2.morphologyEx(bw_img, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))
        bw_img = cv2.morphologyEx(bw_img, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
        n_lbl, labels, stats, _ = cv2.connectedComponentsWithStats(bw_img)
        for lbl in range(1, n_lbl):
            area = float(stats[lbl, cv2.CC_STAT_AREA])
            if area < math.pi * (min_pr ** 2) or area > math.pi * (max_pr ** 2):
                continue
            bw_box = float(stats[lbl, cv2.CC_STAT_WIDTH])
            bh_box = float(stats[lbl, cv2.CC_STAT_HEIGHT])
            aspect = min(bw_box, bh_box) / (max(bw_box, bh_box) + 1e-6)
            if aspect < 0.68:
                continue
            comp = (labels == lbl).astype(np.uint8) * 255
            cnts, _ = cv2.findContours(comp, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
            if not cnts:
                continue
            cnt = max(cnts, key=cv2.contourArea)
            perim = float(cv2.arcLength(cnt, True)) + 1e-6
            circ = 4.0 * math.pi * area / (perim ** 2)
            if circ < 0.62:
                continue
            (fcx, fcy), fr = cv2.minEnclosingCircle(cnt)
            r_eq = math.sqrt(area / math.pi)
            r_cand = 0.5 * (float(fr) + float(r_eq))
            darkness = max(0.05, (95.0 - float(roi[labels == lbl].mean())) / 95.0)
            sc = (circ ** 2) * aspect * darkness
            if sc > best_p_score:
                best_p_score = sc
                px, py, pr = float(fcx) + x0, float(fcy) + y0, r_cand
                found_pupil = True

    angles_p = np.linspace(0.0, 2.0 * np.pi, 90, endpoint=False, dtype=np.float32)
    cos_p, sin_p = np.cos(angles_p), np.sin(angles_p)
    best_p_grad = -1e9
    best_p_ref = (px, py, pr)
    r_p_grid = np.arange(max(12.0, pr - 6.0), min(max_pr, pr + 7.0), 1.0, dtype=np.float32)
    if len(r_p_grid) >= 4:
        for dy in (-3.0, 0.0, 3.0):
            for dx in (-3.0, 0.0, 3.0):
                cx, cy = px + dx, py + dy
                xs = np.clip(np.round(cx + r_p_grid[:, None] * cos_p[None, :]).astype(np.int32), 0, w - 1)
                ys = np.clip(np.round(cy + r_p_grid[:, None] * sin_p[None, :]).astype(np.int32), 0, h - 1)
                arc_val = np.median(blur[ys, xs], axis=1)
                grad = np.diff(cv2.GaussianBlur(arc_val[:, None], (1, 5), 1.0).ravel())
                idx_pk = int(np.argmax(grad))
                if float(grad[idx_pk]) > best_p_grad:
                    best_p_grad = float(grad[idx_pk])
                    best_p_ref = (cx, cy, float(r_p_grid[idx_pk]))
    px, py, pr = best_p_ref

    ang_deg = np.concatenate([np.linspace(-32.0, 32.0, 40), np.linspace(148.0, 212.0, 40)])
    ang_rad = np.deg2rad(ang_deg).astype(np.float32)
    cos_l, sin_l = np.cos(ang_rad), np.sin(ang_rad)

    r_l_min = int(max(pr * 1.70, pr + 24.0))
    r_l_max = int(min(pr * 4.10, min(h, w) * 0.43))
    ix, iy, ir = px, py, min(min(h, w) * 0.27, pr * 2.65)
    found_limbus = False
    best_l_score = -1e9

    if r_l_max > r_l_min + 8:
        radii_l = np.arange(r_l_min, r_l_max, 1.0, dtype=np.float32)
        for dy in (-6.0, -3.0, 0.0, 3.0, 6.0):
            for dx in (-6.0, -3.0, 0.0, 3.0, 6.0):
                cx, cy = px + dx, py + dy
                xs = cx + radii_l[:, None] * cos_l[None, :]
                ys = cy + radii_l[:, None] * sin_l[None, :]
                valid = (xs >= 2) & (xs < w - 2) & (ys >= 2) & (ys < h - 2)
                if valid.mean() < 0.80:
                    continue
                xi = np.clip(np.round(xs).astype(np.int32), 0, w - 1)
                yi = np.clip(np.round(ys).astype(np.int32), 0, h - 1)
                arc_med = np.median(blur[yi, xi], axis=1)
                arc_sm = cv2.GaussianBlur(arc_med[:, None], (1, 9), 1.8).ravel()
                grad_l = np.diff(arc_sm)
                idx_pk = int(np.argmax(grad_l))
                pk_val = float(grad_l[idx_pk])
                sc = pk_val * (1.0 - 0.015 * math.hypot(dx, dy))
                if sc > best_l_score:
                    best_l_score = sc
                    ix, iy, ir = cx, cy, float(radii_l[idx_pk])
                    found_limbus = pk_val > 0.45

    yy, xx = np.ogrid[:h, :w]
    dist_p = np.sqrt((xx - px) ** 2 + (yy - py) ** 2)
    dist_i = np.sqrt((xx - ix) ** 2 + (yy - iy) ** 2)

    pupil_mask = (dist_p <= pr).astype(np.uint8)
    base_ring = (dist_i <= ir * 0.96) & (dist_p >= pr * 1.04)

    stroma = base_ring.copy()
    if np.any(stroma):
        lateral = base_ring & (np.abs(yy - iy) <= ir * 0.30)
        med_stroma = float(np.median(blur[lateral])) if np.any(lateral) else float(np.median(blur[stroma]))
        mad_stroma = float(np.median(np.abs(blur[lateral] - med_stroma))) + 1e-6 if np.any(lateral) else 15.0

        dark_lashes = blur < min(45.0, med_stroma - max(22.0, 2.6 * mad_stroma))
        bright_lid = blur > min(205.0, med_stroma + max(36.0, 3.2 * mad_stroma))
        glint_bad = (glint_u8 > 0) & (gray >= 180)

        grad_y = np.abs(cv2.Sobel(blur, cv2.CV_32F, 0, 1, ksize=3))
        edge_y = grad_y > max(14.0, float(np.percentile(grad_y[base_ring], 78)))
        bad_any = dark_lashes | bright_lid | edge_y

        y_top_ring = max(0, int(round(iy - ir)))
        y_mid = int(round(iy))
        upper_cut = y_top_ring
        for row_y in range(y_mid - int(ir * 0.18), y_top_ring - 1, -1):
            row_ring = base_ring[row_y, :]
            if row_ring.sum() >= 10 and float(bad_any[row_y, row_ring].mean()) > 0.32:
                upper_cut = row_y
                break

        y_bot_ring = min(h - 1, int(round(iy + ir)))
        lower_cut = y_bot_ring
        for row_y in range(y_mid + int(ir * 0.22), y_bot_ring + 1):
            row_ring = base_ring[row_y, :]
            if row_ring.sum() >= 10 and float(bad_any[row_y, row_ring].mean()) > 0.35:
                lower_cut = row_y
                break

        stroma = stroma & (yy > upper_cut) & (yy < lower_cut) & (~dark_lashes) & (~bright_lid) & (~glint_bad)
        stroma_u8 = cv2.morphologyEx(
            stroma.astype(np.uint8) * 255,
            cv2.MORPH_OPEN,
            cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)),
        )
        stroma_u8 = cv2.morphologyEx(
            stroma_u8,
            cv2.MORPH_CLOSE,
            cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)),
        )
        stroma = (stroma_u8 > 127) & base_ring

    cov_frac = float(stroma.sum()) / float(max(1, base_ring.sum()))
    ratio_r = ir / max(1.0, pr)
    conf = 0.0
    if found_pupil and found_limbus and (1.75 <= ratio_r <= 4.0) and (0.36 <= cov_frac <= 0.94):
        conf = min(1.0, 0.45 + 0.25 * min(1.0, best_p_score) + 0.30 * min(1.0, best_l_score / 2.5))

    return PseudoMaskResult(
        pupil_xyr=(float(px), float(py), float(pr)),
        iris_xyr=(float(ix), float(iy), float(ir)),
        stroma_mask=stroma.astype(np.uint8),
        pupil_mask=pupil_mask.astype(np.uint8),
        confidence=float(conf),
    )


class DoubleConv(nn.Module):
    def __init__(self, in_ch: int, out_ch: int):
        super().__init__()
        self.net = nn.Sequential(
            nn.Conv2d(in_ch, out_ch, kernel_size=3, padding=1, bias=False),
            nn.BatchNorm2d(out_ch),
            nn.SiLU(inplace=True),
            nn.Conv2d(out_ch, out_ch, kernel_size=3, padding=1, bias=False),
            nn.BatchNorm2d(out_ch),
            nn.SiLU(inplace=True),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(x)


class IrisUNet(nn.Module):
    def __init__(self, base_ch: int = 24):
        super().__init__()
        c1, c2, c3, c4 = base_ch, base_ch * 2, base_ch * 4, base_ch * 8
        self.enc1 = DoubleConv(1, c1)
        self.enc2 = DoubleConv(c1, c2)
        self.enc3 = DoubleConv(c2, c3)
        self.bottleneck = DoubleConv(c3, c4)

        self.up3 = nn.ConvTranspose2d(c4, c3, kernel_size=2, stride=2)
        self.dec3 = DoubleConv(c3 * 2, c3)
        self.up2 = nn.ConvTranspose2d(c3, c2, kernel_size=2, stride=2)
        self.dec2 = DoubleConv(c2 * 2, c2)
        self.up1 = nn.ConvTranspose2d(c2, c1, kernel_size=2, stride=2)
        self.dec1 = DoubleConv(c1 * 2, c1)
        self.out_conv = nn.Conv2d(c1, 2, kernel_size=1)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        e1 = self.enc1(x)
        e2 = self.enc2(F.max_pool2d(e1, 2))
        e3 = self.enc3(F.max_pool2d(e2, 2))
        b = self.bottleneck(F.max_pool2d(e3, 2))

        d3 = self.dec3(torch.cat([self.up3(b), e3], dim=1))
        d2 = self.dec2(torch.cat([self.up2(d3), e2], dim=1))
        d1 = self.dec1(torch.cat([self.up1(d2), e1], dim=1))
        return self.out_conv(d1)


class IrisSegPseudoDataset(Dataset):
    def __init__(self, items: List[Tuple[Path, np.ndarray, np.ndarray]], seg_hw: Tuple[int, int] = (240, 320), is_train: bool = True):
        self.items = items
        self.seg_h, self.seg_w = int(seg_hw[0]), int(seg_hw[1])
        self.is_train = bool(is_train)

    def __len__(self) -> int:
        return len(self.items)

    def __getitem__(self, idx: int) -> Tuple[torch.Tensor, torch.Tensor]:
        img_path, p_mask, s_mask = self.items[idx]
        gray = cv2.imread(str(img_path), cv2.IMREAD_GRAYSCALE)
        img_r = cv2.resize(gray, (self.seg_w, self.seg_h), interpolation=cv2.INTER_AREA).astype(np.float32) / 255.0
        pm_r = cv2.resize(p_mask, (self.seg_w, self.seg_h), interpolation=cv2.INTER_NEAREST).astype(np.float32)
        sm_r = cv2.resize(s_mask, (self.seg_w, self.seg_h), interpolation=cv2.INTER_NEAREST).astype(np.float32)

        if self.is_train:
            if np.random.rand() < 0.5:
                img_r = np.fliplr(img_r).copy()
                pm_r = np.fliplr(pm_r).copy()
                sm_r = np.fliplr(sm_r).copy()
            gain = float(np.random.uniform(0.88, 1.12))
            bias = float(np.random.uniform(-0.04, 0.04))
            img_r = np.clip(img_r * gain + bias, 0.0, 1.0)

        target = np.stack([pm_r, sm_r], axis=0)
        return torch.from_numpy(img_r).unsqueeze(0), torch.from_numpy(target)


def bce_dice_loss(logits: torch.Tensor, targets: torch.Tensor, eps: float = 1e-6) -> torch.Tensor:
    bce = F.binary_cross_entropy_with_logits(logits, targets)
    probs = torch.sigmoid(logits)
    inter = (probs * targets).sum(dim=(2, 3))
    union = probs.sum(dim=(2, 3)) + targets.sum(dim=(2, 3))
    dice = 1.0 - ((2.0 * inter + eps) / (union + eps)).mean()
    return 0.5 * bce + 0.5 * dice


def train_iris_unet_from_splits(
    splits_csv: Path,
    data_dir: Path,
    save_ckpt_path: Path,
    device: torch.device,
    max_train_candidates: int = 4500,
    min_confidence: float = 0.62,
    seg_hw: Tuple[int, int] = (240, 320),
    epochs: int = 8,
    batch_size: int = 32,
    lr: float = 1e-3,
    seed: int = 42,
) -> IrisUNet:
    import os
    import time
    from concurrent.futures import ThreadPoolExecutor, as_completed

    try:
        from IPython.display import display
        import ipywidgets as widgets
        has_widgets = True
    except Exception:
        has_widgets = False

    def _fmt_t(sec: float) -> str:
        m, s = divmod(int(sec), 60)
        h, m = divmod(m, 60)
        return f"{h:02d}:{m:02d}:{s:02d}" if h > 0 else f"{m:02d}:{s:02d}"

    torch.manual_seed(seed)
    np.random.seed(seed)

    df = pd.read_csv(splits_csv)
    df_train = df[df["split"] == "train"].sample(
        n=min(max_train_candidates, (df["split"] == "train").sum()), random_state=seed
    ).reset_index(drop=True)
    n_cand = len(df_train)

    print(f"[Fase 1/2] Generando pseudo-máscaras Daugman sobre {n_cand} candidatas de train...", flush=True)
    if has_widgets:
        bar_pm = widgets.IntProgress(value=0, min=0, max=n_cand, description="Pseudo-masks:", bar_style="info", layout=widgets.Layout(width="95%"))
        lbl_pm = widgets.HTML(value=f"<b>Pseudo-máscaras:</b> 0/{n_cand} (0.0%) | Válidas: 0 | ETA: --:--")
        display(widgets.VBox([lbl_pm, bar_pm]))

    def _proc_one(rel_p: str):
        p = Path(data_dir) / rel_p
        gray = cv2.imread(str(p), cv2.IMREAD_GRAYSCALE)
        if gray is None:
            return None
        pm = generate_daugman_pseudomask(gray)
        if pm.confidence >= min_confidence:
            return (p, pm.pupil_mask, pm.stroma_mask)
        return None

    curated: List[Tuple[Path, np.ndarray, np.ndarray]] = []
    t0_pm = time.time()
    n_workers = min(8, max(2, os.cpu_count() or 4))
    with ThreadPoolExecutor(max_workers=n_workers) as pool:
        futs = [pool.submit(_proc_one, r) for r in df_train["ruta_relativa"].tolist()]
        for done_i, fut in enumerate(as_completed(futs), start=1):
            res = fut.result()
            if res is not None:
                curated.append(res)
            if done_i % 50 == 0 or done_i == n_cand:
                el = time.time() - t0_pm
                eta = (el / done_i) * (n_cand - done_i)
                if has_widgets:
                    bar_pm.value = done_i
                    lbl_pm.value = (
                        f"<b>Pseudo-máscaras:</b> {done_i}/{n_cand} ({done_i/n_cand*100:.1f}%) | "
                        f"Válidas (conf>={min_confidence}): <b>{len(curated)}</b> | "
                        f"Transcurrido: {_fmt_t(el)} | ETA: <b>{_fmt_t(eta)}</b>"
                    )
            if done_i % 500 == 0 or done_i == n_cand:
                el = time.time() - t0_pm
                eta = (el / done_i) * (n_cand - done_i)
                print(
                    f"[Pseudo-masks] {done_i}/{n_cand} ({done_i/n_cand*100:.1f}%) | "
                    f"Válidas: {len(curated)} | Transcurrido: {_fmt_t(el)} | ETA: {_fmt_t(eta)}",
                    flush=True,
                )

    if has_widgets:
        bar_pm.bar_style = "success"

    if len(curated) < 200:
        raise RuntimeError(f"Solo se obtuvieron {len(curated)} pseudo-máscaras válidas; revisa min_confidence.")

    split_idx = int(len(curated) * 0.90)
    ds_tr = IrisSegPseudoDataset(curated[:split_idx], seg_hw=seg_hw, is_train=True)
    ds_va = IrisSegPseudoDataset(curated[split_idx:], seg_hw=seg_hw, is_train=False)

    dl_tr = DataLoader(ds_tr, batch_size=batch_size, shuffle=True, num_workers=2, pin_memory=True)
    dl_va = DataLoader(ds_va, batch_size=batch_size, shuffle=False, num_workers=2, pin_memory=True)

    print(f"\n[Fase 2/2] Entrenando IrisUNet ({epochs} épocas) con {len(ds_tr)} train / {len(ds_va)} val...", flush=True)
    tot_steps_u = epochs * (len(dl_tr) + len(dl_va))
    if has_widgets:
        bar_u = widgets.IntProgress(value=0, min=0, max=tot_steps_u, description="IrisUNet:", bar_style="info", layout=widgets.Layout(width="95%"))
        lbl_u = widgets.HTML(value=f"<b>Entrenando IrisUNet:</b> 0/{tot_steps_u} batches | ETA: --:--")
        display(widgets.VBox([lbl_u, bar_u]))

    model = IrisUNet(base_ch=24).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=epochs, eta_min=1e-5)

    best_val = 1e9
    step_u = 0
    t0_u = time.time()
    for ep in range(1, epochs + 1):
        ep_t0 = time.time()
        model.train()
        tr_l, tr_n = 0.0, 0
        for x, y in dl_tr:
            x, y = x.to(device, non_blocking=True), y.to(device, non_blocking=True)
            opt.zero_grad(set_to_none=True)
            loss = bce_dice_loss(model(x), y)
            loss.backward()
            opt.step()
            tr_l += loss.item() * x.size(0)
            tr_n += x.size(0)
            step_u += 1
            if has_widgets and (step_u % 5 == 0 or step_u == tot_steps_u):
                el = time.time() - t0_u
                eta = (el / step_u) * (tot_steps_u - step_u)
                bar_u.value = step_u
                lbl_u.value = f"<b>IrisUNet Ep {ep:02d}/{epochs:02d}</b> | {step_u}/{tot_steps_u} ({step_u/tot_steps_u*100:.1f}%) | Transcurrido: {_fmt_t(el)} | ETA: <b>{_fmt_t(eta)}</b>"
        sched.step()

        model.eval()
        va_l, va_n = 0.0, 0
        with torch.no_grad():
            for x, y in dl_va:
                x, y = x.to(device, non_blocking=True), y.to(device, non_blocking=True)
                loss = bce_dice_loss(model(x), y)
                va_l += loss.item() * x.size(0)
                va_n += x.size(0)
                step_u += 1
                if has_widgets and (step_u % 5 == 0 or step_u == tot_steps_u):
                    el = time.time() - t0_u
                    eta = (el / step_u) * (tot_steps_u - step_u)
                    bar_u.value = step_u
                    lbl_u.value = f"<b>IrisUNet Ep {ep:02d}/{epochs:02d}</b> | {step_u}/{tot_steps_u} ({step_u/tot_steps_u*100:.1f}%) | Transcurrido: {_fmt_t(el)} | ETA: <b>{_fmt_t(eta)}</b>"
        va_mean = va_l / max(1, va_n)
        is_b = va_mean < best_val
        if is_b:
            best_val = va_mean
            torch.save(model.state_dict(), save_ckpt_path)
        el_tot = time.time() - t0_u
        eta_tot = (el_tot / step_u) * (tot_steps_u - step_u)
        best_tag = " [MEJOR]" if is_b else ""
        print(
            f"[IrisUNet] Ep {ep:02d}/{epochs:02d} ({_fmt_t(time.time()-ep_t0)}) | "
            f"Train Loss: {tr_l/max(1,tr_n):.4f} | Val Loss: {va_mean:.4f}"
            f"{best_tag} | ETA restante: {_fmt_t(eta_tot)}",
            flush=True,
        )

    if has_widgets:
        bar_u.bar_style = "success"

    model.load_state_dict(torch.load(save_ckpt_path, map_location=device))
    model.eval()
    return model
