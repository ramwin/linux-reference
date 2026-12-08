# 实验室网络：从真实设备到虚拟网络的闭环

```{contents}
:depth: 2
:local:
```

## 一、把需求拆成两条链路

你要的是两个方向相反的动作，它们在**同一份拓扑描述文件**处汇合：

```
链路 A：真实设备 ──▶ 可视化拓扑         （坍缩：把网上的东西记录成数据）
链路 B：拓扑意图 ──▶ 虚拟网络配置        （展开：把数据变成配置和网络）
                  ▲
                  └── 枢纽：一份 YAML
```

**这就是整个选型的核心结论**：不要找一个「能同时做两件事」的软件，因为不存在。要选的是**一个 YAML 规范**作为枢纽，左边找能写它的工具，右边找能读它的工具。

| 链路 | 你要的 | 本质 | 有现成开源吗 |
| --- | --- | --- | --- |
| A | 根据已有设备生成可视化拓扑 | 采集数据 → 建图 | 有，但取决于你采的是哪类数据（见第三节） |
| B | 用户输入拓扑 → 自动生成虚拟网络配置 | 意图 → 地址/协议/配置/部署 | 有，**netlab 是唯一成熟的** |

## 二、结论：分链路选，别想一个

| 需求 | 选它 | 一句话理由 |
| --- | --- | --- |
| 立刻看到自己实验室的 L3 拓扑 | **Topolograph** | 一台路由器导一条 OSPF LSDB，全网图就出来了，不需要录任何台账 |
| 自动 L2/L3 发现 + 图 + 路径追踪 | **NetXMS** | GPLv2，LLDP/CDP/FDB/ARP/路由表全采，自带 OSPF 感知的图 |
| 长期台账 + 物理拓扑 | **NetBox 4.7 + netbox-topology-views 5.0.3** | 生态最大，图最好用 |
| 台账 + 任务编排 + 给别人用 | **Nautobot 3.x + Device Onboarding** | Jobs 框架就是为「点按钮跑流程」设计的 |
| **输入拓扑 → 自动生成虚拟网络配置** | **netlab + netlab-ui** | 画布画完 → 算 IP/协议 → 生成全部设备配置 → 一键起容器 |
| 只要布线、不要协议 | containerlab + TopoViewer | 更快更轻，但不管 IP 和路由协议 |
| 要 K8s 上多租户弹性起 lab | KNE | Google 出品，拓扑 → Pod |

**推荐主线**：

```
Topolograph（先看图）→ NetBox（做台账）→ netlab + netlab-ui（做虚拟网络）
```

先把「图」这件事用零成本的 Topolograph 验证掉，确认你的设备能吐出 LSDB；再决定要不要上 NetBox 这种重台账；最后把虚拟网络交给 netlab。**顺序反过来会浪费很多时间**——没有台账就上 NetBox，光录设备就能耗掉两周。

## 三、链路 A：从已有设备生成可视化拓扑

### 3.1 关键认知：三种数据源，三种工具

「根据已有设备生成拓扑」这句话，取决于你从设备上**采什么**。这决定了工具的选型，也决定了图能画到什么程度。

| 数据源 | 怎么采 | 能画什么 | 工具 | 台账依赖 |
| --- | --- | --- | --- | --- |
| **线缆记录**（cable） | 人工录 / 发现器写回 | 物理拓扑、机柜视图 | netbox-topology-views | 必须有台账 |
| **LLDP/CDP + FDB + ARP** | SNMP/SSH 现场采 | 物理拓扑，可端到端穿透 | NetXMS、Netdisco、netbox-facts | 低 |
| **OSPF/IS-IS LSDB** | 任一台设备导一条命令 | **L3 逻辑拓扑**、最短路、故障演练 | **Topolograph** | **零** |
| **配置文本** | 抓 running-config | L3 拓扑 + ACL/策略 | Batfish | 低 |

最容易被忽略的是第三行：**你不需要任何台账，也不需要任何线缆记录，只要一台路由器能导出 LSDB，就能画出整个 OSPF 域的拓扑。** 这是「根据已有设备生成可视化拓扑」成本最低的路径，值得第一周就试。

### 3.2 工具对比

