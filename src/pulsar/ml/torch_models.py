"""可选轻量 PyTorch 时序模型门面（Conv1d / GRU）。

硬门槛：
- 仅当本机可导入 torch、特征数 >= 4 且训练监督样本 >= 1500 时开放；
- 参数量上限 32,000、最大训练轮数 15、墙钟上限 60 秒；
- 条件不满足时立即抛出结构化 TorchModelError（torch_unavailable / insufficient_samples_for_dl），
  绝不悄悄降级冒充跑了神经网络，也绝不在小样本上强行拟合。
"""

from __future__ import annotations

import importlib.util
import sys
import time
from typing import Any

import numpy as np

MIN_DL_SAMPLES = 1500
MIN_DL_FEATURES = 4
MAX_DL_PARAMS = 32_000
MAX_DL_EPOCHS = 15
MAX_DL_WALL_SECONDS = 60.0
DEFAULT_SEQ_LEN = 16
DEFAULT_HIDDEN_SIZE = 16
SUPPORTED_DL_MODELS = frozenset({"torch_conv1d", "torch_gru"})


class TorchModelError(RuntimeError):
    """PyTorch 轻量时序模型前置条件或训练约束异常。"""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = str(code)
        self.message = str(message)


def is_torch_available() -> bool:
    """安全探测本机是否可导入 torch（不主动导入重包，兼容测试 mock）。"""
    if "torch" in sys.modules:
        return sys.modules["torch"] is not None
    try:
        return importlib.util.find_spec("torch") is not None
    except (ValueError, ImportError):
        return False


def _import_torch() -> Any:
    if not is_torch_available():
        raise TorchModelError(
            "torch_unavailable",
            "本机未安装 PyTorch（可选扩展 [dl]），轻量时序神经网络不可用。",
        )
    try:
        import torch  # type: ignore[import-not-found]
    except Exception as exc:  # noqa: BLE001
        raise TorchModelError(
            "torch_unavailable",
            f"无法导入 PyTorch（{exc}），轻量时序神经网络不可用。",
        ) from exc
    return torch


def check_dl_preconditions(
    model_type: str,
    *,
    train_samples: int | None = None,
    n_features: int | None = None,
) -> Any:
    """严格校验 DL 模型运行门槛，不满足立即拒绝并给出结构化原因码。"""
    mtype = str(model_type or "").strip()
    if mtype not in SUPPORTED_DL_MODELS:
        raise TorchModelError("unknown_model_type", f"未知深度学习模型类型：{mtype}")
    torch = _import_torch()
    if n_features is not None and int(n_features) < MIN_DL_FEATURES:
        raise TorchModelError(
            "insufficient_samples_for_dl",
            f"轻量时序神经网络至少需要 {MIN_DL_FEATURES} 个特征（当前 {int(n_features)} 个），不予拟合。",
        )
    if train_samples is not None and int(train_samples) < MIN_DL_SAMPLES:
        raise TorchModelError(
            "insufficient_samples_for_dl",
            f"轻量时序神经网络需要至少 {MIN_DL_SAMPLES} 条有效训练样本（当前 {int(train_samples)} 条），拒绝在小样本上过拟合。",
        )
    return torch


def build_causal_sequences(
    x_scaled_3d: np.ndarray,
    indices: np.ndarray,
    *,
    seq_len: int = DEFAULT_SEQ_LEN,
) -> np.ndarray:
    """为每个 (t, j) 样本构造严格因果历史序列窗口 [t - seq_len + 1 .. t]。"""
    arr = np.asarray(x_scaled_3d, dtype=np.float32)
    n_feat = arr.shape[2]
    win = max(2, int(seq_len))
    n_items = len(indices)
    out = np.zeros((n_items, win, n_feat), dtype=np.float32)
    for k in range(n_items):
        t = int(indices[k, 0])
        j = int(indices[k, 1])
        start = max(0, t - win + 1)
        seg = arr[start : t + 1, j, :]
        seg = np.where(np.isfinite(seg), seg, 0.0)
        out[k, win - len(seg) :, :] = seg
    return out


