# 为什么 GitHub 叫 Pull Request 而不是 Merge Request

```{contents}
```

## 一句话结论

**Pull Request（PR）和 Merge Request（MR）是同一件事在不同产品里的叫法，底层 Git 工作流完全一样。**

你觉得应该叫 Merge Request，是因为你站在**最终动作 / 目标分支**的角度看问题：“我申请把代码合进 `main`”。
而 GitHub 沿用 PR 这个名字，是因为它继承了 Linux 内核 / Git 原生的分布式协作传统：站在**维护者（maintainer）**的角度，这句话的原文是：

> **Please pull from `<仓库 URL>` `<分支>`**（请你从我的仓库把这个分支 pull 过去）。

也就是：**我请求你执行一次 `git pull`**。`pull` 修饰的是维护者要做的事，不是提交者要做的事。

| 对比项 | Pull Request（PR） | Merge Request（MR） |
| --- | --- | --- |
| 本质功能 | 提交分支 → 代码评审 → CI → 合入（或关闭） | 完全相同 |
| 命名视角 | **代码流向 + 维护者动作**：请对方从我这儿拉取并合入 | **目标分支结果**：请把源分支合并进目标分支 |
| 对应的原生命令 | `git pull <URL> <branch>`（= fetch + merge） | `git merge <branch>`（前提是提交已在本地） |
| 历史来源 | BitKeeper `bk pull` → `git request-pull` → GitHub（2008） | GitLab（2011 年底 2.0 版本）为直观另起的名字 |
| 常见平台 | GitHub、Bitbucket、Azure DevOps、Gitea、Forgejo、Codeberg | GitLab、SourceForge |

## 一、关键技术原因：`git merge` 根本不认仓库 URL，`git pull` 认

这一点直接解释了为什么当年不叫 `merge request`：**在最原始的协作场景里，维护者想合你的代码，能用的一条命令就是 `git pull`，而不是 `git merge`**。

在分布式工作流里（比如你 fork 了我的仓库，或者在内核邮件列表协作），你的提交**只存在于你的仓库里**，维护者本地对象库里根本没有这些 commit。此时：

- **`git merge` 只能合“本地已有的 commit / 分支名”**。你直接把一个仓库 URL 或路径传给 `git merge`，它会报错说这不是一个可合并的引用。
- **`git pull <URL> <branch>` 可以接收远端仓库地址**，它一条命令把 `git fetch`（把对方的提交拉进本地对象库）和 `git merge`（合并进当前分支）一起做完。

下面是一个最小实验，在任何装了 Git 的机器上都能复现（`commit` 信息遵守 Conventional Commits，避免被本地 commit-msg hook 拦截）：

```bash
TMP=$(mktemp -d)
git init -q -b master "$TMP/upstream"
git -C "$TMP/upstream" commit -q --allow-empty -m "chore: init"
git clone -q "$TMP/upstream" "$TMP/fork"
git -C "$TMP/fork" commit -q --allow-empty -m "feat: add feature"

# 维护者尝试直接 merge 一个仓库地址：失败
git -C "$TMP/upstream" merge "$TMP/fork"
# 输出：merge: /tmp/.../fork - not something we can merge

# 维护者用 git pull 从对方仓库地址拉取并合入：成功
git -C "$TMP/upstream" pull "$TMP/fork" master
# 输出：Updating ... Fast-forward ...

rm -rf "$TMP"
```

所以当年的人请人合代码，自然写的是“请你执行 `git pull`（`Please pull ...`）”，后来这个词组直接名词化成了 **pull request**。不是他们没想到 `merge`，而是 `git merge` 单独干不了从远端仓库拉代码这件事。

## 二、历史传承：这名字比 GitHub 大，甚至比 Git 还大

### 1. BitKeeper 时代（2002–2005）：`bk pull` 邮件

Linux 内核在改用 Git 之前，核心维护者用的是商业分布式版本控制工具 BitKeeper。子系统维护者准备好代码后，会发邮件请 Linus 拉取，邮件正文直接就是命令：

> Linus, please do a
>
>     bk pull bk://bk.arm.linux.org.uk/linux-2.5-pci
>
> to include the latest PCI changes from ...

（出处：2003-03-22 Russell King 发给 Linus 的邮件，LKML 存档链接见文末。）

