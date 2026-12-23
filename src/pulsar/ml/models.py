"""零重依赖滚动 ML 模型与防前视预处理（CausalScaler / RollingRidge / NumpyGBDT / RollingGBDT）。

设计约束：
- 全核心零外部重依赖（仅依赖标准库 + NumPy）；
- CausalScaler 仅在当前折训练集拟合分位裁剪边界、中位数与均值/标准差，绝不触碰测试折统计量；
- 当本机可选安装 lightgbm 时自动优先启用浅层 LightGBM，否则无缝走纯 NumPy 浅层 GBDT 并如实标注 backend。
"""

from __future__ import annotations

import importlib.metadata
import importlib.util
import math
import sys
from dataclasses import dataclass
from typing import Any

import numpy as np

from pulsar.ml.torch_models import (
    MAX_DL_EPOCHS,
    MAX_DL_PARAMS,
    MAX_DL_WALL_SECONDS,
    MIN_DL_FEATURES,
    MIN_DL_SAMPLES,
    is_torch_available,
)


def _module_available(name: str) -> bool:
    if name in sys.modules:
        return sys.modules[name] is not None
    try:
        return importlib.util.find_spec(name) is not None
    except (ValueError, ImportError):
        return False


def _package_version(name: str) -> str | None:
    if not _module_available(name):
        return None
    mod = sys.modules.get(name)
    if mod is not None and hasattr(mod, "__version__"):
        return str(getattr(mod, "__version__"))
    try:
        return str(importlib.metadata.version(name))
    except importlib.metadata.PackageNotFoundError:
        return None


def available_ml_backends() -> dict[str, Any]:
    """只读探测本机可用机器学习与可选深度学习后端状态及门槛说明。"""
    lgb_ok = _module_available("lightgbm")
    torch_ok = is_torch_available()
    lgb_ver = _package_version("lightgbm") if lgb_ok else None
    torch_ver = _package_version("torch") if torch_ok else None
    np_ver = str(np.__version__)

    lgb_txt = (
        f"LightGBM 已就绪 ({lgb_ver or 'installed'})"
        if lgb_ok
        else "LightGBM 未安装（自动走纯 NumPy GBDT）"
    )
    torch_txt = (
        f"PyTorch 已就绪 ({torch_ver or 'installed'})"
        if torch_ok
        else f"PyTorch 未安装（需样本 >= {MIN_DL_SAMPLES} 且特征 >= {MIN_DL_FEATURES}）"
    )
    return {
        "ok": True,
        "default_model": "ridge",
        "numpy": {
            "available": True,
            "version": np_ver,
            "models": ["ridge", "gbdt"],
            "status_zh": "内置就绪（纯 NumPy 闭式岭回归与浅层梯度提升树）",
        },
        "lightgbm": {
            "available": lgb_ok,
            "version": lgb_ver,
            "models": ["gbdt"],
            "fallback_model": "numpy_gbdt",
            "status_zh": (
                "已就绪（优先调用浅层 LightGBM）"
                if lgb_ok
                else "未安装可选扩展 [ml]，当前自动使用纯 NumPy 浅层梯度提升树"
            ),
        },
        "torch": {
            "available": torch_ok,
            "version": torch_ver,
            "models": ["torch_conv1d", "torch_gru"],
            "min_dl_samples": MIN_DL_SAMPLES,
            "min_dl_features": MIN_DL_FEATURES,
            "max_dl_params": MAX_DL_PARAMS,
            "max_dl_epochs": MAX_DL_EPOCHS,
            "max_dl_wall_seconds": MAX_DL_WALL_SECONDS,
            "status_zh": (
                f"已就绪（轻量时序神经网络，需训练样本 >= {MIN_DL_SAMPLES} 且特征 >= {MIN_DL_FEATURES}）"
                if torch_ok
                else f"未安装可选扩展 [dl]（torch），轻量时序模型需安装 PyTorch 且训练样本 >= {MIN_DL_SAMPLES}"
            ),
        },
        "thresholds": {
            "min_dl_samples": MIN_DL_SAMPLES,
            "min_dl_features": MIN_DL_FEATURES,
            "max_dl_params": MAX_DL_PARAMS,
            "max_dl_epochs": MAX_DL_EPOCHS,
            "max_dl_wall_seconds": MAX_DL_WALL_SECONDS,
        },
        "summary_zh": f"NumPy Ridge / GBDT 已就绪 · {lgb_txt} · {torch_txt}",
    }


