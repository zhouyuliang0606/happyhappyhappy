# Agent 骨架：能挖到什么程度（结论）

> 尝试了三种挖法，结果如下。**诚实结论：符号层能挖到，实现层挖不到。**

---

## 一、三种挖法及结果

| 挖法 | 工具 | 结果 | 原因 |
|---|---|---|---|
| **符号表** | pclntab 解析 | ✅ **553 个符号全部拿到** | Go 保留函数名 |
| **伪代码** | Ghidra 反编译 | ❌ 不可读 | Go 栈检查 + 内联 + 无类型 |
| **调用图** | Ghidra 引用分析 | ❌ 拿不到 | 小函数被内联，调用消失 |

### 伪代码长什么样（`agentcore.Run` 反编译结果）

```c
undefined1 [16] agentcore_Run(int param_1, undefined8 param_2, ...) {
  if (((param_7 == 0xd) || (param_8 == 10)) && (*(char *)(param_6 + 1 + unaff_RDX) == '-')) {
    ...
  }
  iVar3 = *(uint *)(param_1 + 0x18) - uVar1;
  if (*(int *)(param_1 + 0x38) <= iVar3) { ... }
}
```

**问题**：
- `&stack0x00000000 <= *(unaff_R14 + 0x10)` —— 这是 Go 的 goroutine 栈扩容检查，出现在每个函数开头
- `extraout_RAX` / `auVar8[56]` —— Go 多返回值走寄存器，Ghidra 拆成变量对
- 没有类型信息（DWARF 被 strip 了）
- 想读的逻辑全被内联展开

### 调用图为什么是空的

```
=== harness.(*loop).run
   (function boundary not found)

=== harness.Query
   -> FUN_0048eb80     ← runtime.makeslice
   -> FUN_0048ab40     ← runtime.memmove
   -> FUN_00491ce0     ← runtime.morestack
```

**调的全是 runtime 函数**，因为 Ghidra 没识别出中间层。而中间层之所以消失，是因为 **Go 编译器把小函数内联了** —— 源码里的 `loop.run() → requestMessages() → streamAndExecute()` 调用链，在机器码里被展开成一条直线，调用指令根本不存在。

---

## 二、为什么 norma 特别难

```
buildinfo: github.com/Autumn-27/norma v0.4.3 => ./third_party/norma
```

**它是 vendored 的私有模块，不是公开依赖。**

- GitHub 上找不到源码（`github.com/Autumn-27/norma` 不是公开仓库）
- 作者用 `./third_party/norma` 本地替换，说明是内部框架
- 所以只有两条路：**挖二进制**，或者**自己写**

---

## 三、挖到的符号 = 一份现成设计文档

虽然实现挖不到，但 553 个符号名已经把每个函数的职责写清楚了。**符号名就是天然的接口文档。**

### agentcore（主循环）

```
NewSession          建会话
Session.Close       关会话
Session.Resume      恢复会话（断点续跑）
Session.Prompt      单次提示
Session.system      系统提示构造
buildSystemReminder 每轮注入提醒
Run                 主循环
```

**从这 7 个名字就能推出完整生命周期**：NewSession → Prompt/Run（循环）→ Resume（异常恢复）→ Close。

### harness（单轮执行，14 个）

```
Query                     单轮入口
loop.run                  循环体
loop.requestMessages      组消息
loop.streamAndExecute     流式：边收边执行
loop.completeAndExecute   非流式：收完再执行
loop.execOne              执行单个工具
loop.finish               结束
loop.beginSettlement      结算（收尾统计）
loop.handleMaxOutputTokens 处理输出截断
loop.checkBudgetContinue  预算检查
loop.maybeInjectTodoReminder 注入 TODO 提醒
loop.recordNewBoundary    记录压缩边界
loop.injectTaskNotifications 注入任务通知
capOutput                 输出截断
```

**这条链自解释**：run → requestMessages → (stream|complete)AndExecute → execOne → finish。

### memory（长期记忆，22 个）

```
Store.Scan / readFile / Save / Index / rebuildIndex / buildIndex   存储与索引
Store.Relevant       检索（=> 打分排序）
tokenize / score     检索算法
parseFrontmatter / renderFrontmatter   markdown + YAML 格式
Age / stalenessNote  记忆老化
RenderForInjection   渲染进上下文
Tools / RecallTool / RecordTool       两个工具
```

**关键推断**：`RecallTool` / `RecordTool` 是**工具**（不是自动机制），说明记忆的读写由 agent 主动决定。

### permission（3 个）

```
Evaluate     评估
matchRule    规则匹配
```

---

## 四、真正能拿到的三样东西

| 拿到 | 内容 | 价值 |
|---|---|---|
| **组件划分** | 13 个组件 + 各自符号数 | 知道该写几个模块 |
| **函数清单** | 553 个函数名 | 每个模块该有哪些函数 |
| **职责边界** | 从名字能看出调用顺序 | 知道流程长什么样 |

**再加两样从字符串挖到的：**

| 拿到 | 内容 |
|---|---|
| **压缩 prompt 原文** | Tier 3 的 ULTRA-CONDENSATION 指令（完整英文） |
| **归档标签格式** | `<noa-archive block="b6" tier="2" range="m0012-m0160" path="/abs/b6.md"/>` |

---

## 五、不能拿到的

| 拿不到 | 原因 |
|---|---|
| 完整实现逻辑 | Go 内联 + 无类型信息 |
| 调用关系 | 小函数被内联，调用指令消失 |
| 结构体字段布局 | DWARF 被 strip |
| 算法细节（如 score 打分公式） | 藏在被内联的代码里 |

---

## 六、结论：符号名够用了

**你不需要它的实现，你需要它告诉你"该有哪些函数"——这个已经拿到了。**

比如写 `core/loop.py`，对着 `harness` 的 13 个函数名：

```python
def run(self):                    # loop.run
    while True:
        msgs = self.request_messages()      # loop.requestMessages
        if self.stream:  self.stream_and_execute(msgs)   # loop.streamAndExecute
        else:            self.complete_and_execute(msgs) # loop.completeAndExecute
        if self.check_budget(): break        # loop.checkBudgetContinue
        if self.inject_todo():  continue     # loop.maybeInjectTodoReminder
    self.finish()                            # loop.finish
```

**这就是为什么挖符号比挖伪代码有用**：伪代码给你 500 行看不懂的 C，符号名给你 13 行能直接照着写的方法签名。

---

## 七、一句话

**Agent 骨架挖到"符号层"为止：553 个函数名 + 13 个组件划分 + 2 段 prompt 原文。伪代码和调用图因为 Go 内联拿不到，norma 又是私有模块没有源码。但符号名本身就是设计文档——每个函数该干什么、按什么顺序调，名字里全写着了。照这个写，比读 500 行伪代码快。**