| 工具 | 语言/栈 | 数据来源 | 图 | 部署 | 状态（2026-12） |
| --- | --- | --- | --- | --- | --- |
| **Topolograph** | Python/Web | OSPF/IS-IS LSDB（上传或流式） | 交互式，支持最短路/备份路径、链路代价规划 | 有 docker 版 | 活跃，180+ star，最近仍在更新 |
| **NetXMS** | C++/Java | LLDP、CDP、FDB、ARP、路由表、STP | L2/L3 图 + 逐跳路径追踪，OSPF 感知 | 自托管 | 7.0.5（2026-11-25），GPLv2，节点不限 |
| **NetBox + netbox-topology-views** | Django/Python | cable | 交互图，坐标组多套布局，导出 PNG/draw.io | docker | 5.0.3（2026-11-20），只配 NetBox 4.7.X |
| Netdisco | Perl | LLDP/CDP/ARP/MAC | 拓扑页 | 自托管 | 成熟，API 弱 |
| LibreNMS | PHP | SNMP + LLDP/CDP | Network Map（不稳） | 自托管 | 监控强、拓扑弱 |
| SuzieQ | Python/React | 多厂商采集 | 拓扑/路径查询，Streamlit GUI，REST API | pip/docker | 开源网络可观测性代表项目 |
| netbox-service-canvas | Django/JS | NetBox 数据 | 拖拽画布 + 影响分析 | 插件 | 新，0.3.x |

### 3.3 推荐组合

- **只想要 L3 图**：Topolograph。一条命令：

  ```text
  # 在任意一台 OSPF 路由器上
  show ip ospf database            # Cisco / 部分国产设备
  display ospf lsdb                # Huawei / H3C

  # 输出粘进 Topolograph（或上传文件），出图
  ```

- **想要物理图 + 长期台账**：NetBox + topology-views，线缆靠 LLDP 发现写回（见第六节脚本）。
- **不想碰台账、要全自动**：NetXMS 当发现和画图引擎，NetBox 当台账，两者用 API 对接。

## 四、链路 B：输入拓扑 → 自动生成虚拟网络配置

### 4.1 「输入」有三种入口，先想清楚要哪种

| 入口 | 用户体验 | 适合 | 代表 |
| --- | --- | --- | --- |
| **画布拖拽** | 拖节点、拉线，所见即所得 | 给不熟 CLI 的人用 | netlab-ui、containerlab TopoViewer、GNS3 |
| **写 YAML** | 文本、可 diff、可版本控制 | 自己用、进 CI | netlab、containerlab、KNE |
| **从真实设备子集导出** | 勾选几台机器 → 自动生成 | **你这次的核心诉求** | NetBox API + 脚本 → netlab YAML |

**最实用的组合是第三种 + 第一种**：从真实设备里勾选子集自动生成初始 YAML，再在画布上微调。纯手工画 50 个节点会疯掉。

### 4.2 工具对比（这一节是重点）

| 工具 | 输入 | 输出 | 自动算地址/协议 | GUI | 成熟度 | 硬伤 |
| --- | --- | --- | --- | --- | --- | --- |
| **netlab** | YAML 意图（节点+链路+模块） | **全部设备配置** + containerlab/libvirt 定义 + Ansible inventory | ✅ IP、OSPF、BGP、IS-IS、EIGRP、RIP 全自动 | CLI | 成熟，长期迭代 | 不与 NetBox 集成 |
| **netlab-ui** | 画布 / YAML | 同上（驱动 netlab） | ✅ 同上 | ✅ Web + 桌面 + 容器 | **Alpha 0.0.4** | 单维护者，新 |
| containerlab + TopoViewer | 画布 / YAML | clab.yml + 起容器 + 链路 | ❌ 只布线 | ✅ Web/桌面/VS Code | 成熟 | 不管 IP 和协议 |
| KNE | topology.textproto / YAML | K8s Pod + 厂商仿真 | 部分（gNMI 下发） | ❌ | 中 | 要 K8s + 厂商镜像 |
| GNS3 | GUI 拖拽 | VM/容器 | ❌ 靠模板 | ✅ | 成熟 | 单机、难规模化 |
| Cisco CML | YAML/GUI | 官方镜像 | 部分 | ✅ | 商业 | 只有 Cisco |
| Kathará / Mininet | 脚本 | 容器网络 | ❌ | ❌ | 学术 | 只有 Linux |

### 4.3 为什么 netlab 是这条链路唯一成熟的答案

