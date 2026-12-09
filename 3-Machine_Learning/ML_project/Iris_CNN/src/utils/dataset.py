import random
from pathlib import Path
from typing import Dict, Optional, Tuple
import numpy as np
import pandas as pd
from PIL import Image
import torch
from torch.utils.data import Dataset, DataLoader
from torchvision import transforms


def _seed_worker(worker_id: int) -> None:
    worker_seed = torch.initial_seed() % (2 ** 32)
    np.random.seed(worker_seed)
    random.seed(worker_seed)


class IrisDataset(Dataset):
    """Dataset de PyTorch para imágenes de iris en escala de grises (1 canal)."""

    def __init__(
        self,
        df: pd.DataFrame,
        data_dir: Path,
        label_map: Dict[str, int],
        transform: Optional[transforms.Compose] = None,
    ) -> None:
        self.df = df.reset_index(drop=True)
        self.data_dir = Path(data_dir)
        self.label_map = label_map
        self.transform = transform

    def __len__(self) -> int:
        return len(self.df)

    def __getitem__(self, idx: int) -> Tuple[torch.Tensor, torch.Tensor]:
        row = self.df.iloc[idx]
        img_path = self.data_dir / row["ruta_relativa"]

        with Image.open(img_path) as img:
            image = img.convert("L")

        if self.transform is not None:
            image = self.transform(image)

        target = int(self.label_map[row["clase_iris"]])
        return image, torch.tensor(target, dtype=torch.long)


def build_label_maps(df_splits: pd.DataFrame) -> Tuple[Dict[str, int], Dict[int, str]]:
    """Genera el mapeo determinista entre clase_iris (2.000 clases) e índice entero [0..1999]."""
    clases_ordenadas = sorted(df_splits["clase_iris"].unique())
    label2idx = {clase: int(idx) for idx, clase in enumerate(clases_ordenadas)}
    idx2label = {int(idx): clase for clase, idx in label2idx.items()}
    return label2idx, idx2label


def get_iris_transforms(
    img_size: int = 224,
    mean: Tuple[float, ...] = (0.5,),
    std: Tuple[float, ...] = (0.5,),
) -> Tuple[transforms.Compose, transforms.Compose]:
    """Devuelve las transformaciones de entrenamiento y validación/prueba."""
    train_transform = transforms.Compose([
        transforms.Resize((img_size, img_size)),
        transforms.RandomRotation(degrees=8),
        transforms.RandomAffine(degrees=0, translate=(0.03, 0.03), scale=(0.95, 1.05)),
        transforms.ToTensor(),
        transforms.Normalize(mean=list(mean), std=list(std)),
    ])

    eval_transform = transforms.Compose([
        transforms.Resize((img_size, img_size)),
        transforms.ToTensor(),
        transforms.Normalize(mean=list(mean), std=list(std)),
    ])

    return train_transform, eval_transform


def create_dataloaders(
    splits_csv: Path = Path("/content/src/data/splits.csv"),
    data_dir: Path = Path("/content/dataset"),
    img_size: int = 224,
    batch_size: int = 64,
    num_workers: int = 2,
    seed: int = 42,
) -> Tuple[Dict[str, DataLoader], Dict[str, int], Dict[int, str]]:
    """Construye los DataLoaders de train, val y test a partir de src/data/splits.csv."""
    df_splits = pd.read_csv(splits_csv)
    label2idx, idx2label = build_label_maps(df_splits)
    train_tf, eval_tf = get_iris_transforms(img_size=img_size)

    datasets = {
        "train": IrisDataset(
            df_splits[df_splits["split"] == "train"], data_dir, label2idx, transform=train_tf
        ),
        "val": IrisDataset(
            df_splits[df_splits["split"] == "val"], data_dir, label2idx, transform=eval_tf
        ),
        "test": IrisDataset(
            df_splits[df_splits["split"] == "test"], data_dir, label2idx, transform=eval_tf
        ),
    }

    g_train = torch.Generator()
    g_train.manual_seed(int(seed))

    pin_memory = torch.cuda.is_available()
    loaders = {
        "train": DataLoader(
            datasets["train"],
            batch_size=batch_size,
            shuffle=True,
            num_workers=num_workers,
            pin_memory=pin_memory,
            worker_init_fn=_seed_worker,
            generator=g_train,
        ),
        "val": DataLoader(
            datasets["val"],
            batch_size=batch_size,
            shuffle=False,
            num_workers=num_workers,
            pin_memory=pin_memory,
            worker_init_fn=_seed_worker,
        ),
        "test": DataLoader(
            datasets["test"],
            batch_size=batch_size,
            shuffle=False,
            num_workers=num_workers,
            pin_memory=pin_memory,
            worker_init_fn=_seed_worker,
        ),
    }

    return loaders, label2idx, idx2label
