from pathlib import Path

import pytest

from fincrime.data.elliptic import load_elliptic_dataset, write_receipt


def _write_fixture(root: Path, *, bad_label: str | None = None) -> Path:
    root.mkdir(parents=True)
    (root / "elliptic_txs_features.csv").write_text(
        "1,1," + ",".join(["0.1"] * 165) + "\n"
        "2,2," + ",".join(["0.2"] * 165) + "\n"
        "3,3," + ",".join(["0.3"] * 165) + "\n"
        "4,4," + ",".join(["0.4"] * 165) + "\n",
        encoding="utf-8",
    )
    label = bad_label or "unknown"
    (root / "elliptic_txs_classes.csv").write_text(
        f"txId,class\n1,1\n2,2\n3,{label}\n4,1\n", encoding="utf-8"
    )
    (root / "elliptic_txs_edgelist.csv").write_text(
        "txId1,txId2\n1,2\n2,3\n3,4\n", encoding="utf-8"
    )
    return root


def test_loader_excludes_future_derived_columns_and_unknown_labels(tmp_path: Path) -> None:
    dataset = load_elliptic_dataset(_write_fixture(tmp_path / "elliptic_bitcoin_dataset"))
    assert dataset.rows.height == 3
    assert dataset.labeled_rows.height == 3
    assert "f23" not in dataset.feature_columns
    assert "f94" not in dataset.feature_columns
    assert "f131" not in dataset.feature_columns
    assert "f166" not in dataset.feature_columns
    assert "f22" in dataset.feature_columns
    assert "f95" in dataset.feature_columns
    assert dataset.edges.height == 3


def test_temporal_split_is_disjoint(tmp_path: Path) -> None:
    dataset = load_elliptic_dataset(_write_fixture(tmp_path / "elliptic_bitcoin_dataset"))
    split = dataset.temporal_split(train_last_step=1, calibration_last_step=2)
    assert len(split.train) == len(split.calibration) == len(split.test) == 1
    assert set(split.train).isdisjoint(split.calibration)
    assert set(split.calibration).isdisjoint(split.test)


def test_include_future_features_is_explicit(tmp_path: Path) -> None:
    dataset = load_elliptic_dataset(
        _write_fixture(tmp_path / "elliptic_bitcoin_dataset"), include_future_features=True
    )
    assert len(dataset.feature_columns) == 166
    assert dataset.excluded_future_columns == ()


def test_invalid_label_fails_closed(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="Unknown Elliptic labels"):
        load_elliptic_dataset(_write_fixture(tmp_path / "elliptic_bitcoin_dataset", bad_label="2.5"))


def test_receipt_contains_checksums(tmp_path: Path) -> None:
    dataset = load_elliptic_dataset(_write_fixture(tmp_path / "elliptic_bitcoin_dataset"))
    receipt = tmp_path / "receipt.json"
    write_receipt(dataset, receipt)
    content = receipt.read_text(encoding="utf-8")
    assert "source_checksums" in content
    assert "elliptic_txs_features.csv" in content