`netlab create` 读一份 YAML，做三件事：

1. **算地址**：按 `addressing` 池自动分配管理网、环回口、点对点网段。
2. **算协议**：声明 `module: [ospf, bgp]`，它自动生成 OSPF 进程、区域、BGP 邻居、AS 号、router-id。
3. **生成配置**：为每个节点生成**完整的设备配置**（2026.01 版本重写了配置生成流程），再通过 bash 脚本或 Ansible playbook 下发。

而且**一个 YAML 能换三种执行后端**：

| provider | 跑什么 | 用途 |
| --- | --- | --- |
| `clab` | 容器化 NOS（FRR、SR Linux、cEOS…） | 秒级起停，做功能测试 |
| `libvirt` | VM 镜像（vMX、IOSv、CSR…） | 要真厂商行为 |
| `external` | **真实设备** | 同一份拓扑，先在仿真验证再下发真机 |

第三行是关键：`external` provider 意味着「输入拓扑 → 生成配置」这条链路**不只能生成虚拟网络的配置，还能生成真实设备的配置**。你的两个诉求在这个工具里是同一件事。

再加两条：

- `netlab validate` 内置验证测试（拓扑里写断言，跑完给 pass/fail）——和你做测试平台的诉求直接对上。
- 产物是标准的 containerlab 文件 + Ansible inventory，**可以脱离 netlab 使用**，不会把你锁死。

### 4.4 netlab-ui：把「画拓扑」变成浏览器里的操作

这是 2026 年才出现的项目（PyPI 0.0.4，2026-11-24，Apache-2.0），但已经被收进 netlab 官方文档的 extool 列表。它把 netlab 的命令行能力包成了 Web UI：

| 能力 | 说明 |
| --- | --- |
| 画布编辑 | 拖节点、拉链路，画布引擎来自 containerlab 的 clab-ui；同时可切分屏改 YAML |
| 节点编辑器 | 选设备型号、模块、自定义配置，**实时预览 netlab 将要生成的那份配置** |
| 一键部署 | Deploy 后看 netlab/containerlab/Ansible 的实时输出 |
| 浏览器 shell | 每个节点一个终端，相当于 `netlab connect` |
| 批量执行 | 对一组节点跑同一条命令，逐节点收结果 |
| Lenses | 同一个 lab 切换物理连线/地址/路由/服务/路径/实时流量六种视图 |
| 故障注入 | 点链路菜单就能 down / 加延迟 / 加丢包，看协议怎么收敛 |
| 验证 | 跑 `netlab validate`，再加链路故障测试，出 pass/fail 判定 |
| 监控 | 内置 monitoring 插件，BGP/OSPF 状态对照拓扑，Grafana 嵌在标签页 |
| 配置漂移 | 快照每台设备 running-config，手动改过之后出 per-device diff |
| 报告 | 地址表、BGP、OSPF、接线报告，可导出 |
| **接 AI Agent** | 接 Claude Code / Codex / Copilot / Kiro 或任意 MCP 工具，Agent 提改动、你在画布上 review diff |

最后一行对你特别有价值：**它自带「Agent 提案 → 人工 review diff」的交互**，正好是多 Agent 协作测试平台需要的形态。

安装（三种任选）：

```bash
# 1) 官方脚本
curl -fsSL https://raw.githubusercontent.com/Muddyblack/netlab-ui/main/packaging/install.sh | bash
netlab-ui                      # http://127.0.0.1:8000

# 2) pipx
pipx install "netlab-ui[netlab]"   # 连 netlab + Ansible 一起装
netlab-ui

# 3) 容器（用宿主机的 netlab 和 containerlab）
docker compose -f https://github.com/Muddyblack/netlab-ui.git up -d
```

**风险要讲清楚**：0.0.x、单维护者、Alpha。适合内部用，不适合直接交付给别人当产品。如果这条 UI 挂了，底下的 YAML 和 netlab 命令行都还在，不会丢东西。

## 五、完整闭环：四档方案

### 方案 L0：只看图（半天）

```text
交换机/路由器 ──LSDB──▶ Topolograph ──▶ L3 拓扑图
```

零台账、零发现器。验收：能画出你实验室的 OSPF/IS-IS 域。

**如果这一步就跑不通**（设备不支持导 LSDB、或全是静态路由），直接跳到 L1，别在 L0 上耗。

