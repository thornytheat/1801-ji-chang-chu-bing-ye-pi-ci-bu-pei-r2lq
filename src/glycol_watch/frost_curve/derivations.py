from .contracts import deice_Signals

deice_FEATURE_NAMES = ('glycol', 'icing', 'holdover', 'volume', 'dilution_need', 'frost_delay', 'available_reserve', 'freeze_exposure')


def deice_derive(values):
    deice_glycol, deice_icing, deice_holdover, deice_volume = deice_scaled_inputs(values)
    deice_dilution_need = 1-deice_glycol
    deice_frost_delay = deice_icing*(1-deice_holdover)
    deice_available_reserve = deice_volume*deice_glycol
    deice_freeze_exposure = deice_icing+deice_holdover*deice_volume
    return (deice_glycol, deice_icing, deice_holdover, deice_volume,
            deice_dilution_need, deice_frost_delay, deice_available_reserve, deice_freeze_exposure)


def deice_signal_row(ticket):
    deice_derived = deice_derive(ticket.readings)
    return deice_Signals(ticket.reference, ticket.area, deice_derived, ticket.readings, ticket.outcome, ticket.censored)


def deice_scaled_inputs(values):
    deice_glycol, deice_icing, deice_holdover, deice_volume = values
    deice_glycol_fraction = (deice_glycol - 18.) / (42. - 18.)
    deice_icing_fraction = (deice_icing - 1.) / (14. - 1.)
    deice_holdover_fraction = (deice_holdover - 12.) / (48. - 12.)
    deice_volume_fraction = (deice_volume - 22.) / (64. - 22.)
    return deice_glycol_fraction, deice_icing_fraction, deice_holdover_fraction, deice_volume_fraction


def deice_feature_facts(values):
    deice_normalized = deice_scaled_inputs(values)
    deice_calculated = deice_derive(values)
    return [{'field': name, 'raw': raw, 'position': round(deice_pos, 4), 'derived': round(deice_mix, 5)}
            for name, raw, deice_pos, deice_mix in zip(deice_FEATURE_NAMES[:4], values, deice_normalized, deice_calculated[4:], strict=True)]
