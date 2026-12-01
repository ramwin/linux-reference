# dsh-ears 识别效果差的排查与调优

> 现象：换一台机器（比如公司电脑）装完 `dsh-ears`，语音输入「识别效果很弱」——
> 错字多、技术英文术语全丢、或者干脆没反应。
>
> 结论先说：**`dsh-ears` 的两个默认值本身就是「弱」的根源**。识别后端默认
> `web-speech`（把音频发给浏览器厂商的境外语音服务），本地 Whisper 默认
> `tiny`（77 MB，中文基本不可用）。把这两项分别改成 `local-whisper` +
> `turbo`、语言写死 `zh`、润色开启并补术语白名单之后，实测英文术语保留率从
> 43% / 61% 提到 83% / 91%。在家能用的配置，复制到公司不是「原样生效」，
> 而是要重新落一遍。

本文分三部分：**先按现象定位（第一～七节）**，**再用同一段录音客观测一遍
（第八节）**，最后是**把「两个引擎都要」做成插件的完整过程（第十一节）**——
包括三个静默失败的坑和三次迭代的耗时曲线。所有命令都不依赖家目录里的私货，
粘到公司机器上能直接跑。

## 一、先花三分钟定位：现象对照表

打开 DSH Web → 设置 → `dsh-ears`，对照下表找最像的一行：

| 现象 | 最可能的原因 | 先看哪里 |
|---|---|---|
| 麦克风图标是灰的，点了没反应 | 后端未就绪：本地运行时缺平台原生包，或云后端缺 key | 设置 → 识别 → 后端；悬停图标看提示 |
| 点了有反应，但浏览器报麦克风错误 | 页面没拿到麦克风权限 | 浏览器地址栏权限；系统隐私设置 |
| 转写「意思差不多、字全错」，术语变成中文词 | 还在用 `web-speech`，或本地模型是 `tiny` | 设置 → 识别 → 后端 / 模型 |
| 中文不错，但英文术语一律变成汉字音译 | 小模型 + 没开润色 | 换 `turbo`；设置 → 润色 |
| 转写忠实但啰嗦、没标点、口气词全在 | 润色没生效 | 设置 → 润色；DSH 的 LLM 凭据 |
| 第一次说话卡两三秒甚至更久 | 模型首次加载（`turbo` 1.6 GB） | 正常，之后常驻 |
| 长句后面整段丢失 | 录音上限、VAD 阈值、后端不支持长音频 | 设置 → 通用 → 最长录音时间 |

对着表改完还是不对，再往下面看细节。

## 二、原因一：后端还是默认的 Web Speech

`dsh-ears` 的默认配置是：

```text
recognition.backend = "web-speech"
recognition.webSpeech.language = ""      # 跟随界面语言
```

Web Speech 是浏览器的实时识别接口，**音频交给浏览器厂商的服务处理**（Chromium
系走 Google 的语音服务）。这带来三个问题：

1. **不是本地**：网络抖动直接反映成识别质量。
2. **跨境**：国内网络访问境外语音服务不稳定，公司网络还多一层出口策略。
3. **只认「通用中文」**：`kubectl`、`CrashLoopBackOff`、`snake_case` 这类词基本
   不认，出来是汉字音译。

改法：设置 → 识别 → 后端选 **本地 Whisper**（或某个云后端，见第七节）。

> 判断当前是哪种后端：点一下麦克风，看是「说完话立刻出字」（Web Speech，边说
> 边出）还是「说完停一下才出字」（本地/云，录完才转写）。

## 三、原因二：本地模型默认是 `tiny`

即使切到了本地 Whisper，默认模型是 `tiny`——77 MB，几乎只能识别日常口语，中文
技术词全军覆没。可选模型与体积：

