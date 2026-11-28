from dataclasses import asdict
from datetime import datetime
from pathlib import Path
import json
from .profile import deice_CLASSIFICATION, deice_BASE_CAPACITY
from .blend_ticket.service import deice_reconcile_delivery
from .glycol_ledger.contracts import deice_Clock
from .glycol_ledger.service import deice_for_decision, deice_revision_chain, deice_embargo_audit, deice_clock_diagnostics, deice_cutoff_comparison
from .frost_curve.service import deice_learn_geometry, deice_signal_row, deice_support_check, deice_perturbation_paths, deice_feature_quality, deice_summarize_feature_flags
from .refill_fit.service import deice_fit, deice_paired, deice_local_sensitivity, deice_measurement_uncertainty, deice_grouped_fit_effects, deice_attribution_breakdown, deice_scored_revisions, deice_low_high_accounts
from .mix_validation.service import deice_calibrate, deice_evaluate, deice_benchmark, deice_audit_residuals, deice_reliability_points, deice_choose_operating_threshold
from .tow_drift.service import deice_watch, deice_conditional_population, deice_isolate_mix, deice_paired_historical_reasons, deice_observable_shift_alerts
from .tanker_load.service import deice_build_plan, deice_judge, deice_affected, deice_reserve_sensitivity, deice_availability_impact
from .dispatch_receipt.service import deice_fingerprint
from .retest_quota.service import deice_retest_quota, deice_build_trial, deice_trial_stale, deice_clock_time
from .retest_quota.contracts import deice_RetestRecord

deice_DATA = Path(__file__).resolve().parents[2]/'sample_data'
deice_DEFAULT_INPUT = deice_DATA/'glycol_watch-business-export.csv'
deice_DEFAULT_CLOCK = deice_DATA/'decision-window.json'


