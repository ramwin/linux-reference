# 华为路由器实战：一台路由器带两个叶子交换机，Web 与 DB 直连

```{contents}
:depth: 2
:local:
```

## 零、结论先行

你要的东西可以压成一句话：**一台华为 AR 路由器做两个服务器网段的网关和出口，两台二层交换机当叶子，Web 与 DB 之间再拉一条独立的 /30 直连通道；外网访问用 NAT Server 按端口映射，内网访问直接走路由。**

但你给的编号有两个硬伤，必须先改：

| 你的写法 | 问题 | 改成 |
| --- | --- | --- |
| `1.1.1.0/24`、`2.1.1.0/24` | 这是**公网地址段**，`1.1.1.1` 还是 Cloudflare 的公共 DNS，内网用了会撞 | `192.168.10.0/24`、`192.168.20.0/24` |
| 路由器接口 `2.1.1.1` 去连 `1.1.1.1` 服务器 | 两者不在同一网段，服务器不会把 `2.1.1.1` 当网关，包根本发不出去 | 网关放在服务器同网段：`192.168.10.1`、`192.168.20.1` |
| 服务器直连 | 两台机器各加一块网卡，用 `10.10.10.0/30` 点对点 | 见 3.5 节 |

下面所有配置都按真实设备型号和 VRP 语法写，IP 用 RFC1918 私网 + 文档保留段，可直接照抄改。

两个理解口径，先对齐：

- **“3 层组网里的 3 个叶子节点”**：我按“原来三层结构里有 3 个叶子，现在压平成 1 台路由器 + 2 台叶子交换机”来设计。如果你其实有 3 台叶子，第三台挂在 SW1/SW2 的空口上或路由器的第三个 LAN 口即可，配置同构。
- **“NGINX 路由器到 Web 服务器”**：如果你指的是路由器本身跑反向代理，或者前面还有一台 NGINX 做七层代理，那属于应用层，不影响本文的二三层配置；按“客户端 → R1 → web01”的路径套就行。

## 一、先纠正两个概念

### 1.1 为什么不能用 `1.1.1.0`、`2.1.1.0`

`1.0.0.0/8`、`2.0.0.0/8` 都是已分配的公网地址。内网用了会出两类问题：

1. **访问真实公网地址时路由冲突**。比如内网有 `1.1.1.0/24`，你 `ping 1.1.1.1`（Cloudflare DNS）永远到不了公网，包被内网直连路由吃掉。
2. **和上下游设备对不上**。运营商、VPN、云上 VPC 都可能用到这些段，排障时非常难受。

内网老老实实用 `10.0.0.0/8`、`172.16.0.0/12`、`192.168.0.0/16`。如果只是想让地址“看起来像公网”，用 `198.18.0.0/15`（RFC 2544 测试段），别碰真公网段。

### 1.2 “2.1.1.1 连 1.1.1.0 交换机”错在哪

网关和主机必须在**同一个二层广播域、同一个 IP 网段**。服务器 `1.1.1.1/24` 配的网关只能是 `1.1.1.x`，它做 ARP 时喊的是“谁是 `1.1.1.254`”，不会喊 `2.1.1.1`。所以：

- 如果你要的是**路由器做网关**（本文主方案）：路由器接口直接配 `192.168.10.1/24`，和服务器同段。
- 如果你要的是**交换机做三层**（交换机上配 SVI，路由器用 /30 互联）：可以保留“路由器 2.x 连交换机 1.x”的形状，但要给交换机配 `Vlanif` 和静态路由，见 5.2 节。

另外，“`1.1.1.0` 交换机”这个说法本身不准：**网段属于 VLAN / 子网，不属于交换机**。交换机只是把端口划进某个 VLAN。

## 二、目标拓扑与地址规划

### 2.1 拓扑