### 方案 L1：台账 + 物理图（1–2 周）

```text
设备 ──SNMP/SSH──▶ 发现器 ──▶ NetBox(cable) ──▶ topology-views 图
```

组成：NetBox 4.7 + netbox-topology-views 5.0.3 + LLDP 写回脚本（第六节）。

### 方案 L2：闭环（推荐，+1–2 周）

```text
     ┌──────────── NetBox（台账）────────────┐
     │  device / interface / cable / ip       │
     └───────┬────────────────────┬───────────┘
             │ topology-views     │ API 勾选子集
             ▼                    ▼
        可视化拓扑图          topology.yml
                                  │
                                  ▼
                    ┌─────────────────────────┐
                    │ netlab + netlab-ui       │
                    │ 算地址 / 算协议 / 生成配置 │
                    └───────┬─────────┬───────┘
                            ▼         ▼
                     containerlab   external provider
                     （虚拟网络）     （真实设备）
```

这一档就是你说的「指定部分机器生成一个新的虚拟拓扑网络」的完整实现。关键动作只有一个：**把「子集」定义成一个 tag**，其余全是 API 调用。

### 方案 L3：平台化（1–2 月，只在要给别人用时做）

把 L2 里的「勾选 → 生成 → 部署」包成 Nautobot 的 Job：

- 用户在 Nautobot UI 里选设备（原生过滤器）
- 点 Job 按钮 → 后台生成 YAML → 调 netlab → 回写结果
- 自带权限、审计日志、API

Nautobot 的 Jobs 框架就是 Django 的后台任务，写一个 `Job` 类即可，不用另起服务。

### 方案 L4：K8s 化（按需）

- **KNE**：Google 的 Kubernetes Network Emulation，拓扑（textproto/YAML）→ Pod + 厂商仿真（Arista cEOS、Cisco XRd、Nokia SR Linux、Juniper cRPD）。适合要弹性、多租户、多机的场景，代价是要维护 K8s 集群和厂商仿真容器。
- **clabernetes**：containerlab 的 K8s 控制器，把 lab 里的每个节点跑成一个 Pod。
- **LTB（Lab Topology Builder）**：学术项目，K8s 后端 + API，思路和你要的一样，但 2023 年后基本停更，只当参考架构看。

这三条都别在 L2 跑通之前碰。

## 六、可照抄的实例

### 6.1 最小 netlab 拓扑：输入意图，自动生成配置

```yaml
# topology.yml
defaults:
  device: frr
  provider: clab

module: [ ospf, bgp ]

nodes:
  r1:
    bgp.as: 65000
  r2:
    bgp.as: 65000
  sw1:
    device: frr
  srv1:
    device: linux
    image: python:3.12

links:
  - r1-r2
  - r1-sw1
  - sw1-srv1
```

```bash
netlab create topology.yml     # 生成全部设备配置 + clab.yml + Ansible inventory
netlab up                      # 起容器并下发配置
netlab validate                # 跑拓扑里定义的验证
netlab down
```

`netlab create` 之后你会看到每个节点一份完整配置——OSPF 进程、区域、BGP 邻居、router-id、接口地址，全是它算的。这就是「自动生成虚拟网络配置」。

### 6.2 netlab-ui 一条命令起

```bash
pipx install "netlab-ui[netlab]"
netlab-ui          # 打开 http://127.0.0.1:8000
```

在 Settings → Environment 里确认它找到的 netlab 路径，然后画布上拖节点、拉线，切到 YAML 分屏看生成的内容，点 Deploy。

### 6.3 从 NetBox 勾选子集 → topology.yml

用 tag 定义「子集」：在 NetBox UI 里给要进仿真的机器打 `sim-a` 标签。

```python
# nb2netlab.py —— 角色映射表按你的实验室改
import sys, pynetbox, yaml

ROLE_MAP = {"router": "frr", "switch": "frr", "server": "linux"}

nb = pynetbox.api("http://netbox.example.com", token="...")
tag = sys.argv[1]

devices = list(nb.dcim.devices.filter(tag=tag))
by_id = {d.id: d.name for d in devices}
nodes = {d.name: {"device": ROLE_MAP.get(d.role.slug, "linux")} for d in devices}

links = []
for c in nb.dcim.cables.filter(device_id=list(by_id)):
    a, b = c.a_terminations[0], c.b_terminations[0]
    if a.device.id in by_id and b.device.id in by_id:
        links.append([f"{by_id[a.device.id]}-{by_id[b.device.id]}"])

out = {"defaults": {"provider": "clab", "device": "frr"},
       "module": ["ospf"], "nodes": nodes, "links": links}
print(yaml.safe_dump(out, sort_keys=False, allow_unicode=True))
```

