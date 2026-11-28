from statistics import mean, median
from .service import deice_paired


def deice_error_band(model, rows):
    deice_guesses = deice_paired(model,rows)
    deice_errors = sorted(abs(prediction-deice_record.target) for prediction,deice_record in deice_guesses if deice_record.target is not None and not deice_record.censored)
    if not deice_errors:
        return {'count':0,'mean':None,'median':None,'maximum':None}
    return {'count':len(deice_errors),'mean':mean(deice_errors),'median':median(deice_errors),'maximum':deice_errors[-1]}


def deice_stable_slice(model, rows):
    deice_bulk = deice_paired(model,rows)
    deice_worst = max((abs(prediction-model.predict(item.number)) for prediction,item in deice_bulk),default=0.)
    return {'samples':len(deice_bulk),'singleton_delta':deice_worst,'passed':deice_worst<=1e-8}
