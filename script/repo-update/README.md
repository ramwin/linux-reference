---
orphan: true
---

# repo-update（工具已迁出本仓）

这里曾经放着 `repo-update.py` + `rules.toml` + `codes.md`（主仓/子模块批量维护脚本，
说明见 `ai/coding/repetitive-ops-automation.md`）。2026-12-13 起**只保留技能包一份实现**，
本仓不再留副本——两份拷贝上次已经漂移（脚本同版本、`codes.md`/`rules.toml` 各改各的），
留一份才不会再对不上。

- 源码 / 文档：<https://github.com/ramwin/dsh-skill-repo-update>
- 安装：`dsh plugin add dsh-skill-repo-update`（npm 同名包；装完 `repo-update` 进技能目录）
- 直接用：

```bash
RU=$HOME/.dsh/profiles/web/node_modules/dsh-skill-repo-update/skills/repo-update/scripts/repo-update.py
python3 "$RU" --repo ~/github --dry-run                    # 先看计划
python3 "$RU" --repo ~/github --all-subs --apply --skip-ask --main-rebase pointers
```

设计思路、错误信封的由来、以及「哪些决策该交给机器、哪些必须停下问人」写在
[重复性运维：把「感知」交给脚本，把「判断」留给 AI](../../ai/coding/repetitive-ops-automation.md)。
