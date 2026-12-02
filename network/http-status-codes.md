# HTTP 状态码：401 / 403 / 502 的区别

```{contents}
```

## 一句话结论

| 状态码 | 类别 | 一句话 | 问题出在 |
| --- | --- | --- | --- |
| **401 Unauthorized** | 4xx 客户端 | **你是谁？**——没带凭证，或凭证无效/过期 | 请求方（或凭证配置） |
| **403 Forbidden** | 4xx 客户端 | **知道你是谁，但你不许碰这个。**——认证过了，权限不够 | 请求方（或授权配置） |
| **502 Bad Gateway** | 5xx 服务端 | **网关连上了后端，但后端给了个不像话的回答。**——通常是后端进程没了 | 服务端（网关背后的上游） |

记忆口诀：**401 没认证，403 没权限，502 后端死了**。

4xx 是「你的问题」，5xx 是「我的问题」——这也是为什么排查方向完全相反：
401/403 去查请求头和账号权限，502 去查后端进程、端口和日志。

## 401 Unauthorized：没有有效身份

标准语义是「请求缺少**有效**的身份凭证」，注意名字有误导性，它跟「authorized（授权）」无关，实际是 *unauthenticated*。

常见原因：

- 完全没带认证头：`curl http://api/xxx` 没带 `-H 'Authorization: Bearer ...'`；
- token 过期或被吊销（JWT 的 `exp` 过了是最常见的线上现象）；
- 签名算错、`Authorization` 头拼错（`Bearer` 后面少个空格）；
- basic auth 的密码错（部分实现返回 401）。

响应里通常会带 `WWW-Authenticate`，告诉客户端该怎么认证：

```
HTTP/1.1 401 Unauthorized
WWW-Authenticate: Bearer realm="api"
```

## 403 Forbidden：认证过了，但没这个权限

身份是有效的，服务端也认出了你，但你这个身份**没有权限**做这件事。再换密码、再刷新 token 都没用。

常见原因：

- 普通用户访问管理员接口（角色/RBAC 不足）；
- token 的 scope 不够（只授了 `read`，却调了 `write`）；
- 访问别的租户/别人的资源（对象级鉴权，常见于 IDOR）；
- IP 白名单、用户代理、Referer 校验拦截；
- 目录/文件没权限（nginx 的 `403 Forbidden`，多为目录没 `index` 且禁止列目录，或 `deny all`）；
- WAF / 安全组把请求当成攻击直接掐掉（有时返回 403 而不是 444）。

区别的判定方法：**换一个高权限账号再发同样的请求**。401 → 200 说明是凭证问题；403 → 200 说明是权限问题。

## 502 Bad Gateway：网关说，后端给我的回应不对

反向代理（nginx / Traefik / 云负载均衡 / API 网关）作为「网关」，把请求转给上游（backend），但**没拿到合法响应**。这个码是**网关返回的**，不是后端返回的——后端往往压根没响应。

常见原因：

1. **后端进程没起来或崩了**：`connection refused` → nginx 记 `connect() failed (111: Connection refused) while connecting to upstream`；
2. **后端启动中/正在重启**：滚动发布、`systemctl restart` 的那几秒；
3. **端口/地址配错**：`proxy_pass` 指到了没人监听的端口，或容器名解析不到；
4. **后端返回了非法 HTTP 响应**：比如后端直接把连接掐了、响应头格式错；
5. **超时类**——注意区分：上游**读超时**一般报 **504**，连接阶段失败才是 502；
6. **TLS 握手失败**：网关用 https 连上游但上游是 http。

nginx 的典型日志：

```bash
tail -f /var/log/nginx/error.log
# connect() failed (111: Connection refused) while connecting to upstream
# upstream prematurely closed connection while reading response header from upstream
```

## 502 / 503 / 504 别混

| 码 | 含义 | 排法 |
| --- | --- | --- |
| 502 | 网关拿到的是**坏响应/连不上** | 看后端进程在不在、端口对不对 |
| 503 | 服务**暂时不可用**（过载、维护、主动拒绝） | 看上游是否主动返回、健康检查是否全挂 |
| 504 | 网关等**响应超时** | 看后端慢查询、长任务、超时配置 |

## 可照抄的实测命令

```bash
# 1. 看状态码 + 响应头（不带认证 = 预期 401）
curl -i -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8080/api/user

# 2. 带 token 请求
curl -i http://127.0.0.1:8080/api/user \
  -H 'Authorization: Bearer <TOKEN>'

# 3. 只打印状态码，便于脚本判断
curl -s -o /dev/null -w '%{http_code} %{time_total}s\n' \
  -H 'Authorization: Bearer <TOKEN>' http://127.0.0.1:8080/api/user

# 4. 区分「网关问题」还是「后端问题」：绕过网关直连后端
curl -i http://127.0.0.1:8080/api/user     # 直连后端 OK
curl -i https://example.com/api/user       # 走网关 502 → 问题在网关/转发这一层

# 5. 502 时确认后端在监听
ss -lntp | grep 8080
curl -v http://127.0.0.1:8080/            # connection refused 就是进程没起
```

## 排查决策树

```text
拿到状态码
├─ 401 → 查 Authorization 头在不在、格式对不对、token 是否过期
├─ 403 → 账号有权限吗？scope/RBAC/白名单/文件权限；换高权限账号复测
└─ 502
   ├─ 看 nginx error.log：Connection refused → 后端进程/端口
   ├─ upstream prematurely closed → 后端崩了，看后端日志
   ├─ 直连后端正常、走网关 502 → proxy_pass 配置 / 容器网络
   └─ 只在发布窗口出现 → 滚动发布的 preStop / 优雅退出没做对
```

## 和业务设计相关的一条

接口对「未登录」和「无权访问」的返回要**稳定且区分**：该 401 就 401（前端好跳登录页），该 403 就 403（前端提示无权限）。把所有鉴权失败都写成 401 会导致前端反复弹登录、后端日志里也看不出到底是哪种失败。反过来，出于防枚举考虑，部分系统会把「资源不存在」和「无权访问」都返回 404——这是安全取舍，要在文档里写明。
