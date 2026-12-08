# 实验室网络设备统一管理：自动拓扑与虚拟拓扑的选型

```{contents}
:depth: 2
:local:
```

## 一、先把需求拆成三层

「管理实验室所有交换机、路由器、服务器」这句话里其实藏着三个独立能力，市面上**没有一个工具能同时把三件事做好**，所以答案是组合，不是找一个插件。

| 层 | 你要的能力 | 本质是什么 | 现实里的工具类别 | 能全自动吗 |
| --- | --- | --- | --- | --- |
| ① 台账 | 有哪些设备、型号、序列号、管理 IP、接口 | CMDB / DCIM 数据模型 | NetBox、Nautobot、phpIPAM | 能，靠 SNMP/SSH/agent 采集 |
| ② 拓扑图 | 谁连谁，画出来能看能点 | **链路数据**（cable）的渲染 | netbox-topology-views、LibreNMS、Netdisco | **半自动**，见第五节 |
| ③ 虚拟拓扑 | 挑一部分机器，生成一个新拓扑网络 | 拓扑描述文件 + 虚拟化编排 | netlab、containerlab、GNS3、EVE-NG | 能，但需要你先给「子集」的定义 |

关键认知：**② 的瓶颈不是画图，是链路数据。** 设备自己只会说「我的邻居是谁」（LLDP/CDP），它不知道「这是一根线、两端是哪个口」。把邻居关系写回 CMDB 变成 cable，这步占整个项目 80% 的坑，也是选型时最该看的地方。

## 二、结论

| 你的处境 | 选它 |
| --- | --- |
| 只想两天内看到自己实验室的图，一个人维护 | **NetBox 4.7 + netbox-topology-views 5.0.3** |
| 要给别人用、要跑任务、要审批留痕、以后接自动化 | **Nautobot 3.x + Device Onboarding（开源）+ nautobot-topology-views** |
| 要做成自己产品的一部分，数据模型和流程都很特殊 | 自研 Django + DRF，但宁可先上 NetBox 当后台 |
| 要「虚拟拓扑」 | **netlab**（YAML 意图 → 自动配 IP/路由）或 **containerlab**（容器化 NOS，可虚实混合） |

一句话：**NetBox 是「记录」，Nautobot 是「记录 + 执行」，netlab/containerlab 是「仿真」。三件套分开买，别指望一个。**

两台都是 Django：NetBox 和 Nautobot 同源（Nautobot 是 NetBox 的分叉），插件就是 pip 包，`pip install netbox-topology-views` 然后加进 `PLUGINS` 就完事，扩展点也是标准 Django app。所以「最好是 Django APP」这个条件，这两个是唯一的重量级答案。

## 三、候选方案横向对比

### 3.1 台账 + 拓扑（CMDB 类）

| 方案 | 技术栈 | 自动发现 | 拓扑图 | 接口/导入导出 | 上手 | 硬伤 |
| --- | --- | --- | --- | --- | --- | --- |
| **NetBox 4.7** + netbox-topology-views 5.0.3 | Django / Python | 自身无，靠 Diode/orb-agent 或自写 | 交互式，按 name/site/tag/role 过滤，坐标组可存多套布局，导出 PNG / draw.io XML | REST + GraphQL + CSV/YAML 批量导入导出 | 一天 | 线缆不会自己长出来；Discovery 完整版是商业版 |
| **Nautobot 3.x** + Device Onboarding 5.6 | Django / Python | 开源 onboarding 作业：`Sync Devices From Network`、`Sync Network Data From Network`（接口/VLAN/VRF/**Cabling**/版本） | nautobot-topology-views（netbox 版的移植，成熟度略低） | REST + GraphQL + Jobs（可在 UI 里点按钮跑脚本） | 两三天 | 生态比 NetBox 小；Device Discovery 商业版才做全网扫段 |
| NetBox + Diode + orb-agent | Django + Go agent | 开放源码，agent 主动扫，`device_discovery` 后端支持多厂商 | 同 NetBox | 同 NetBox + gRPC 上报 | 两三天 | 组件多一套（Diode + agent + worker） |
| LibreNMS | PHP | 强，SNMP + LLDP/CDP 自动加设备 | 有 Network Map，但 LLDP 链路类型支持不全，社区常年报 map 空白 | REST 一般 | 半天 | 不是 Django；图不稳 |
| Netdisco | Perl | **L2 发现最强**（LLDP/CDP/ARP/MAC/路由表） | 有拓扑页 | API 弱、老派 | 一天 | 只能看，不能当 CMDB 主库 |
| Zabbix | C / PHP | LLD 自动建主机 | 手工画 map 为主 | API 完善 | 一天 | 拓扑靠 LLD 拼，不是真拓扑 |
| OpenNMS | Java | Enlinkd 做 L2/L3 拓扑推断 | 有 | REST | 两天 | 重，JVM 全家桶 |
| 自研 Django | Django / DRF | 自己写 | vis-network / Cytoscape | 自己定义 | 两周起 | 会一直维护自己的 CMDB |

