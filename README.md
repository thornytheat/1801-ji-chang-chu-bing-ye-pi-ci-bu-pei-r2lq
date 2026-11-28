# 机场除冰液批次补配

罐车补配先核来源，再估足量并核实移动罐车可用容量。 工作台面向机场地服配液员，处理机坪配液任务和补配乙二醇。

```sh
docker compose up --build -d
docker compose exec -T app pytest -q
```

工作台 `http://localhost:18200`。按分区筛选，点选记录可展开四项实测、修订链和模型的局部响应。重算容量后导出对账 CSV，签发回执留存在本地数据卷。接口说明位于 `/docs`。

```sh
docker compose exec -T app python -m glycol_watch.cli evidence
docker compose exec -T app python -m glycol_watch.cli compare --capacity 0
docker compose down
```

[使用手册](docs/OPERATIONS.md) · [字段和算法](docs/SPEC.md) · [模块和陷阱](docs/DEPTH.md)