```bash
python nb2netlab.py sim-a > topology.yml
netlab create topology.yml && netlab up
```

**这是唯一需要自己写的一段胶水**，因为 netlab 官方明确不做 NetBox 集成（作者原话：和 IPAM 系统集成「维护一致的子网分配会难得多」，属于 DIY 步骤）。代码不到 30 行。

### 6.4 Topolograph：不碰台账，直接出 L3 图

```text
# 在域内任意一台路由器上执行，把输出保存成文件
show ip ospf database         # Cisco：粘贴到 Topolograph 的 upload
display ospf lsdb             # Huawei / H3C

# 或者用它的 docker 版本自建
```

拿到图之后可以做的事：查任意两点最短路、模拟某条链路 down 之后的备份路径、规划链路 cost 调整。

### 6.5 服务器上装一个 daemon，让它自己进图

```bash
apt install -y lldpd
systemctl enable --now lldpd
lldpcli show neighbors
```

交换机侧的 LLDP 邻居表里就会出现这台服务器，物理拓扑自动连通，不需要人工连一根线。

## 七、落地路线

| 阶段 | 时间 | 做什么 | 验收 |
| --- | --- | --- | --- |
| 1 看 L3 图 | 半天 | 一台路由器导 LSDB 进 Topolograph | 能画出自己的 OSPF 域 |
| 2 建台账 | 1 周 | 起 NetBox，服务器装 `lldpd`，交换机给只读账号 | 设备自动出现，不手录 |
| 3 连物理图 | 1 周 | LLDP 邻居写回 cable（6.3 的脚本改成写 cable） | 新插一根线，10 分钟内图上有 |
| 4 通虚拟链路 | 1 周 | 装 netlab + netlab-ui，手写一份 5 节点 `topology.yml` 跑通 | `netlab up` 起得来，`netlab validate` 通过 |
| 5 打穿闭环 | 1 周 | tag 定义子集 → 6.3 脚本 → netlab-ui 微调 → 部署 | 一条命令，从「勾 6 台机器」到「一套能 ping 通的仿真网」 |
| 6 平台化 | 按需 | 把第 5 步包成 Nautobot Job | 别人能自己点按钮用 |

第 5 步才是你这次提的需求。第 1–3 步是它的数据基础，别跳。

## 八、坑与边界

- **netlab 不与 NetBox 集成**，这是官方立场，桥必须自己写。好在只是 API 读 + YAML 写。
- **Topolograph 只懂 OSPF/IS-IS。** 静态路由、直连、BGP-only 的段画不出来。
- **LLDP 只能看直连。** 中间有配线架、光转、非管理交换机，链路就断在那里。
- **「自动生成配置」不等于「能下发生产」。** netlab 生成的是实验用配置，缺 ACL、安全加固、监控、日志，别直接往生产设备上推。
- **netlab-ui 是 Alpha 0.0.x。** 内部用没问题，交付给别人要三思；好在底下的 YAML 是标准格式，UI 坏了不丢数据。
- **containerlab 是单机的。** 要多机或弹性扩容，才轮到 clabernetes / KNE，那是一个数量级的复杂度上升。
- **真实 NOS 镜像有授权问题。** Cisco/Juniper 的 vrnetlab 镜像要你自己有合法来源，先拿 FRR / SR Linux / cEOS 练手。
- **GNS3 别当平台底座。** 单用户、难规模化、配置靠模板，官方对比里都这么说。

## 九、原始资料整理