### 3.2 虚拟拓扑（仿真/编排类）

| 方案 | 模型 | 能跑真实 NOS 吗 | 虚实混合 | 接口 | 适合 |
| --- | --- | --- | --- | --- | --- |
| **netlab** | YAML 意图 → 自动算 IP、起协议（OSPF/BGP/IS-IS…）、生成 Ansible inventory | 能，`external` provider 直接管物理设备 | 能，`unmanaged` 节点挂外部设备 | CLI + YAML，产物是 Ansible/containerlab/libvirt | **首选**，最像「描述意图，机器执行」 |
| **containerlab** | `clab.yml` 描述节点和链路，容器秒级起停 | 能，vrnetlab 把 Cisco/Juniper/Arista 镜像包成容器 | 能，链路可接到宿主机真实网卡 | `clab` CLI + **clab-api-server**（HTTP REST，默认 8090） | 要真 NOS 行为、要快 |
| GNS3 | GUI 拖拽 + server | 能（VM） | 能（cloud 节点接真实网口） | v2 REST API | 要给不熟命令行的人用 |
| EVE-NG | GUI + VM | 能 | 能 | Pro 版才有完善 API | 教学场景 |
| Cisco CML | 官方 | 只有 Cisco | 有限 | 有 | 纯 Cisco 环境 |
| Kathará | 容器 | 只 Linux | 有限 | Python API | 写论文/算法验证 |
| Mininet | 容器/命名空间 | 只 Linux | 弱 | Python API | SDN 实验 |

## 四、三档落地方案

### 方案 A：只装一个 NetBox（半天出图，先验证）

```yaml
# docker-compose.override.yml（放在 netbox-docker 仓库根目录）
services:
  netbox:
    ports:
      - "8000:8080"
```

```text
# plugin_requirements.txt
netbox-topology-views==5.0.3
```

```python
# configuration/plugins.py
PLUGINS = ["netbox_topology_views"]
PLUGINS_CONFIG = {
    "netbox_topology_views": {
        "allow_coordinates_saving": True,
        "always_save_coordinates": True,
    },
}
```

```bash
git clone https://github.com/netbox-community/netbox-docker.git
cd netbox-docker
# 建好上面两个文件后再起；Dockerfile-Plugins 里需要
# RUN mkdir -p /opt/netbox/netbox/static/netbox_topology_views/img
docker compose up -d
```

起来以后：建 Site → 建 Manufacturer/DeviceType/DeviceRole → 导入设备 CSV → 在设备接口之间连 Cable → 打开 `Plugins → Topology`。

**验证点**：先手工连 5 根线，看图是不是你想要的样子。图不对，换什么发现工具都白搭。

### 方案 B：Nautobot 平台化（推荐做长期平台）

选它的真正理由只有一条：**Jobs 框架**。「指定一部分机器 → 生成虚拟拓扑」这个动作，在 Nautobot 里就是一个 Django 后台作业，有 UI 按钮、有权限、有日志、有 API，不用另写一个服务。

```bash
pip install nautobot-device-onboarding nautobot-topology-views
# nautobot_config.py
PLUGINS = ["nautobot_device_onboarding", "nautobot_topology_views"]
```

两个开源作业的分工（这是它比 NetBox 强的地方）：

- `Sync Devices From Network`：给一个 IP + Location + 凭据，自动建出主机名、序列号、型号、平台、管理接口、管理 IP。
- `Sync Network Data From Network`：对已有设备回采**接口、MTU、MAC、VLAN、VRF、软件版本、Cabling**——cable 是它原生同步的，NetBox 那边得自己写脚本或装第三方插件。

注意：Nautobot 的 **Device Discovery**（全网扫段 + 分类 + 自动入库）是**商业授权版**，2.0 起要求 Nautobot 3.1+。开源路线用 Device Onboarding 就够，只是要你自己给 IP 清单。