| 模型 id | 文件 | 体积 | 中文可用性 |
|---|---|---|---|
| `tiny` | `ggml-tiny.bin` | 77 MB | 基本不可用（默认值） |
| `base` | `ggml-base.bin` | 148 MB | 勉强，错字多 |
| `small` | `ggml-small.bin` | 488 MB | 可用，术语差 |
| `medium` | `ggml-medium.bin` | 1.5 GB | 较好，速度一般 |
| `large` | `ggml-large-v3.bin` | 3.1 GB | 最好，最慢 |
| `turbo` | `ggml-large-v3-turbo.bin` | 1.6 GB | **推荐**：质量接近 large，速度快得多 |

推荐 `turbo`（`large-v3` 的剪枝版解码器）。ARM 机器的 macOS 构建带 Metal 加速，
实测 5 秒音频约 1.1 秒转完；纯 CPU 环境会明显慢，但准确率不受影响。

## 四、原因三：模型下载失败（大概率卡在 Hugging Face）

`dsh-ears` 的内置下载器只连一个域名：

```text
https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-<model>.bin
```

实测（国内家宽）：`huggingface.co` 8 秒无响应，`hf-mirror.com` 0.7 秒返回 200。
公司网络通常更严格。所以「点了下载没反应 / 卡在 0%」是常态，不是插件坏了。

### 手动下好，再让插件认

插件按「文件 + 校验通过 + 标记文件」三件套判断模型就绪。手动补齐即可：

```bash
# 1. 找到缓存目录（macOS；Linux 见下表）
DIR=~/Library/Caches/dsh-ears/whisper
mkdir -p "$DIR" && cd "$DIR"

# 2. 从镜像站下 turbo（1.6 GB）
curl -L --fail --retry 3 -C - \
  -o ggml-large-v3-turbo.bin.partial \
  https://hf-mirror.com/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo.bin

# 3. 校验 sha256（必须一致，否则插件会拒绝加载）
EXPECT=1fc70f774d38eb169993ac391eea357ef47c88757ef72ee5943879b7e8e2bc69
ACTUAL=$(shasum -a 256 ggml-large-v3-turbo.bin.partial | cut -d' ' -f1)   # Linux: sha256sum
[ "$EXPECT" = "$ACTUAL" ] || { echo "hash mismatch"; exit 1; }

# 4. 落位 + 写标记
mv ggml-large-v3-turbo.bin.partial ggml-large-v3-turbo.bin
printf '{"version":1,"model":"turbo","sha256":"%s","bytes":1624555275}' "$EXPECT" \
  > ggml-large-v3-turbo.bin.dsh-ears-done
```

缓存目录按平台：

