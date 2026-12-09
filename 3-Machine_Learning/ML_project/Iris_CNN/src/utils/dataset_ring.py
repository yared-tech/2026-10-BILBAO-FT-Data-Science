from __future__ import annotations

import hashlib
import os
import random
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Dict, Optional, Tuple

import cv2
import numpy as np
import pandas as pd
import torch
from torch.utils.data import DataLoader, Dataset

from utils.iris_norm import IrisRingNormalizer


def _seed_worker(worker_id: int) -> None:
    worker_seed = torch.initial_seed() % (2 ** 32)
    np.random.seed(worker_seed)
    random.seed(worker_seed)


class IrisPolarDataset(Dataset):
    """
    Dataset biométrico polar sobre CASIA-Iris-Thousand con aislamiento estricto de tejido
    válido del iris (sin piel, párpados ni bordes) y máscara binaria asociada (polar_mask).
    Aplica desplazamiento angular circular (np.roll en eje horizontal theta) en entrenamiento
    de forma reproducible cuando se fija semilla global.
    """

    def __init__(
        self,
        df_split: pd.DataFrame,
        data_dir: Path,
        label2idx: Dict[str, int],
        polar_size: Tuple[int, int] = (128, 512),
        is_train: bool = False,
        cache_dir: Optional[Path] = None,
        normalizer: Optional[IrisRingNormalizer] = None,
        max_roll_frac: float = 0.08,
        seed: int = 42,
    ) -> None:
        self.df = df_split.reset_index(drop=True)
        self.data_dir = Path(data_dir)
        self.label2idx = label2idx
        self.polar_h, self.polar_w = int(polar_size[0]), int(polar_size[1])
        self.is_train = bool(is_train)
        self.cache_dir = Path(cache_dir) if cache_dir is not None else None
        self.normalizer = (
            normalizer
            if normalizer is not None
            else IrisRingNormalizer(polar_size=(self.polar_h, self.polar_w))
        )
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
        key = hashlib.md5(f"polar_clean_v2_{rel_path}_{self.polar_h}x{self.polar_w}".encode("utf-8")).hexdigest()
        return self.cache_dir / f"{key}.npz"

    def _load_polar_and_mask(self, rel_path: str) -> Tuple[np.ndarray, np.ndarray]:
        cpath = self._cache_path(rel_path)
        if cpath is not None and cpath.exists():
            with np.load(cpath) as data:
                strip_u8 = data["strip"]
                mask_u8 = data["mask"]
            strip = strip_u8.astype(np.float32) / 255.0
            mask = (mask_u8 > 127).astype(np.float32)
            strip *= mask
            return strip, mask

        img_path = self.data_dir / rel_path
        gray = cv2.imread(str(img_path), cv2.IMREAD_GRAYSCALE)
        if gray is None:
            raise FileNotFoundError(f"No se pudo leer la imagen: {img_path}")

        res = self.normalizer.process_image(gray)
        strip = res.polar_strip.astype(np.float32)
        mask = (res.polar_mask > 0.5).astype(np.float32)

        if strip.shape != (self.polar_h, self.polar_w):
            strip = cv2.resize(strip, (self.polar_w, self.polar_h), interpolation=cv2.INTER_AREA)
            mask = (
                cv2.resize(mask, (self.polar_w, self.polar_h), interpolation=cv2.INTER_NEAREST) > 0.5
            ).astype(np.float32)

        strip *= mask

        if cpath is not None:
            strip_u8 = np.clip(np.round(strip * 255.0), 0, 255).astype(np.uint8)
            mask_u8 = (mask > 0.5).astype(np.uint8) * 255
            np.savez_compressed(cpath, strip=strip_u8, mask=mask_u8)

        return strip, mask

    def _augment_polar(
        self, strip: np.ndarray, mask: np.ndarray, idx: int
    ) -> Tuple[np.ndarray, np.ndarray]:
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
            gain = float(rng.uniform(0.88, 1.12))
            bias = float(rng.uniform(-0.04, 0.04))
            out_s[active] = np.clip(out_s[active] * gain + bias, 0.0, 1.0)

            if rng.random() < 0.40:
                rh = int(rng.integers(8, max(10, self.polar_h // 6)))
                rw = int(rng.integers(16, max(18, self.polar_w // 8)))
                y0 = int(rng.integers(0, max(1, self.polar_h - rh)))
                x0 = int(rng.integers(0, max(1, self.polar_w - rw)))
                cand_m = out_m.copy()
                cand_m[y0 : y0 + rh, x0 : x0 + rw] = 0.0
                if cand_m.mean() >= 0.25:
                    out_m = cand_m
                    out_s[y0 : y0 + rh, x0 : x0 + rw] = 0.0

        out_s *= (out_m > 0.5).astype(np.float32)
        return np.clip(out_s, 0.0, 1.0).astype(np.float32), (out_m > 0.5).astype(np.float32)

    def __getitem__(self, idx: int) -> Tuple[torch.Tensor, torch.Tensor, int]:
        row = self.df.iloc[idx]
        strip, mask = self._load_polar_and_mask(row["ruta_relativa"])
        if self.is_train:
            strip, mask = self._augment_polar(strip, mask, idx=int(idx))
        img_tensor = torch.from_numpy(strip).unsqueeze(0)
        mask_tensor = torch.from_numpy(mask).unsqueeze(0)
        target = int(self.label2idx[row["clase_iris"]])
        return img_tensor, mask_tensor, target


IrisRingDataset = IrisPolarDataset


def create_polar_dataloaders(
    splits_csv: Path,
    data_dir: Path,
    polar_size: Tuple[int, int] = (128, 512),
    batch_size: int = 64,
    num_workers: int = 2,
    cache_dir: Optional[Path] = Path("/content/cache_polar_clean"),
    precompute_cache: bool = True,
    seed: int = 42,
) -> Tuple[Dict[str, DataLoader], Dict[str, int], Dict[int, str]]:
    df = pd.read_csv(splits_csv)
    classes = sorted(df["clase_iris"].unique())
    label2idx = {c: int(i) for i, c in enumerate(classes)}
    idx2label = {int(i): c for c, i in label2idx.items()}

    normalizer = IrisRingNormalizer(polar_size=polar_size)

    datasets = {
        "train": IrisPolarDataset(
            df[df["split"] == "train"],
            data_dir=data_dir,
            label2idx=label2idx,
            polar_size=polar_size,
            is_train=True,
            cache_dir=cache_dir,
            normalizer=normalizer,
            seed=seed,
        ),
        "val": IrisPolarDataset(
            df[df["split"] == "val"],
            data_dir=data_dir,
            label2idx=label2idx,
            polar_size=polar_size,
            is_train=False,
            cache_dir=cache_dir,
            normalizer=normalizer,
            seed=seed,
        ),
        "test": IrisPolarDataset(
            df[df["split"] == "test"],
            data_dir=data_dir,
            label2idx=label2idx,
            polar_size=polar_size,
            is_train=False,
            cache_dir=cache_dir,
            normalizer=normalizer,
            seed=seed,
        ),
    }

    if precompute_cache and cache_dir is not None:
        cache_dir.mkdir(parents=True, exist_ok=True)
        pending_items = []
        already_cached = 0
        for split_name in ("train", "val", "test"):
            ds = datasets[split_name]
            for _, r in ds.df.iterrows():
                rel_p = r["ruta_relativa"]
                cpath = ds._cache_path(rel_p)
                if cpath is not None and cpath.exists():
                    already_cached += 1
                else:
                    pending_items.append((ds, rel_p))

        total_imgs = len(df)
        done_imgs = already_cached
        if pending_items:
            max_workers = min(8, max(2, (os.cpu_count() or 4)))
            with ThreadPoolExecutor(max_workers=max_workers) as pool:
                futures = [pool.submit(ds_item._load_polar_and_mask, rel_p) for ds_item, rel_p in pending_items]
                for fut in as_completed(futures):
                    fut.result()
                    done_imgs += 1
                    if done_imgs % 2500 == 0 or done_imgs == total_imgs:
                        print(
                            f"Preprocesando/verificando caché polar limpia: {done_imgs}/{total_imgs} ({done_imgs/total_imgs*100:.1f}%)",
                            flush=True,
                        )
        else:
            print(f"Preprocesando/verificando caché polar limpia: {total_imgs}/{total_imgs} (100.0%)", flush=True)

    g_train = torch.Generator()
    g_train.manual_seed(int(seed))

    pin_mem = torch.cuda.is_available()
    loaders = {
        "train": DataLoader(
            datasets["train"],
            batch_size=batch_size,
            shuffle=True,
            num_workers=num_workers,
            pin_memory=pin_mem,
            drop_last=False,
            worker_init_fn=_seed_worker,
            generator=g_train,
        ),
        "val": DataLoader(
            datasets["val"],
            batch_size=batch_size,
            shuffle=False,
            num_workers=num_workers,
            pin_memory=pin_mem,
            drop_last=False,
            worker_init_fn=_seed_worker,
        ),
        "test": DataLoader(
            datasets["test"],
            batch_size=batch_size,
            shuffle=False,
            num_workers=num_workers,
            pin_memory=pin_mem,
            drop_last=False,
            worker_init_fn=_seed_worker,
        ),
    }
    return loaders, label2idx, idx2label


create_ring_dataloaders = create_polar_dataloaders