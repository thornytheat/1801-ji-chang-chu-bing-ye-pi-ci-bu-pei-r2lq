import numpy as np
from .contracts import deice_FeatureShift


def deice_hist_counts(values, cuts):
    deice_assignments = np.searchsorted(cuts, values, side='right')
    return np.bincount(deice_assignments, minlength=len(cuts)+1)


def deice_fit_breaks(values):
    if not len(values):
        raise ValueError('漂移参考窗为空')
    source = np.asarray(values, dtype=float)
    raw = np.quantile(source, [.10,.25,.5,.75,.90])
    if np.ptp(source)<1e-9:
        deice_center = float(source[0])
        return (deice_center-max(1e-8, abs(deice_center)*1e-7), deice_center+max(1e-8, abs(deice_center)*1e-7))
    return tuple(float(deice_bound) for deice_bound in np.unique(raw) if source.min() < deice_bound < source.max())


def deice_stabilized_distribution(counts):
    deice_padded = np.asarray(counts, dtype=float) + .5
    return deice_padded / deice_padded.sum()


def deice_psi(reference_counts, live_counts):
    if not sum(live_counts):
        return 0.0
    deice_ref = deice_stabilized_distribution(reference_counts)
    deice_new = deice_stabilized_distribution(live_counts)
    return float(np.sum((deice_new-deice_ref)*np.log(deice_new/deice_ref)))


def deice_column_shift(name, train, live):
    cuts = deice_fit_breaks(train)
    deice_old = deice_hist_counts(train, cuts)
    deice_new = deice_hist_counts(live, cuts)
    return deice_FeatureShift(name, deice_psi(deice_old,deice_new), len(train), len(live),
                        tuple(int(v) for v in deice_old), tuple(int(v) for v in deice_new), cuts)