大家天天收到这种 “please do a `bk pull`” 的邮件，就把它简称为 **pull request**。

### 2. Git 原生时代（2005 至今）：官方内置 `git request-pull`

2005 年 Linus 写 Git 就是为了替代 BitKeeper，自然完整继承了这套流程，并且官方内置了生成这种请求的命令 **`git request-pull`**（2005 年 7 月由 Ryan Anderson 首次提交）。

Git 官方手册 `gitworkflows(7)` 在 “Merge workflow” 一节写得很明白（原文）：

> If you are a maintainer and would like to merge other people's topic branches to the integration branches, they will typically send a request to do so by mail. Such a request looks like
>
> ```
> Please pull from
>     <URL> <branch>
> ```
>
> In that case, `git pull` can do the fetch and merge in one go...

而 `git-request-pull(1)` 的 DESCRIPTION 第一句就是：

> Generate a request asking your upstream project to **pull changes into their tree**.

直到今天，Linux 内核仓库里的合并提交标题仍然是这种格式：

```text
Merge tag 'for-linus' of git://git.kernel.org/pub/scm/linux/kernel/git/...
```

这个标题正是维护者执行 `git pull <仓库URL> <tag>` 时 Git 自动生成的 merge commit 信息（`Merge ... of <URL>`）——**命令行层面的“pull”一直活生生地存在于 Git 和内核历史里**。

### 3. GitHub 时代（2008–2011）：最硬的证据——2011 年才有 Merge 按钮

GitHub 2008 年上线，面向的正是用 Git、混内核/开源社区的那批人。2008 年 2 月 23 日它推出这个功能时，没有发明新名字，发布公告的标题甚至透着一股“你们早就在用了吧”的味道：《Oh yeah, there's pull requests now》。

第一版 GitHub PR 几乎就是 `git request-pull` 的网页通知版：

- 你填一个仓库、一个 commit SHA、一段留言，勾选通知哪几个人；
- 对方收到的通知标题是：**`defunkt wants you to pull from defunkt/grit at 4f0ea0c`**（某某想让你从他那儿 pull）；
- 对方点开后，得**回到自己电脑终端里手动敲命令**才能把代码拿下来（当年官方指南给的就是 `git remote add ...` + `git pull ...` 这类步骤）。

**决定性时间线**：GitHub 直到 **2011 年 4 月 25 日**才给 PR 加上网页上的 **Merge 按钮**（官方博客《The Merge Button》，作者 Aman Gupta）。这篇博客原话是：

> Traditionally, merging this pull request required **multiple steps via the git command line**. Not anymore!
> （传统上，合并这个 pull request 需要在 git 命令行里走好**好几个步骤**。现在不用了！）

也就是说：

- **2008–2011 这三年里，GitHub PR 在网页上根本没有“合并”这个动作可点**，维护者收到 PR 后唯一能做的就是去终端 `git pull`。那时候不叫 Pull Request 才叫名不副实。
- 2010 年 8 月的 **Pull Requests 2.0** 把它改造成今天的样子（“living discussions about the code you want merged”，即围绕代码的持续讨论 + diff 评审），2011 年 2 月加了行内评论、4 月加了 Merge 按钮。但此时 **pull request** 这个名字已经叫了三年，早成了行业惯用语，没有改名的必要。

## 三、那 GitLab 为什么叫 Merge Request？其他平台叫什么？

GitLab 是后来者（2011 年发布，2011 年 12 月 2.0 版本引入 Merge Requests）。它不用背着 Linux 内核邮件列表的历史包袱，于是选了一个**对新手更直白、面向最终结果**的名字：

- 不用先向新人解释 `git pull = fetch + merge`（很多新手看到 “pull request” 的第一反应就是：“拉代码？我是来合代码的啊，我又没让你 pull 我本地？”——这正是觉得 MR 更合理的直觉来源）；
- GitLab 的核心场景偏企业内同仓多分支 + MR 合并进目标分支（target branch），界面直接让你选 Source branch → Target branch，最终动作就是 merge 进 target branch，所以叫 Merge Request 非常自洽。

各平台叫法一览：

