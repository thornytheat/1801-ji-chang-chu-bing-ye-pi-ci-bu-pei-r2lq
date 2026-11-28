from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class deice_RetestRecord:
    """一条晚到的复测读数，按收件时点决定它能进入哪一次试算。"""
    reference: str
    revision: int
    received: datetime
    readings: tuple[float, float, float, float]

    def visible(self, at):
        return self.received <= at

    def payload(self):
        return (self.reference, self.revision, self.received, self.readings)


@dataclass(frozen=True, slots=True)
class deice_RetestNeed:
    """单张单据在测量误差内的排车敏感性。

    priority 是可避免短补升数（与 exposure 同值，作为排名主键）；
    displacement 是误差连带把同批可排车单据推入等车的升数，作风险而非收益。
    """
    reference: str
    area: str
    baseline_state: str
    request: int
    exposure: int
    displacement: int
    relevant: bool
    priority: float
    variants: int

    def public(self):
        return {'reference': self.reference, 'area': self.area, 'baseline_state': self.baseline_state,
                'request': self.request, 'exposure': self.exposure, 'displacement': self.displacement,
                'relevant': self.relevant, 'priority': round(self.priority, 8), 'variants': self.variants}


@dataclass(frozen=True, slots=True)
class deice_RetestSlot:
    """复测名额的一次落位；state 决定该单据本班是否复测。"""
    reference: str
    area: str
    exposure: int
    displacement: int
    priority: float
    relevant: bool
    state: str

    def public(self):
        return {'reference': self.reference, 'area': self.area, 'exposure': self.exposure,
                'displacement': self.displacement, 'priority': round(self.priority, 8),
                'relevant': self.relevant, 'state': self.state}


@dataclass(frozen=True, slots=True)
class deice_RetestQuota:
    slots: int
    capacity: int
    unavailable: tuple[str, ...]
    needs: tuple[deice_RetestNeed, ...]
    placements: tuple[deice_RetestSlot, ...]
    released: int

    def summary(self):
        deice_counts = {}
        for item in self.placements:
            deice_counts[item.state] = deice_counts.get(item.state, 0) + 1
        deice_allocated = [item for item in self.placements if item.state == 'allocated']
        return {'slots': self.slots, 'capacity': self.capacity, 'unavailable': list(self.unavailable),
                'states': deice_counts, 'allocated': len(deice_allocated),
                'covered_exposure': sum(item.exposure for item in deice_allocated),
                'collateral': sum(item.displacement for item in deice_allocated),
                'released': self.released}

    def public(self):
        return {'summary': self.summary(), 'needs': [item.public() for item in self.needs],
                'placements': [item.public() for item in self.placements]}


@dataclass(frozen=True, slots=True)
class deice_RetestTrial:
    """一次试算：绑定上游数据、复测安排与截至时点已收件的复测读数。"""
    as_of: datetime
    data_key: str
    arrangement: str
    applied: tuple[str, ...]
    fingerprint: str

    def public(self):
        return {'as_of': self.as_of.isoformat(), 'data_key': self.data_key,
                'arrangement': self.arrangement, 'applied': list(self.applied),
                'fingerprint': self.fingerprint}
