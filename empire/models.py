"""Lightweight hierarchical adaptive models with temporal evaluation, drift detection, and versioning."""

from __future__ import annotations

import json
import sqlite3
from collections import defaultdict
from datetime import UTC, datetime

from .learning import Scope

HIERARCHY_KEYS = (
    "product",
    "brand",
    "variant",
    "category",
    "platform",
    "condition",
    "price_band",
    "strategy",
)

DEFAULT_BASELINE_PARAMS = {
    "prior_strength": 5.0,
    "global_resale_mult": 1.0,
    "global_days_mult": 1.0,
    "global_prob_shift": 0.0,
    "adjustments": {k: {} for k in HIERARCHY_KEYS},
}


def _ensure_baseline(db: sqlite3.Connection) -> dict:
    row = db.execute(
        "SELECT * FROM model_versions WHERE status='active' ORDER BY created_at DESC LIMIT 1"
    ).fetchone()
    if row:
        return dict(row)
    now = datetime.now(UTC).isoformat()
    db.execute(
        """INSERT OR IGNORE INTO model_versions(
            version, created_at, status, parent_version, params_json, metrics_json,
            explanation, promoted_at, manual_override
        ) VALUES('v0-baseline', ?, 'active', NULL, ?, '{}', 'Modelo base sin ajustes adaptativos', ?, 0)""",
        (now, json.dumps(DEFAULT_BASELINE_PARAMS, sort_keys=True), now),
    )
    db.execute(
        "INSERT INTO model_audit(stamp, version, event, detail_json) VALUES(?, 'v0-baseline', 'init', '{}')",
        (now,),
    )
    db.commit()
    return dict(
        db.execute(
            "SELECT * FROM model_versions WHERE version='v0-baseline'"
        ).fetchone()
    )


def get_active_model(db: sqlite3.Connection) -> dict:
    row = _ensure_baseline(db)
    return {
        **row,
        "params": json.loads(row["params_json"]),
        "metrics": json.loads(row["metrics_json"]),
    }


def scoped_active(db, scope):
    if scope == "personal":
        return get_active_model(db)
    return {"version": "v0-baseline", "params": DEFAULT_BASELINE_PARAMS}


def fit_hierarchical_params(rows: list[dict], prior_strength: float = 5.0) -> dict:
    """Fit regularized hierarchical multipliers from closed personal outcomes. No GPU or NN."""
    if not rows:
        return dict(DEFAULT_BASELINE_PARAMS)

    resale_ratios = []
    days_ratios = []
    prob_diffs = []
    for r in rows:
        if r["predicted_resale"] and r["actual_resale_price"] is not None:
            ratio = r["actual_resale_price"] / max(1, r["predicted_resale"])
            resale_ratios.append(max(0.4, min(1.8, ratio)))
        if (
            r["predicted_days"] is not None
            and r["actual_days"] is not None
            and r["predicted_days"] > 0
        ):
            dr = max(1, r["actual_days"]) / max(1, r["predicted_days"])
            days_ratios.append(max(0.3, min(3.0, dr)))
        if r["predicted_prob_30"] is not None and r["actual_days"] is not None:
            sold_30 = 1.0 if r["actual_days"] <= 30 else 0.0
            prob_diffs.append(sold_30 - r["predicted_prob_30"])

    # Shrink global multipliers toward neutral (1.0 / 0.0) using prior_strength.
    g_resale = (
        (sum(resale_ratios) + prior_strength * 1.0)
        / (len(resale_ratios) + prior_strength)
        if resale_ratios
        else 1.0
    )
    g_days = (
        (sum(days_ratios) + prior_strength * 1.0) / (len(days_ratios) + prior_strength)
        if days_ratios
        else 1.0
    )
    g_prob = sum(prob_diffs) / (len(prob_diffs) + prior_strength) if prob_diffs else 0.0

    adjustments: dict[str, dict[str, dict]] = {}
    for key in HIERARCHY_KEYS:
        groups: dict[str, list[dict]] = defaultdict(list)
        for r in rows:
            val = (r.get(key) or "").strip().lower()
            if val:
                groups[val].append(r)
        key_adj: dict[str, dict] = {}
        for val, grp in groups.items():
            n = len(grp)
            r_list = [
                max(
                    0.4,
                    min(1.8, g["actual_resale_price"] / max(1, g["predicted_resale"])),
                )
                for g in grp
                if g["predicted_resale"] and g["actual_resale_price"] is not None
            ]
            d_list = [
                max(
                    0.3,
                    min(3.0, max(1, g["actual_days"]) / max(1, g["predicted_days"])),
                )
                for g in grp
                if g["predicted_days"]
                and g["actual_days"] is not None
                and g["predicted_days"] > 0
            ]
            # Empirical Bayes shrinkage toward global mean.
            r_mult = (
                (sum(r_list) + prior_strength * g_resale)
                / (len(r_list) + prior_strength)
                if r_list
                else g_resale
            )
            d_mult = (
                (sum(d_list) + prior_strength * g_days) / (len(d_list) + prior_strength)
                if d_list
                else g_days
            )
            key_adj[val] = {
                "n": n,
                "resale_mult": round(r_mult, 4),
                "days_mult": round(d_mult, 4),
            }
        adjustments[key] = key_adj

    return {
        "prior_strength": prior_strength,
        "global_resale_mult": round(g_resale, 4),
        "global_days_mult": round(g_days, 4),
        "global_prob_shift": round(max(-0.25, min(0.25, g_prob)), 4),
        "adjustments": adjustments,
    }