| 来源 | 时间 | 要点 |
| --- | --- | --- |
| [netlab-ui README](https://github.com/Muddyblack/netlab-ui) | 0.0.4，2026-11-24 | 画布编辑、节点编辑器带生成配置预览、一键部署、浏览器 shell、Lenses（物理/地址/路由/服务/路径/流量）、故障注入、validate、监控、配置漂移 diff、报告、接 AI Agent；支持 containerlab / libvirt / external 三种 provider；Apache-2.0，Alpha |
| [netlab-ui (PyPI)](https://pypi.org/project/netlab-ui/) | 2026-11-24 | `pipx install "netlab-ui[netlab]"`；FastAPI 后端；自带 monitoring 插件；有容器镜像和 NixOS module；不捆绑 netlab/Ansible |
| [netlab create](https://ipspace.github.io/netlab/netlab/create.html) | — | YAML → 数据变换 → 生成虚拟化与自动化配置文件（clab/libvirt 定义、Ansible inventory、设备配置） |
| [netlab 26.01 发布说明](https://ipspace.github.io/netlab/release/26.01.html) | 26.01 | 配置生成流程完全重写：`netlab create` 生成全部设备配置，`netlab initial` 用 bash 脚本或 Ansible 下发 |
| [netlab 外部连通性](https://netlab.tools/example/external/) | — | `external` provider 管物理实验室；`unmanaged` 节点把真实设备混进虚拟拓扑；不提供物理设备清理流程 |
| [ipSpace: Using netlab to Configure Live Devices](https://blog.ipspace.net/2026/06/netlab-live-device-config/) | 2026-06 | 明确：netlab **不与 NetBox 等 IPAM 集成**，从 IPAM 拉数据再补进 topology 文件属于 DIY |
| [Topolograph](https://github.com/vadims06/topolograph) | 活跃 | 从**单台设备**的 LSDB 构建 OSPF/IS-IS 拓扑；可查最短路、模拟链路/节点故障、规划 cost；有 docker 版 |
| [NetXMS](https://netxms.org/) | 7.0.5，2026-11-25 | GPLv2，Linux 上节点不限；L2/L3 自动发现（ARP、路由表、STP、LLDP、CDP）；逐跳路径追踪；OSPF 感知图 |
| [Containerlab GUI](https://containerlab.dev/manual/gui/) | — | TopoViewer 画布；Web / 桌面 / VS Code 三端共用；Web 与桌面需 `clab-api-server`；批量连线（leaf*/spine*）；导出 Draw.io/SVG |
| [Containerlab API Server](https://containerlab.dev/manual/api-server/) | — | REST，默认 8090，供外部程序/前端控制 lab 生命周期 |
| [openconfig/kne](https://github.com/openconfig/kne) | — | 拓扑 → K8s Pod，厂商仿真标准化；多厂商镜像生态仍需补 |
| [LTB 对比页](https://lab-topology-builder.github.io/LTB-K8s-Backend/comparison/) | 2023 | 对 vrnetlab / containerlab / netlab / KNE / Mininet / GNS3 的定位描述；LTB 自身 K8s 后端 |
| [SuzieQ](https://github.com/netenglabs/suzieq) | 0.25.0 | 开源网络可观测性；CLI + Streamlit GUI + REST API + Python 库；路径分析、断言校验 |
| [netbox-service-canvas](https://pypi.org/project/netbox-service-canvas/) | 0.3.x | NetBox 里的拖拽画布，图从真实数据生成，可做影响分析 |
| [netbox-facts](https://github.com/jsenecal/netbox-facts) | — | `lldp` collector 直接建 `dcim.Cable`，限定同站点，避免误连 |

**未核实项**（用之前自己验一遍）：

- netlab-ui 0.0.4 对你实验室 Linux 发行版/容器运行时的实际兼容性。
- Topolograph 是否支持你的交换机输出的 LSDB 格式（国产设备格式差异较大）。
- 你的设备是否支持 LLDP 邻居的「远端接口名」输出——只给 MAC 的，得靠 FDB 反查。
- KNE 当前支持的厂商仿真清单。
- `nautobot-topology-views` 对 Nautobot 3.x 的兼容矩阵。

## 版本记录

| 版本 | 日期 | 变更 |
| --- | --- | --- |
| v1 | 2026-12-08 | 初稿：三层需求拆解、CMDB/仿真两类工具对比、NetBox vs Nautobot 选型、LLDP→cable 边界 |
| v2 | 2026-12-08 | 重写为「两条链路 + 一个 YAML 枢纽」：新增 Topolograph/NetXMS 数据源视角、netlab 配置生成、netlab-ui 画布、KNE/LTB/clabernetes、四档方案 L0–L4 |

- 使用模型：DeepSeek Harness（deepseek-flash）