| 平台 | 默认缓存目录 |
|---|---|
| macOS | `~/Library/Caches/dsh-ears/whisper/` |
| Linux | `${XDG_CACHE_HOME:-~/.cache}/dsh-ears/whisper/` |
| Windows | `%LOCALAPPDATA%\dsh-ears\whisper\` |

也可以用环境变量 `DSH_EARS_WHISPER_CACHE_DIR` 把这个目录指到别处（比如公司里
空间更大的盘，或者多人共享的只读缓存）。

> 标记文件是 JSON：`{"version":1,"model":"<模型 id>","sha256":"<哈希>","bytes":<字节>}`。
> 内容对不上时插件会把模型判为「未验证」并要求重新下载。

## 五、原因四：语言没设 `zh`

本地 Whisper 的语言默认是**空**（等于自动检测）。对「中文夹技术英文」的输入，
自动检测经常把整句判成英文或短句判错，而且更慢。实测同一批录音：

| 语言提示 | 术语保留 | 中文 CER | 平均耗时 |
|---|---|---|---|
| `zh`（写死） | 61% | 24.5% | 1.09 s |
| `auto`（自动） | 61% | 24.5% | **2.08 s** |

质量一样，耗时翻倍——**写死 `zh`**。中英混说时英文单词仍会原样输出，不会被翻成
中文（这是 Whisper 的已知翻译倾向，靠润色里的「绝不翻译」规则压住）。

## 六、原因五：润色没生效

润色的默认值是「开」，但提供方和模型都留空 = **用 DSH 的默认 Agent 模型**。如果
公司实例的 LLM 凭据没配好，或者用的是另一套内网模型，润色会失败并**静默回退到
原始转写**（不报错、不打断）。表现就是：能出字，但没有纠错、没有标点、口气词
全在。

判断方法：设置 → 润色 → 看「提供方 / 模型」是不是空白；或者干脆关掉润色跑一遍、
开着再跑一遍，同一句话对比。

润色的价值在实测里是决定性的：

| 引擎 | 裸识别 | + 润色 |
|---|---|---|
| SenseVoice | 43% 术语 / 10.2% CER | 83% / 6.8% |
| Whisper turbo | 61% 术语 / 24.5% CER | **91%** / 13.6% |

但要清楚它的边界：润色**只能修「看起来像术语」的错**，修不了听丢的内容，而且会
偶发幻觉——实测出现过 `明天三五十点 → 明天 3:50`（凭空造时间）、`gzip → Tencent IP`
（凭空造产品名）。所以**高频术语必须写进自定义 prompt**，别指望通用提示词兜住。

提示词上限 4000 字，内置提示词已占 3497 字，留给白名单的只有约 500 字：

```text
# 术语白名单（听不准时按最接近的白名单写法输出，绝不替换成别的技术名词或时间数字）
英文：gzip、stacktrace、kubectl、namespace、pod、CrashLoopBackOff、docker-compose、
healthcheck、gRPC、timeout、TTL、Redis、S3、JSON、snake_case、camelCase、rebase、CI、PR、main、email
中文：评审会、归档桶、唯一索引、单元测试、缓存、日志、压缩
若原转写里的词与白名单只差一两个音，直接改成白名单写法；若差别很大，保留原样不要猜。
```

## 七、原因六：输入链路和平台原生包

前五条都不是的话，问题往往在「声音进来之前」或「运行时没装上」：

- **麦克风本身**：公司常用耳麦/会议麦，灵敏度、指向性、系统降噪都不同；蓝牙耳机
  切成 HFP 模式时采样率会掉到 8–16 kHz，识别质量明显下降。先用系统录音工具录一
  段，回放确认声音本身干净。
- **录音上限**：默认 120 秒，超过会被截断。长句子分段说。
- **平台原生包**：本地 Whisper 依赖 `@fugood/node-whisper-<platform>`（`darwin-arm64`、
  `darwin-x64`、`win32-x64`、`win32-arm64`、`linux-x64`、`linux-arm64`，另有 vulkan/cuda
  变体）。公司如果是 Windows/Linux，确认对应包装上了，否则「本地 Whisper」按钮会灰。
- **版本闸门**：`dsh-ears@0.4.x` 要求 DSH `>= 0.2.0-rc.1`、Node `^22.19.0 || >= 24`。
  版本不够会在安装阶段被直接拒绝。
- **加速方式**：`default` / `vulkan` / `cuda` 在首次加载原生运行时后**锁定**，切换要
  重启 DSH。

## 八、客观测一遍：同一段录音，两个引擎

调参最怕「感觉好点了」。下面这套流程几分钟就能给出可对比的数字，而且不需要
装任何额外依赖（macOS 用系统自带 `afconvert`；Linux 用 `ffmpeg`）。

### 8.1 准备语料

准备 5–10 句覆盖你日常句式的句子，每句一条录音。判断标准只有两个：

- **术语保留率**：句子里点名的英文技术词（`kubectl`、`gzip`、`TTL`……）有几个原样出现。
- **中文 CER**：剥掉英文和数字，只比中文，字错率越低越好。

### 8.2 录音

一句话一条文件，一条一条录（停顿半秒以上），后面才能按语音活动切段：

```bash
# macOS：把 m4a 转成 16 kHz 单声道 WAV
afconvert -f WAVE -d LEI16@16000 -c 1 input.m4a output.wav

