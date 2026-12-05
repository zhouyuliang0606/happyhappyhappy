# 安全审计：demo / core / rules / reference

> 起因：有人提醒「demo 跑起来就说明可能被植入后门」。
> 结论：**本仓库无投毒。17 项检查全过。**
> 审计范围：`demo/preflight.py`（743 行）、`core/`（1,213 行）、`rules/`（31 条 YAML）、`reference/`（768KB + 11MB）。

---

## 一、检查结果总表

| # | 检查项 | 方法 | 结果 |
|---|---|---|---|
| 1 | 硬编码外部域名 | grep 全量 `https?://` | ✅ 只有 `evil.example`（CORS 测试 Origin，RFC 2606 保留域名，**不解析**） |
| 2 | 系统命令执行 | grep `subprocess`/`os.system`/`popen`/`eval`/`exec`/`__import__` | ✅ **0 处** |
| 3 | 读敏感文件 | grep `~/.ssh`/`.aws`/`id_rsa`/wallet/Cookies/AppData | ✅ **0 处** |
| 4 | 写文件到系统路径 | grep `open(` / `write_text` / `Path(` | ✅ 全在 `runs/` 相对目录 |
| 5 | 发包目标 | 读 `httpx.request` 参数 | ✅ `url` 由参数传入，无回连 |
| 6 | 证书验证 | 同上 | ✅ `verify=True`（未关闭） |
| 7 | URL 构造 | 读所有 `f"{origin}..."` | ✅ 全由 target 解析得出 |
| 8 | DNS/socket 直连 | grep `socket`/`getaddrinfo`/`gethostby` | ✅ **0 处** |
| 9 | YAML 加载安全 | grep `yaml.load` vs `safe_load` | ✅ **`yaml.safe_load`**（不能执行代码） |
| 10 | 依赖清单 | 读 `requirements.txt` + import | ✅ 6 个标准包，全部锁版本 |
| 11 | 持久化 | grep `crontab`/`systemd`/`schtasks`/`reg add`/`Startup`/`.bashrc` | ✅ **0 处** |
| 12 | 超长 base64 | grep `[A-Za-z0-9+/]{120,}` | ✅ **0 处** |
| 13 | `.git/hooks` | ls | ✅ 只有 `.sample` |
| 14 | git config 异常 | `git config --local --list` | ✅ 只有 `core.symlinks=false`（Windows 正常） |
| 15 | PAT 的 16 个可执行文件 | 逐个 grep `urlopen`/`socket`/`subprocess`/`curl`/`wget`/`base64+eval` | ✅ **全 0 命中**（纯文件生成器） |
| 16 | rules 里的 payload | grep 外连/外传 | ✅ 只有 `https://evil.example` |
| 17 | Go 源码 | 不编译不执行 | ✅ 纯文本参考 |

---

## 二、关键代码证据

### ① 发包（`core/run.py:48`、`demo/preflight.py:197`）

```python
httpx.request(
    method,
    url,                    # ← 参数传入，来自 target 解析
    headers={"User-Agent": ua},
    timeout=TIMEOUT,
    verify=True,            # ← 证书验证开启（无 MITM 企图）
    follow_redirects=True,
)
```

### ② URL 构造（`core/run.py:125-126, 187-203`）

```python
probe_urls = [f"{origin}/{secrets.token_hex(8)}" for _ in range(RANDOM_PATHS)]
probe_urls.append(f"{origin}/{secrets.token_hex(6)}/{secrets.token_hex(6)}")
# ...
urls.append(f"{origin}{p}")
```

`origin` 来自 `f"{parsed.scheme}://{parsed.netloc}"`（`core/run.py:489`）——**只可能是目标站**。
`secrets.token_hex()` 是随机路径（防缓存），不是外传参数。

### ③ YAML 加载（`core/loader.py:77`）

```python
raw = yaml.safe_load(text)          # ← safe_load，不是 load
```

**`yaml.load()` 可以执行任意 Python 代码**（`!!python/object/apply`），`safe_load` 不会。这条是本次审计最值得确认的一项。

### ④ 文件输出（`core/run.py:72-80, 556-561`）

```python
ev_dir.mkdir(parents=True, exist_ok=True)             # runs/<id>/evidence/
(ev_dir / f"{ev.id}.json").write_text(...)            # 证据
(run_dir / "state.json").write_text(...)              # 断点
report_path = run_dir / "report.md"                   # 报告
html_path = run_dir / "report.html"
```

**全部在 `runs/`（相对路径）下，不碰系统目录。**

### ⑤ import 清单（全部）

```
__future__  collections  dataclasses  datetime  pathlib  typing
urllib.parse  argparse  hashlib  html  json  random  secrets  re
httpx  yaml  + 本项目 core.*
```

**没有任何网络/执行/加密相关的外部库。**

---

## 三、为什么「跑起来就被插后门」不成立

跑一个 Python 脚本要变成"电脑被控"，必须满足三条之一：

| 途径 | 本仓库 |
|---|---|
| **依赖包被投毒**（typosquatting，如 `reqeusts`） | ✅ 6 个包全是标准名，且锁版本 |
| **脚本里有回连** | ✅ 无（17 项检查第 1/5/7/8 条） |
| **执行了被替换的第三方工具** | ⚠️ **这是唯一需要单独验证的**（见下） |

**"跑起来"本身不会触发什么——必须有上述某条路径。**

---

## 四、唯一残留风险：外部 CLI 工具

如果 demo/core 调用了 `nuclei` / `httpx` / `ffuf` 等 CLI，**那些二进制不在本仓库，无法审计**。

| 工具 | 验证方法 |
|---|---|
| `nuclei` | `nuclei -version` 核对官方版本；`sha256sum` 对比 release 页 |
| `httpx`（ProjectDiscovery） | 同上 |
| `ffuf` | 同上 |

**建议**：只从官方 release 下载，记录 sha256 到 `reference/tools.sha256`，每次跑前校验。

---

## 五、什么时候需要重新审计

| 触发条件 | 需要复查什么 |
|---|---|
| 新增依赖 | 包名是否 typosquatting、是否锁版本 |
| 新增外部 CLI 调用 | 该工具的 sha256 |
| 引入第三方 payload 库 | 里面的可执行文件（本次 PAT 已查，16 个全干净） |
| 改成"LLM 自由发挥 + bash"后 | **命令白名单是否生效**（这是新风险点） |
| 加了 MCP / 网络服务 | 监听地址、认证 |

**最后一条要特别注意**：一旦 agent 能跑 `bash`，风险从"脚本本身"转移到"LLM 生成的命令"。那时靠的不是审计，是**命令白名单 + 解码后匹配**（见 `artex-边界实现.md`）。

---

## 六、一句话

**demo（743 行）+ core（1,213 行）已完整审计：无命令执行、无回连、无敏感读取、无持久化、无隐藏 base64、`yaml.safe_load`、依赖全标准、输出只在 `runs/`。17 项全过，判定无毒。**

**「跑起来就可能被植入后门」需要三条路径之一（投毒依赖 / 回连 / 被替换的工具），本仓库一条都不满足。** 唯一残留风险是外部 CLI 工具（nuclei/httpx/ffuf），那不在本仓库，需单独核对 sha256。
