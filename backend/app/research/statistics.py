"""Deterministic scientific statistical engine built on NumPy, SciPy, and pandas.
Never uses an LLM for numerical calculations. Validates assumptions and reports limitations explicitly.
"""
from typing import Any
import math
import numpy as np
import pandas as pd
import scipy
from scipy import stats


def _safe_float(v: Any) -> float | None:
    if v is None:
        return None
    try:
        f = float(v)
        return None if (math.isnan(f) or math.isinf(f)) else round(f, 6)
    except (TypeError, ValueError):
        return None


def descriptive_stats(series: pd.Series) -> dict[str, Any]:
    total = int(len(series))
    nums = pd.to_numeric(series, errors="coerce").dropna()
    n = int(len(nums))
    missing = total - n
    if n == 0:
        return {"count": 0, "missing_count": missing, "status": "insufficient_data"}
    q25, q50, q75, q90 = np.percentile(nums, [25, 50, 75, 90])
    return {
        "count": n,
        "missing_count": missing,
        "mean": _safe_float(nums.mean()),
        "median": _safe_float(q50),
        "std": _safe_float(nums.std(ddof=1)) if n > 1 else 0.0,
        "variance": _safe_float(nums.var(ddof=1)) if n > 1 else 0.0,
        "min": _safe_float(nums.min()),
        "max": _safe_float(nums.max()),
        "range": _safe_float(nums.max() - nums.min()),
        "q25": _safe_float(q25),
        "q75": _safe_float(q75),
        "iqr": _safe_float(q75 - q25),
        "p90": _safe_float(q90),
    }


def apply_multiple_comparison_correction(p_values: list[float], method: str = "bonferroni") -> list[float]:
    m = len(p_values)
    if m == 0 or method == "none":
        return list(p_values)
    if method == "bonferroni":
        return [round(min(1.0, p * m), 6) for p in p_values]
    if method == "holm":
        order = sorted(range(m), key=lambda i: p_values[i])
        adj = [0.0] * m
        prev = 0.0
        for rank, idx in enumerate(order):
            val = min(1.0, max(prev, p_values[idx] * (m - rank)))
            adj[idx] = round(val, 6)
            prev = val
        return adj
    if method == "fdr_bh":
        order = sorted(range(m), key=lambda i: p_values[i], reverse=True)
        adj = [0.0] * m
        prev = 1.0
        for rank_rev, idx in enumerate(order):
            rank = m - rank_rev
            val = min(1.0, min(prev, p_values[idx] * m / rank))
            adj[idx] = round(val, 6)
            prev = val
        return adj
    return list(p_values)


def estimate_sample_size(design: str, effect_size_d: float, alpha: float = 0.05, power: float = 0.80) -> dict[str, Any]:
    """Normal-approximation power analysis for paired or independent two-sided t-test."""
    if effect_size_d <= 0:
        raise ValueError("effect_size_d must be greater than 0")
    if not (0.0 < alpha < 1.0):
        raise ValueError("alpha must be between 0 and 1")
    if not (0.0 < power < 1.0):
        raise ValueError("power must be between 0 and 1")
    z_alpha = float(stats.norm.ppf(1.0 - alpha / 2.0))
    z_beta = float(stats.norm.ppf(power))
    if design == "paired_ttest":
        n_est = math.ceil(((z_alpha + z_beta) / effect_size_d) ** 2)
        unit_label = "paired participants"
    else:
        n_per_group = math.ceil(2.0 * ((z_alpha + z_beta) / effect_size_d) ** 2)
        n_est = n_per_group * 2
        unit_label = f"{n_per_group} per group ({n_est} total)"
    return {
        "design": design,
        "effect_size_d": effect_size_d,
        "alpha": alpha,
        "power": power,
        "estimated_sample_size": max(2, n_est),
        "description": f"Estimated requirement: {unit_label}",
        "assumptions": [
            "Two-sided test using normal approximation (add ~1-2 participants per group for small-n t-distribution).",
            "Assumes roughly normal distribution and no dropout; adjust upward for expected attrition.",
        ],
        "library_versions": {"numpy": np.__version__, "scipy": scipy.__version__},
    }