# Linux
ffmpeg -i input.m4a -ac 1 -ar 16000 -c:a pcm_s16le output.wav
```

> 如果是一整段连续录音，用 Silero VAD 切段（阈值 0.5、静音 0.5 s 左右），
> 段数和句子数对上就能逐句打分。

### 8.3 两种跑法

| 跑法 | 做法 | 适合 |
|---|---|---|
| 插件实测 | 同一句分别点两个插件的麦克风各录一遍，看草稿 | 零配置，代价是每句说两遍 |
| 同音频对比 | 录一次，把 WAV 分别喂给两个引擎 | 公平，可信，需要几行脚本 |

第二种的骨架（Node，直接把引擎当库调用）：

```js
// SenseVoice：官方 experimental-voice-input-bundle 用的就是它
import { createRequire } from 'node:module';
const sherpa = createRequire(process.cwd() + '/')('sherpa-onnx-node');
const recognizer = new sherpa.OfflineRecognizer({
  featConfig: { sampleRate: 16000, featureDim: 80 },
  modelConfig: {
    senseVoice: { model: 'model.onnx', language: 'zh', useInverseTextNormalization: 1 },
    tokens: 'tokens.txt', numThreads: 4, provider: 'cpu', debug: 0,
  },
});

// 本地 Whisper：dsh-ears 用的就是它
const { initWhisper } = require('@fugood/whisper.node');
const ctx = await initWhisper({ filePath: 'ggml-large-v3-turbo.bin', useGpu: true });
const { promise } = ctx.transcribeFile('sample.wav', { language: 'zh', temperature: 0 });
```

两边的模型路径分别是：SenseVoice 在 DSH 的 `speech-to-text/sensevoice/models/sensevoice-onnx/`
下，Whisper 就是第四节那个缓存目录。

### 8.4 参考基线（同一段真人录音，VAD 切 10 句）

| 列 | 英文术语保留 | 中文 CER | 平均耗时 |
|---|---|---|---|
| SenseVoice 裸 | 10/23 (43%) | 10.2% | 0.52 s |
| SenseVoice + 润色 | 19/23 (83%) | **6.8%** | 0.67 s |
| Whisper turbo 裸 | 14/23 (61%) | 24.5% | 1.09 s |
| Whisper turbo + 润色 | **21/23 (91%)** | 13.6% | 0.60 s |

结论：**没有单一赢家**。Whisper 的英文术语更准，SenseVoice 的中文更干净；两个
都过一遍润色之后，差距主要落在术语上。对「中文夹技术英文」的程序员输入，术语错
比中文错字更要命（`kubectl` 听成别的就完全变意思），所以默认选 Whisper + 润色；
如果中文错字让你反复改，就把 dsh-ears 的后端换成云端的 SenseVoice（硅基流动上就
有 `FunAudioLLM/SenseVoiceSmall`），等于用 SenseVoice 的中文加润色的术语修复。

> 样本小（23 个术语点 / 147 个中文字），方向可信，具体百分点别当真。

## 九、一套能直接抄的配置

配置文件在 profile 的 `cordis.patch.yml` 里（设置页改的就是它），加上这一段：

```yaml
- id: dsh-ears
  config:
    recognition:
      backend: local-whisper
      localWhisper:
        model: turbo
        language: zh
    polishing:
      enabled: true
      # prompt 留空 = 用内置提示词；自定义时注意总长 ≤ 4000 字
      prompt: |
        ...内置提示词 + 第五节那段术语白名单...
```

改完要让它生效：**设置页里改是即时的；直接改文件则要重启 DSH**（补丁文件只在
启动时读一次）：

```bash
# macOS 由 launchd 托管的情形，label 换成你自己的
sudo launchctl kickstart -k system/<dsh-web 的 label>
```

判断有没有生效：设置页里看到的就是运行时值。如果显示的还是默认的 `Web Speech`
/ `tiny`，说明没重载。

## 十、排错命令速查

| 目的 | macOS | Linux |
|---|---|---|
| 看麦克风设备 | `system_profiler SPAudioDataType` | `arecord -l` |
| 转 16 kHz 单声道 | `afconvert -f WAVE -d LEI16@16000 -c 1 in.wav out.wav` | `ffmpeg -i in.wav -ac 1 -ar 16000 out.wav` |
| 看文件信息 | `afinfo x.wav` | `ffprobe x.wav` |
| 算哈希 | `shasum -a 256 x` | `sha256sum x` |
| 测下载可达 | `curl -sI -m 8 https://huggingface.co` | 同左 |