def apply_model(
    params: dict,
    features: dict,
    base_resale: int,
    base_days: int | None,
    base_prob: float | None,
) -> dict:
    """Apply hierarchical shrinkage calibration to a single prediction."""
    r_mult = params.get("global_resale_mult", 1.0)
    d_mult = params.get("global_days_mult", 1.0)
    p_shift = params.get("global_prob_shift", 0.0)
    adjustments = params.get("adjustments", {})

    # Weight matched hierarchy levels by sample count (n / (n + prior)).
    prior = float(params.get("prior_strength", 5.0))
    r_num, r_den = r_mult, 1.0
    d_num, d_den = d_mult, 1.0
    matched = []
    for key in HIERARCHY_KEYS:
        val = (features.get(key) or "").strip().lower()
        if not val:
            continue
        entry = adjustments.get(key, {}).get(val)
        if entry:
            w = entry["n"] / (entry["n"] + prior)
            r_num += w * entry["resale_mult"]
            r_den += w
            d_num += w * entry["days_mult"]
            d_den += w
            matched.append(f"{key}={val}(n={entry['n']})")

    final_r_mult = r_num / r_den
    final_d_mult = d_num / d_den
    adj_resale = max(1, round(base_resale * final_r_mult))
    adj_days = (
        max(1, round(base_days * final_d_mult)) if base_days is not None else None
    )
    adj_prob = (
        round(max(0.01, min(0.99, base_prob + p_shift)), 4)
        if base_prob is not None
        else None
    )
    return {
        "resale": adj_resale,
        "days": adj_days,
        "prob_30": adj_prob,
        "resale_mult": round(final_r_mult, 4),
        "days_mult": round(final_d_mult, 4),
        "matched_levels": matched,
    }


def evaluate_params(params: dict, eval_rows: list[dict]) -> dict:
    """Evaluate model parameters on a chronological holdout set."""
    if not eval_rows:
        return {"n": 0, "resale_mae": None, "days_mae": None, "brier_30": None}
    r_errs = []
    d_errs = []
    briers = []
    for r in eval_rows:
        pred = apply_model(
            params,
            r,
            r["predicted_resale"],
            r["predicted_days"],
            r["predicted_prob_30"],
        )
        if r["actual_resale_price"] is not None:
            r_errs.append(abs(pred["resale"] - r["actual_resale_price"]))
        if pred["days"] is not None and r["actual_days"] is not None:
            d_errs.append(abs(pred["days"] - r["actual_days"]))
        if pred["prob_30"] is not None and r["actual_days"] is not None:
            sold_30 = 1.0 if r["actual_days"] <= 30 else 0.0
            briers.append((pred["prob_30"] - sold_30) ** 2)
    return {
        "n": len(eval_rows),
        "resale_mae": round(sum(r_errs) / len(r_errs), 2) if r_errs else None,
        "days_mae": round(sum(d_errs) / len(d_errs), 2) if d_errs else None,
        "brier_30": round(sum(briers) / len(briers), 5) if briers else None,
    }


