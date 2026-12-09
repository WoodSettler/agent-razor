# drift

> 在 `git commit` 之前，抓住"在我电脑上能跑、别人拉下来必报错"的隐性配置漂移。

一个给独立开发者用的本地 CLI，只干一件事：对比**你本地真正跑通的配置**和**你仓库里给别人看的配置**，把两者之间悄悄漂开的差异，提前摆到你面前。

## 它解决什么

你写代码时一切正常，因为你的 `.env` 里有一个别人没有的值：

- 一个本地才有的 `DATABASE_URL`
- 一个 hardcode 进脚本的临时 token
- 一条只在 README 里写过、`.env.example` 早就漏掉的变量
- 一个你加了、但**忘了写进 `.env.example`** 的新环境变量

这些不会让你的本地报错，但会让下一个 clone 仓库的人卡在一个你必须亲自解释的报错上。`drift` 在提交前替你把它们揪出来，而不是让你的用户成为你的 CI。

## 安装

```bash
# npm
npm install -g drift

# 或直接从仓库构建
git clone <your-repo-url>
cd drift && npm install && npm run build
```

（如果你是发布第一天，这里贴你实际的包名和发布渠道，别让第一条命令跑空。）

## 快速上手

在你的项目根目录跑：

```bash
drift
```

它会：

1. 扫描你本地真实的 `.env` / 环境变量 / 运行进程里实际用到的配置
2. 读取仓库里给别人看的 `.env.example`、`README.md` 等参考文件
3. 逐项对齐，输出一份**漂移清单**

### 典型输出

```
drift v0.1.0 · 发现 3 处配置漂移

✗ MISSING   DATABASE_URL    在 .env 里存在，但 .env.example 未声明
                             → 别人 clone 后启动会直接报错
✗ EXTRA     SUPABASE_KEY    .env.example 声明了，但 README 未提及
                             → 文档与示例不一致
✗ VALUE     DEBUG            .env.example 说 false，本地实际是 true
                             → 提交时可能误带调试开关
```

## 命令

| 命令 | 作用 |
|------|------|
| `drift` | 扫描并对齐当前目录，全量检查 |
| `drift check` | 仅检查，输出漂移清单（也支持 `--json`） |
| `drift --json` | 输出机器可读的 JSON，方便接 CI / pre-commit hook |
| `drift init` | 生成可选的 `drift.config` 配置模板 |

## 最省事的用法：挂进 git hook

把 `drift` 接进 pre-commit，让每一次提交都自动拦住漂移：

```bash
# 以 husky 为例
npx husky add .husky/pre-commit "drift check"
```

或直接写原生 hook：

```bash
cat > .git/hooks/pre-commit <<'EOF'
#!/bin/sh
drift check || exit 1
EOF
chmod +x .git/hooks/pre-commit
```

有漂移时 `drift` 返回非零退出码，commit 被打断，问题进不了历史。

## 配置

支持一个可选的 `drift.config`：

```json
{
  "sources": [".env", ".env.local"],
  "references": [".env.example", "README.md"],
  "ignore": ["LOCAL_DEBUG_ONLY"]
}
```

- `sources`：本地真实配置从哪来（环境变量、文件、进程）
- `references`：仓库里给别人看的参考从哪来
- `ignore`：明确声明"就是本地专用"的变量，漂移也不报

## 它不是什么 / 不是什么范围

- **不是** dotenv 管理器，不帮你加载或合并环境变量
- **不是** 密钥扫描器，不承诺找所有泄露的 secret
- **不上传任何东西** —— 全部离线，本地对比，凭据永不离开你的机器

## 谁该用它

- 独立开发者 / 一个人维护 side project，文档和代码容易悄悄脱节
- 有一堆环境变量、`.env.example` 常年没更新的开源项目 maintainer
- 每次回答"为什么我在你机器上跑不起来"跑到心力交瘁的人

## 许可

MIT
