# 机场除冰液批次补配

罐车补配先核来源，再估足量并核实移动罐车可用容量。 工作台面向机场地服配液员，处理机坪配液任务和补配乙二醇。

```sh
docker compose up --build -d
docker compose exec -T app pytest -q
```

工作台 `http://localhost:18200`。按分区筛选，点选记录可展开四项实测、修订链和模型的局部响应。重算容量后导出对账 CSV，签发回执留存在本地数据卷。接口说明位于 `/docs`。

复测名额紧时，工作台按“误差内换读数会改变排车名单”筛出需要的单，再按可避免短补升数分配；名单不变的单不占名额，停用区单据退出后名额顺延。已签发回执为不可变快照，晚到读数只进后续试算。

```sh
docker compose exec -T app python -m glycol_watch.cli evidence
docker compose exec -T app python -m glycol_watch.cli compare --capacity 0
docker compose exec -T app python -m glycol_watch.cli retest --slots 3 --records sample_data/retest-readings.json
docker compose down
```

[使用手册](docs/OPERATIONS.md) · [字段和算法](docs/SPEC.md) · [模块和陷阱](docs/DEPTH.md)
