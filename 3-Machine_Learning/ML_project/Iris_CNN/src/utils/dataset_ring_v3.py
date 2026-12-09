from __future__ import annotations

import hashlib
import os
import random
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Dict, Optional, Tuple

import cv2
import numpy as np
import pandas as pd
import torch
from torch.utils.data import DataLoader, Dataset

from utils.iris_norm_v3 import IrisUNetNormalizer

try:
    from IPython.display import display
    import ipywidgets as widgets
    HAS_WIDGETS = True
except Exception:
    HAS_WIDGETS = False


def _fmt_c(sec: float) -> str:
    m, s = divmod(int(sec), 60)
    h, m = divmod(m, 60)
    return f"{h:02d}:{m:02d}:{s:02d}" if h > 0 else f"{m:02d}:{s:02d}"


def _seed_worker(worker_id: int) -> None:
    worker_seed = torch.initial_seed() % (2 ** 32)
    np.random.seed(worker_seed)
    random.seed(worker_seed)


class IrisPolarUNetDataset(Dataset):
    def __init__(
        self,
        df_split: pd.DataFrame,
        data_dir: Path,
        label2idx: Dict[str, int],
        normalizer: IrisUNetNormalizer,
        polar_size: Tuple[int, int] = (128, 512),
        is_train: bool = False,
        cache_dir: Optional[Path] = Path("/content/cache_polar_unet_128x512"),
        max_roll_frac: float = 0.08,
        seed: int = 42,
    ) -> None:
        self.df = df_split.reset_index(drop=True)
        self.data_dir = Path(data_dir)
        self.label2idx = label2idx
        self.normalizer = normalizer
        self.polar_h, self.polar_w = int(polar_size[0]), int(polar_size[1])
        self.is_train = bool(is_train)
        self.cache_dir = Path(cache_dir) if cache_dir is not None else None
        self.max_roll_frac = float(max_roll_frac)
        self.base_seed = int(seed)
        self._call_counts: Dict[int, int] = {}
        if self.cache_dir is not None:
            self.cache_dir.mkdir(parents=True, exist_ok=True)

    def __len__(self) -> int:
        return len(self.df)

    def _cache_path(self, rel_path: str) -> Optional[Path]:
        if self.cache_dir is None:
            return None
        key = hashlib.md5(f"polar_unet_v3_{rel_path}_{self.polar_h}x{self.polar_w}".encode("utf-8")).hexdigest()
        return self.cache_dir / f"{key}.npz"

    def _load_polar_and_mask(self, rel_path: str) -> Tuple[np.ndarray, np.ndarray]:
        cpath = self._cache_path(rel_path)
        if cpath is not None and cpath.exists():
            with np.load(cpath) as data:
                strip = data["strip"].astype(np.float32) / 255.0
                mask = (data["mask"] > 127).astype(np.float32)
            strip *= mask
            return strip, mask

        img_path = self.data_dir / rel_path
        gray = cv2.imread(str(img_path), cv2.IMREAD_GRAYSCALE)
        if gray is None:
            raise FileNotFoundError(f"No se pudo leer la imagen: {img_path}")

        res = self.normalizer.process_image(gray)
        strip = res.polar_strip.astype(np.float32)
        mask = (res.polar_mask > 0.5).astype(np.float32)
        strip *= mask

        if cpath is not None:
            np.savez_compressed(
                cpath,
                strip=np.clip(np.round(strip * 255.0), 0, 255).astype(np.uint8),
                mask=(mask > 0.5).astype(np.uint8) * 255,
            )
        return strip, mask

    def _augment_polar(self, strip: np.ndarray, mask: np.ndarray, idx: int) -> Tuple[np.ndarray, np.ndarray]:
        out_s = strip.copy()
        out_m = mask.copy()
        step = self._call_counts.get(idx, 0)
        self._call_counts[idx] = step + 1
        rng = np.random.default_rng([self.base_seed, int(idx), int(step)])

        max_shift = max(1, int(round(self.polar_w * self.max_roll_frac)))
        shift = int(rng.integers(-max_shift, max_shift + 1))
        if shift != 0:
            out_s = np.roll(out_s, shift=shift, axis=1)
            out_m = np.roll(out_m, shift=shift, axis=1)

        active = out_m > 0.5
        if np.any(active):
            gain = float(rng.uniform(0.90, 1.10))
            bias = float(rng.uniform(-0.03, 0.03))
            out_s[active] = np.clip(out_s[active] * gain + bias, 0.0, 1.0)

        out_s *= (out_m > 0.5).astype(np.float32)
        return out_s.astype(np.float32), (out_m > 0.5).astype(np.float32)

    def __getitem__(self, idx: int) -> Tuple[torch.Tensor, torch.Tensor, int]:
        row = self.df.iloc[idx]
        strip, mask = self._load_polar_and_mask(row["ruta_relativa"])
        if self.is_train:
            strip, mask = self._augment_polar(strip, mask, idx=int(idx))
        return torch.from_numpy(strip).unsqueeze(0), torch.from_numpy(mask).unsqueeze(0), int(self.label2idx[row["clase_iris"]])


