"""Shared pieces for the 30 Nov sweeps. Imports the existing model code unchanged (see PROTOCOL.md).
Desktop simulation on a software model: verification on a model, not clinical validation.
"""
import sys
sys.dont_write_bytecode = True
import os
import numpy as np

ROB = os.environ.get("TWINCARE_ROBUSTNESS", "full/robustness")
sys.path.insert(0, ROB)
import common as c          # noqa: E402  (adds analysis/ to the path)
from common import b, vp    # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = dict(K=100.0, theta=120.0, tau=180.0, adapt=False)   # report DT values, twin updates off
BOOT_SEED, NB = 20261130, 2000
_POP = None


def pop():
    global _POP
    if _POP is None:
        _POP, _ = c.population()
    return _POP


class TwinRuleFixed(b.TwinRule):
    """Report Equation eq:rule on the bench twin's forecast: exactly one step when the forecast leaves the band."""
    name = "twin rule, fixed step"

    def propose(self, u, m):
        fc = self.twin.forecast_ss(m, u)
        if b.LOW <= fc <= b.HIGH:
            return None
        v = u + b.MAX_STEP if fc < b.LOW else u - b.MAX_STEP
        v = max(vp.DOSE_MIN, min(vp.DOSE_MAX, v))
        return v if abs(v - u) >= b.GRID / 2 else None


def loop_low(tm, doses, window=600):
    """Seconds with MAP < 65 within `window` s after a dose decrease made by the loop; and direction reversals."""
    tm = np.asarray(tm); d = np.asarray(doses)
    dd = np.diff(d, prepend=d[0])
    dec = dd < -1e-9
    idx = np.flatnonzero(dec)
    recent = np.zeros(len(d), bool)
    for i in idx:
        recent[i:i + window] = True
    low = (tm < b.LOW) & recent
    s = np.sign(dd[np.abs(dd) > 1e-9])
    rev = int((s[1:] != s[:-1]).sum()) if len(s) > 1 else 0
    return int(low.sum()), rev


def boot_mean(x, seed=BOOT_SEED, n=NB):
    x = np.asarray(x, float)
    rng = np.random.default_rng(seed)
    m = np.array([x[rng.integers(0, len(x), len(x))].mean() for _ in range(n)])
    return dict(mean=float(x.mean()), lo=float(np.percentile(m, 2.5)), hi=float(np.percentile(m, 97.5)), n=int(len(x)))