def detect_diagnostics(
    db: sqlite3.Connection, *, data_scope: Scope = "personal"
) -> dict:
    """Detect market drift, model degradation, and selection bias."""
    closed = [
        dict(r)
        for r in db.execute(
            """SELECT d.*, o.actual_resale_price, o.actual_days, o.net_profit, o.closed_at
               FROM decisions d
               JOIN outcomes o ON o.decision_id = d.decision_id
               WHERE d.data_scope = ? AND o.status = 'closed'
               ORDER BY COALESCE(o.closed_at, d.created_at) ASC""",
            (data_scope,),
        ).fetchall()
    ]
    drift = {"detected": False, "reason": "Muestra insuficiente", "n": len(closed)}
    degradation = {"detected": False, "reason": "Muestra insuficiente"}

    if len(closed) >= 8:
        mid = len(closed) // 2
        early, recent = closed[:mid], closed[mid:]
        early_ratios = [
            r["actual_resale_price"] / max(1, r["predicted_resale"])
            for r in early
            if r["actual_resale_price"] is not None and r["predicted_resale"]
        ]
        recent_ratios = [
            r["actual_resale_price"] / max(1, r["predicted_resale"])
            for r in recent
            if r["actual_resale_price"] is not None and r["predicted_resale"]
        ]
        if early_ratios and recent_ratios:
            early_mean = sum(early_ratios) / len(early_ratios)
            recent_mean = sum(recent_ratios) / len(recent_ratios)
            shift = round(recent_mean - early_mean, 4)
            is_drift = abs(shift) >= 0.12
            drift = {
                "detected": is_drift,
                "shift": shift,
                "early_ratio": round(early_mean, 4),
                "recent_ratio": round(recent_mean, 4),
                "n": len(closed),
                "reason": (
                    f"Cambio de relación precio real/previsto ({shift:+.2%})"
                    if is_drift
                    else "Sin deriva significativa"
                ),
            }
        active = scoped_active(db, data_scope)
        m_early = evaluate_params(active["params"], early)
        m_recent = evaluate_params(active["params"], recent)
        if m_early["resale_mae"] is not None and m_recent["resale_mae"] is not None:
            ratio = m_recent["resale_mae"] / max(1.0, m_early["resale_mae"])
            is_deg = ratio >= 1.35
            degradation = {
                "detected": is_deg,
                "early_mae": m_early["resale_mae"],
                "recent_mae": m_recent["resale_mae"],
                "ratio": round(ratio, 3),
                "reason": (
                    "El error absoluto medio reciente supera en >=35% al histórico"
                    if is_deg
                    else "Error dentro del rango esperado"
                ),
            }

    # Selection bias: compare bought vs discarded predicted scores.
    bought_scores = [
        r[0]
        for r in db.execute(
            "SELECT predicted_score FROM decisions WHERE data_scope=? AND action='bought'",
            (data_scope,),
        ).fetchall()
    ]
    discarded_scores = [
        r[0]
        for r in db.execute(
            "SELECT predicted_score FROM decisions WHERE data_scope=? AND action='discarded'",
            (data_scope,),
        ).fetchall()
    ]
    selection_bias = {
        "detected": False,
        "bought_n": len(bought_scores),
        "discarded_n": len(discarded_scores),
        "reason": "Muestra insuficiente para estimar sesgo de selección",
    }
    if len(bought_scores) >= 3 and len(discarded_scores) >= 3:
        b_avg = sum(bought_scores) / len(bought_scores)
        d_avg = sum(discarded_scores) / len(discarded_scores)
        gap = round(b_avg - d_avg, 2)
        selection_bias = {
            "detected": abs(gap) >= 15.0,
            "bought_avg_score": round(b_avg, 2),
            "discarded_avg_score": round(d_avg, 2),
            "score_gap": gap,
            "bought_n": len(bought_scores),
            "discarded_n": len(discarded_scores),
            "reason": (
                "Fuerte concentración en puntuaciones altas; las calibraciones están condicionadas a compras aceptadas"
                if abs(gap) >= 15.0
                else "Distribución de selección moderada"
            ),
        }

    return {
        "drift": drift,
        "degradation": degradation,
        "selection_bias": selection_bias,
    }