```text
                         Internet
                            │
                   203.0.113.1/30 (ISP，文档保留地址)
                            │
                  ┌─────────┴──────────┐
                  │   R1  AR6140       │
                  │  NAT / 默认路由     │
                  └──┬──────────────┬──┘
        GE0/0/1      │              │      GE0/0/2
     192.168.10.1/24 │              │ 192.168.20.1/24
                ┌────┴────┐    ┌────┴────┐
                │  SW1    │    │  SW2    │
                │ S5735   │    │ S5735   │
                └────┬────┘    └────┬────┘
          192.168.10.10/24   192.168.20.10/24
                ┌────┴────┐    ┌────┴────┐
                │ web01   │    │ db01    │
                │ eno1    │    │ eno1    │
                │ eno2    │    │ eno2    │
                └────┬────┘    └────┬────┘
                     └──── 直连 ────┘
                   10.10.10.1/30  10.10.10.2/30

  管理笔记本（可选）── R1 GE0/0/3  192.168.1.1/24
```

### 2.2 地址规划表

| 用途 | 网段 | 网关/对端 | 说明 |
| --- | --- | --- | --- |
| WAN | `203.0.113.0/30` | R1 `.2`，ISP `.1` | 文档保留段，实际换成运营商给的地址 |
| Web 段 | `192.168.10.0/24` | R1 `192.168.10.1` | SW1 一个 VLAN，接 web01 |
| DB 段 | `192.168.20.0/24` | R1 `192.168.20.1` | SW2 一个 VLAN，接 db01 |
| 服务器直连 | `10.10.10.0/30` | web01 `.1`，db01 `.2` | 独立网卡 + 直连网线，不经过路由器 |
| 管理段（可选） | `192.168.1.0/24` | R1 `192.168.1.1` | GE0/0/3 直插笔记本，DHCP |

主机地址分配：

| 主机 | 网卡 | 地址 | 默认网关 |
| --- | --- | --- | --- |
| web01 | eno1 | `192.168.10.10/24` | `192.168.10.1` |
| web01 | eno2 | `10.10.10.1/30` | 无 |
| db01 | eno1 | `192.168.20.10/24` | `192.168.20.1` |
| db01 | eno2 | `10.10.10.2/30` | 无 |

服务器地址用 `.10` 起，`.1` 留给网关，`.100–.200` 留给 DHCP，这是运维上最省心的习惯。

### 2.3 设备与线缆

| 设备 | 型号 | 软件 |
| --- | --- | --- |
| R1 | AR6140-16G4XG | VRP V200R021C00 |
| SW1/SW2 | S5735-L24T4S-A1 | VRP V200R021C00 |
| web01/db01 | 2×1GE 的 x86 服务器 | Ubuntu 24.04 LTS |

| 连线 | A 端 | B 端 |
| --- | --- | --- |
| 1 | ISP | R1 GE0/0/0 |
| 2 | R1 GE0/0/1 | SW1 GE0/0/1 |
| 3 | R1 GE0/0/2 | SW2 GE0/0/1 |
| 4 | SW1 GE0/0/2 | web01 eno1 |
| 5 | SW2 GE0/0/2 | db01 eno1 |
| 6 | web01 eno2 | db01 eno2（直连网线） |
| 7（可选） | R1 GE0/0/3 | 管理笔记本 |

现在网卡都支持 Auto-MDIX，直连网线用普通直通线就行，不用做交叉线。

## 三、完整配置流程

按“交换机 → 路由器 → 服务器 → 直连 → NAT → 加固 → 验收”的顺序做。每一步都有验证命令，**上一步验证不过不要往下做**。

### 3.1 上电与 Console 登录

Console 线接 R1 的 CONSOLE 口，串口参数 `9600-8-N-1`，流控关。登录后先看版本和单板：

```text
display version
display device
```

### 3.2 配置两台叶子交换机

SW1（Web 叶子）：

```text
system-view
sysname SW1
vlan batch 10
interface GigabitEthernet0/0/1
 description to-R1-GE0/0/1
 port link-type access
 port default vlan 10
 quit
interface GigabitEthernet0/0/2
 description to-web01-eno1
 port link-type access
 port default vlan 10
 quit
save
```

SW2（DB 叶子）只改名字、VLAN 和描述：

```text
system-view
sysname SW2
vlan batch 20
interface GigabitEthernet0/0/1
 description to-R1-GE0/0/2
 port link-type access
 port default vlan 20
 quit
interface GigabitEthernet0/0/2
 description to-db01-eno1
 port link-type access
 port default vlan 20
 quit
save
```