### 方案 C：自研 Django 最小核心

只有一种情况值得自研：你的设备模型和别人的完全不一样（比如每台机器还挂着测试任务、占用计划、Agent 版本）。即便这样也建议：

- 用 `pynetbox` 把 NetBox 当只读后台，自研库只存「实验室特有」的那层；
- 拓扑渲染用 `vis-network` 或 `Cytoscape.js`，不要自己写布局；
- 拓扑文件格式**直接采用 netlab 的 YAML**，别发明新格式。

自研最容易死在两件事：链路数据的清洗规则，和拓扑布局。这两块已经有现成的，重写等于白送三个月。

## 五、「自动出图」到底能自动到哪一步

先接受这个边界，再谈工具：

| 场景 | 自动化程度 | 做法 |
| --- | --- | --- |
| 交换机/路由器之间的直连 | **高** | SNMP 或 SSH 抓 LLDP/CDP 邻居表 → 写 cable |
| 服务器接入交换机 | **高** | 服务器装 `lldpd`；或从交换机的 MAC/ARP 表反查 |
| 经过配线架/光转的链路 | 中 | LLDP 只能看到直连，中间跳要人工补 patch panel |
| 跨三层的邻居（BGP/OSPF 邻居） | 中 | 解析路由协议邻居（NetBox 侧可用 Batfish 类工具），或直接建「逻辑连接」 |
| 哑设备（便宜交换机、串口设备） | 低 | 只能人工录入或 CSV 导入 |
| 堆叠 / MLAG / VPC 的多根线 | 低 | 容易把一根逻辑链路画成四根，需要规则收敛 |

服务器侧最省事的一步，装完就自动进图：

```bash
# 每台服务器都装，交换机就能通过 LLDP 看见它
apt install -y lldpd
systemctl enable --now lldpd
lldpcli show neighbors
```

交换机侧（以常见厂商为例，命令按你的型号调）：

```text
show lldp neighbors detail     # Cisco / H3C
display lldp neighbor detail   # Huawei
```

拿到邻居表后，把它变成 cable 有三条路：

1. **Nautobot**：用 Device Onboarding 的 `Sync Network Data From Network`，cable 原生同步，最省事。
2. **NetBox + 第三方插件**：`netbox-facts` 的 `lldp` collector 会建 `dcim.Cable`（同站点才建，避免误连）；`netbox-plugin-config-officer-2` 把 LLDP 邻居和已有 cable 比对，缺的可以「一键补」（`CREATE_CABLES` 默认关，别急着开自动）；`netbox-catalyst-center` 支持选中的邻居批量建 cable。
3. **自己写 30 行**：`netmiko` 抓邻居 → `pynetbox` 建 `dcim.Cable(a_terminations=[...], b_terminations=[...])`，这是最可控的，脚本见 6.3。

## 六、可照抄的实例

### 6.1 从 NetBox 导出一组设备，生成虚拟拓扑

用 tag 当「子集」的定义：在 UI 里给要进仿真的机器打 `sim-a` 标签。

```python
# nb2netlab.py —— 按你的角色映射表改 ROLE_MAP
import sys, pynetbox, yaml

ROLE_MAP = {"router": "frr", "switch": "frr", "server": "linux"}

nb = pynetbox.api("http://netbox.example.com", token="...")
tag = sys.argv[1]

devices = list(nb.dcim.devices.filter(tag=tag))
nodes, links = {}, []

for d in devices:
    nodes[d.name] = {"device": ROLE_MAP.get(d.role.slug, "linux")}

by_id = {d.id: d.name for d in devices}
for c in nb.dcim.cables.filter(device_id=[i for i in by_id]):
    a, b = c.a_terminations[0], c.b_terminations[0]
    if a.device.id in by_id and b.device.id in by_id:
        links.append([f"{by_id[a.device.id]}-{by_id[b.device.id]}"])

print(yaml.safe_dump(
    {"defaults": {"provider": "clab"}, "nodes": nodes, "links": links},
    sort_keys=False, allow_unicode=True))
```

```bash
python nb2netlab.py sim-a > topology.yml
netlab create topology.yml     # 自动算 IP、起 OSPF/BGP、生成 Ansible inventory
netlab up                      # 起容器
netlab down                    # 收工
```

### 6.2 containerlab：虚实混合

