import math
import numpy as np
from .contracts import deice_Calibration


def deice_stable_probability(logits):
    return np.exp(-np.logaddexp(0.0, -np.asarray(logits, dtype=float)))


def deice_observed_pairs(pairs):
    return [(forecast, row.target) for forecast, row in pairs if row.target is not None and not row.censored]


def deice_residual_radius(residuals):
    residuals = sorted(float(abs(deice_error)) for deice_error in residuals)
    if not residuals:
        return 0.0
    deice_rank = min(len(residuals), math.ceil((len(residuals) + 1) * .80))
    return residuals[deice_rank - 1]


def deice_calibrate(pairs, classification):
    deice_known = deice_observed_pairs(pairs)
    if not deice_known:
        return deice_Calibration(0., 1., 1. if classification else 0., 0, 'NO_LABELS', classification)
    deice_estimated, deice_measured = np.asarray(deice_known, dtype=float).T
    if classification and len(set(deice_measured)) < 2:
        return deice_Calibration(0., 1., deice_residual_radius(deice_estimated-deice_measured), len(deice_known), 'SINGLE_CLASS', classification)
    if len(deice_known) < 8:
        return deice_Calibration(0., 1., deice_residual_radius(deice_estimated-deice_measured), len(deice_known), 'LOW_SUPPORT', classification)
    if classification:
        deice_limited = np.clip(deice_estimated, 1e-6, 1.-1e-6)
        logits = np.log(deice_limited / (1-deice_limited))
        deice_alternatives = []
        for deice_temp in (.70, .85, 1., 1.15, 1.4, 1.8):
            deice_probabilities = deice_stable_probability(logits / deice_temp)
            deice_alternatives.append((float(np.mean((deice_probabilities-deice_measured)**2)), abs(deice_temp-1.), deice_temp))
        deice_temperature = min(deice_alternatives)[2]
        deice_shaped = deice_stable_probability(logits / deice_temperature)
        deice_spread = float(np.var(deice_shaped))
        deice_slope = float(np.clip(np.mean((deice_shaped-deice_shaped.mean()) * (deice_measured-deice_measured.mean())) / (deice_spread+.022), .50, 1.35))
        deice_bias = float((deice_measured.mean() - deice_slope * deice_shaped.mean())*.65)
        # Keep the exported calibrator affine in raw probability and compare on the calibrator window.
        deice_candidate = np.clip(deice_bias+deice_slope*deice_estimated, 0., 1.)
        if np.mean((deice_candidate-deice_measured)**2) >= np.mean((deice_estimated-deice_measured)**2):
            deice_bias, deice_slope, deice_candidate = 0., 1., deice_estimated
        return deice_Calibration(deice_bias, deice_slope, deice_residual_radius(deice_candidate-deice_measured), len(deice_known), 'AFFINE_VALIDATED', True)
    deice_bias = float(np.median(deice_measured-deice_estimated))
    return deice_Calibration(deice_bias, 1., deice_residual_radius(deice_measured-deice_estimated-deice_bias), len(deice_known), 'RESIDUAL_VALIDATED', False)
