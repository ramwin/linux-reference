# 网络与服务器

网络、DNS、HTTP、文件共享，以及实验室网络设备管理。完整站点目录见[全站目录](../contents.md)。

```{toctree}
:maxdepth: 1

./lab-network-topology-tools.md
./net网络.md
./bind9.md
./http.md
./http-status-codes.md
./nfs.md
./bbr.md
```

## 实验室网络设备管理

如果目标是「管住实验室里的交换机、路由器、服务器，自动出拓扑，再从子集生成虚拟网络」，直接看
[实验室网络：从真实设备到虚拟网络的闭环](./lab-network-topology-tools.md)。那篇把需求拆成两条链路：

| 链路 | 结论 |
| --- | --- |
| 真实设备 → 可视化拓扑 | 想要零台账就用 Topolograph（导 OSPF LSDB）；要物理图就用 NetBox + netbox-topology-views；要全自动发现就用 NetXMS |
| 拓扑意图 → 虚拟网络配置 | netlab 算地址和协议并生成全部设备配置，netlab-ui 提供浏览器画布 |