验证：

```text
display vlan
display port vlan
display interface brief
```

要点：路由器的 `GE0/0/1` 是普通三层口（不配 `dot1q`），所以交换机上联口做成 **access**，不是 trunk。两边都 access、同一个 VLAN，才能通。

### 3.3 配置路由器 R1

```text
system-view
sysname R1

interface GigabitEthernet0/0/0
 description to-ISP
 ip address 203.0.113.2 255.255.255.252
 quit

interface GigabitEthernet0/0/1
 description to-SW1-web
 ip address 192.168.10.1 255.255.255.0
 quit

interface GigabitEthernet0/0/2
 description to-SW2-db
 ip address 192.168.20.1 255.255.255.0
 quit

ip route-static 0.0.0.0 0.0.0.0 203.0.113.1
save
```

回程路由不需要写：`192.168.10.0/24`、`192.168.20.0/24` 是直连网段，自动进路由表。

验证：

```text
display ip interface brief
display ip routing-table
ping -a 192.168.10.1 192.168.10.10
ping -a 192.168.10.1 192.168.20.10
```

`display ip interface brief` 里 `Physical` 和 `Protocol` 都必须是 `up`；`ping` 带 `-a` 指定源地址，能避免“路由器 ping 通但服务器回包走错”的假象。

### 3.4 配置服务器基础网络

以 Ubuntu 24.04 + netplan 为例。web01：

```yaml
# /etc/netplan/01-lab.yaml
network:
  version: 2
  ethernets:
    eno1:
      addresses: [192.168.10.10/24]
      routes:
        - to: default
          via: 192.168.10.1
      nameservers:
        addresses: [223.5.5.5]
    eno2:
      addresses: [10.10.10.1/30]
      optional: true
```

db01：

```yaml
# /etc/netplan/01-lab.yaml
network:
  version: 2
  ethernets:
    eno1:
      addresses: [192.168.20.10/24]
      routes:
        - to: default
          via: 192.168.20.1
      nameservers:
        addresses: [223.5.5.5]
    eno2:
      addresses: [10.10.10.2/30]
      optional: true
```

应用并验证：

```bash
sudo netplan apply
ip -br addr
ip route
ping -c 2 192.168.10.1     # web01 上
ping -c 2 192.168.20.1     # db01 上
```

`optional: true` 很关键：直连口没插线时，systemd-networkd 不会卡在 `wait-online` 上拖慢启动。

不想用 netplan 的话，等价的 nmcli 写法：

```bash
nmcli con add type ethernet ifname eno1 con-name lan ipv4.method manual \
  ipv4.addresses 192.168.10.10/24 ipv4.gateway 192.168.10.1 ipv4.dns 223.5.5.5
nmcli con add type ethernet ifname eno2 con-name direct ipv4.method manual \
  ipv4.addresses 10.10.10.1/30
nmcli con up lan
nmcli con up direct
```

### 3.5 打通 Web 与 DB 的直连通道

有三种“直连”，先想清楚要哪种：

| 方式 | 路径 | 是否经过路由器 | 适用 |
| --- | --- | --- | --- |
| A. 服务器网卡直连 | web01 eno2 ↔ db01 eno2 | 不经过 | 同机柜、有第二块网卡，**推荐** |
| B. 交换机 VLAN 转接 | web01 → SW1 → SW2 → db01 | 不经过（二层） | 两台机器跨机柜 |
| C. 路由器 /30 子接口 | web01 → SW1 → R1 → SW2 → db01 | 经过 | 没有第二块网卡时的“独立路径” |

**方式 A 的接线和地址**：两块网卡用一根网线直连，配 `10.10.10.0/30`，web01 `10.10.10.1`，db01 `10.10.10.2`。`/30` 只有两个可用地址，正好点对点，不会误接第三台设备。

**方式 B 的配置**：两台交换机之间拉一根 trunk，划一个专用 VLAN 30，两台服务器的第二块网卡各接一个 access 口。SW1 上：