class CausalScaler:
    """严格训练集内拟合的防前视预处理（去极值 -> 中位数填补 -> 标准化 -> [-8, 8] 剪裁）。"""

    def __init__(self, *, low_q: float = 0.01, high_q: float = 0.99, z_clip: float = 8.0) -> None:
        self.low_q = float(low_q)
        self.high_q = float(high_q)
        self.z_clip = float(z_clip)
        self.n_features_: int = 0
        self.clip_low_: np.ndarray = np.zeros(0, dtype=float)
        self.clip_high_: np.ndarray = np.zeros(0, dtype=float)
        self.medians_: np.ndarray = np.zeros(0, dtype=float)
        self.means_: np.ndarray = np.zeros(0, dtype=float)
        self.stds_: np.ndarray = np.ones(0, dtype=float)
        self.fitted_: bool = False

    def fit(self, x_train: np.ndarray) -> CausalScaler:
        arr = np.asarray(x_train, dtype=float)
        if arr.ndim != 2 or arr.shape[0] < 1 or arr.shape[1] < 1:
            raise ValueError("CausalScaler.fit 需要非空二维矩阵 (M, F)。")
        arr = np.where(np.isfinite(arr), arr, np.nan)
        _, n_feat = arr.shape
        clip_low = np.zeros(n_feat, dtype=float)
        clip_high = np.zeros(n_feat, dtype=float)
        medians = np.zeros(n_feat, dtype=float)
        means = np.zeros(n_feat, dtype=float)
        stds = np.ones(n_feat, dtype=float)

        for j in range(n_feat):
            col = arr[:, j]
            finite = col[np.isfinite(col)]
            if len(finite) == 0:
                clip_low[j] = 0.0
                clip_high[j] = 0.0
                medians[j] = 0.0
                means[j] = 0.0
                stds[j] = 1.0
                continue
            if len(finite) >= 20:
                lo = float(np.quantile(finite, self.low_q))
                hi = float(np.quantile(finite, self.high_q))
            else:
                lo = float(np.min(finite))
                hi = float(np.max(finite))
            if hi < lo:
                lo, hi = hi, lo
            clipped = np.clip(col, lo, hi)
            fin_clipped = clipped[np.isfinite(clipped)]
            med = float(np.median(fin_clipped))
            filled = np.where(np.isfinite(clipped), clipped, med)
            mu = float(np.mean(filled))
            sd = float(np.std(filled, ddof=0))
            if not math.isfinite(sd) or sd < 1e-8:
                sd = 1.0
            clip_low[j] = lo
            clip_high[j] = hi
            medians[j] = med
            means[j] = mu
            stds[j] = sd

        self.n_features_ = n_feat
        self.clip_low_ = clip_low
        self.clip_high_ = clip_high
        self.medians_ = medians
        self.means_ = means
        self.stds_ = stds
        self.fitted_ = True
        return self

    def transform(self, x: np.ndarray) -> np.ndarray:
        if not self.fitted_:
            raise RuntimeError("CausalScaler 尚未在训练集上拟合。")
        arr = np.asarray(x, dtype=float)
        if arr.ndim != 2 or arr.shape[1] != self.n_features_:
            raise ValueError(
                f"输入维度 {arr.shape} 与已拟合特征数 {self.n_features_} 不匹配。"
            )
        if arr.shape[0] == 0:
            return np.zeros((0, self.n_features_), dtype=float)
        clean = np.where(np.isfinite(arr), arr, np.nan)
        clipped = np.clip(clean, self.clip_low_, self.clip_high_)
        # 将缺失单元替换为训练期中位数，绝不触碰输入期统计量
        nan_mask = ~np.isfinite(clipped)
        if np.any(nan_mask):
            filled = np.where(nan_mask, self.medians_[None, :], clipped)
        else:
            filled = clipped
        scaled = (filled - self.means_[None, :]) / self.stds_[None, :]
        return np.clip(scaled, -self.z_clip, self.z_clip)

    def fit_transform(self, x_train: np.ndarray) -> np.ndarray:
        return self.fit(x_train).transform(x_train)