```yaml
name: lab-a
topology:
  nodes:
    r1:
      kind: nokia_srlinux
      image: ghcr.io/nokia/srlinux
    sw1:
      kind: linux
      image: quay.io/frrouting/frr:10.0.0
  links:
    - endpoints: ["sw1:eth1", "r1:e1-1"]
    # 把链路接到宿主机真实网卡，于是虚拟节点能和真实交换机对接
    - endpoints: ["sw1:eth2", "host:eth2"]
```

```bash
containerlab deploy -t lab-a.cls.yml
containerlab inspect -t lab-a.cls.yml
# 要把「起停实验室」包成 HTTP 接口给平台用：
sudo containerlab tools api-server start   # 默认 :8090
```

`host:` 前缀是接到宿主机网卡的写法，具体语法以 containerlab 当前 Links 文档为准——不同版本改过。

### 6.3 自己写：抓 LLDP，建 cable

```python
import pynetbox
from netmiko import ConnectHandler

nb = pynetbox.api("http://netbox.example.com", token="...")

def sync_cables(host, platform="cisco_ios", **cred):
    conn = ConnectHandler(device_type=platform, host=host, **cred)
    out = conn.send_command("show lldp neighbors detail", use_textfsm=True)
    conn.disconnect()
    for n in out:
        local = nb.dcim.interfaces.get(device=host, name=n["local_interface"])
        remote_dev = nb.dcim.devices.get(name=n["neighbor"])
        if not local or not remote_dev:
            continue                      # 邻居不在台账里，先跳过
        remote = nb.dcim.interfaces.get(
            device=remote_dev.id, name=n["neighbor_interface"])
        if not remote or local.cable or remote.cable:
            continue                      # 已有线缆不动，只补空口
        nb.dcim.cables.create(
            a_terminations=[{"object_type": "dcim.interface", "object_id": local.id}],
            b_terminations=[{"object_type": "dcim.interface", "object_id": remote.id}],
            status="connected",
        )
```

两条铁律：**只补空口，永不改已有 cable**；**邻居不在台账里就跳过**，别自动建设备，否则会造出一堆错名设备。

### 6.4 常用 API

```bash
# 拉设备清单（含接口）
curl -H "Authorization: Token $TOKEN" \
  "http://netbox.example.com/api/dcim/devices/?tag=sim-a&limit=100"

# 导出全部接口为 CSV（UI 上点 Export 也行）
curl -H "Authorization: Token $TOKEN" -H "Accept: text/csv" \
  "http://netbox.example.com/api/dcim/interfaces/?limit=0" -o interfaces.csv
```

NetBox/Nautobot 都自带 CSV/YAML 批量导入（UI 的 Import 按钮）和导出，这也是「能导入导出」这条需求最省事的满足方式——不用自己造 Excel 解析。

## 七、四步落地路线

| 阶段 | 时间 | 做什么 | 验收 |
| --- | --- | --- | --- |
| 1 手工建图 | 1 天 | 起 NetBox + topology-views，手工录 5 台设备 8 根线 | 图能看、能点、能导出 draw.io |
| 2 自动台账 | 1 周 | 服务器装 `lldpd` + `netbox-agent`；交换机给 SNMP/SSH 只读账号 | 设备自己出现在 NetBox，不用手录 |
| 3 自动链路 | 1 周 | 6.3 的脚本 + 定时任务；或换 Nautobot 用开源 onboarding | 新增一根线，10 分钟内图上有 |
| 4 虚拟拓扑 | 1 周 | tag 定义子集 → 6.1 生成 YAML → netlab/containerlab 起停 | 一条命令出一套可 ping 通的仿真网 |

第 4 步才是你要的「指定部分机器生成新的虚拟拓扑网络」，但它是**建在第 2、3 步的数据质量上的**：台账不准，生成的虚拟拓扑就是错的。别跳过前两步。

## 八、坑与边界