```text
vlan batch 30
interface GigabitEthernet0/0/24
 description to-SW2
 port link-type trunk
 port trunk allow-pass vlan 30
 quit
interface GigabitEthernet0/0/3
 description to-web01-eno2
 port link-type access
 port default vlan 30
 quit
```

SW2 对称：`GE0/0/24` trunk 放行 VLAN 30，`GE0/0/3` access VLAN 30 接 db01。服务器地址还是 `10.10.10.0/30`，因为中间只有二层交换机，没有路由器跳。

**方式 C** 只适合“两台服务器都没有第二块网卡”的情况：在 R1 上给两个叶子各起一个 /30 子接口（或各占一个物理口），服务器把默认路由指过去。它本质上还是三层转发，只是把这条路径从业务网段里独立出来，别把它当真正的直连。

应用怎么连数据库，决定了要不要写路由：

**做法一（推荐）：应用直接连 `10.10.10.2`。** 两台机器在同一个 `/30` 里，流量天然走直连网卡，不需要任何静态路由，也不会有回程问题。web01 的 `.env` 写：

```text
DB_HOST=10.10.10.2
DB_PORT=3306
```

db01 上 MySQL 监听所有地址即可（它只有 eno1、eno2 两块业务网卡）：

```ini
# /etc/mysql/mysql.conf.d/mysqld.cnf
bind-address = 0.0.0.0
```

然后只允许直连地址登录：

```sql
CREATE USER 'app'@'10.10.10.1' IDENTIFIED BY 'ChangeMe_Str0ng';
GRANT SELECT, INSERT, UPDATE, DELETE ON app.* TO 'app'@'10.10.10.1';
FLUSH PRIVILEGES;
```

注意 MySQL 是按**源 IP** 匹配账号的。走直连时源地址是 `10.10.10.1`，所以账号必须写成 `'app'@'10.10.10.1'`，写成 `'app'@'192.168.10.10'` 会登录失败。

**做法二：应用里坚持写 `192.168.20.10`。** 这时需要让 `192.168.20.10` 这个目标优先从直连口出去，在 web01 上加两条 /32 路由：

```bash
sudo ip route add 192.168.20.10/32 via 10.10.10.2 dev eno2 metric 10
sudo ip route add 192.168.20.10/32 via 192.168.20.1 dev eno1 metric 100
```

db01 对称加回程：

```bash
sudo ip route add 192.168.10.10/32 via 10.10.10.1 dev eno2 metric 10
sudo ip route add 192.168.10.10/32 via 192.168.20.1 dev eno1 metric 100
```

metric 小的优先；直连网卡 down 掉时，这条路由自动消失，备份路由接管，这就是最朴素的故障倒换。

这里有个 Linux 的坑要提前说：**包的源地址必须选直连口的地址（`10.10.10.1`），不能选 `192.168.10.10`。** 否则 db01 的 `rp_filter`（严格反向路径过滤）会检查“回 `192.168.10.10` 该走哪”，发现应该走 eno1（路由器）而不是收到包的 eno2，直接丢包。用 `10.10.10.2` 做目标、`10.10.10.1` 做源，就不存在这个问题。

把路由写进 netplan 持久化（web01）：

```yaml
    eno1:
      addresses: [192.168.10.10/24]
      routes:
        - to: default
          via: 192.168.10.1
        - to: 192.168.20.10/32
          via: 192.168.20.1
          metric: 100
    eno2:
      addresses: [10.10.10.1/30]
      routes:
        - to: 192.168.20.10/32
          via: 10.10.10.2
          metric: 10
      optional: true
```

验证直连确实是一跳：

```bash
ping -c 3 -I 10.10.10.1 10.10.10.2
traceroute -n -s 10.10.10.1 10.10.10.2   # 应该只有 1 跳
nc -vz -s 10.10.10.1 10.10.10.2 3306
ss -tnp | grep 3306
```

抓包确认业务走的是 eno2 而不是 eno1：

```bash
sudo tcpdump -ni eno2 port 3306
```

**故障倒换验证**（做法二）：在 web01 上把 eno2 down 掉，`ip route get 192.168.20.10` 应该变成走 `192.168.20.1`，MySQL 连接在 TCP 超时后重连能恢复：