三个高频死因，按出现概率排：**后端没切** > **模型是 tiny** > **模型没下下来**。
先把这三个排掉，再看润色和输入链路。

## 十一、再进一步：多引擎融合（已做成插件 `dsh-asr-fusion`）

前面八、九两节是「选一个引擎，把参数调对」。这一节是「两个都要」——把 N 个引擎的输出
融合成一条，并给出可解释的置信度。整段过程踩了三个「静默失败」的坑，比调参有意思得多，
一并记下来。

### 11.1 为什么值得再做一层

第八节的实测已经说明两个引擎**错的地方不一样**：Whisper 的英文术语保留高但中文有错字，
SenseVoice 中文干净但技术术语常被音译。同音频 10 句的对比：

| 方案 | 英文术语保留 | 中文 CER |
|---|---|---|
| Whisper turbo 裸 | 14/23 (61%) | 24.5% |
| SenseVoice 裸 | 10/23 (43%) | 10.2% |
| Whisper + 润色 | 21/23 (91%) | 13.6% |
| SenseVoice + 润色 | 19/23 (83%) | 6.8% |
| **两引擎融合** | **20/23 (87%)** | **6.8%** |

融合不会创造信息，但它能在「两路分歧」时挑出更符合语境的那条——而分歧恰恰是最需要
判断的时候。两路一致时融合没有意义，这正是后面「一致性短路」的依据。

### 11.2 接口怎么接

插件注册成一个 **speech-to-text Provider**（`inject = ['speechToText']`），于是 DSH 现有的
语音输入界面（麦克风、语言选择、准备状态）直接复用，不用另做 UI。每次转写：

1. 并行跑 N 个引擎，每个独立超时；失败或超时的引擎记为「一票缺失」，不影响其余；
2. 过滤不可信候选（见 11.5）；
3. 按一致性决定要不要调模型（`consensus` / `llm-merge` / `weighted-best` / `single-engine`）；
4. 写一条完整记录（每个引擎的原文、置信度、支持度、一致性、策略、耗时、回退原因）。

数据结构定成 `dsh.asr-fusion/1`，三层：`input → hypotheses[] → fusion`。字段语义借了几家公开
输出约定（Whisper `verbose_json` 的概率语义、Google/AWS/Deepgram 的 `confidence` 0..1、
alternatives 数组），但不绑定它们的传输格式。契约原文在仓库的 `docs/FUSION-SCHEMA.md`：
<https://github.com/ramwin/dsh-asr-fusion>。

置信度**默认来自跨引擎一致性**，而不是伪造的声学概率：

```text
support_i    = max_{j≠i} 归一化编辑相似度(text_i, text_j)
agreement    = 所有无序对的平均相似度
confidence_i = support_i                       # 引擎自带概率时：0.5*support + 0.5*declared
confidence   = clamp01(加权平均(confidence_i) × (0.5 + 0.5*agreement))
```

选一致性而不是「概率」，是因为 whisper.cpp 和 sherpa-onnx 都不把逐词 logprob 暴露给 JS 层；
凭空编一个概率数字比给一个可复现的一致性分数更误导人。`confidenceSource` 字段如实标明来源。

> Provider 契约只返回 `{text, audioSeconds, inferenceSeconds}`，**没有置信度位置**。所以
> 完整记录写进 `~/.dsh/asr-fusion/fusions.jsonl`，另开一个只读工具供排查——既不破坏契约，
> 又让「这次为什么错」可查。

### 11.3 三个阶段：耗时曲线

同一台机器、同一批真人录音，三次迭代的实测：

| 版本 | 端到端 | 策略 | 问题 |
|---|---|---|---|
| 0.1.2 | **13.1 s** | `weighted-best` | 融合静默没生效（见 11.4 第 1 条） |
| 0.1.5 / 0.1.6 | **9.1 s** | `weighted-best` | 融合生效了，但 LLM 路由次次打满超时 |
| 0.1.8 | **3.0 s** | `llm-merge`（模型耗时 1.0 s） | 可用 |

