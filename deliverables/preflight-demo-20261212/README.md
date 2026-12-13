# preflight 纵向 Demo（精简包）

> 源码 + 纵向 Demo PRD + 启动说明。
> 版本：2026-12-12

## 当前口径

这是一个**只读安全自测原型**，不是完整平台，也不是“模型自己进去扫”。

- 检测标准由代码定义：匿名未授权怎么判、什么算业务数据、什么算待确认。
- 检测对象自动发现：首页 / 链接 / 表单 / JS / robots / sitemap。
- 模型只负责理解意图、调用白名单工具、解释结果；不选接口、不选参数、不判定。
- 判定由 Python 确定性引擎完成；每条结论绑定证据与覆盖账本。
- “模型自主探索循环 / 多 Agent / 自主选 intent”是后续阶段，不在本包验收内。

## 现在能做什么

输入一个 URL 后，自动完成：

```text
建面（页面 / 链接 / 表单 / JS / robots / sitemap）
  → 随机不存在路径基线
  → 优先对发现的 API 做匿名 control / attack；没有 API 候选时回退探测 GET 页面
  → 确定性 judge 三态
  → evidence + coverage
  → 对话结论 + HTML/Markdown 报告
```

当前只做 **匿名未授权**，scope 固定为**同源 + GET/HEAD**。

## 快速开始

环境：Windows、Node.js 20+、Python 3.11+。

```bat
pip install -r deploy\requirements.txt

rem 首次：安装 API 依赖
node scripts\setup-api.mjs

rem 首次：构建 API、安装 Electron，然后启动
scripts\start-desktop.bat
```

之后日常启动：

```bat
scripts\start-desktop.vbs
```

或生成桌面快捷方式：

```bat
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\create-desktop-shortcut.ps1
```

浏览器模式：

```bat
scripts\start-demo.bat
```

打开 <http://127.0.0.1:5090>。

## 测试输入

在对话里输入：

```text
对 http://127.0.0.1:8000 做一次只读自检
```

本地靶场预期：

- 自动发现 **17** 个 endpoint
- 实测 **8** 个 API：**2 confirmed / 3 inconclusive / 3 not_vuln**
- 覆盖账本：**8 tested / 9 skipped / 0 missing**
- 右侧执行图按事件出现；点节点回对话，点证据打开原文

模型可以不配：走确定性 fallback，纵向结果一致。

公网目标：当前 Demo 是自测模式，操作者负责确认目标为自有或已授权；工具不再逐目标弹授权，也不做白名单拦截。边界靠同源、GET/HEAD、预算和无写入收缩。正式版把授权收进项目创建时的 scope，不在扫描时反复拦。

## 目录

```text
core/                    Python 建面 / 探测 / 判定 / 报告
labs/vuln-site/          本地合成靶场
rules/                   YAML 规则（9 条可执行 + 草案）
config/                  目标配置示例
deploy/requirements.txt  Python 依赖
scripts/                 安装 / 启动 / 快捷方式
packages/api/            Fastify + SQLite + 静态前端
packages/desktop/        Electron 桌面壳
docs/PRD纵向Demo-v1.md   纵向 Demo 规格、事件契约与验收
```

## 已知边界

- 只做匿名未授权；IDOR、账号池、参数注入、上传、JWT 未接
- 只发 GET/HEAD，不写目标数据
- 证据保存 `body_preview`，不是完整响应体
- 没有多 Agent、critic、记忆、复盘
- 桌面壳依赖本机 Node/Python，未打独立安装包
- 本包不含 `node_modules` / Python venv，首次运行需要联网安装