class Session:
    def __init__(self, source=deice_DEFAULT_INPUT, specification=deice_DEFAULT_CLOCK):
        payload = Path(source).read_bytes()
        raw_clock = json.loads(Path(specification).read_text(encoding='utf-8'))
        self.clock = deice_Clock(*(datetime.fromisoformat(raw_clock[key]) for key in
                             ('opened','fit_end','calibration_end','scored')), raw_clock['embargo_hours'])
        self.source = deice_reconcile_delivery(payload)
        self.replay = deice_for_decision(self.source.rows,self.clock)
        deice_training = tuple(deice_signal_row(row) for row in self.replay.fit.booked)
        cal_rows = tuple(deice_signal_row(row) for row in self.replay.calibration.booked)
        audit_rows = tuple(deice_signal_row(row) for row in self.replay.audit.booked)
        self.training = deice_training
        self.audit = audit_rows
        self.calibration_rows = cal_rows
        self.by_reference = {row.reference:row for row in self.replay.live}
        self.live_signals = {row.reference:deice_signal_row(row) for row in self.replay.live}
        self.geometry = deice_learn_geometry(deice_training)
        self.model = deice_fit(deice_training)
        self.calibration = deice_calibrate(deice_paired(self.model,cal_rows),deice_CLASSIFICATION)
        baseline = deice_benchmark([row.target for row in deice_training if not row.censored],deice_CLASSIFICATION)
        self.validation = deice_evaluate(deice_paired(self.model,audit_rows),self.calibration,baseline,deice_CLASSIFICATION)
        self.shift = deice_watch(deice_training,tuple(self.live_signals.values()),self.geometry)
        self.candidates = tuple(deice_judge(ticket,self.live_signals[ticket.reference],self.calibration,
                                      deice_support_check(self.live_signals[ticket.reference],self.geometry,
                                                    {row.area for row in deice_training}),self.model)
                                for ticket in self.replay.live)
        self.data_key = deice_fingerprint({'payload':self.source.digest,'window':raw_clock,
                                     'estimator':self.model.describe(),'policy':'glycol_watch-1'})

    def evidence(self):
        return {'source': {'delivered':self.source.delivery_count,'accepted':len(self.source.rows),
                            'rejected':len(self.source.rejected),'digest':self.source.digest},
                'replay':deice_embargo_audit(self.replay),'validation':self.validation.public(),
                'model':self.model.describe(),'calibration':self.calibration.public(),
                'geometry':self.geometry.inspect(),'shift':self.shift.public(),'as_of':self.clock.scored.isoformat()}

    def diagnostics(self):
        incoming = tuple(self.live_signals.values())
        evaluation = deice_paired(self.model,self.audit)
        return {'timeline':deice_clock_diagnostics(self.source.rows,self.replay,self.clock),
                'training_support':deice_feature_quality(self.training,self.geometry),
                'training_residuals':deice_grouped_fit_effects(self.model,self.training),
                'projection_boundaries':deice_low_high_accounts(self.model,incoming),
                'shift_alerts':deice_observable_shift_alerts(incoming,self.training,self.geometry),
                'flagged_signals':deice_summarize_feature_flags(incoming,self.geometry,{row.area for row in self.training}),
                'residuals':deice_audit_residuals(evaluation,self.calibration),
                'reliability':deice_reliability_points(evaluation,self.calibration),
                'operating_threshold':deice_choose_operating_threshold(deice_paired(self.model,self.calibration_rows),self.calibration),
                'outlier_reasons':deice_paired_historical_reasons(incoming,self.geometry,self.training),
                'audited_records':deice_scored_revisions(self.model,self.audit),
                'conditional_drift':deice_conditional_population(self.shift,self.training,incoming),
                'composition':deice_isolate_mix(self.training,incoming),
                'capacity_sensitivity':deice_reserve_sensitivity(self.candidates,deice_BASE_CAPACITY,()),
                'area_impact':deice_availability_impact(self.candidates,deice_BASE_CAPACITY)}

    def preview(self, capacity=deice_BASE_CAPACITY, unavailable=()):
        scenario = {'capacity':capacity,'unavailable':sorted(set(unavailable))}
        plan = deice_build_plan(self.candidates,capacity,scenario['unavailable'])
        key = deice_fingerprint({'source':self.data_key,'scenario':scenario})
        return key, plan, scenario

    def document(self, capacity=deice_BASE_CAPACITY, unavailable=()):
        key,plan,scenario = self.preview(capacity,unavailable)
        return {'scenario':scenario,'fingerprint':key,'summary':plan.summary(),
                'queue':[item.public() for item in plan.queue], 'evidence':self.evidence()}

    def explain(self, reference):
        source = self.by_reference[reference]
        ticket = next(item for item in self.candidates if item.reference==reference)
        return {**ticket.public(),'record':source.public(),
                'revisions':deice_revision_chain(self.source.rows,reference,self.clock.scored),
                'sensitivity':deice_local_sensitivity(self.model,self.live_signals[reference]),
                'measurement_bounds':deice_measurement_uncertainty(self.model,deice_perturbation_paths(source,self.geometry)),
                'importance':deice_attribution_breakdown(self.model,self.live_signals[reference]),
                'cutoff_transition':deice_cutoff_comparison(self.source.rows,reference,self.clock.calibration_end,self.clock.scored)}

    def rejection_manifest(self):
        return [asdict(item) for item in self.source.rejected]

    def difference(self, capacity, unavailable):
        before = self.preview()[1]
        after = self.preview(capacity,unavailable)[1]
        return {'before':before.summary(),'after':after.summary(),'changed':deice_affected(before,after)}

    def _retest_quota(self, slots, capacity, unavailable):
        return deice_retest_quota(self.candidates,self.by_reference,self.geometry,{row.area for row in self.training},
                                  self.calibration,self.model,slots,capacity,unavailable)

    def retest(self, slots=0, capacity=deice_BASE_CAPACITY, unavailable=(), records=()):
        """安排本班复测，套用已收件读数重排后返回试算。"""
        quota = self._retest_quota(slots,capacity,unavailable)
        trial,retested = deice_build_trial(self.by_reference,self.clock.scored,self.data_key,quota,records)
        candidates = tuple(self._rejudge(retested[item.reference]) if item.reference in retested else item
                           for item in self.candidates)
        plan = deice_build_plan(candidates,capacity,unavailable)
        scenario = {'capacity':capacity,'unavailable':sorted(set(unavailable)),
                    'slots':slots,'trial':trial.fingerprint}
        return {'quota':quota.public(),'trial':trial.public(),
                'fingerprint':deice_fingerprint({'source':self.data_key,'scenario':scenario}),
                'summary':plan.summary(),'queue':[item.public() for item in plan.queue]}

    def retest_document(self, slots, capacity=deice_BASE_CAPACITY, unavailable=(), records=()):
        """把复测重排后的方案封装为可签发文书；指纹绑定试算。"""
        report = self.retest(slots,capacity,unavailable,records)
        scenario = {'capacity':capacity,'unavailable':sorted(set(unavailable)),
                    'slots':slots,'trial':report['trial']['fingerprint']}
        return {'scenario':scenario,'fingerprint':report['fingerprint'],'summary':report['summary'],
                'queue':report['queue'],'quota':report['quota'],'trial':report['trial'],
                'evidence':self.evidence()}

    def _rejudge(self, ticket):
        return deice_judge(ticket,deice_signal_row(ticket),self.calibration,
                           deice_support_check(deice_signal_row(ticket),self.geometry,
                                         {row.area for row in self.training}),self.model)

    def retest_stale(self, trial, slots=0, capacity=deice_BASE_CAPACITY, unavailable=()):
        """上游单据版本或复测安排变化后，旧试算作废。"""
        return deice_trial_stale(trial,self.data_key,self._retest_quota(slots,capacity,unavailable))

    @staticmethod
    def load_retest_records(path):
        """读取复测记录文件：JSON 数组，每项含 reference、revision、received、readings。"""
        raw = json.loads(Path(path).read_text(encoding='utf-8'))
        if not isinstance(raw,list):
            raise ValueError('复测记录须为 JSON 数组')
        deice_records = []
        for deice_entry in raw:
            try:
                deice_records.append(deice_RetestRecord(deice_entry['reference'],int(deice_entry['revision']),
                                                        deice_clock_time(deice_entry['received']),
                                                        tuple(float(v) for v in deice_entry['readings'])))
            except (KeyError,TypeError,ValueError) as deice_error:
                raise ValueError('复测记录字段非法') from deice_error
        return tuple(deice_records)