def _solve_ridge(x: np.ndarray, y: np.ndarray, alpha: float) -> tuple[np.ndarray, float]:
    n_samples, n_feat = x.shape
    x_mean = np.mean(x, axis=0)
    y_mean = float(np.mean(y))
    xc = x - x_mean
    yc = y - y_mean
    xtx = xc.T @ xc
    xty = xc.T @ yc
    reg = max(1e-6, float(alpha)) * np.eye(n_feat, dtype=float)
    try:
        coef = np.linalg.solve(xtx + reg, xty)
    except np.linalg.LinAlgError:
        coef, *_ = np.linalg.lstsq(xtx + reg, xty, rcond=None)
    coef = np.where(np.isfinite(coef), coef, 0.0)
    intercept = float(y_mean - np.dot(x_mean, coef))
    if n_samples == 0 or not math.isfinite(intercept):
        intercept = 0.0
    return coef.astype(float), intercept


class RollingRidge:
    """纯 NumPy 闭式岭回归（含严格时间序内层验证择优正则化系数）。"""

    def __init__(
        self,
        *,
        alphas: tuple[float, ...] = (100.0, 10.0, 1.0, 0.1),
        val_ratio: float = 0.2,
    ) -> None:
        self.alphas = tuple(float(a) for a in alphas)
        self.val_ratio = float(val_ratio)
        self.backend = "numpy_ridge"
        self.best_alpha_: float = 10.0
        self.coef_: np.ndarray = np.zeros(0, dtype=float)
        self.intercept_: float = 0.0
        self.feature_importances_: np.ndarray = np.zeros(0, dtype=float)

    def fit(
        self,
        x_train: np.ndarray,
        y_train: np.ndarray,
        *,
        time_index: np.ndarray | None = None,
        purge_bars: int = 1,
    ) -> RollingRidge:
        x = np.asarray(x_train, dtype=float)
        y = np.asarray(y_train, dtype=float).ravel()
        if x.ndim != 2 or len(x) != len(y) or len(x) == 0:
            raise ValueError("RollingRidge.fit 需要非空且长度匹配的 (X, y)。")
        n_samples, n_feat = x.shape

        t_idx = np.arange(n_samples, dtype=int) if time_index is None else np.asarray(time_index, dtype=int).ravel()
        u_times = np.unique(t_idx)
        purge = max(1, int(purge_bars))
        best_alpha = self.alphas[0] if self.alphas else 10.0

        if len(u_times) >= max(16, purge + 10):
            val_t_cnt = max(4, int(round(len(u_times) * self.val_ratio)))
            if val_t_cnt < len(u_times):
                val_start_t = int(u_times[-val_t_cnt])
                in_tr = t_idx <= (val_start_t - purge - 1)
                in_va = t_idx >= val_start_t
                if int(np.sum(in_tr)) >= max(10, n_feat + 2) and int(np.sum(in_va)) >= 5:
                    inner_scaler = CausalScaler()
                    x_in_tr = inner_scaler.fit_transform(x[in_tr])
                    x_in_va = inner_scaler.transform(x[in_va])
                    y_in_tr = y[in_tr]
                    y_in_va = y[in_va]

                    best_mse = float("inf")
                    for alpha in self.alphas:
                        w, b = _solve_ridge(x_in_tr, y_in_tr, alpha)
                        pred_va = x_in_va @ w + b
                        mse = float(np.mean((y_in_va - pred_va) ** 2))
                        if math.isfinite(mse) and mse < best_mse - 1e-12:
                            best_mse = mse
                            best_alpha = alpha

        coef, intercept = _solve_ridge(x, y, best_alpha)
        self.best_alpha_ = float(best_alpha)
        self.coef_ = coef
        self.intercept_ = intercept
        abs_w = np.abs(coef)
        tot = float(np.sum(abs_w))
        self.feature_importances_ = (abs_w / tot) if tot > 0.0 else np.zeros(n_feat, dtype=float)
        return self

    def predict(self, x: np.ndarray) -> np.ndarray:
        arr = np.asarray(x, dtype=float)
        if arr.ndim != 2 or arr.shape[1] != len(self.coef_):
            raise ValueError("RollingRidge.predict 输入维度不匹配。")
        if arr.shape[0] == 0:
            return np.zeros(0, dtype=float)
        clean = np.nan_to_num(arr, nan=0.0, posinf=0.0, neginf=0.0)
        return clean @ self.coef_ + self.intercept_


