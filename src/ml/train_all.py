"""One-command training entrypoint: python -m src.ml.train_all [--force-data]"""

from __future__ import annotations

import json
import sys

from .training import run_all


def main() -> None:
    force = "--force-data" in sys.argv
    m = run_all(force_data=force)
    print(
        json.dumps(
            {
                "stall_models": {
                    k: {
                        "auc": v["roc_auc"],
                        "pr_auc": v["pr_auc"],
                        "brier": v.get("brier"),
                    }
                    for k, v in m["stall_model"]["models"].items()
                },
                "stall_temporal": {
                    k: m["stall_model"]["temporal_holdout"][k]
                    for k in ["roc_auc", "pr_auc", "brier"]
                },
                "funding": {
                    "logreg_auc": m["funding_model"]["logistic_baseline"]["roc_auc"],
                    "lgbm_auc": m["funding_model"]["lgbm_only"]["roc_auc"],
                    "ensemble_auc": m["funding_model"]["hybrid_ensemble_main"]["roc_auc"],
                    "ensemble_pr_auc": m["funding_model"]["hybrid_ensemble_main"]["pr_auc"],
                    "policy": m["funding_model"]["policy_simulation"],
                    "mc_1000": m["funding_model"]["monte_carlo_1000_campaigns_month"],
                },
                "donor": {
                    "logreg_auc": m["donor_model"]["logistic_baseline"]["roc_auc"],
                    "lgbm_auc": m["donor_model"]["lgbm_only"]["roc_auc"],
                  "ensemble_auc": m["donor_model"]["hybrid_ensemble_main"]["roc_auc"],
                    "ensemble_pr_auc": m["donor_model"]["hybrid_ensemble_main"]["pr_auc"],
                    "ranking": m["donor_model"]["ranking"],
                    "amount": m["donor_model"]["amount_model"],
                },
                "fraud": {
                    "iforest": m["fraud_model"]["isolation_forest_unsupervised"][
                        "pr_auc"
                    ],
                    "logreg": m["fraud_model"]["logistic_baseline"]["pr_auc"],
                    "lgbm": m["fraud_model"]["lgbm_only"]["pr_auc"],
                    "hybrid": m["fraud_model"]["hybrid_main_0.9_ensemble_0.1_iforest"]["pr_auc"],
                    "operating": m["fraud_model"]["precision_at_block_ge_0.75"],
                    "thresholds": m["fraud_model"]["production_thresholds"],
                },
                "seconds": m["total_train_seconds"],
            },
            indent=2,
            default=str,
        )
    )


if __name__ == "__main__":
    main()
