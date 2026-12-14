"""Hand-derived tests for MinT-shrink reconciliation (C07)."""
import numpy as np
import pytest

from forecasting_core.reconciliation import (
    build_summing_matrix,
    mint_reconcile,
    proportional_split,
    reconcile_nonneg,
    shrinkage_intensity,
    shrunk_covariance,
)

TREE = {"CEDIS": None, "S1": "CEDIS", "S2": "CEDIS"}


def _S():
    return build_summing_matrix(TREE).S


def test_summing_matrix():
    sm = build_summing_matrix(TREE)
    assert sm.nodes == ["CEDIS", "S1", "S2"]
    assert sm.leaves == ["S1", "S2"]
    assert sm.S.tolist() == [[1, 1], [1, 0], [0, 1]]


def test_summing_matrix_three_levels_parent_first():
    sm = build_summing_matrix({"R": None, "A": "R", "B": "R", "a1": "A", "a2": "A", "b1": "B"})
    assert sm.nodes == ["R", "A", "B", "a1", "a2", "b1"]
    assert sm.leaves == ["a1", "a2", "b1"]
    # R covers all, A covers a1+a2, B covers b1, leaves are identity rows
    assert sm.S.tolist() == [[1, 1, 1], [1, 1, 0], [0, 0, 1], [1, 0, 0], [0, 1, 0], [0, 0, 1]]


def test_ols_reconcile():
    # S'S = [[2,1],[1,2]], S'y = [100+40, 100+50] = [140,150]
    # leaves = (1/3)[2*140-150, -140+2*150] = [130/3, 160/3]; CEDIS = 290/3
    out = mint_reconcile(np.array([100.0, 40.0, 50.0]), _S())
    assert out == pytest.approx([290 / 3, 130 / 3, 160 / 3])
    assert out[0] == pytest.approx(96.6667, abs=1e-4)
    assert out[1] == pytest.approx(43.3333, abs=1e-4)
    assert out[2] == pytest.approx(53.3333, abs=1e-4)


def test_wls_reconcile():
    # W=diag(4,1,1): S'W^-1 S = [[.25+1,.25],[.25,.25+1]] = [[1.25,.25],[.25,1.25]]
    # S'W^-1 y = [100/4+40, 100/4+50] = [65,75]; det = 1.5625-.0625 = 1.5
    # leaves = (1/1.5)[1.25*65-.25*75, -.25*65+1.25*75] = [62.5/1.5, 77.5/1.5]
    W = np.diag([4.0, 1.0, 1.0])
    out = mint_reconcile(np.array([100.0, 40.0, 50.0]), _S(), W)
    assert out[1] == pytest.approx(41.6667, abs=1e-4)
    assert out[2] == pytest.approx(51.6667, abs=1e-4)
    assert out[0] == pytest.approx(93.3333, abs=1e-4)
    assert out[0] == pytest.approx(out[1] + out[2])


def test_horizon_matrix_equals_columns():
    S = _S()
    base = np.array([[100.0, 200.0], [40.0, 90.0], [50.0, 100.0]])
    out = mint_reconcile(base, S)
    assert out.shape == (3, 2)
    for h in range(2):
        assert out[:, h] == pytest.approx(mint_reconcile(base[:, h], S))
    # hand check for column 2: S'y = [200+90, 200+100] = [290,300]; leaves (1/3)[280, 310]
    assert out[1, 1] == pytest.approx(280 / 3)
    assert out[2, 1] == pytest.approx(310 / 3)


def test_nonneg():
    # S'y = [20+30, 20+0] = [50,20]; leaves (1/3)[2*50-20, -50+2*20] = [80/3, -10/3]
    # clip -> [26.667, 0]; CEDIS = 26.667
    out = reconcile_nonneg(np.array([20.0, 30.0, 0.0]), _S())
    assert out[1] == pytest.approx(80 / 3)
    assert out[2] == 0.0
    assert out[0] == pytest.approx(80 / 3)


def test_lambda_zero_when_perfectly_correlated():
    e = np.array([1.0, -1.0, 1.0, -1.0])
    # z^2 = 1/(4/3) = 0.75 constant -> w_t constant -> Var = 0 -> lambda 0
    assert shrinkage_intensity(np.column_stack([e, e])) == 0.0


def test_lambda_one_when_uncorrelated():
    a = np.array([1.0, -1.0, 1.0, -1.0])
    b = np.array([1.0, 1.0, -1.0, -1.0])
    res = np.column_stack([a, b])
    # r_12 = sum(a*b)/3 = 0 -> denominator 0 -> lambda 1
    assert shrinkage_intensity(res) == 1.0
    W, lam = shrunk_covariance(res)
    assert lam == 1.0
    assert W[0, 1] == 0.0 and W[1, 0] == 0.0