| 平台 / 生态 | 名称与缩写 | 备注 |
| --- | --- | --- |
| GitHub（含 GitHub Enterprise） | Pull Request（PR） | 沿用 Git 内核社区传统 |
| Bitbucket | Pull Request（PR） | 最早做 Mercurial，hg 的拉取命令同样叫 `hg pull` |
| Azure DevOps / Azure Repos | Pull Request（PR） | 跟随 GitHub 习惯 |
| Gitea / Forgejo / Codeberg | Pull Request（PR） | 跟随 GitHub 习惯 |
| GitLab | Merge Request（MR） | 面向合并结果命名 |
| SourceForge | Merge Request（MR） | 少数也叫 MR 的老平台 |
| Gerrit | Change（变更） | 更彻底：评审单位是单个 commit/Change，连分支合并都不强调 |
| Linux 内核 / Git 邮件列表 | `[GIT PULL]` 或 `[PATCH]` | 维护者间用 `git request-pull`；普通贡献者用 `git format-patch` + `git am` |

**结论：PR 和 MR 没有任何功能上的本质区别**，就是不同厂商的品牌术语。写脚本、敲 CLI 时才需要严格区分（GitHub CLI 是 `gh pr create`，GitLab CLI 是 `glab mr create`）。

## 四、其实叫 Merge Request 也没完全说对

如果按“最终执行哪条 Git 命令”来抠字眼，今天的 MR 同样名不副实：

1. **合入方式不止一种 merge**：现在点一下按钮，平台可以执行普通合并（产生 `--no-ff` merge commit）、Squash and merge（压成一个新提交，原分支的 commit 不进主线）、Rebase and merge（变基后快进，**根本不产生 merge commit**）。后两种严格说都不算一次传统的 branch merge。
2. **PR/MR 的主体早就不是“合并”这一下，而是评审与讨论**：它可以评审好几天、push 十几次修改、跑 CI、被 close 掉而永远不合入。GitHub 2010 年 PR 2.0 的官方定义就已经是“关于代码的持续讨论（living discussions）”了。

所以今天把 PR / MR 当成一个**专有名词（code review 的载体）**理解即可，不用逐字翻译。

## 五、动手验证（可照抄实例）

### 实例 1：看看 Git 原生 PR 长什么样（纯本地、不联网）

在任意一个至少有 2 个提交的 Git 仓库根目录执行：

```bash
# 语法：git request-pull <起点commit> <仓库URL> [终点commit]
# 这里用当前目录 . 当仓库 URL，比较 HEAD~1 到 HEAD 的差异
git request-pull HEAD~1 . HEAD
```

真实输出结构如下（hash 和提交标题随所在仓库变化）：

```text
The following changes since commit 6363225cfefde827c58a3a6f521711e92a6a571a:

  docs(ai): 新增 AI 时代内源开源与分层管控方案 (2026-12-22 15:18:26 +0800)

are available in the Git repository at:

  . HEAD

for you to fetch changes up to eb82287edab7dbb92072701e859b227dd225f2d1:

  docs(ai): 新增 Skill 与 MCP 适用场景对比 (2026-12-23 16:06:49 +0800)

----------------------------------------------------------------
Xiang Wang (1):
      docs(ai): 新增 Skill 与 MCP 适用场景对比

 ai/tools/README.md       |   1 +
 ai/tools/skill-vs-mcp.md | 141 +++++++++++++++++++++++++++++++++++++++++++++++
 2 files changed, 142 insertions(+)
```

维护者收到这段话后要做的事，用一句话就能概括：**去这个 URL 把这段历史 pull 下来**。换成 GitHub 场景，把 `.` 换成你的 fork 地址即可：

```bash
# 可照抄模板：<你的用户名> 换成 GitHub 用户名，其他按分支名替换
git request-pull origin/master https://github.com/<你的用户名>/linux-reference.git my-feature
```

### 实例 2：在命令行手动“pull 一个 GitHub PR”（最贴近字面意思）

GitHub 把所有开放 PR 的代码放在特殊引用 `refs/pull/<PR号>/head` 下，不需要装 `gh` 也能直接拉。假设你要合别人的一个 PR：

**方式 A：先拉下来审查，满意后再合（安全，推荐）**

```bash
# 可替换变量：<PR号> 例如 123；<源分支名> 可自取，例如 pr-123
git fetch origin pull/<PR号>/head:pr-<PR号>
git switch pr-<PR号>        # 本地查看代码、跑测试

# 审查通过后切回目标分支合入（可替换 master 为你的目标分支，如 main）：
git switch master
git merge --no-ff pr-<PR号>
```