```bash
sudo ip link set eno2 down
ip route get 192.168.20.10
sudo ip link set eno2 up
```

生产环境想要“链路没断但对端挂了”也能切，静态路由不够，得上 BFD/OSPF（服务器装 FRR）或用脚本探活，这是另一个复杂度，实验室阶段不必。

### 3.6 配 NAT：内网上网 + 外网按 IP 访问

先给内网段做源 NAT，让服务器能上网更新：

```text
acl number 2000
 rule 5 permit source 192.168.10.0 0.0.0.255
 rule 10 permit source 192.168.20.0 0.0.0.255
 rule 15 permit source 192.168.1.0 0.0.0.255
 quit

interface GigabitEthernet0/0/0
 nat outbound 2000
 quit
```

再做端口映射（NAT Server），把公网 `203.0.113.2` 的不同端口分给不同服务：

```text
interface GigabitEthernet0/0/0
 nat server protocol tcp global current-interface 8080 inside 192.168.10.10 80
 nat server protocol tcp global current-interface 2222 inside 192.168.10.10 22
 nat server protocol tcp global current-interface 13306 inside 192.168.20.10 3306
 quit
```

这里用 `8080 → 80` 而不是直接 `80 → 80`，是因为很多宽带/园区网封了入站 80/443，8080 更容易通。SSH 用 `2222` 同理，顺带避开全网扫描。

对应的访问方式：

| 目标 | 从外网 | 从内网 |
| --- | --- | --- |
| Web | `http://203.0.113.2:8080` | `http://192.168.10.10` |
| SSH 到 web01 | `ssh -p 2222 user@203.0.113.2` | `ssh user@192.168.10.10` |
| MySQL | `mysql -h 203.0.113.2 -P 13306 -u app -p` | `mysql -h 192.168.20.10` |

验证：

```text
display nat server
display nat session all
```

**限制 DB 只允许你的出口 IP 访问**（强烈建议，别让 13306 对全网开放）：

```text
acl number 3000
 rule 5 permit tcp source 198.51.100.50 0 destination 203.0.113.2 0 destination-port eq 13306
 rule 10 deny tcp destination 203.0.113.2 0 destination-port eq 13306
 rule 100 permit ip
 quit

interface GigabitEthernet0/0/0
 traffic-filter inbound acl 3000
 quit
```

`198.51.100.50` 换成你实际办公网的出口 IP。最后用 `rule 100 permit ip` 显式放行其余流量，不依赖设备版本的默认动作，所以 8080/2222 不受影响；`rule 10` 只把“其它人访问 13306”挡掉。

注意不同 VRP 版本里 ACL 和 NAT Server 的处理顺序可能不同：如果 `display acl 3000` 看到 `deny` 规则不涨计数、DB 却连不上，就把 `rule 10` 的 `destination` 改成 NAT 后的 `192.168.20.10` 再试。用计数验证，别猜。

**内网用户访问公网映射地址**（比如管理段 `192.168.1.0/24` 的笔记本访问 `203.0.113.2:8080`）需要 hairpin：

```text
interface GigabitEthernet0/0/3
 nat hairpin enable
 quit
```

如果管理段接在 SW1 上而不是 GE0/0/3，就把 `nat hairpin enable` 配到对应接口（`GE0/0/1`）。

**可选：管理段直接发 DHCP**。GE0/0/3 插笔记本，自动拿 `192.168.1.100–192.168.1.200`：

```text
dhcp enable
ip pool office
 network 192.168.1.0 mask 255.255.255.0
 gateway-list 192.168.1.1
 dns-list 223.5.5.5
 lease day 1
 quit
interface GigabitEthernet0/0/3
 description to-admin-laptop
 ip address 192.168.1.1 255.255.255.0
 dhcp select global
 quit
```

### 3.7 安全加固（别省）

**路由器**：

```text
stelnet server enable
aaa
 local-user admin password irreversible-cipher ChangeMe_Str0ng!
 local-user admin privilege level 15
 local-user admin service-type ssh
 quit
user-interface vty 0 4
 authentication-mode aaa
 protocol inbound ssh
 idle-timeout 10 0
 quit
```