def train_and_evaluate(
    db: sqlite3.Connection,
    *,
    data_scope: Scope = "personal",
    min_train: int = 4,
    min_eval: int = 4,
    shadow: bool = False,
    auto_promote: bool = True,
) -> dict:
    """Chronologically train a candidate model and compare against the active model."""
    db.execute("BEGIN IMMEDIATE")
    active = get_active_model(db)
    if data_scope != "personal":
        active = {"version": "v0-baseline", "params": DEFAULT_BASELINE_PARAMS}
        shadow = True
    closed = [
        dict(r)
        for r in db.execute(
            """SELECT d.*, o.actual_resale_price, o.actual_days, o.net_profit, o.closed_at
               FROM decisions d
               JOIN outcomes o ON o.decision_id = d.decision_id
               WHERE d.data_scope = ? AND o.status = 'closed'
               ORDER BY COALESCE(o.closed_at, d.created_at) ASC""",
            (data_scope,),
        ).fetchall()
    ]
    total = len(closed)
    if total < min_train + min_eval:
        return {
            "promoted": False,
            "status": "insufficient_data",
            "active_version": active["version"],
            "n_closed": total,
            "required": min_train + min_eval,
            "explanation": f"Se requieren al menos {min_train + min_eval} ventas cerradas en ámbito '{data_scope}' (actual: {total}).",
        }

    split = min(total - min_eval, max(min_train, int(total * 0.6)))
    train_rows = closed[:split]
    eval_rows = closed[split:]

    # This optional import laboratory evaluates settlement order only.
    # A model is never deployed to the trading ledger.
    candidate_params = fit_hierarchical_params(train_rows)
    candidate_params["scope"] = data_scope
    candidate_params["last_train_close"] = train_rows[-1]["closed_at"]
    active_metrics = evaluate_params(active["params"], eval_rows)
    candidate_metrics = evaluate_params(candidate_params, eval_rows)

    cutoff = max(
        candidate_params["last_train_close"],
        active["params"].get("last_train_close", ""),
    )
    future = [r for r in eval_rows if r["created_at"] > cutoff]
    prospective = {
        "n": len(future),
        "cutoff": cutoff,
        "candidate": evaluate_params(candidate_params, future)
        if len(future) >= min_eval
        else None,
        "active": evaluate_params(active["params"], future)
        if len(future) >= min_eval
        else None,
    }
    improved = bool(
        active_metrics["resale_mae"] is not None
        and candidate_metrics["resale_mae"] is not None
        and (
            candidate_metrics["resale_mae"] < active_metrics["resale_mae"]
            or (
                candidate_metrics["resale_mae"] == active_metrics["resale_mae"]
                and active_metrics["brier_30"] is not None
                and candidate_metrics["brier_30"] is not None
                and candidate_metrics["brier_30"] < active_metrics["brier_30"]
            )
        )
    )

    count = db.execute("SELECT COUNT(*) FROM model_versions").fetchone()[0]
    version = f"v{count}-{datetime.now(UTC).strftime('%Y%m%d%H%M%S')}"
    now = datetime.now(UTC).isoformat()

    explanation = (
        f"Laboratorio por orden de cierre. Validación prospectiva separada ({len(future)} elegibles). Evaluación cronológica ({len(train_rows)} entrenamiento / {len(eval_rows)} validación). "
        f"MAE reventa candidato={candidate_metrics['resale_mae']} vs activo={active_metrics['resale_mae']}. "
        f"Factor global reventa={candidate_params['global_resale_mult']}."
    )

    if (
        eval_rows[0]["closed_at"] <= train_rows[-1]["closed_at"]
        or (active["params"].get("last_train_close") or "") >= eval_rows[0]["closed_at"]
    ):
        improved = False
    if shadow:
        status = "shadow"
        promoted = False
    elif auto_promote and improved:
        status = "active"
        promoted = True
    else:
        status = "candidate"
        promoted = False

    if promoted:
        db.execute("UPDATE model_versions SET status='archived' WHERE status='active'")
    db.execute(
        """INSERT INTO model_versions(
            version, created_at, status, parent_version, params_json, metrics_json,
            explanation, promoted_at, manual_override
        ) VALUES(?,?,?,?,?,?,?,?,0)""",
        (
            version,
            now,
            status,
            active["version"],
            json.dumps(candidate_params, sort_keys=True),
            json.dumps(
                {
                    "candidate": candidate_metrics,
                    "active": active_metrics,
                    "prospective": prospective,
                },
                sort_keys=True,
            ),
            explanation,
            now if promoted else None,
        ),
    )
    db.execute(
        "INSERT INTO model_audit(stamp, version, event, detail_json) VALUES(?,?,?,?)",
        (
            now,
            version,
            "promoted" if promoted else ("shadow_created" if shadow else "rejected"),
            json.dumps(
                {
                    "improved": improved,
                    "candidate_metrics": candidate_metrics,
                    "active_metrics": active_metrics,
                },
                sort_keys=True,
            ),
        ),
    )
    db.commit()

    return {
        "version": version,
        "status": status,
        "promoted": promoted,
        "laboratory_only": True,
        "prospective": prospective,
        "improved": improved,
        "active_version": version if promoted else active["version"],
        "candidate_metrics": candidate_metrics,
        "active_metrics": active_metrics,
        "explanation": explanation,
    }