**方式 B：一句话 literally 执行 “pull request”（维护者老派做法）**

```bash
# 先确保自己当前在目标分支上（如 master / main），然后直接从 PR 引用 pull：
git switch master
git pull origin pull/<PR号>/head
```

方式 B 执行的就是最标准的 `git pull`（fetch PR 的 head 到 `FETCH_HEAD` 并立即 merge 进当前分支）——看，**一个 GitHub Pull Request，最后真的是靠 `git pull` 合进去的**。

## 判定口诀与常见误区

**口诀**：
> PR 看的是**维护者敲的命令**（`git pull`），MR 看的是**目标分支的结果**（merge）；一个说“请你从我这儿拉”，一个说“请把我的合进去”。

常见误区：

1. **误以为 pull request 是让“提交者”去 `git pull`**。不是。是请求**接收方（维护者 / 目标仓库）** pull 提交者的代码。
2. **误以为 `git pull` 只是下载代码，不含合并**。`git pull` 默认就是 `git fetch` + `git merge`（除非配了 `--rebase` 或 `pull.ff only`），拉下来当场就合进当前分支了。
3. **误以为 GitHub 发明了 PR，或者 PR/MR 是两种不同的评审机制**。PR 概念来自 BitKeeper/Linux 内核并内置于 Git（`git request-pull`）；GitHub 和 GitLab 提供的网页功能是一回事，只是合并策略、权限门禁、CLI 参数等平台细节不同。

## 参考资料与原始出处

- `git-request-pull(1)` 官方手册（“asking your upstream project to pull changes into their tree”）：<https://git-scm.com/docs/git-request-pull>
- `gitworkflows(7)` 官方手册 Distributed Workflows 一节（`Please pull from <URL> <branch>` 与 `git pull` 一步完成 fetch+merge）：<https://git-scm.com/docs/gitworkflows>
- Daniel Smith, *A Brief History of the Pull Request*（2023-11-19，考证 BitKeeper 2003 年邮件、`git request-pull` 2005 年起源、GitHub 2008/2010/2011 各节点，含原始邮件与官方指南存档链接）：<https://rdnlsmith.com/posts/2023/004/pull-request-origins/>
  - 2003-03-22 Russell King 的 `bk pull` 邮件原文（LKML）：<https://lore.kernel.org/lkml/20030322165525.D8712@flint.arm.linux.org.uk/>
  - `git request-pull` 2005 年 7 月首次发布邮件（Git mailing list）：<https://lore.kernel.org/git/20050726073036.GJ6098@mythryan2.michonline.com/>
  - GitHub 2008-02-23 发布公告存档（*Oh yeah, there's pull requests now*）：<https://web.archive.org/web/20081119104228/http://github.com/blog/3-oh-yeah-there-s-pull-requests-now>
  - GitHub 2008 年原始 Pull Request 使用指南存档（含 `defunkt wants you to pull...` 通知截图）：<https://web.archive.org/web/20080303043315/http://github.com/guides/pull-requests>
- GitHub 官方博客, *Pull Requests 2.0*（2010-08-31，PR 变为代码评审讨论）：<https://github.blog/2010-08-31-pull-requests-2-0/>（旧链接跳转至 <https://github.blog/news-insights/the-library/pull-requests-2-0/>）
- GitHub 官方博客, *The Merge Button*（2011-04-25，首次引入网页 Merge 按钮，“Traditionally... multiple steps via the git command line”）：<https://blog.github.com/news-insights/the-library/the-merge-button/>
- GitLab 2.0 发布公告（2011-12-22，含 Merge Requests）：<https://about.gitlab.com/releases/2011/12/22/gitlabhq-v2-0-moderno/>

## 版本记录

- v1（2026-12-24）：初版。解释 Pull Request 与 Merge Request 命名差异的视角根源、`git merge` 不认仓库 URL 的技术原因、BitKeeper → `git request-pull` → GitHub（2011 年才有 Merge 按钮）的历史脉络，附可照抄验证命令。使用模型：DeepSeek Harness（k3.2-flash）。本次会话消耗（定稿时统计）：输入 144,698 / 输出 36,470 / 缓存读 2,369,498，总计 2,550,666 tokens。