如果 Telnet 是开的，关掉：

```text
undo telnet server enable
```

**服务器**：

```bash
# db01
sudo ufw default deny incoming
sudo ufw allow 22/tcp
sudo ufw allow from 10.10.10.1 to any port 3306 proto tcp
sudo ufw enable
```

**最重要的一条建议：数据库不要长期暴露公网。** 上面的 `13306` 映射只适合临时排障。长期方案是：

1. 外网只开 Web（8080/443），DB 完全不开公网端口；
2. 你在外面用 SSH 隧道：`ssh -p 2222 -L 13306:10.10.10.2:3306 user@203.0.113.2`，然后本地连 `127.0.0.1:13306`；
3. 或者路由器上起 WireGuard/IPsec，进内网后用 `192.168.20.10` 直连。

这样“通过 IP 直接访问数据库”的需求还在，但公网攻击面从“全网”缩到“你的密钥”。

### 3.8 验收清单

| 检查项 | 命令/操作 | 预期 |
| --- | --- | --- |
| 路由器接口 | `display ip interface brief` | 三个口 `up/up`，IP 正确 |
| 路由表 | `display ip routing-table` | 有默认路由 + 两个直连网段 |
| 到 Web | `ping -a 192.168.10.1 192.168.10.10` | 通 |
| 到 DB | `ping -a 192.168.10.1 192.168.20.10` | 通 |
| 服务器上网 | web01 上 `ping 223.5.5.5` | 通 |
| 直连 | web01 上 `ping -I 10.10.10.1 10.10.10.2` | 通，traceroute 1 跳 |
| 业务直连 | `tcpdump -ni eno2 port 3306` | 有包，eno1 无 |
| 外网 Web | 浏览器 `http://203.0.113.2:8080` | 打开 |
| 外网 SSH | `ssh -p 2222 user@203.0.113.2` | 登录成功 |
| DB 映射 | 从 allowlist IP `mysql -h 203.0.113.2 -P 13306` | 成功；换其它 IP 失败 |
| NAT 会话 | `display nat session all` | 有对应会话 |

### 3.9 故障排查

| 现象 | 先查什么 | 常见原因 |
| --- | --- | --- |
| 服务器 ping 不通网关 | `display interface brief`、交换机 `display port vlan` | 上联口不是 access / VLAN 不一致 / 网线插错口 |
| 能 ping 网关，ping 不通另一网段 | 路由器 `display ip routing-table`、服务器 `ip route` | 服务器网关写错 / 双网卡默认路由打架 |
| 内网能通，外网不通 | `display nat session all`、ACL 2000 | 忘配 `nat outbound` / ACL 没放行该网段 |
| 外网访问映射失败 | `display nat server`、ISP 是否封端口 | 映射写错 / 80 被封 / 安全组 |
| 直连不走 eno2 | `ip route get 192.168.20.10`、`tcpdump` | 应用写的是 `192.168.20.10` 且没加 /32 路由 |
| 直连能 ping 不能连 MySQL | db01 `ss -lntp`、`ufw status` | 只监听 127.0.0.1 / 防火墙没放行 / 账号 host 不对 |
| 外网能连但很快断 | `display nat session all` | 会话老化 / MSS/MTU，查 `ping -s 1472` |

## 四、华为路由器常用命令速查

以下命令在 AR 系列 VRP V200R010 及以上通用；交换机部分适用于 S 系列 VRP。

### 4.1 视图与保存

| 命令 | 作用 |
| --- | --- |
| `system-view` | 用户视图 → 系统视图 |
| `quit` / `return` | 退一级 / 直接回用户视图 |
| `sysname R1` | 改主机名 |
| `save` | 保存配置（`vrpcfg.zip`） |
| `display current-configuration` | 看当前运行配置 |
| `display saved-configuration` | 看下次启动配置 |
| `reset saved-configuration` | 清空下次启动配置（慎用） |
| `reboot` | 重启 |
| `display version` | 版本、运行时长 |
| `display device` | 单板、温度、电源 |

### 4.2 接口与 IP