def run_analysis(
    rows: list[dict[str, Any]],
    method: str,
    x_column: str | None = None,
    y_column: str | None = None,
    group_column: str | None = None,
    alpha: float = 0.05,
    correction: str = "none",
) -> dict[str, Any]:
    df = pd.DataFrame(rows)
    if df.empty:
        return {"status": "insufficient_data", "method": method, "warnings": ["Dataset is empty."]}

    warnings: list[str] = []
    assumptions: list[str] = []
    base = {
        "method": method,
        "alpha": alpha,
        "multiple_comparison_correction": correction,
        "library_versions": {"numpy": np.__version__, "scipy": scipy.__version__, "pandas": pd.__version__},
    }

    if method == "descriptive":
        cols = [x_column] if x_column and x_column in df.columns else [c for c in df.columns if pd.to_numeric(df[c], errors="coerce").notna().any()]
        summary = {c: descriptive_stats(df[c]) for c in cols}
        return {**base, "status": "ok", "sample_size": int(len(df)), "results": summary, "warnings": warnings, "assumptions": ["Descriptive summaries only; no causal inference."]}

    if method in ("paired_ttest", "wilcoxon"):
        if not x_column or not y_column or x_column not in df.columns or y_column not in df.columns:
            raise ValueError("paired_ttest and wilcoxon require valid x_column (pre) and y_column (post)")
        sub = df[[x_column, y_column]].apply(pd.to_numeric, errors="coerce").dropna()
        n = int(len(sub))
        if n < 3:
            return {**base, "status": "insufficient_data", "sample_size": n, "warnings": ["Need at least 3 paired observations."]}
        diff = sub[y_column] - sub[x_column]
        if n >= 3:
            _, sw_p = stats.shapiro(diff)
            assumptions.append(f"Shapiro-Wilk normality on differences: p={sw_p:.4f}")
            if sw_p < 0.05 and method == "paired_ttest":
                warnings.append("Differences may violate normality (p<0.05); consider non-parametric 'wilcoxon'.")
        if method == "paired_ttest":
            t_stat, p_val = stats.ttest_rel(sub[y_column], sub[x_column])
            d_sd = float(diff.std(ddof=1)) or 1e-9
            cohens_dz = float(diff.mean() / d_sd)
            se = d_sd / math.sqrt(n)
            t_crit = float(stats.t.ppf(1.0 - alpha / 2.0, df=n - 1))
            ci = [_safe_float(diff.mean() - t_crit * se), _safe_float(diff.mean() + t_crit * se)]
            ci_level = round(1.0 - alpha, 6)
            return {
                **base, "status": "ok", "sample_size": n, "df": n - 1,
                "statistic": _safe_float(t_stat), "p_value": _safe_float(p_val),
                "effect_size": {"name": "cohens_dz", "value": _safe_float(cohens_dz)},
                "confidence_level": ci_level, "confidence_interval": ci, "mean_difference": _safe_float(diff.mean()),
                "assumptions": assumptions, "warnings": warnings,
                "interpretation_note": "Statistical significance (p < alpha) does not guarantee practical magnitude or prove causation.",
            }
        w_stat, p_val = stats.wilcoxon(sub[y_column], sub[x_column])
        return {
            **base, "status": "ok", "sample_size": n, "statistic": _safe_float(w_stat),
            "p_value": _safe_float(p_val), "median_difference": _safe_float(diff.median()),
            "assumptions": assumptions, "warnings": warnings,
        }

    if method in ("independent_ttest", "mann_whitney_u", "one_way_anova"):
        if not y_column or not group_column or y_column not in df.columns or group_column not in df.columns:
            raise ValueError(f"{method} requires valid y_column and group_column")
        sub = df[[group_column, y_column]].copy()
        sub[y_column] = pd.to_numeric(sub[y_column], errors="coerce")
        sub = sub.dropna()
        groups = [g[y_column].values for _, g in sub.groupby(group_column) if len(g) >= 2]
        if len(groups) < 2:
            return {**base, "status": "insufficient_data", "sample_size": int(len(sub)), "warnings": ["Need at least 2 groups with >=2 observations each."]}
        if method == "one_way_anova":
            f_stat, p_val = stats.f_oneway(*groups)
            lev_stat, lev_p = stats.levene(*groups)
            assumptions.append(f"Levene homogeneity of variance: p={lev_p:.4f}")
            if lev_p < 0.05:
                warnings.append("Unequal group variances detected (Levene p<0.05).")
            grand_mean = float(sub[y_column].mean())
            ss_between = sum(len(g) * (float(np.mean(g)) - grand_mean) ** 2 for g in groups)
            ss_total = float(((sub[y_column] - grand_mean) ** 2).sum()) or 1e-9
            eta_sq = ss_between / ss_total
            return {
                **base, "status": "ok", "sample_size": int(len(sub)), "group_count": len(groups),
                "statistic": _safe_float(f_stat), "p_value": _safe_float(p_val),
                "effect_size": {"name": "eta_squared", "value": _safe_float(eta_sq)},
                "assumptions": assumptions, "warnings": warnings,
            }
        g1, g2 = groups[0], groups[1]
        if method == "independent_ttest":
            lev_stat, lev_p = stats.levene(g1, g2)
            assumptions.append(f"Levene variance equality: p={lev_p:.4f}")
            equal_var = bool(lev_p >= 0.05)
            if not equal_var:
                warnings.append("Unequal variances detected; using Welch's t-test.")
            t_stat, p_val = stats.ttest_ind(g1, g2, equal_var=equal_var)
            s_pool = math.sqrt(((len(g1) - 1) * np.var(g1, ddof=1) + (len(g2) - 1) * np.var(g2, ddof=1)) / max(1, len(g1) + len(g2) - 2)) or 1e-9
            cohens_d = (float(np.mean(g1)) - float(np.mean(g2))) / s_pool
            return {
                **base, "status": "ok", "sample_size": int(len(g1) + len(g2)),
                "welch_used": not equal_var,
                "statistic": _safe_float(t_stat), "p_value": _safe_float(p_val),
                "effect_size": {"name": "cohens_d", "value": _safe_float(cohens_d)},
                "assumptions": assumptions, "warnings": warnings,
            }
        u_stat, p_val = stats.mannwhitneyu(g1, g2, alternative="two-sided")
        return {
            **base, "status": "ok", "sample_size": int(len(g1) + len(g2)),
            "statistic": _safe_float(u_stat), "p_value": _safe_float(p_val),
            "assumptions": assumptions, "warnings": warnings,
        }

    if method in ("pearson", "spearman", "linear_regression"):
        if not x_column or not y_column or x_column not in df.columns or y_column not in df.columns:
            raise ValueError(f"{method} requires valid x_column and y_column")
        sub = df[[x_column, y_column]].apply(pd.to_numeric, errors="coerce").dropna()
        n = int(len(sub))
        if n < 3:
            return {**base, "status": "insufficient_data", "sample_size": n, "warnings": ["Need at least 3 valid paired points."]}
        x, y = sub[x_column].values, sub[y_column].values
        if method == "pearson":
            r, p_val = stats.pearsonr(x, y)
            ci = None
            if n > 3 and abs(r) < 1.0:
                z = math.atanh(float(r))
                se = 1.0 / math.sqrt(n - 3)
                z_c = float(stats.norm.ppf(1.0 - alpha / 2.0))
                ci = [_safe_float(math.tanh(z - z_c * se)), _safe_float(math.tanh(z + z_c * se))]
            ci_level = round(1.0 - alpha, 6)
            return {
                **base, "status": "ok", "sample_size": n, "statistic": _safe_float(r),
                "p_value": _safe_float(p_val), "confidence_level": ci_level, "confidence_interval": ci,
                "assumptions": ["Correlation measures linear association, NOT causation."], "warnings": warnings,
            }
        if method == "spearman":
            rho, p_val = stats.spearmanr(x, y)
            return {
                **base, "status": "ok", "sample_size": n, "statistic": _safe_float(rho),
                "p_value": _safe_float(p_val),
                "assumptions": ["Monotonic rank association; does NOT establish causation."], "warnings": warnings,
            }
        lr = stats.linregress(x, y)
        return {
            **base, "status": "ok", "sample_size": n,
            "slope": _safe_float(lr.slope), "intercept": _safe_float(lr.intercept),
            "r_squared": _safe_float(lr.rvalue ** 2), "p_value": _safe_float(lr.pvalue),
            "std_err": _safe_float(lr.stderr),
            "assumptions": ["Assumes linear relationship and independent residuals."], "warnings": warnings,
        }

    if method == "chi_square":
        if not x_column or not y_column or x_column not in df.columns or y_column not in df.columns:
            raise ValueError("chi_square requires valid categorical x_column and y_column")
        table = pd.crosstab(df[x_column], df[y_column])
        if table.shape[0] < 2 or table.shape[1] < 2:
            return {**base, "status": "insufficient_data", "warnings": ["Need at least a 2x2 contingency table."]}
        chi2, p_val, dof, expected = stats.chi2_contingency(table)
        min_expected = float(np.min(expected))
        if min_expected < 5.0:
            warnings.append(
                f"Low expected cell frequency detected (min={min_expected:.2f} < 5); chi-square approximation may be unreliable. Consider Fisher's exact test for 2x2 tables."
            )
        return {
            **base, "status": "ok", "sample_size": int(len(df)), "df": int(dof),
            "statistic": _safe_float(chi2), "p_value": _safe_float(p_val),
            "min_expected_frequency": _safe_float(min_expected),
            "assumptions": ["Expected cell frequencies should generally be >= 5."], "warnings": warnings,
        }

    raise ValueError(f"Unsupported statistical method '{method}'")