def test_shrunk_covariance_is_spd_with_variances():
    rng = np.random.default_rng(7)
    res = rng.normal(size=(30, 4)) * np.array([1.0, 2.0, 3.0, 0.5])
    W, lam = shrunk_covariance(res)
    assert 0.0 <= lam <= 1.0
    assert np.allclose(W, W.T)
    assert np.all(np.linalg.eigvalsh(W) > 0)
    assert np.diag(W) == pytest.approx(res.var(axis=0, ddof=1))
    a = np.array([1.0, -1.0, 1.0, -1.0])
    b = np.array([1.0, 1.0, -1.0, -1.0])
    # sum (e-mean)^2 = 4, / (T-1=3) = 4/3 ; lambda=1 -> W = diag(4/3, 4/3)
    W2, lam2 = shrunk_covariance(np.column_stack([a, b]))
    assert lam2 == 1.0
    assert W2 == pytest.approx(np.diag([4 / 3, 4 / 3]))


def test_perfectly_correlated_gives_singular_w_and_pinv_fallback():
    e = np.array([1.0, -1.0, 1.0, -1.0])
    res = np.column_stack([e, e, 2 * e])  # node order CEDIS, S1, S2
    W, lam = shrunk_covariance(res)
    assert lam == 0.0
    assert np.linalg.matrix_rank(W) == 1
    S = _S()
    y = np.array([100.0, 40.0, 50.0])
    out = mint_reconcile(y, S, W)
    Wp = np.linalg.pinv(W)
    expected = S @ np.linalg.pinv(S.T @ Wp @ S) @ S.T @ Wp @ y
    assert out == pytest.approx(expected)


def test_constant_column_gives_finite_lambda():
    rng = np.random.default_rng(3)
    res = np.column_stack([np.full(20, 0.5), rng.normal(size=20), rng.normal(size=20)])
    W, lam = shrunk_covariance(res)
    assert np.isfinite(lam) and 0.0 <= lam <= 1.0
    assert W[0, 0] == pytest.approx(1e-9)
    assert W[0, 1] == 0.0 and W[0, 2] == 0.0 and W[1, 0] == 0.0 and W[2, 0] == 0.0


def test_too_few_rows_is_degenerate_but_finite():
    W, lam = shrunk_covariance(np.array([[1.0, 2.0], [3.0, 5.0]]))
    assert np.isfinite(lam) and np.all(np.isfinite(W))
    assert W[0, 1] == 0.0


def test_nan_base_raises_and_single_leaf_unchanged():
    with pytest.raises(ValueError):
        mint_reconcile(np.array([1.0, np.nan, 3.0]), _S())
    sm = build_summing_matrix({"ROOT": None, "ONLY": "ROOT"})
    base = np.array([10.0, 7.0])
    assert mint_reconcile(base, sm.S) == pytest.approx(base)


def test_proportional_split():
    assert proportional_split(100.0, {"S1": 0.6, "S2": 0.4}) == pytest.approx({"S1": 60.0, "S2": 40.0})
    # unnormalised shares 3:1 -> 75/25
    assert proportional_split(100.0, {"a": 3, "b": 1}) == pytest.approx({"a": 75.0, "b": 25.0})


def test_fractional_lambda_pins_variance_scaling():
    # T = 4, a = [-1,-1,1,1], b = [-1,0,0,1] (both mean 0)
    # s_a^2 = 4/3, s_b^2 = 2/3 ; sum(a*b) = 2 -> cov = 2/3, r = (2/3)/sqrt(8/9) = 1/sqrt(2), r^2 = 1/2
    # w_t = z_a z_b = (a_t b_t)/sqrt(8/9) = [1.0607, 0, 0, 1.0607] -> mean 0.5303, deviations +-0.5303
    # sum dev^2 = 4 * 9/32 = 9/8 ; Var(r) = T/(T-1)^3 * 9/8 = 4/27 * 9/8 = 1/6
    # lambda = (2 * 1/6) / (2 * 1/2) = 1/3 ; W offdiag = (1 - 1/3) * cov = 4/9
    res = np.column_stack([[-1.0, -1.0, 1.0, 1.0], [-1.0, 0.0, 0.0, 1.0]])
    assert shrinkage_intensity(res) == pytest.approx(1 / 3)
    W, lam = shrunk_covariance(res)
    assert lam == pytest.approx(1 / 3)
    assert W == pytest.approx(np.array([[4 / 3, 4 / 9], [4 / 9, 2 / 3]]))


def test_non_finite_residuals_raise():
    for bad in (np.nan, np.inf):
        res = np.array([[1.0, 2.0], [2.0, bad], [3.0, 1.0], [4.0, 0.0]])
        with pytest.raises(ValueError):
            shrunk_covariance(res)
        with pytest.raises(ValueError):
            shrinkage_intensity(res)


def test_non_finite_inputs_to_mint_raise():
    S = _S()
    y = np.array([100.0, 40.0, 50.0])
    with pytest.raises(ValueError):
        mint_reconcile(np.array([np.inf, 40.0, 50.0]), S)
    W = np.eye(3)
    W[1, 1] = np.nan
    with pytest.raises(ValueError):
        mint_reconcile(y, S, W)
    S_bad = S.copy()
    S_bad[0, 0] = np.nan
    with pytest.raises(ValueError):
        mint_reconcile(y, S_bad)


def test_summing_matrix_rejects_cycles_and_unknown_parents():
    with pytest.raises(ValueError):
        build_summing_matrix({"R": None, "A": "GHOST"})
    with pytest.raises(ValueError):
        build_summing_matrix({"R": None, "A": "B", "B": "A"})
    with pytest.raises(ValueError):
        build_summing_matrix({"R": None, "A": "A"})
