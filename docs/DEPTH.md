# 深度登记 · AI/ML

## 功能模块

| 模块 ID | 职责 | 算法与约束 | 核心实现 | 独立测试 |
| --- | --- | --- | --- | --- |
| M1 | blend_ticket · 单据规范校验、同版冲突隔离和来源对账 | 机坪配液任务 | `src/glycol_watch/blend_ticket/service.py` | `tests/test_blend_ticket.py` |
| M2 | glycol_ledger · 按收件与标签成熟时点分别回放三套时间窗 | 机坪配液任务 | `src/glycol_watch/glycol_ledger/service.py` | `tests/test_glycol_ledger.py` |
| M3 | frost_curve · 按工艺派生指标、锁定训练窗口尺度和异常边界 | 机坪配液任务 | `src/glycol_watch/frost_curve/service.py` | `tests/test_frost_curve.py` |
| M4 | refill_fit · 训练主模型、逐单推断并留存可追溯参数 | 机坪配液任务 | `src/glycol_watch/refill_fit/service.py` | `tests/test_refill_fit.py` |
| M5 | mix_validation · 使用独立校准与留出窗，报告区间覆盖和历史基线 | 机坪配液任务 | `src/glycol_watch/mix_validation/service.py` | `tests/test_mix_validation.py` |
| M6 | tow_drift · 按历史分桶和工位构成报告分布变化 | 机坪配液任务 | `src/glycol_watch/tow_drift/service.py` | `tests/test_tow_drift.py` |
| M7 | tanker_load · 按多条状态约束和可用容量形成处置单 | 机坪配液任务 | `src/glycol_watch/tanker_load/service.py` | `tests/test_tanker_load.py` |
| M8 | dispatch_receipt · 原子签发、并发拦截和 CSV 守恒导出 | 机坪配液任务 | `src/glycol_watch/dispatch_receipt/service.py` | `tests/test_dispatch_receipt.py` |
| M9 | retest_quota · 按测量误差评估复测必要性、名额分配与试算版本 | 机坪配液任务 | `src/glycol_watch/retest_quota/service.py` | `tests/test_retest_quota.py` |

## 陷阱登记

| TRAP | 输入情况 | 设计 | 实现 | 测试锚点 |
| --- | --- | --- | --- | --- |
| TRAP-14 | 同修订版本冲突 | 显式边界验证与可定位回执 | `src/glycol_watch/blend_ticket/service.py` | `tests/test_blend_ticket.py::test_revision_collision_quarantines_both` |
| TRAP-19 | 异常证据优先于容量条件 | 显式边界验证与可定位回执 | `src/glycol_watch/tanker_load/service.py` | `tests/test_tanker_load.py::test_rule_order_is_explicit_when_failures_overlap` |
| TRAP-23 | 迟到记录只有收件后才可见 | 显式边界验证与可定位回执 | `src/glycol_watch/glycol_ledger/service.py` | `tests/test_glycol_ledger.py::test_event_and_receipt_must_both_be_visible` |
| TRAP-24 | 分配总量与剩余容量守恒 | 显式边界验证与可定位回执 | `src/glycol_watch/tanker_load/service.py` | `tests/test_tanker_load.py::test_default_reservation_reconciles` |
| TRAP-32 | 恒定观测列稳健缩放 | 显式边界验证与可定位回执 | `src/glycol_watch/frost_curve/service.py` | `tests/test_frost_curve.py::test_zero_spread_is_well_defined` |
| TRAP-42 | 未来修订隔离 | 显式边界验证与可定位回执 | `src/glycol_watch/glycol_ledger/service.py` | `tests/test_glycol_ledger.py::test_future_correction_cannot_reach_training` |
| TRAP-43 | 空正例平均精确率 | 显式边界验证与可定位回执 | `src/glycol_watch/mix_validation/service.py` | `tests/test_mix_validation.py::test_class_prior_never_explodes` |
| TRAP-44 | 分布外警戒转人工 | 显式边界验证与可定位回执 | `src/glycol_watch/frost_curve/service.py` | `tests/test_frost_curve.py::test_ood_can_veto_a_high_point_forecast` |
| TRAP-53 | 逐笔与批量推断一致 | 显式边界验证与可定位回执 | `src/glycol_watch/refill_fit/service.py` | `tests/test_refill_fit.py::test_batch_and_singleton_agree` |
| TRAP-54 | 上游变化更新预览指纹 | 显式边界验证与可定位回执 | `src/glycol_watch/dispatch_receipt/service.py` | `tests/test_dispatch_receipt.py::test_changed_input_rejects_old_preview` |
| TRAP-55 | 误差内换读数不改名单不占名额、名额按可避免短补排名 | 显式边界验证与可定位回执 | `src/glycol_watch/retest_quota/service.py` | `tests/test_retest_quota.py::test_irrelevant_ticket_never_takes_a_slot` |
| TRAP-56 | 停用区退出复测并让出名额 | 显式边界验证与可定位回执 | `src/glycol_watch/retest_quota/service.py` | `tests/test_retest_quota.py::test_disabled_area_exits_retest_and_frees_slots` |
| TRAP-57 | 晚到复测只进后续试算、不改已签发回执 | 显式边界验证与可定位回执 | `src/glycol_watch/retest_quota/service.py` | `tests/test_retest_quota.py::test_late_retest_only_affects_later_trial` |
| TRAP-58 | 上游版本更新后旧版复测与旧试算一并作废 | 显式边界验证与可定位回执 | `src/glycol_watch/retest_quota/service.py` | `tests/test_retest_quota.py::test_retest_for_stale_revision_is_ignored` |

## 对账与不变量规则

- 移动罐车剩余升数 = 已预留量 + 剩余量。
- 预览绑定输入数据、建模结果和容量参数。签发凭当前版本比较并返回可回放快照。
- 原始交付数量等于接收笔数和隔离笔数之和。
- 复测名额只计“误差内换读数会改变排车名单”的单据；停用区单据退出复测，名额顺延给可作业区。
- 试算绑定上游数据摘要、复测安排和已收件复测读数；任一项变化，旧试算作废，已签发回执不变。
