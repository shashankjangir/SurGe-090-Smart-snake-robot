"""Pure-numpy (mu/mu_w, lambda)-CMA-ES optimizer (Hansen, 2016) in normalized bounds."""
import math

import numpy as np


class CMAES:
    """Covariance Matrix Adaptation Evolution Strategy over box-bounded parameters."""

    def __init__(
        self,
        mean: np.ndarray,
        std: np.ndarray,
        low: np.ndarray,
        high: np.ndarray,
        pop_size: int = 24,
        elite_k: int | None = None,
    ) -> None:
        self.low = np.asarray(low, dtype=float)
        self.high = np.asarray(high, dtype=float)
        self.span = np.maximum(self.high - self.low, 1e-8)
        self.dim = len(self.low)
        self.pop_size = max(4, int(pop_size))
        self.mu = max(2, int(elite_k) if elite_k is not None else self.pop_size // 2)
        self.mu = min(self.mu, self.pop_size)

        # Normalize into [0, 1]^dim so parameters with different units share isotropic scale.
        self.mean = np.clip((np.asarray(mean, dtype=float) - self.low) / self.span, 0.0, 1.0)
        init_norm_std = np.clip(np.asarray(std, dtype=float) / self.span, 0.02, 0.5)
        self.sigma = float(np.mean(init_norm_std))
        self.C = np.diag((init_norm_std / max(self.sigma, 1e-6)) ** 2)
        self.p_sigma = np.zeros(self.dim, dtype=float)
        self.p_c = np.zeros(self.dim, dtype=float)

        raw_w = np.log(self.mu + 0.5) - np.log(np.arange(1, self.mu + 1, dtype=float))
        self.weights = raw_w / raw_w.sum()
        self.mu_eff = 1.0 / float(np.sum(self.weights ** 2))

        n = float(self.dim)
        self.c_sigma = (self.mu_eff + 2.0) / (n + self.mu_eff + 5.0)
        self.d_sigma = 1.0 + 2.0 * max(0.0, math.sqrt((self.mu_eff - 1.0) / (n + 1.0)) - 1.0) + self.c_sigma
        self.c_c = (4.0 + self.mu_eff / n) / (n + 4.0 + 2.0 * self.mu_eff / n)
        self.c_1 = 2.0 / ((n + 1.3) ** 2 + self.mu_eff)
        self.c_mu = min(1.0 - self.c_1, 2.0 * (self.mu_eff - 2.0 + 1.0 / self.mu_eff) / ((n + 2.0) ** 2 + self.mu_eff))
        self.chi_n = math.sqrt(n) * (1.0 - 1.0 / (4.0 * n) + 1.0 / (21.0 * n * n))
        self._gen = 0
        self._B = np.eye(self.dim, dtype=float)
        self._D = np.sqrt(np.diag(self.C))
        self._invsqrt_C = np.diag(1.0 / np.maximum(self._D, 1e-8))

    def _update_eigensystem(self) -> None:
        sym = 0.5 * (self.C + self.C.T)
        eigvals, eigvecs = np.linalg.eigh(sym)
        eigvals = np.maximum(eigvals, 1e-12)
        self._D = np.sqrt(eigvals)
        self._B = eigvecs
        self._invsqrt_C = eigvecs @ np.diag(1.0 / self._D) @ eigvecs.T

    def ask(self, rng: np.random.Generator) -> np.ndarray:
        """Sample pop_size box-clamped candidate vectors in original parameter units."""
        z = rng.standard_normal(size=(self.pop_size, self.dim))
        y = z @ np.diag(self._D) @ self._B.T
        x_norm = np.clip(self.mean + self.sigma * y, 0.0, 1.0)
        return self.low + x_norm * self.span

    def mean_vector(self) -> np.ndarray:
        """Return current distribution mean in original parameter units."""
        return np.clip(self.low + self.mean * self.span, self.low, self.high)

    def tell(self, candidates: np.ndarray, scores: np.ndarray) -> np.ndarray:
        """Update mean, step-size, and full covariance from evaluated candidates (maximizing score)."""
        self._gen += 1
        order = np.argsort(scores)[::-1][: self.mu]
        x_norm = (np.asarray(candidates, dtype=float)[order] - self.low) / self.span
        old_mean = self.mean.copy()
        self.mean = np.clip(np.sum(self.weights[:, None] * x_norm, axis=0), 0.0, 1.0)

        y_w = (self.mean - old_mean) / max(self.sigma, 1e-8)
        self.p_sigma = (1.0 - self.c_sigma) * self.p_sigma + math.sqrt(self.c_sigma * (2.0 - self.c_sigma) * self.mu_eff) * (self._invsqrt_C @ y_w)

        norm_p_sigma = float(np.linalg.norm(self.p_sigma))
        h_sig = 1.0 if (norm_p_sigma / math.sqrt(max(1e-12, 1.0 - (1.0 - self.c_sigma) ** (2 * self._gen)))) < (1.4 + 2.0 / (self.dim + 1.0)) * self.chi_n else 0.0
        self.p_c = (1.0 - self.c_c) * self.p_c + h_sig * math.sqrt(self.c_c * (2.0 - self.c_c) * self.mu_eff) * y_w

        y_k = (x_norm - old_mean[None, :]) / max(self.sigma, 1e-8)
        rank_mu = np.einsum("k,ki,kj->ij", self.weights, y_k, y_k)
        delta_h = (1.0 - h_sig) * self.c_c * (2.0 - self.c_c)
        self.C = (
            (1.0 - self.c_1 - self.c_mu) * self.C
            + self.c_1 * (np.outer(self.p_c, self.p_c) + delta_h * self.C)
            + self.c_mu * rank_mu
        )
        self.sigma = float(np.clip(self.sigma * math.exp((self.c_sigma / self.d_sigma) * (norm_p_sigma / self.chi_n - 1.0)), 1e-3, 0.6))
        self._update_eigensystem()
        return self.mean_vector()
