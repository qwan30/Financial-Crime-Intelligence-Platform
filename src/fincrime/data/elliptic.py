from __future__ import annotations

import json
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

import numpy as np
import polars as pl

RAW_DIRECTORY = Path("elliptic_bitcoin_dataset")
FEATURES_FILE = "elliptic_txs_features.csv"
CLASSES_FILE = "elliptic_txs_classes.csv"
EDGES_FILE = "elliptic_txs_edgelist.csv"
LABEL_MAP: dict[str, int | None] = {"1": 1, "2": 0, "unknown": None}


@dataclass(frozen=True, slots=True)
class EllipticSplit:
    train: np.ndarray
    calibration: np.ndarray
    test: np.ndarray


@dataclass(frozen=True, slots=True)
class EllipticDataset:
    rows: pl.DataFrame
    edges: pl.DataFrame
    feature_columns: tuple[str, ...]
    excluded_future_columns: tuple[str, ...]
    source_checksums: tuple[tuple[str, str], ...]

    @property
    def labeled_rows(self) -> pl.DataFrame:
        return self.rows.filter(pl.col("label").is_not_null())

    def temporal_split(self, *, train_last_step: int = 30, calibration_last_step: int = 37) -> EllipticSplit:
        if not 1 <= train_last_step < calibration_last_step:
            raise ValueError("train_last_step must be positive and lower than calibration_last_step")
        steps = self.labeled_rows.get_column("time_step").to_numpy()
        train = np.flatnonzero(steps <= train_last_step)
        calibration = np.flatnonzero((steps > train_last_step) & (steps <= calibration_last_step))
        test = np.flatnonzero(steps > calibration_last_step)
        if not all(len(part) for part in (train, calibration, test)):
            raise ValueError("temporal split must contain train, calibration, and test rows")
        return EllipticSplit(train=train, calibration=calibration, test=test)

    def receipt(self) -> dict[str, object]:
        return {
            "dataset": "elliptic-bitcoin-v1",
            "row_count": self.rows.height,
            "labeled_row_count": self.labeled_rows.height,
            "edge_count": self.edges.height,
            "time_steps": sorted(self.rows.get_column("time_step").unique().to_list()),
            "feature_columns": list(self.feature_columns),
            "excluded_future_columns": list(self.excluded_future_columns),
            "source_checksums": dict(self.source_checksums),
        }


def _sha256(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _paths(root: Path) -> tuple[Path, Path, Path]:
    directory = root / RAW_DIRECTORY if (root / RAW_DIRECTORY).is_dir() else root
    return (
        directory / FEATURES_FILE,
        directory / CLASSES_FILE,
        directory / EDGES_FILE,
    )


def _validate_frame(frame: pl.DataFrame, *, expected_columns: int) -> None:
    if frame.width != expected_columns:
        raise ValueError(f"Elliptic feature file must have {expected_columns} columns, got {frame.width}")
    if frame.get_column("tx_id").n_unique() != frame.height:
        raise ValueError("Elliptic feature file contains duplicate tx_id values")
    if frame.null_count().sum_horizontal().item() != 0:
        raise ValueError("Elliptic feature file contains null values")
    numeric = frame.select(pl.exclude("tx_id")).to_numpy()
    if not np.isfinite(numeric).all():
        raise ValueError("Elliptic feature file contains non-finite values")


def load_elliptic_dataset(
    root: Path,
    *,
    labeled_only: bool = True,
    include_future_features: bool = False,
) -> EllipticDataset:
    feature_path, class_path, edge_path = _paths(root)
    for path in (feature_path, class_path, edge_path):
        if not path.is_file():
            raise FileNotFoundError(path)

    feature_columns = ["tx_id", *(f"f{index}" for index in range(1, 167))]
    features = pl.read_csv(
        feature_path,
        has_header=False,
        new_columns=feature_columns,
        schema_overrides={"tx_id": pl.String, **{name: pl.Float64 for name in feature_columns[1:]}},
    )
    _validate_frame(features, expected_columns=167)
    features = features.with_columns(pl.col("f1").cast(pl.Int64).alias("time_step"))
    min_step = int(features.select(pl.col("time_step").min()).item())
    max_step = int(features.select(pl.col("time_step").max()).item())
    if min_step < 1 or max_step > 49:
        raise ValueError("Elliptic time_step must be between 1 and 49")

    classes = pl.read_csv(class_path, schema_overrides={"txId": pl.String, "class": pl.String})
    if classes.columns != ["txId", "class"] or classes.get_column("txId").n_unique() != classes.height:
        raise ValueError("Elliptic classes file has an invalid schema or duplicate txId values")
    unknown_labels = set(classes.get_column("class").unique().to_list()) - set(LABEL_MAP)
    if unknown_labels:
        raise ValueError(f"Unknown Elliptic labels: {sorted(unknown_labels)}")
    classes = classes.rename({"txId": "tx_id"}).with_columns(
        pl.col("class").replace_strict(LABEL_MAP, return_dtype=pl.Int64).alias("label")
    )
    rows = features.join(classes.select("tx_id", "class", "label"), on="tx_id", how="left")
    if rows.get_column("class").null_count():
        raise ValueError("Elliptic feature and class identifiers do not match")
    if labeled_only:
        rows = rows.filter(pl.col("label").is_not_null())

    edges = pl.read_csv(edge_path, schema_overrides={"txId1": pl.String, "txId2": pl.String})
    if edges.columns != ["txId1", "txId2"]:
        raise ValueError("Elliptic edge file must contain txId1 and txId2 columns")
    known_ids = set(features.get_column("tx_id").to_list())
    if not set(edges.get_column("txId1").to_list()).issubset(known_ids) or not set(
        edges.get_column("txId2").to_list()
    ).issubset(known_ids):
        raise ValueError("Elliptic edge file references an unknown transaction")

    excluded = tuple(f"f{index}" for index in (*range(23, 95), *range(131, 167)))
    selected = tuple(
        column
        for column in feature_columns[1:]
        if include_future_features or column not in excluded
    )
    rows = rows.select("tx_id", "time_step", "class", "label", *selected)
    checksums = tuple((path.name, _sha256(path)) for path in (feature_path, class_path, edge_path))
    return EllipticDataset(
        rows=rows,
        edges=edges,
        feature_columns=selected,
        excluded_future_columns=() if include_future_features else excluded,
        source_checksums=checksums,
    )


def write_receipt(dataset: EllipticDataset, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(dataset.receipt(), indent=2, sort_keys=True) + "\n", encoding="utf-8")