| 命令 | 作用 |
| --- | --- |
| `display interface brief` | 所有口 up/down、速率、错包 |
| `display ip interface brief` | 接口 IP 与协议状态 |
| `display interface GigabitEthernet0/0/1` | 单口详情（CRC、丢包） |
| `interface GigabitEthernet0/0/1` | 进入接口 |
| `ip address 192.168.10.1 255.255.255.0` | 配 IP |
| `description to-SW1` | 接口描述 |
| `shutdown` / `undo shutdown` | 关/开接口 |
| `display arp` | ARP 表 |
| `display mac-address` | MAC 表（交换机） |

### 4.3 路由

| 命令 | 作用 |
| --- | --- |
| `display ip routing-table` | 路由表 |
| `display ip routing-table 192.168.20.10` | 查某目的地的明细 |
| `display ip routing-table protocol static` | 只看静态路由 |
| `ip route-static 0.0.0.0 0.0.0.0 203.0.113.1` | 默认路由 |
| `ip route-static 192.168.30.0 255.255.255.0 192.168.20.2` | 明细静态路由 |
| `ip route-static ... preference 100` | 备份路由（值越小越优先，静态默认 60） |
| `tracert 223.5.5.5` | 逐跳路径 |

### 4.4 NAT

| 命令 | 作用 |
| --- | --- |
| `acl number 2000` + `rule 5 permit source 192.168.10.0 0.0.0.255` | 定义允许上网的内网源 |
| `nat outbound 2000` | 源 NAT（内网上网） |
| `nat server protocol tcp global current-interface 8080 inside 192.168.10.10 80` | 端口映射到当前接口 IP |
| `nat server protocol tcp global 203.0.113.2 13306 inside 192.168.20.10 3306` | 映射到指定公网 IP |
| `nat static global 203.0.113.10 inside 192.168.10.10` | 1:1 NAT（有独立公网 IP 时） |
| `nat hairpin enable` | 内网访问公网映射地址 |
| `display nat server` | 看映射规则 |
| `display nat session all` | 看 NAT 会话 |
| `reset nat session` | 清会话（排障用） |

### 4.5 DHCP

| 命令 | 作用 |
| --- | --- |
| `dhcp enable` | 全局开启 DHCP |
| `ip pool office` | 建地址池 |
| `network 192.168.1.0 mask 255.255.255.0` | 池网段 |
| `gateway-list 192.168.1.1` | 下发的网关 |
| `dns-list 223.5.5.5` | 下发的 DNS |
| `lease day 1` | 租期 |
| `dhcp select global` | 接口引用全局池 |
| `display ip pool` | 看池使用情况 |

### 4.6 ACL 与安全

| 命令 | 作用 |
| --- | --- |
| `acl number 3000` | 建高级 ACL |
| `rule 5 permit tcp source 198.51.100.50 0 destination 203.0.113.2 0 destination-port eq 13306` | 放行指定源到指定目的端口 |
| `traffic-filter inbound acl 3000` | 接口入方向下发 |
| `display acl 3000` | 看规则和命中计数 |
| `stelnet server enable` | 开 SSH |
| `aaa` + `local-user ...` | 建本地用户 |
| `user-interface vty 0 4` + `protocol inbound ssh` | VTY 只允许 SSH |
| `display users` | 在线用户 |

### 4.7 诊断

| 命令 | 作用 |
| --- | --- |
| `ping -a 192.168.10.1 192.168.20.10` | 指定源地址 ping |
| `ping -c 10 -s 1472 192.168.20.10` | 大包/分片/MTU 测试 |
| `display logbuffer` | 日志缓冲 |
| `display trapbuffer` | 告警缓冲 |
| `display cpu-usage` / `display memory-usage` | 资源占用 |
| `display lldp neighbor brief` | LLDP 邻居 |
| `display current-configuration \| include nat` | 过滤配置 |

### 4.8 交换机常用

| 命令 | 作用 |
| --- | --- |
| `vlan batch 10 20` | 批量建 VLAN |
| `port link-type access` + `port default vlan 10` | 接入口 |
| `port link-type trunk` + `port trunk allow-pass vlan 10 20` | 干道口 |
| `display vlan` | VLAN 及成员口 |
| `display port vlan` | 每口 link-type / PVID |
| `display interface brief` | 端口状态 |
| `display lldp neighbor brief` | 邻居设备/端口 |

