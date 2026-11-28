from glycol_watch.frost_curve.derivations import deice_derive,deice_scaled_inputs
from glycol_watch.tanker_load.service import deice_demand_and_limits

import pytest

deice_READINGS = (30.0, 7.5, 30.0, 43.0)


def test_dilution_need_at_working_midpoint():
    deice_actual = deice_derive(deice_READINGS)[4]
    assert deice_actual == pytest.approx(0.5)
    assert deice_scaled_inputs(deice_READINGS)[0] == pytest.approx(0.5)
    assert deice_derive(deice_READINGS)[0] == pytest.approx(0.5)

def test_frost_delay_at_working_midpoint():
    deice_actual = deice_derive(deice_READINGS)[5]
    assert deice_actual == pytest.approx(0.25)
    assert deice_scaled_inputs(deice_READINGS)[1] == pytest.approx(0.5)
    assert deice_derive(deice_READINGS)[1] == pytest.approx(0.5)

def test_available_reserve_at_working_midpoint():
    deice_actual = deice_derive(deice_READINGS)[6]
    assert deice_actual == pytest.approx(0.25)
    assert deice_scaled_inputs(deice_READINGS)[2] == pytest.approx(0.5)
    assert deice_derive(deice_READINGS)[2] == pytest.approx(0.5)

def test_freeze_exposure_at_working_midpoint():
    deice_actual = deice_derive(deice_READINGS)[7]
    assert deice_actual == pytest.approx(0.75)
    assert deice_scaled_inputs(deice_READINGS)[3] == pytest.approx(0.5)
    assert deice_derive(deice_READINGS)[3] == pytest.approx(0.5)


def test_tanker_load_independent_dimension_capacity():
    deice_required, deice_minutes, threshold, deice_rank, deice_flags = deice_demand_and_limits(deice_READINGS,11.,(4.,16.))
    assert deice_required == pytest.approx(10.55)
    assert deice_minutes == 32
    assert deice_required > 0 and deice_minutes > 0
    assert not deice_flags and deice_rank > 0

def test_frost_curve_source_boundaries():
    deice_floor, deice_ceiling = (18.0, 1.0, 12.0, 22.0), (42.0, 14.0, 48.0, 64.0)
    assert deice_scaled_inputs(deice_floor) == (0.,0.,0.,0.)
    assert deice_scaled_inputs(deice_ceiling) == (1.,1.,1.,1.)
    assert len(deice_derive(deice_floor)) == len(deice_derive(deice_ceiling)) == 8