- **NetBox 的拓扑图只认 cable。** 你以为的「自动拓扑」在 NetBox 里等于「自动写 cable」，而官方没有这功能，这是最容易被忽视的工作量。
- **插件和 NetBox 主版本硬绑定。** netbox-topology-views 5.0.3 只配 NetBox 4.7.X，4.5.X 要 4.5.1，4.4.X 要 4.4.0。升级 NetBox 前先查它的版本表，否则插件直接崩。
- **不要再选 NextBox UI。** 自动布局确实好，但最后一个 release 停在 2024-12（只标 NetBox 4.1），新版上别用。
- **`nautobot-topology-views` 是移植版**，能用，但迭代节奏和 issue 响应不如 netbox 原版。
- **LibreNMS 的 Network Map 别指望。** 社区长期报 LLDP link type 不支持、map 空白，它适合做监控，不适合当拓扑来源。
- **自动建 cable 默认要关。** 一开就会在堆叠/MLAG 上造出一堆错线，先跑「比对」模式看差异，人肉确认几轮再开自动。
- **虚拟拓扑不要发明格式。** 直接吃 netlab 的 `topology.yml`，将来换 provider（libvirt ↔ containerlab ↔ 真实设备）不用改数据。
- **真实 NOS 镜像有授权问题。** Cisco/Juniper 的 vrnetlab 镜像需要你自己有合法镜像源，实验室里先拿 FRR / Nokia SR Linux / Arista cEOS 这类好搞的练手。

## 九、原始资料整理

| 来源 | 时间 | 要点 |
| --- | --- | --- |
| [netbox-topology-views (PyPI)](https://pypi.org/project/netbox-topology-views/) | 5.0.3，2026-11-20 | 按 name/site/tag/device role 过滤；导出 PNG 与 draw.io XML；Coordinate Groups 支持同一张拓扑多套布局；附 NetBox 4.7↔v5.0.3 的版本对照表 |
| [NetBox Diagram Tools 对比](https://netdiagrams.com/tips/best-netbox-diagram-tools/) | 2026-11-03 核对 | NextBox UI 停在 2024-12（NetBox 4.1）；netbox-drawio 存手绘图；Scanopy 做独立扫描；NetBox 本体没有全网视图 |
| [Nautobot Device Onboarding 文档](https://docs.nautobot.com/projects/device-onboarding/en/latest/user/app_overview/) | v5.6 | SSoT 两个作业；`Sync Network Data From Network` 同步接口、VLAN、VRF、**Cabling**、软件版本；Apache-2.0 |
| [Nautobot Device Discovery](https://networktocode.com/nautobot/nautobot-apps/device-discovery/) | v2.0 | 商业授权，Nautobot 3.1+，扫段 + 分类 + 自动 onboard |
| [netlab 外部连通性](https://netlab.tools/example/external/) | — | `external` provider 管物理实验室；`unmanaged` 节点把真实设备混进虚拟拓扑 |
| [containerlab deploy](https://containerlab.dev/cmd/deploy/) / [API Server](https://containerlab.dev/manual/api-server/) | — | 容器化 NOS；`clab-api-server` 暴露 REST（默认 8090）供平台调用 |
| [netboxlabs/orb-agent](https://github.com/netboxlabs/orb-agent) | — | Diode 的发现 agent，`device_discovery` 后端，多厂商驱动持续加 |
| [netbox-facts](https://github.com/jsenecal/netbox-facts) | — | `lldp` collector 直接把邻居建成 `dcim.Cable`，限定同站点 |
| [netbox-plugin-config-officer-2](https://pypi.org/project/netbox-plugin-config-officer-2/) | — | CDP/LLDP 邻居与 NetBox cable 比对，`CREATE_CABLES` 默认关 |
| [solvik/netbox-agent](https://github.com/solvik/netbox-agent) | — | 跑在服务器上，靠 dmidecode/lldpd/sysfs 自动建服务器和硬件清单 |
| [LibreNMS LLDP 讨论](https://community.librenms.org/t/link-types-of-lldp-are-not-supported/28446/7) | — | LLDP link type 不支持、map 空白，佐证「别拿它当拓扑源」 |

**未核实项**（用之前自己验一遍）：

- `nautobot-topology-views` 当前版本对 Nautobot 3.x 的具体兼容矩阵。
- containerlab `host:` 链路端点的确切语法（版本间有变化）。
- 你的交换机型号是否支持 LLDP 邻居的「远端接口名」输出（部分国产设备只给 MAC，那就得靠 MAC 表反查）。
- NetBox 版本升级时 `netbox-topology-views` 是否已跟进，装之前查那张版本对照表。

## 版本记录

| 版本 | 日期 | 变更 |
| --- | --- | --- |
| v1 | 2026-12-08 | 初稿：三层需求拆解、CMDB/仿真两类工具对比、NetBox vs Nautobot 选型、LLDP→cable 自动化边界、四步落地路线 |

- 使用模型：DeepSeek Harness（deepseek-flash）