def _build_network(torch: Any, model_type: str, n_features: int, hidden_size: int) -> Any:
    nn = torch.nn

    class _CausalConv1dNet(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.pad = 2
            self.conv = nn.Conv1d(n_features, hidden_size, kernel_size=3, padding=0)
            self.act = nn.ReLU()
            self.drop = nn.Dropout(0.2)
            self.head = nn.Linear(hidden_size, 1)

        def forward(self, x: Any) -> Any:
            # x: (B, L, F) -> (B, F, L)，仅在左侧因果补零
            xt = x.transpose(1, 2)
            xt = nn.functional.pad(xt, (self.pad, 0))
            h = self.drop(self.act(self.conv(xt)))
            return self.head(h[:, :, -1]).squeeze(-1)

    class _CausalGruNet(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.gru = nn.GRU(
                input_size=n_features,
                hidden_size=hidden_size,
                num_layers=1,
                batch_first=True,
            )
            self.drop = nn.Dropout(0.2)
            self.head = nn.Linear(hidden_size, 1)

        def forward(self, x: Any) -> Any:
            out, _ = self.gru(x)
            last = self.drop(out[:, -1, :])
            return self.head(last).squeeze(-1)

    if model_type == "torch_conv1d":
        return _CausalConv1dNet()
    return _CausalGruNet()


class RollingTorchModel:
    """轻量受限 PyTorch 滚动时序回归封装（仅在满足样本与墙钟上限时运行）。"""

    def __init__(
        self,
        model_type: str,
        *,
        seq_len: int = DEFAULT_SEQ_LEN,
        hidden_size: int = DEFAULT_HIDDEN_SIZE,
        max_epochs: int = MAX_DL_EPOCHS,
        max_seconds: float = MAX_DL_WALL_SECONDS,
        batch_size: int = 128,
        lr: float = 1e-3,
        weight_decay: float = 1e-2,
        patience: int = 3,
        seed: int = 42,
    ) -> None:
        self.model_type = str(model_type or "").strip()
        self.seq_len = max(4, int(seq_len))
        self.hidden_size = max(4, int(hidden_size))
        self.max_epochs = min(MAX_DL_EPOCHS, max(1, int(max_epochs)))
        self.max_seconds = min(MAX_DL_WALL_SECONDS, max(1.0, float(max_seconds)))
        self.batch_size = max(16, int(batch_size))
        self.lr = float(lr)
        self.weight_decay = float(weight_decay)
        self.patience = max(1, int(patience))
        self.seed = int(seed)
        self.backend = self.model_type
        self.net_: Any = None
        self.torch_: Any = None
        self.feature_importances_: np.ndarray = np.zeros(0, dtype=float)
        self.param_count_: int = 0
        self.y_mean_: float = 0.0
        self.y_std_: float = 1.0

    def fit_fold(
        self,
        x_scaled_3d: np.ndarray,
        y_2d: np.ndarray,
        train_indices: np.ndarray,
        *,
        purge_bars: int = 1,
        started_at: float | None = None,
    ) -> RollingTorchModel:
        """在当前训练折因果序列上训练并做时间序 Early Stopping。"""
        n_train = len(train_indices)
        n_feat = int(x_scaled_3d.shape[2])
        torch = check_dl_preconditions(
            self.model_type,
            train_samples=n_train,
            n_features=n_feat,
        )
        self.torch_ = torch
        t_start = started_at if started_at is not None else time.monotonic()

        torch.manual_seed(self.seed)
        net = _build_network(torch, self.model_type, n_feat, self.hidden_size)
        param_count = int(sum(p.numel() for p in net.parameters()))
        if param_count > MAX_DL_PARAMS:
            raise TorchModelError(
                "dl_param_budget_exceeded",
                f"模型参数量 {param_count} 超过轻量上限 {MAX_DL_PARAMS}。",
            )
        self.param_count_ = param_count

        t_col = train_indices[:, 0]
        u_times = np.unique(t_col)
        val_t_cnt = max(4, int(round(len(u_times) * 0.2)))
        val_start_t = int(u_times[-val_t_cnt]) if len(u_times) > val_t_cnt + purge_bars else int(u_times[-1]) + 1
        in_tr_mask = t_col < (val_start_t - max(1, int(purge_bars)))
        in_va_mask = t_col >= val_start_t

        if int(np.sum(in_tr_mask)) < 32 or int(np.sum(in_va_mask)) < 8:
            in_tr_mask = np.ones(n_train, dtype=bool)
            in_va_mask = np.zeros(n_train, dtype=bool)

        tr_idx = train_indices[in_tr_mask]
        va_idx = train_indices[in_va_mask]

        y_tr_raw = np.asarray(y_2d[tr_idx[:, 0], tr_idx[:, 1]], dtype=np.float32)
        self.y_mean_ = float(np.mean(y_tr_raw))
        y_sd = float(np.std(y_tr_raw, ddof=0))
        self.y_std_ = y_sd if np.isfinite(y_sd) and y_sd > 1e-8 else 1.0
        y_tr = (y_tr_raw - self.y_mean_) / self.y_std_

        x_tr_seq = build_causal_sequences(x_scaled_3d, tr_idx, seq_len=self.seq_len)
        x_tr_t = torch.from_numpy(x_tr_seq)
        y_tr_t = torch.from_numpy(y_tr)

        has_val = len(va_idx) >= 8
        if has_val:
            y_va_raw = np.asarray(y_2d[va_idx[:, 0], va_idx[:, 1]], dtype=np.float32)
            y_va = (y_va_raw - self.y_mean_) / self.y_std_
            x_va_seq = build_causal_sequences(x_scaled_3d, va_idx, seq_len=self.seq_len)
            x_va_t = torch.from_numpy(x_va_seq)
            y_va_t = torch.from_numpy(y_va)
        else:
            x_va_t = None
            y_va_t = None

        optimizer = torch.optim.AdamW(net.parameters(), lr=self.lr, weight_decay=self.weight_decay)
        loss_fn = torch.nn.MSELoss()
        best_val = float("inf")
        best_state: dict[str, Any] | None = None
        stale = 0
        rng = np.random.default_rng(self.seed)

        for _epoch in range(self.max_epochs):
            if (time.monotonic() - t_start) > self.max_seconds:
                raise TorchModelError(
                    "train_timeout",
                    f"深度学习模型训练超时（超过 {self.max_seconds:.1f} 秒上限）。",
                )
            net.train()
            perm = rng.permutation(len(x_tr_seq))
            for start in range(0, len(perm), self.batch_size):
                batch_i = perm[start : start + self.batch_size]
                xb = x_tr_t[batch_i]
                yb = y_tr_t[batch_i]
                optimizer.zero_grad()
                pred = net(xb)
                loss = loss_fn(pred, yb)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0)
                optimizer.step()

            if has_val and x_va_t is not None and y_va_t is not None:
                net.eval()
                with torch.no_grad():
                    val_pred = net(x_va_t)
                    val_loss = float(loss_fn(val_pred, y_va_t).item())
                if val_loss < best_val - 1e-6:
                    best_val = val_loss
                    best_state = {k: v.detach().clone() for k, v in net.state_dict().items()}
                    stale = 0
                else:
                    stale += 1
                    if stale >= self.patience:
                        break

        if best_state is not None:
            net.load_state_dict(best_state)
        net.eval()
        self.net_ = net

        # 仅用训练集内部序列梯度显著性估算特征重要度（绝对不碰测试折）
        sal_src = x_va_t[:256] if (has_val and x_va_t is not None) else x_tr_t[:256]
        sal_in = sal_src.clone().detach().requires_grad_(True)
        out_sal = net(sal_in)
        out_sal.sum().backward()
        if sal_in.grad is not None:
            imp = sal_in.grad.detach().abs().mean(dim=(0, 1)).cpu().numpy().astype(float)
            s = float(np.sum(imp))
            self.feature_importances_ = (imp / s) if s > 0.0 else np.full(n_feat, 1.0 / n_feat)
        else:
            self.feature_importances_ = np.full(n_feat, 1.0 / n_feat)
        return self

    def predict_indices(
        self,
        x_scaled_3d: np.ndarray,
        indices: np.ndarray,
    ) -> np.ndarray:
        """对指定样本外索引产出预测打分（仅使用 <= t 的因果序列）。"""
        if self.net_ is None or self.torch_ is None:
            raise RuntimeError("RollingTorchModel 尚未完成训练。")
        if len(indices) == 0:
            return np.zeros(0, dtype=float)
        seq = build_causal_sequences(x_scaled_3d, indices, seq_len=self.seq_len)
        x_t = self.torch_.from_numpy(seq)
        self.net_.eval()
        with self.torch_.no_grad():
            pred = self.net_(x_t).cpu().numpy().astype(float)
        return pred * self.y_std_ + self.y_mean_