@dataclass
class _TreeNode:
    leaf_value: float = 0.0
    feature_idx: int = -1
    threshold: float = 0.0
    left: _TreeNode | None = None
    right: _TreeNode | None = None


class NumpyGBDT:
    """纯 NumPy 浅层梯度提升回归树（MSE 负梯度 + 等频分箱 + L2 叶子正则 + 收缩步长）。"""

    def __init__(
        self,
        *,
        n_estimators: int = 32,
        max_depth: int = 3,
        min_samples_leaf: int = 12,
        learning_rate: float = 0.06,
        reg_lambda: float = 8.0,
        subsample: float = 0.8,
        max_bins: int = 16,
        seed: int = 42,
    ) -> None:
        self.n_estimators = max(1, int(n_estimators))
        self.max_depth = max(1, int(max_depth))
        self.min_samples_leaf = max(2, int(min_samples_leaf))
        self.learning_rate = float(learning_rate)
        self.reg_lambda = max(1e-3, float(reg_lambda))
        self.subsample = min(1.0, max(0.1, float(subsample)))
        self.max_bins = max(2, int(max_bins))
        self.seed = int(seed)
        self.backend = "numpy_gbdt"
        self.base_score_: float = 0.0
        self.trees_: list[_TreeNode] = []
        self.n_features_: int = 0
        self.feature_importances_: np.ndarray = np.zeros(0, dtype=float)

    def fit(self, x_train: np.ndarray, y_train: np.ndarray) -> NumpyGBDT:
        x = np.nan_to_num(np.asarray(x_train, dtype=float), nan=0.0, posinf=0.0, neginf=0.0)
        y = np.asarray(y_train, dtype=float).ravel()
        if x.ndim != 2 or len(x) != len(y) or len(x) == 0:
            raise ValueError("NumpyGBDT.fit 需要非空且长度匹配的 (X, y)。")
        n_samples, n_feat = x.shape
        self.n_features_ = n_feat
        self.base_score_ = float(np.mean(y))
        self.trees_ = []
        importances = np.zeros(n_feat, dtype=float)

        # 一次性分位数分箱，配合 np.bincount 把复杂度降到 O(K)
        q_probs = np.linspace(0.0, 1.0, self.max_bins + 2)[1:-1]
        edges_list: list[np.ndarray] = []
        x_bin = np.zeros((n_samples, n_feat), dtype=np.int32)
        for j in range(n_feat):
            col = x[:, j]
            raw_edges = np.quantile(col, q_probs)
            uniq = np.unique(raw_edges)
            if len(uniq) > 1:
                # 剔除与最大值完全重合的边界，确保右侧至少留有样本空间
                col_max = float(np.max(col))
                uniq = uniq[uniq < col_max]
            elif len(uniq) == 1 and uniq[0] >= float(np.max(col)):
                uniq = np.zeros(0, dtype=float)
            edges_list.append(uniq)
            if len(uniq) > 0:
                x_bin[:, j] = np.searchsorted(uniq, col, side="left")

        pred = np.full(n_samples, self.base_score_, dtype=float)
        rng = np.random.default_rng(self.seed)
        sub_n = max(1, int(round(n_samples * self.subsample)))
        use_sub = self.subsample < 1.0 and n_samples > self.min_samples_leaf * 2 and sub_n < n_samples
        all_idx = np.arange(n_samples, dtype=np.int32)

        for _ in range(self.n_estimators):
            residual = y - pred
            row_idx = rng.choice(all_idx, size=sub_n, replace=False) if use_sub else all_idx
            tree = self._build_tree(x_bin, edges_list, residual, row_idx, depth=0, importances=importances)
            self.trees_.append(tree)
            pred += self.learning_rate * self._predict_one_tree(tree, x)

        tot = float(np.sum(importances))
        self.feature_importances_ = (importances / tot) if tot > 0.0 else np.zeros(n_feat, dtype=float)
        return self

    def _build_tree(
        self,
        x_bin: np.ndarray,
        edges_list: list[np.ndarray],
        residual: np.ndarray,
        idx: np.ndarray,
        *,
        depth: int,
        importances: np.ndarray,
    ) -> _TreeNode:
        cnt = len(idx)
        s_tot = float(np.sum(residual[idx])) if cnt > 0 else 0.0
        leaf_val = s_tot / (float(cnt) + self.reg_lambda)
        if depth >= self.max_depth or cnt < 2 * self.min_samples_leaf:
            return _TreeNode(leaf_value=leaf_val)

        parent_score = 0.5 * (s_tot * s_tot) / (float(cnt) + self.reg_lambda)
        res_node = residual[idx]
        best_gain = 1e-12
        best_feat = -1
        best_bin = -1

        for j, edges in enumerate(edges_list):
            n_edges = len(edges)
            if n_edges == 0:
                continue
            n_bins = n_edges + 1
            b = x_bin[idx, j]
            sum_hist = np.bincount(b, weights=res_node, minlength=n_bins)
            cnt_hist = np.bincount(b, minlength=n_bins)
            s_left = np.cumsum(sum_hist[:-1])
            c_left = np.cumsum(cnt_hist[:-1])
            s_right = s_tot - s_left
            c_right = cnt - c_left
            valid = (c_left >= self.min_samples_leaf) & (c_right >= self.min_samples_leaf)
            if not np.any(valid):
                continue
            gains = (
                0.5
                * (
                    (s_left * s_left) / (c_left + self.reg_lambda)
                    + (s_right * s_right) / (c_right + self.reg_lambda)
                )
                - parent_score
            )
            gains = np.where(valid, gains, -1.0)
            local_k = int(np.argmax(gains))
            local_gain = float(gains[local_k])
            if local_gain > best_gain:
                best_gain = local_gain
                best_feat = j
                best_bin = local_k

        if best_feat < 0:
            return _TreeNode(leaf_value=leaf_val)

        importances[best_feat] += best_gain
        go_left = x_bin[idx, best_feat] <= best_bin
        left_node = self._build_tree(
            x_bin, edges_list, residual, idx[go_left], depth=depth + 1, importances=importances
        )
        right_node = self._build_tree(
            x_bin, edges_list, residual, idx[~go_left], depth=depth + 1, importances=importances
        )
        return _TreeNode(
            leaf_value=leaf_val,
            feature_idx=best_feat,
            threshold=float(edges_list[best_feat][best_bin]),
            left=left_node,
            right=right_node,
        )

    @staticmethod
    def _predict_tree_raw(node: _TreeNode, x: np.ndarray, idx: np.ndarray, out: np.ndarray) -> None:
        if len(idx) == 0:
            return
        if node.feature_idx < 0 or node.left is None or node.right is None:
            out[idx] = node.leaf_value
            return
        go_left = x[idx, node.feature_idx] <= node.threshold
        NumpyGBDT._predict_tree_raw(node.left, x, idx[go_left], out)
        NumpyGBDT._predict_tree_raw(node.right, x, idx[~go_left], out)

    def _predict_one_tree(self, node: _TreeNode, x: np.ndarray) -> np.ndarray:
        out = np.empty(x.shape[0], dtype=float)
        self._predict_tree_raw(node, x, np.arange(x.shape[0], dtype=np.int32), out)
        return out

    def predict(self, x: np.ndarray) -> np.ndarray:
        arr = np.nan_to_num(np.asarray(x, dtype=float), nan=0.0, posinf=0.0, neginf=0.0)
        if arr.ndim != 2 or arr.shape[1] != self.n_features_:
            raise ValueError("NumpyGBDT.predict 输入维度不匹配。")
        if arr.shape[0] == 0:
            return np.zeros(0, dtype=float)
        pred = np.full(arr.shape[0], self.base_score_, dtype=float)
        idx = np.arange(arr.shape[0], dtype=np.int32)
        buf = np.empty(arr.shape[0], dtype=float)
        for tree in self.trees_:
            self._predict_tree_raw(tree, arr, idx, buf)
            pred += self.learning_rate * buf
        return pred