三条曲线的差别几乎全在「融合那一步到底有没有跑成」，而不是引擎本身——引擎加起来
1–3 秒就完了。

### 11.4 三个坑，全是「静默失败」

**坑一：`prepareCall({})` 不会自动用默认模型。**
直觉是「provider/model 留空就用默认 Agent 模型」，实际必须显式解析。DSH 的正确姿势是
先取默认路由再传：

```js
const svc = ctx.get('agentDefaultModel')
const sel = svc?.currentSelection?.()      // ← 方法名就是 currentSelection()
await ctx.llm.prepareCall({ provider: sel.provider, model: sel.model }, signal)
```

`selection()` 是这个包内部的辅助函数，**服务对象上没有它**——调它得到 `undefined`，
`prepareCall` 拿到空路由，融合静默退化成启发式。这个错误很难发现，因为没有任何报错，
只是「结果永远不走模型」。后来在记录里加 `fallbackReason` 才一眼看到
`no default agent model to merge with`。

教训：**凡是「失败就降级」的分支，必须把原因写进可观测的地方**，否则降级会伪装成正常。

**坑二：宿主进程没有 `DSH_PROFILE_DIR`。**
插件要复用别的插件装进来的原生包（`@fugood/whisper.node` 随 dsh-ears 装在
`<profile>/node_modules`）。如果按环境变量或 `~/node_modules` 去找，就会漏掉它，
表现为「两个引擎只识别到一个」。

宿主由 launchd 守护进程启动时，环境里只有 `PATH`/`HOME`，没有 `DSH_*`。可靠做法是
**从本包自身位置往上解析**：本包在 `<profile>/node_modules/<pkg>/lib/`，往上两级就是同一棵
依赖树。

```js
const HERE = path.dirname(fileURLToPath(import.meta.url))
const bases = [
  process.env.DSH_PROFILE_DIR,
  path.resolve(HERE, '..', '..'),        // <profile>/node_modules
  os.homedir(),                          // dsh 安装根
].filter(Boolean)
```

**坑三：DSH 的 LLM 路由比直连慢一个数量级。**
同一条 prompt、同一个 `deepseek-chat`：

| 路径 | 耗时 |
|---|---|
| `ctx.llm.prepareCall` + stream（DSH 路由） | 8 秒仍不返回 |
| 直连 `https://api.deepseek.com/chat/completions` | **0.5 秒** |

语音输入等不起 8 秒。解法是给融合留一条**可选的直连路径**：配置里给了 `fusion.endpoint`
就自己发 OpenAI 兼容请求，没给仍走 `ctx.llm`（对别人的部署更友好）。注意直连发出的是
**转写文本**，不是音频——音频始终只在本地引擎里。

### 11.5 两个便宜但有效的防线

**语言一致性过滤。** 实测 whisper 在低信噪比的中文语音上会**整句输出冰岛语**
（`Var vel þérsta titillega gæts hljós mig.`）。判据很简单：语言是 zh/yue/ja/ko 时，
候选里一个 CJK 字符都没有就判为不可信，在融合前剔除。剔除后只剩一个候选 → 走单引擎，
连模型调用都省了。

**白名单平局判据。** 两路互相矛盾时置信度都很低且相同，原来按顺序取第一条，结果取到了
幻觉。改成：平局时优先选**命中术语白名单**的那条。`法律是在地上的家人` vs
`把Redis的TTL改成60秒`，显然选后者。

**一致性短路。** `agreement ≥ 0.9` 直接取共识文本，不调模型（策略记为 `consensus`）。
两路已经一致时，花 1 秒让模型复述一遍没有收益。

### 11.6 配置长这样