def create_unet_polar_dataloaders(
    splits_csv: Path,
    data_dir: Path,
    normalizer: IrisUNetNormalizer,
    polar_size: Tuple[int, int] = (128, 512),
    batch_size: int = 64,
    num_workers: int = 2,
    cache_dir: Path = Path("/content/cache_polar_unet_128x512"),
    precompute_cache: bool = True,
    seed: int = 42,
) -> Tuple[Dict[str, DataLoader], Dict[str, int], Dict[int, str]]:
    df = pd.read_csv(splits_csv)
    classes = sorted(df["clase_iris"].unique())
    label2idx = {c: int(i) for i, c in enumerate(classes)}
    idx2label = {int(i): c for c, i in label2idx.items()}

    datasets = {
        sp: IrisPolarUNetDataset(
            df[df["split"] == sp],
            data_dir=data_dir,
            label2idx=label2idx,
            normalizer=normalizer,
            polar_size=polar_size,
            is_train=(sp == "train"),
            cache_dir=cache_dir,
            seed=seed,
        )
        for sp in ("train", "val", "test")
    }

    if precompute_cache and cache_dir is not None:
        cache_dir.mkdir(parents=True, exist_ok=True)
        pending = []
        done = 0
        for sp in ("train", "val", "test"):
            ds = datasets[sp]
            for _, r in ds.df.iterrows():
                cp = ds._cache_path(r["ruta_relativa"])
                if cp is not None and cp.exists():
                    done += 1
                else:
                    pending.append((ds, r["ruta_relativa"]))
        total = len(df)
        if pending:
            n_pend = len(pending)
            print(f"[Caché U-Net Polar] Precomputando {n_pend} imágenes pendientes (total={total})...", flush=True)
            if HAS_WIDGETS:
                bar_c = widgets.IntProgress(value=done, min=0, max=total, description="Caché U-Net:", bar_style="info", layout=widgets.Layout(width="95%"))
                lbl_c = widgets.HTML(value=f"<b>Caché U-Net polar:</b> {done}/{total} ({done/total*100:.1f}%) | ETA: --:--")
                display(widgets.VBox([lbl_c, bar_c]))

            t0_c = time.time()
            done_new = 0
            if normalizer.unet is not None and normalizer.device.type == "cuda":
                for ds_it, rp in pending:
                    ds_it._load_polar_and_mask(rp)
                    done += 1
                    done_new += 1
                    if done_new % 100 == 0 or done == total:
                        el = time.time() - t0_c
                        eta = (el / done_new) * (n_pend - done_new)
                        if HAS_WIDGETS:
                            bar_c.value = done
                            lbl_c.value = f"<b>Caché U-Net polar:</b> {done}/{total} ({done/total*100:.1f}%) | Transcurrido: {_fmt_c(el)} | ETA: <b>{_fmt_c(eta)}</b>"
                    if done_new % 1000 == 0 or done == total:
                        el = time.time() - t0_c
                        eta = (el / done_new) * (n_pend - done_new)
                        print(f"[Caché U-Net] {done}/{total} ({done/total*100:.1f}%) | Transcurrido: {_fmt_c(el)} | ETA: {_fmt_c(eta)}", flush=True)
            else:
                with ThreadPoolExecutor(max_workers=min(8, max(2, os.cpu_count() or 4))) as pool:
                    futs = [pool.submit(ds_it._load_polar_and_mask, rp) for ds_it, rp in pending]
                    for fut in as_completed(futs):
                        fut.result()
                        done += 1
                        done_new += 1
                        if done_new % 100 == 0 or done == total:
                            el = time.time() - t0_c
                            eta = (el / done_new) * (n_pend - done_new)
                            if HAS_WIDGETS:
                                bar_c.value = done
                                lbl_c.value = f"<b>Caché U-Net polar:</b> {done}/{total} ({done/total*100:.1f}%) | Transcurrido: {_fmt_c(el)} | ETA: <b>{_fmt_c(eta)}</b>"
                        if done_new % 1000 == 0 or done == total:
                            el = time.time() - t0_c
                            eta = (el / done_new) * (n_pend - done_new)
                            print(f"[Caché U-Net] {done}/{total} ({done/total*100:.1f}%) | Transcurrido: {_fmt_c(el)} | ETA: {_fmt_c(eta)}", flush=True)
            if HAS_WIDGETS:
                bar_c.bar_style = "success"
        else:
            print(f"Caché U-Net polar verificada: {total}/{total} (100.0%)", flush=True)

    g_train = torch.Generator()
    g_train.manual_seed(int(seed))
    pin_mem = torch.cuda.is_available()

    loaders = {
        "train": DataLoader(datasets["train"], batch_size=batch_size, shuffle=True, num_workers=num_workers, pin_memory=pin_mem, worker_init_fn=_seed_worker, generator=g_train),
        "val": DataLoader(datasets["val"], batch_size=batch_size, shuffle=False, num_workers=num_workers, pin_memory=pin_mem, worker_init_fn=_seed_worker),
        "test": DataLoader(datasets["test"], batch_size=batch_size, shuffle=False, num_workers=num_workers, pin_memory=pin_mem, worker_init_fn=_seed_worker),
    }
    return loaders, label2idx, idx2label