class RollingGBDT:
    """浅层梯度提升回归树门面：自动择优 LightGBM，未安装时无缝走 NumpyGBDT。"""

    def __init__(self, *, seed: int = 42, force_numpy: bool = False) -> None:
        self.seed = int(seed)
        self.force_numpy = bool(force_numpy)
        self.backend: str = "numpy_gbdt"
        self.model_: Any = None
        self.feature_importances_: np.ndarray = np.zeros(0, dtype=float)

    def fit(self, x_train: np.ndarray, y_train: np.ndarray) -> RollingGBDT:
        x = np.nan_to_num(np.asarray(x_train, dtype=float), nan=0.0, posinf=0.0, neginf=0.0)
        y = np.asarray(y_train, dtype=float).ravel()
        n_samples, n_feat = x.shape

        if not self.force_numpy and _module_available("lightgbm"):
            try:
                import lightgbm as lgb  # type: ignore[import-not-found]

                min_child = 15 if n_samples >= 45 else max(2, n_samples // 4)
                est = lgb.LGBMRegressor(
                    max_depth=3,
                    num_leaves=7,
                    reg_lambda=5.0,
                    learning_rate=0.05,
                    n_estimators=40,
                    subsample=0.8,
                    subsample_freq=1,
                    min_child_samples=min_child,
                    random_state=self.seed,
                    verbose=-1,
                    n_jobs=1,
                )
                est.fit(x, y)
                self.model_ = est
                self.backend = "lightgbm"
                raw_imp = np.asarray(est.feature_importances_, dtype=float)
                tot = float(np.sum(raw_imp))
                self.feature_importances_ = (
                    (raw_imp / tot) if tot > 0.0 else np.zeros(n_feat, dtype=float)
                )
                return self
            except Exception:  # noqa: BLE001
                pass

        est_np = NumpyGBDT(seed=self.seed)
        est_np.fit(x, y)
        self.model_ = est_np
        self.backend = "numpy_gbdt"
        self.feature_importances_ = est_np.feature_importances_.copy()
        return self

    def predict(self, x: np.ndarray) -> np.ndarray:
        if self.model_ is None:
            raise RuntimeError("RollingGBDT 尚未拟合。")
        arr = np.nan_to_num(np.asarray(x, dtype=float), nan=0.0, posinf=0.0, neginf=0.0)
        if arr.shape[0] == 0:
            return np.zeros(0, dtype=float)
        return np.asarray(self.model_.predict(arr), dtype=float).ravel()