```yaml
- id: asr-fusion
  config:
    language: zh
    fusion:
      strategy: llm-merge
      # 直连快路径；留空则走 DSH 的模型路由（慢，但不碰本机凭据体系）
      endpoint: https://api.deepseek.com/chat/completions
      model: deepseek-chat
      timeoutMs: 4000
      # 出现只差一两个音的写法时按白名单输出（实测 TTL 会被听成 DDR/DTL）
      glossary: TTL、gRPC、kubectl、CrashLoopBackOff、docker-compose、healthcheck、
                stacktrace、gzip、snake_case、camelCase、Redis、S3、JSON、namespace、
                pod、rebase、CI、PR、main、email、timeout
```

引擎列表不设上限，`kind` 支持 `whisper`（本地 whisper.cpp）、`sensevoice`（本地 sherpa-onnx）、
`openai`（任意 OpenAI 兼容端点，可以写多次）。不配引擎时自动发现本机已有模型。

### 11.7 三次真实口述的记录

| 你说的 | 引擎输出（whisper / sensevoice） | 融合结果 | 耗时 |
|---|---|---|---|
| 就是把 TTL 改成 60 秒 | `就是把KDR改成六十秒` / `就是把KT也L改成60秒。` | `就是把TTL改成60秒` | 13.1 s（路由超时） |
| 把 Redis 的 TTL 改成 60 秒 | `Var vel þérsta…`（冰岛语幻觉） / `my is的TTL改成60秒。` | 过滤幻觉后单引擎 | 9.1 s（路由超时） |
| 把这一件事的 TTL 改成 60 秒 | `把这一件事的TTL改成60秒` / `把这点4的TTL改成60秒。` | `把这一件事的TTL改成60秒` | **3.0 s** |

第三行是可用状态：模型 1.0 秒、总 3.0 秒（约等于 whisper 单独推理的时间），两个引擎都
没听出「这一件事」/「这点4」的差别，模型按上下文选了前者。

### 11.8 顺带踩到的 DSH 插件发布坑

- `npm publish` 必须显式 `--registry https://registry.npmjs.org`（本机默认源是镜像）。
- **npm token 会轮换**：报 401/404 时先比对 `~/.npmrc` 与凭据仓里的 token 是不是同一个。
- 同名包升级要**先 remove 再 install**，直接 install 会报 `already-installed`。
- 从同一路径重装可以**热生效**（`application: applied`）；换了安装目录则会
  `restart-required`，必须重启 host。
- commit subject 首行 ≤ 72 字符，太长会被全局 hook 拒。
- 给市场提 PR 时，fork 出来的 `main` 可能落后上游上万个提交，要先
  `PATCH git/refs/heads/main` 同步到上游 head 再 PUT 文件，否则 PR 会带上无关 diff 变成 dirty。

## 版本记录

- v2（2026-12-01）：新增第十一节「多引擎融合」，记录把融合做成 `dsh-asr-fusion` 插件的
  全过程：`dsh.asr-fusion/1` 契约、置信度公式、三个静默失败的坑（`prepareCall` 空路由、
  宿主缺 `DSH_PROFILE_DIR`、LLM 路由比直连慢一个数量级），以及 13.1 s → 9.1 s → 3.0 s
  的三阶段耗时曲线。第十一节所有数字来自真实口述的三次录音记录，不是估算。
  使用模型：DeepSeek Harness（deepseek-flash）。
  本次消耗 token：本会话累计 input 33.3 万 / output 26.7 万 / cacheRead 9931 万，
  合计约 9991 万 token。
- v1（2026-12-01）：初版。基于一台 macOS（Apple Silicon）上的实测：同一段真人
  录音、VAD 切 10 句、逐句双引擎对比（SenseVoice fp32 vs whisper.cpp
  large-v3-turbo），术语保留率与中文 CER 均为脚本计算，不是目测。下载可达性实测：
  `huggingface.co` 超时、`hf-mirror.com` 0.7 秒。
  使用模型：DeepSeek Harness（deepseek-flash）。
  本次消耗 token：本会话累计 input 12.8 万 / output 11.6 万 / cacheRead 2389 万，
  合计约 2414 万 token。