## 五、两种“三层”做法，别混

你原话里的“3 层组网”有两种可能，配置完全不同：

### 5.1 本文主方案：路由器做三层，交换机做二层

- 交换机只划 VLAN，不配 `Vlanif`；
- 路由器每个网段一个接口/子接口，天然是网关；
- 服务器网关指向路由器；
- 优点：简单、故障域清晰；缺点：路由器是单点。

### 5.2 变体：交换机做三层（SVI），路由器用 /30 互联

如果你想要“路由器 2.x 连交换机、交换机后面是 1.x 服务器”的形状，就这样配。

SW1（三层交换机）：

```text
system-view
sysname SW1
vlan batch 10 100
interface Vlanif10
 ip address 192.168.10.254 255.255.255.0
 quit
interface Vlanif100
 ip address 192.168.11.2 255.255.255.252
 quit
interface GigabitEthernet0/0/1
 description to-web01
 port link-type access
 port default vlan 10
 quit
interface GigabitEthernet0/0/24
 description to-R1
 port link-type access
 port default vlan 100
 quit
ip route-static 0.0.0.0 0.0.0.0 192.168.11.1
```

R1：

```text
interface GigabitEthernet0/0/1
 description to-SW1
 ip address 192.168.11.1 255.255.255.252
 quit
ip route-static 192.168.10.0 255.255.255.0 192.168.11.2
```

服务器网关改成 `192.168.10.254`。SW2 同理，互联段用 `192.168.12.0/30`，别把两个 /30 配成同一个网段——路由器的两个接口不能在同一网段，这是你原方案里 `2.1.1.1` 和 `2.1.1.2` 最危险的地方。

两种做法的取舍：

| 维度 | 路由器做三层（主方案） | 交换机做三层（变体） |
| --- | --- | --- |
| 配置量 | 少 | 多（每台交换机 SVI + 静态路由） |
| 网关位置 | 路由器 | 交换机 |
| 东西向流量 | 绕路由器 | 在交换机内直接转发 |
| 故障域 | 路由器挂了全网断 | 单台交换机挂了只影响自己 |
| 适用 | 小实验室、少量网段 | 多 VLAN、东西向流量大 |

## 六、三档方案与建议

| 档位 | 做法 | 可用性 | 成本 | 复杂度 | 适合 |
| --- | --- | --- | --- | --- | --- |
| L1 | 单臂路由：一根线 trunk 到一台交换机，两个 VLAN 子接口 | 低（单线单点） | 最低 | 低 | 临时实验、只有一台交换机 |
| L2 | 本文：双物理口 + 两台叶子交换机 + 直连 /30 + NAT | 中 | 低 | 中 | 实验室、小公司内网 |
| L3 | 双路由器 VRRP + 双上行 + OSPF/BFD + 防火墙/VPN | 高 | 高 | 高 | 生产、对外服务 |

**建议**：你的场景（Web + DB、要直连、要外网按 IP 访问）直接做 **L2**，但把两件事做对：

1. **DB 不要长期开公网端口**，用 SSH 隧道或 VPN 代替 `13306` 映射；
2. 直连通道用独立网卡 + `/30`，应用连 `10.10.10.2`，别在应用里写 `192.168.20.10` 再绕路由。

如果这套要上生产，再升 L3：至少加一台防火墙做 DMZ，Web 放 DMZ、DB 放内网，路由器和防火墙之间跑 OSPF，别让一台 AR 既当网关又当安全设备。

## 版本记录

| 版本 | 日期 | 变更 |
| --- | --- | --- |
| v1 | 2026-12-11 | 初稿：纠正公网地址与网关不同段两个硬伤，给出 AR6140 + S5735 双叶子 + Web/DB 直连 /30 的完整配置、NAT 映射、ACL、验收与排错，附华为常用命令速查和两层/三层两种组网对比 |

- 使用模型：DeepSeek Harness（deepseek-flash）
