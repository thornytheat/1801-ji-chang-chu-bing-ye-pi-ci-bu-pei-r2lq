import numpy as np


def deice_augment(matrix):
    deice_strength, deice_ice, deice_time, deice_volume = matrix[:,:4].T
    return np.column_stack((np.ones(len(matrix)), matrix, np.maximum(deice_ice-.60,0.)*deice_volume, (1.-deice_time)*deice_strength))


def train(x, y, censored):
    deice_design = deice_augment(x)
    deice_penalty = np.diag([0]+[.65]*x.shape[1]+[2.4,1.2])
    deice_parameters = np.linalg.solve(deice_design.T@deice_design+deice_penalty, deice_design.T@y)
    deice_residual = y-deice_design@deice_parameters
    return lambda matrix: deice_augment(matrix)@deice_parameters, {
        'intercept': float(deice_parameters[0]), 'coefficients': deice_parameters[1:].tolist(),
        'fit_mae': float(np.mean(np.abs(deice_residual))), 'ridge': .65,
    }
