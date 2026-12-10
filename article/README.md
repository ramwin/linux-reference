# 知识类

```{contents}
```

```{toctree}
:maxdepth: 1

./computer-organization.md
./zram原理.md
./cdc-no-loss-dfs.md
./sram-read-write.md
./numa架构下访存时延优化.md
./ip-login-auth-security.md
```

## TCP拥塞算法
[参考资料](https://www.youtube.com/watch?v=1pYIvfeIO1E)

![](/_static/tcp_congestion.png){width=800}  

* 为什么人人要遵守  
因为路由器会监听每个人的丢包率. 如果你不减少, 你后面可能更容易被路由器丢包.  

* 为什么减半  
HighSpeed TCP现代协议的确增加了动态调整策略, 在高带宽下, 只减少10%, 带宽利用率从45%提升到92%.  

* 自己电脑配置, 我发现默认就是cubic了, β=0.2, reno是0.5  
```
[#7#wangx@manjaroamd:linux-reference (master)] $ sysctl  net.ipv4.tcp_congestion_control
net.ipv4.tcp_congestion_control = cubic
```
