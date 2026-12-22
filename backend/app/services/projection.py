from __future__ import annotations

from typing import Any

import numpy as np

from app.models import VectorPoint
from app.stores.postgres import PostgresStore


def _parse_vector(literal: str) -> np.ndarray[Any, np.dtype[np.float64]]:
    cleaned = literal.strip().lstrip("[").rstrip("]")
    if not cleaned:
        return np.zeros(1, dtype=float)
    return np.array([float(part) for part in cleaned.split(",")], dtype=float)


def project_embeddings(store: PostgresStore) -> list[VectorPoint]:
    rows = store.all_embeddings()
    if not rows:
        return []
    matrix = np.vstack([_parse_vector(str(row["embedding"])) for row in rows])
    centered = matrix - matrix.mean(axis=0, keepdims=True)
    # Deterministic 2D PCA via SVD.
    _u, _s, vt = np.linalg.svd(centered, full_matrices=False)
    components = vt[:2].T
    coords = centered @ components
    points: list[VectorPoint] = []
    for row, coord in zip(rows, coords, strict=True):
        preview = str(row["text"])
        points.append(
            VectorPoint(
                chunk_id=str(row["chunk_id"]),
                document_id=str(row["document_id"]),
                citation=str(row["citation"]),
                x=round(float(coord[0]), 6),
                y=round(float(coord[1]), 6) if coords.shape[1] > 1 else 0.0,
                preview=preview[:180],
            )
        )
    return points