def rollback_model(db: sqlite3.Connection, target_version: str) -> dict:
    """Restore a previous model version as active."""
    db.execute("BEGIN IMMEDIATE")
    if (
        target_version != "v0-baseline"
        and not db.execute(
            "SELECT 1 FROM model_versions WHERE version=? AND promoted_at IS NOT NULL",
            (target_version,),
        ).fetchone()
    ):
        raise ValueError("Modelo sin activación previa")
    row = db.execute(
        "SELECT * FROM model_versions WHERE version=?", (target_version,)
    ).fetchone()
    if not row or (
        target_version != "v0-baseline"
        and json.loads(row["params_json"]).get("scope") != "personal"
    ):
        raise ValueError("Versión de modelo no disponible")
    now = datetime.now(UTC).isoformat()
    db.execute("UPDATE model_versions SET status='archived' WHERE status='active'")
    db.execute(
        "UPDATE model_versions SET status='active', promoted_at=?, manual_override=0 WHERE version=?",
        (now, target_version),
    )
    db.execute(
        "INSERT INTO model_audit(stamp, version, event, detail_json) VALUES(?, ?, 'rollback', '{}')",
        (now, target_version),
    )
    db.commit()
    return get_active_model(db)


def activate_experimental_model(db: sqlite3.Connection, target_version: str) -> dict:
    """Manually activate a candidate or shadow model as experimental active model."""
    db.execute("BEGIN IMMEDIATE")
    row = db.execute(
        "SELECT * FROM model_versions WHERE version=?", (target_version,)
    ).fetchone()
    if not row or (
        target_version != "v0-baseline"
        and json.loads(row["params_json"]).get("scope") != "personal"
    ):
        raise ValueError("Versión de modelo no disponible")
    now = datetime.now(UTC).isoformat()
    db.execute("UPDATE model_versions SET status='archived' WHERE status='active'")
    db.execute(
        "UPDATE model_versions SET status='active', promoted_at=?, manual_override=1 WHERE version=?",
        (now, target_version),
    )
    db.execute(
        "INSERT INTO model_audit(stamp, version, event, detail_json) VALUES(?, ?, 'manual_activate', '{}')",
        (now, target_version),
    )
    db.commit()
    return get_active_model(db)


def list_models(db: sqlite3.Connection, scope="personal") -> dict:
    _ensure_baseline(db)
    versions = [
        {
            **dict(r),
            "params": json.loads(r["params_json"]),
            "metrics": json.loads(r["metrics_json"]),
        }
        for r in db.execute(
            "SELECT * FROM model_versions ORDER BY created_at DESC"
        ).fetchall()
    ]
    versions = [
        v
        for v in versions
        if v["version"] == "v0-baseline" or v["params"].get("scope") == scope
    ]
    allowed = {v["version"] for v in versions}
    audit = [
        {**dict(r), "detail": json.loads(r["detail_json"])}
        for r in db.execute(
            "SELECT * FROM model_audit ORDER BY seq DESC LIMIT 50"
        ).fetchall()
    ]
    return {
        "versions": versions,
        "audit": [a for a in audit if a["version"] in allowed],
    }
