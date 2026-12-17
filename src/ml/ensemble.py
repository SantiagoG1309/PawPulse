"""Small reusable ensemble estimator for the hybrid linear + GBDT models."""

from __future__ import annotations

import numpy as np


class BlendModel:
    """Soft-voting ensemble of fitted probabilistic classifiers."""

    def __init__(
        self,
        models: list,
        weights: list[float] | None = None,
        names: list[str] | None = None,
    ):
        self.models = models
        self.weights = (
            list(weights) if weights is not None else [1.0 / len(models)] * len(models)
        )
        if abs(sum(self.weights) - 1.0) > 1e-6:
            raise ValueError("weights must sum to 1")
        self.names = names or [type(m).__name__ for m in models]

    def predict_proba(self, X):
        total = None
        for w, m in zip(self.weights, self.models):
            p = m.predict_proba(X)
            total = w * p if total is None else total + w * p
        return total

    def predict(self, X):
        p = self.predict_proba(X)[:, 1]
        return (p >= 0.5).astype(int)

    def get_params(self, deep: bool = True):
        return {"models": self.models, "weights": self.weights, "names": self.names}

    def __repr__(self) -> str:
        return f"BlendModel(names={self.names}, weights={self.weights}, n_models={len(self.models)})"
