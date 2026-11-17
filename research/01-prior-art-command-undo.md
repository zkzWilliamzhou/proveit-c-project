# 任意 Shell 命令的文件系统级“撤销”已有大量先例，但工程化通用方案仍未闭环

## 摘要

**答案不是“没有”，而是“已有大量局部实现，但没有一个完全满足题干的全部条件”。** 最直接的先验是 Kazuho Oku 的 **Unco（2014/2015 年开发，2019 年最后提交）**：用户显式以 `unco record -- cmd` 运行命令，工具通过 `LD_PRELOAD`/`DYLD_INSERT_LIBRARIES` 拦截文件操作，记录变更日志，并提供 `undo` 与 `redo`[8]。因此，任何将“undo any command”“Ctrl-Z for the terminal”“filesystem mutation journal”宣传为全新想法的主张，都需要面对明确的专利性和学术新颖性质疑。

2024—2026 年的新项目并非发明了“撤销”，而是把可撤销性迁移到 AI 工作流：`doover`、`oops`、`stepback` 与 `undo-cli` 采用命令分类、shell hook、预快照、文件监视和 Git 存储后端；`oops` 甚至以“Ctrl+Z for the terminal”自居[14][16][19]。它们更接近“按动作或时间点恢复”，而不是对任何进程树、任何平台和任何写路径都透明的命令级事务日志。

**Closest prior art 是 Unco 与 doover 的组合。** Unco 已建立“包装执行—拦截—日志—undo/redo”范式，但已接近停滞；doover 增加了破坏性命令解析、BLAKE3 内容寻址、冲突检查和原子恢复，但仍依赖 Claude Code 钩子，跳过部分构建目录，且当前不原生支持 Windows[14][17]。2026 年 `oops` 更坦白：其受保护目录之外的写入、网络副作用、衍生守护进程和其他进程状态不可撤销[16]。

**Verdict on novelty：MODERATE（工程/产品新颖性），不是 STRONG（概念新颖性）。** 若方案仅是 LD_PRELOAD 拦截、快照回滚或 Git 后端，则新颖性很弱；若能在无 hook、无容器、无 root 的 Windows/macOS/Linux 上透明捕获任意子进程，包括静态链接、setuid、跨挂载、重命名、硬/符号链接、并发写和权限元数据，并保留内容寻址存储与命令级原子恢复，则仍有实质工程价值。外部网络、数据库、设备、daemon、已泄露密钥和跨主机副作用在原理上不可由纯文件系统工具撤销；TOCTOU、符号链接、路径穿越和静态/setuid 绕过也构成不可消除的安全边界[33][34]。

## 1. 用户真正想要的不是“删除回收站”，而是可从后续工作流中切除的因果逆操作

**“撤销命令”至少有四种互不等价的含义，混用会导致严重的过度承诺。** 第一类是删除安全网，例如把 `rm` 换成移动到回收站；第二类是时间快照，例如回到五分钟前的目录状态；第三类是命令事务，例如记录“这一条命令改变了哪些文件”并仅对该命令求逆；第四类是语义回滚，例如把一次部署、数据库迁移或 AI 动作整体撤销。前三类都只处理文件树，第四类才可能涉及网络、进程和远程状态。

题干要求的理想工具显然是第三类加上部分第四类：用户运行“任意命令”，工具知道命令边界，保存受影响的文件系统净效应，之后仅撤销该命令，同时保留其前后工作。这比 `git reset --hard` 更难：Git 管理已提交或可暂存的内容，并不知道 `curl` 写了什么、构建脚本删除了什么，也不会保护未跟踪文件、被忽略文件以及仓库外写入。Git 的 stash 是保存工作目录和索引状态并在之后 apply/pop 的事务，但恢复可能冲突；误 drop/clear 后也无法通过常规机制恢复[1]。Git 能成为存储引擎，却不能单独构成“任意命令级撤销”。

**命令级与时间点级撤销的差别，决定了恢复会不会误伤后续工作。** 如果 `rm -rf build` 后用户又手工修改 `README.md`，纯粹把整棵树回滚到命令之前，会把合法的 `README.md` 修改也抹掉；命令级撤销则要恢复 `build`，同时保留新的 `README.md`。不过，所谓“选择性恢复”并非永远正确：如果后续命令依赖被撤销命令新写入的中间文件，机械地删除该文件会破坏后来状态。因此成熟工具必须显示差异、检测冲突并要求用户确认，而不是假装“一键无损撤销”。

![没有工具同时给出完整命令级回滚](figures/undoshell_coverage_matrix.png)

*图 1：14 个代表项目的覆盖维度。颜色为项目明确主张的能力解读，而非独立测评；来源见第 5—6 章引用 [8]—[31]。*

图 1 表明，按时间点回滚的系统往往覆盖创建、修改、删除、元数据和外部范围，却通常不能证明某一文件改动属于哪条命令；反过来，命令级拦截器知道命令边界，却常把范围限制在工作区、已识别命令或动态链接的进程树内。真正稀缺的不是“能恢复文件”，而是把 **command identity、process ancestry、before-state、after-state、collision-safe replay** 五者绑定。

## 2. 安全删除 CLI 只解决删除，是最容易被误当成“撤销”的一类工具

**安全删除工具的正确定位是“延迟不可恢复性”，不是记录并逆转任意文件操作。** trash-cli、gomi、safe-rm、rmtrash、rip 和 OS 回收站的共同模型是：不立即 unlink，而是移动、记录原路径，并在一段时间后清空。它们可以恢复被删除文件，却不会撤销覆盖、原地截断、重命名、权限改变或新文件创建。

| 项目 | 主要功能与范围 | 明确不覆盖 | 星标/版本（检索日） | 维护状态 |
|---|---|---|---|---|
| trash-cli | 符合 FreeDesktop 规范的 Linux 回收站；`put/list/restore/empty` | 覆盖删除；不撤销 overwrite、truncate、chmod 或后续创建 | 约 4.6k stars；持续低频维护 | 成熟、稳定、长周期更新[3] |
| gomi | 跨平台垃圾箱；多卷、TUI、XDG/legacy 策略 | 同上；其“安全删除”依赖用户以 gomi 代替 rm | v1.6.4；跨平台 | 活跃[4] |
| safe-rm | 删除前拦截或移入回收站；macOS 可保留 Finder Put Back | 不直接恢复 overwrite/chmod；自定义回收目录会丢失部分元数据 | 3.4.1；2025 年更新 | 活跃维护[5] |
| rmtrash | Cygwin 下移动到 Windows `$RECYCLE.BIN` | 只替代危险删除；非 Cygwin 不适用 | 约 0 stars；1 commit | 实质上停滞[6] |
| rip | Rust 删除安全网；墓园式目录、恢复、冲突后缀 | README 不鼓励全局 alias；恢复依赖墓园记录 | 约 1.7k stars；最后主仓提交 2024-04-08 | 维护明显放缓[7] |

**trash-cli 和 gomi 的“还原”语义也并不完全相同。** trash-cli 的 `restore` 把文件送回原始目录（若目录仍存在），gomi 通过 FreeDesktop 信息保持与桌面环境回收站的互操作。safe-rm 揭示了跨平台实现的真实代价：macOS 用 AppleScript/Finder 时可保留 Put Back 元数据，但改成自定义目录或 `mv` 后，这项能力消失；`SAFE_RM_PER_MOUNT` 也只解决跨设备移动变慢的问题，不扩展撤销语义[5]。

**rmtrash 不构成独立技术路线，rip 也不构成命令日志。** rmtrash 的公开页面显示只有一个提交，而 rip 更接近交互式删除工作流；二者都不能通过 hook 观察 `cp A B` 覆盖 B、通过 shell 内置执行 `>file`，或追踪一个构建脚本内部的三级进程树。因此这一类项目最多是 UI/运维习惯层的“软删除”，不能支撑“arbitrary shell command undo”主张。

## 3. 快照与版本化文件系统可恢复时间点，却通常不建立命令因果链

**文件系统快照最接近“通用文件恢复”，但其语义单位是时间，而不是命令。** btrfs/ZFS 的写时复制让快照占用少且创建快；Snapper 可为 YaST/Zypper 事务生成 pre/post 快照；Time Machine 与 Windows 文件历史/卷影副本分别按备份或卷级机制保存历史。它们能恢复创建、修改、删除、部分元数据以及整个目录，但窗口之间可能丢失多次快速变化，快照本身也可能发生数据不一致。

**Snapper 明确警告用户：恢复文件不等于回滚系统，也不等于自动选取正确集合。** openSUSE 文档区分“undoing changes”和“rollback”：前者比较两个快照并恢复所选文件，后者把系统重置到快照时间点；数据库在快照瞬间并发写入可能产生损坏，某些系统文件绝不应恢复[9]。这直接反驳了“快照越多就越安全”：若工具在命令中途读目录、工具之间交错写盘，记录点本身就是不一致视图。

| 机制 | 恢复单位 | 能覆盖创建/修改/删除 | 命令归因 | 跨挂载/外部写入 | 关键限制 |
|---|---|---:|---|---|---|
| btrfs/ZFS | 子卷或数据集 | 是 | 通常否 | 否，需分别快照 | 需要预配置；恢复影响之后写入 |
| Snapper | pre/post 快照、单文件 | 是 | 对 YaST/Zypper 有事务标签 | 需要单独配置 `/home` 等 | 不一致快照、手工审查[9] |
| Time Machine | 文件/文件夹/整盘版本 | 是 | 否 | 否 | 需要外置盘或网络位置；macOS 机制[10] |
| Windows 文件历史/VSS | 受保护个人文件夹/卷影副本 | 是 | 否 | VSS 可跨受保护卷，但非任意路径 | 需开启；目录/文件历史可能排除项目缓存[11] |
| NILFS2 | 检查点/连续快照 | 是 | 部分时间归因 | 否 | 不支持 atime、ACL、配额、fsck、碎片整理[12] |
| ext3cow/copyfs | 版本化文件 | 是 | 否 | 取决于文件系统 | 早期/研究性项目，缺少现代维护与规模证据 |
| Git stash/Nix/Guix/etckeeper | 工作树、系统或配置生成 | 受管范围内 | 是，但限于受管操作 | 否 | 不覆盖未跟踪/被忽略或包外副作用 |

**版本化文件系统的论文比 2026 年的营销更早提出了“不可删除”。** MIT 的 PersiFS（2005）是持续版本化网络文件系统，认为 trash 只能处理删除，VCS 需要显式配置，而周期快照可能错过窗口内的多次变化[32]。这构成“按时间持续保留旧版本”的直接先验；不过论文实现是网络文件系统，并非拦截任意 shell 命令并建立命令级逆操作。

**NILFS2 内核文档明确承认功能残缺。** 官方内核文档称其每隔几秒或同步写创建检查点，可挂载只读快照恢复文件，却同时列出尚不支持 atime、扩展属性、POSIX ACL、磁盘配额、fsck 和碎片整理[12]。所以“内核级连续版本”不是银弹：它能保留旧块，但不能保证任意应用语义、并发一致性和完整元数据历史。

**Nix/Guix/etckeeper 只回滚受管理的声明式状态。** NixOS 每次 `nixos-rebuild switch` 建立 generation，Guix 保存 `guix system reconfigure` 之前的系统 generation，用户可列舉、切换或回滚[13]。但 `nix-env -i` 一类用户环境、手工 `/etc` 修改、不在 store 中的数据以及网络/服务外部效果仍可能遗留。etckeeper 用 VCS 跟踪 `/etc`，home-manager/yadm/chezmoi/GNU Stow 则管理 dotfiles；它们不会为任意 `make install` 建立一条可撤销日志。

## 4. Git 化配置与包扫描器解决的是可追溯性，不是任意命令的逆操作

**Git 类配置管理擅长把“现在的状态”和“已提交的历史状态”对齐，却不擅长解释 shell 造成的临时副作用。** git stash 保存工作树和索引，可在不同提交上 apply，并可能在冲突时失败[1]；yadm 在 `$HOME` 上提供 Git 工作树，支持 alternate、模板、加密和 hook[20]；chezmoi 是跨平台、静态链接的 dotfile manager，支持模板、脚本和加密，但其 `update` 是从源状态向目标机器收敛，不是把任意命令的写操作求逆[21]；GNU Stow 只管理 symlink farm，不保存独立状态数据库[22]；home-manager 用 Nix 语言生成用户环境。它们共同覆盖的是“有意的配置版本”，不是无主构建脚本的删除。

**Git 作为存储后端并不等于 Git 作为用户体验。** doover 把文件按 BLAKE3 哈希去重、在恢复前验证，并把旧树构建到目标旁、整体交换；stepback 使用独立 `GIT_INDEX_FILE`、private ref 和裸仓库，使 HEAD、索引和提交历史不受干扰[14][19]。这些设计规避了 Git 的几个 UX 陷阱：不污染真实分支、不误改暂存区、避免 `git gc` 删除正在使用的恢复点。它们值得借鉴，但 backend 是 Git 仍不能解决 syscall 层采集。

**包管理器供应链扫描器不应进入撤销竞品矩阵。** npm/yarn audit、Snyk、Socket、GuardDog、Packj 等读取清单、lockfile、依赖图或发布元数据，识别漏洞、恶意行为、许可证和可疑网络调用。它们可以阻止高风险包进入项目，却无法撤销已经发生的 `npm install`、全局安装、postinstall 脚本或远程请求。它们是 **admission control/SCA**，不是 filesystem mutation journal。

| 类型 | 主要输出 | 能否撤销命令 | 是否能阻止执行 | 不能处理 |
|---|---|---:|---:|---|
| audit/SCA | 漏洞、依赖建议、策略告警 | 否 | 少数集成可阻断 | 已执行脚本的副作用 |
| 文件快照 | 时间点状态、diff、恢复 | 可回滚时间点 | 通常否 | 命令归因、外部状态 |
| 操作日志 | 文件事件、命令级 undo/redo | 有限度可以 | 通常不 | 非拦截调用、外部副作用 |
| 事务沙箱 | 可提交/丢弃的写层 | 可丢弃或选择性应用 | 是 | 逃逸、跨挂载、网络 |

## 5. AI 代理推动了“动作级恢复”，但主要厂商仍把沙箱和恢复分开

**2024—2026 的明显变化不是首次出现 undo，而是从用户 shell 扩展迁移到 agent harness。** Claude Code、Cursor、Codex、Devin、OpenHands 和 Anthropic sandbox-runtime 多把“最小权限/沙箱”“审批”“checkpoint”分层实现。Sandbox 回答“命令能写哪里、能否联网”，permission/approval 回答“是否暂停人工确认”，checkpoint 回答“出错后如何回到代理看到的旧状态”；三者没有一项单独保证远程副作用可撤销。

### 5.1 Claude Code 提供 checkpoint，但明确不覆盖 Bash 的全部写操作

**Claude Code 的 checkpoint 是文件工具级预备份，而非任意 shell 命令级日志。** 每次用户提示发出前自动保存代码状态，保留最近 100 个检查点的文件快照；`/rewind` 可恢复代码与对话、仅代码、仅对话或总结对话[21]。然而官方同时明确：Bash 命令修改的文件不被追踪；subagent 的编辑在会话检查点之外；用户在 Claude Code 外手工修改通常不被捕获；符号链接和硬链接不回滚。SDK 文档把备份限定在 Write、Edit、NotebookEdit 之前的文件内容，并明确 `rewindFiles()` 不会撤销 `sed -i` 或其他 Bash 改动，除非 Write/Edit 先修改过该文件[23]。

**这不是 bug，而是安全边界的结果。** 文件工具拥有明确的 before/after 语义，Bash 工具则把解释、重定向、管道、子进程和权限决策交给真实 shell。Claude Code 因此不会假装对 bash 有完整因果视图。任何声称“Claude Code 已经完全解决 undo”的竞品比较都不准确；同样，任何声称能在不解析 shell、不拦截 syscall 的情况下完整追踪 Bash 的项目，也需承担证明责任。

### 5.2 Cursor 的 restore checkpoint 更接近时间点恢复，而不是选择性命令逆操作

**Cursor Agent 的 Restore Checkpoint 可把该提示之后的所有 Agent 文件变更回滚。** 官方帮助文档确认，点击历史消息中的 Restore Checkpoint 会回滚此后 Agent 做出的所有文件变化，但不删除对话消息；缩短对话本身需要 fork 聊天[24]。Agent 可以运行 shell 命令，然而 restore checkpoint 的语义仍是时间点状态，而非只对一条 shell 命令求逆。

**Cursor 的版本可能快速变化，文档日期应被当作下限。** 本次检索到的是当前公开帮助页面，不是 2024—2026 的完整发布历史。因此不能据单一页面断言其 2024 年初就具有完全相同语义。报告对厂商功能只使用当前文档能验证的部分。

### 5.3 Codex、Devin、OpenHands 和 sandbox-runtime 证明“隔离优于事后猜测”

**Codex CLI 把 sandbox 与 approval policy 分开：沙箱是 OS 级执行边界，审批决定何时暂停。** OpenAI 文档称默认 permission mode 自动启用沙箱；macOS 使用 Seatbelt，Linux/WSL2 使用 bubblewrap，Windows 使用 native sandbox。子进程继承同一边界，网络和可写路径受策略控制[25]。这是一种“fail closed”的设计：不确定时不让命令获得权限，而不是让命令执行后尝试修补。

**Anthropic sandbox-runtime（srt）把文件系统、网络、MCP 和任意进程同时纳入边界。** 官方仓库将其定义为对任意进程实施文件系统和网络限制的轻量工具；macOS 用 sandbox-exec，Linux 用 bubblewrap，Windows 用受限账户和 WFP。默认策略是读开放、写拒绝、网络拒绝，并要求显式声明允许项[26]。这说明 2026 年的行业共识是“控制能做什么”，而不是“相信事后撤销”。

**Devin 与 OpenHands 的公开主站更强调隔离、审计、身份和策略，而非可证明的逐命令 undo。** OpenHands 称代理在隔离执行环境中运行并具备可审计性[27]，但没有足够证据把其公开主站承诺等同于与 Claude/Cursor 同等级的透明检查点回放。检索结果还出现了同名项目与营销站混淆；本报告不把无法核验的“Devin undo”功能列入事实矩阵。

### 5.4 2026 年专用工具已把恢复嵌入 agent lifecycle，但都带明确的故障边界

| 工具 | 机制 | 命令级 | 跨平台/零配置 | 内容寻址/原子恢复 | 明确限制 |
|---|---|---:|---|---|---|
| Claude Code checkpoint | Write/Edit/NotebookEdit 前快照 | 仅文件工具 | 代理内置 | 时间点恢复 | Bash、subagent、symlink/hardlink 不在追踪范围[21][23] |
| Cursor Restore Checkpoint | agent 动作间状态 | 时间点，非单命令 | IDE 集成 | 恢复文件、保留对话 | 不删消息；shell 命令边界较弱[24] |
| doover | PreToolUse 解析 + 预快照 + SQLite 日志 | 是 | macOS/Linux/WSL；Claude 钩子 | BLAKE3、冲突检查、整体交换 | 不原生支持 Windows；部分构建目录跳过；5s/5GiB 预算[14][17] |
| oops | PATH/命令规则 + 破坏性命令预复制 | 名义上单命令，实为已识别动作 | macOS/Linux、zsh/bash/fish | 恢复计划；2 小时自动清理 | 目录外写入、网络、daemon、其他进程不可撤销[16] |
| undo-cli | prompt/Claude 工具后快照 | 时间点 | Linux/macOS、Git≥2.25 | Git bare repo、内容去重 | 恢复模式与 refs/权限有边界；依赖 shell hook[18] |
| stepback | 文件监视 + Git checkpoint/rewind | 动作级近似 | 设计上多代理/任意命令 | atomic move、redo、跨进程锁 | 尊重 `.gitignore`；agent session 恢复 best-effort[19] |
| backstep | seccomp user notification 规划中 | 目标为单命令 | Linux 5.5+、cgroup v2、CAP_SYS_ADMIN | SHA-256 blob store | 核心 capture/restore 尚未实现[15] |

**doover 是 closest prior art 中“最完整的产品化样本”。** 它用真正的 bash parser 处理 `&&`、管道、重定向、glob 和引号；无法证明安全的命令（command substitution、eval、未知工具）被视为潜在破坏性，不默认安全；APFS/Btrfs/XFS 上利用 copy-on-write，文件按 BLAKE3 哈希去重并在恢复前再验证；冲突时默认拒绝，支持 `--force` 与 `--dry-run`；恢复先构造整树再整体交换，崩溃不会留下半恢复状态[17]。这已经覆盖了“内容寻址对象存储”的大部分直觉。

**但 doover 仍是有范围的安全网，而非“任意命令”。** 其快照默认 5 秒并受 5 GiB 限制；跳过 `node_modules/`、`.venv/`、`target/` 等只有在名称与 `.gitignore` 同时匹配时才成立；`.git` 通常保留给 Git；不原生支持 Windows；仅目标明确时才捕获被跳过目录[14][17]。这些不是实现缺陷清单，而是可辩护的工程取舍：完全透明、零配置和无容量限制同时成立，理论上会无限放大攻击面与成本。

## 6. “Ctrl-Z for the terminal”市场话术高度拥挤，Unco 已占据核心概念先手

**第五类项目几乎没有留下未被占用的命名空间。** 公开项目使用 “undo any command”“Ctrl+Z but for your filesystem”“Ctrl-Z for the terminal and your AI agent”“undo for AI agent shell commands”“filesystem transactions”“transaction log for agent shell actions”等表述。它们彼此也构成直接先验：新项目若只换一种 hook、快照频率或 Git backend，难以主张概念创新。

| 项目 | 覆盖/机制 | 明确不覆盖 | Stars/版本（检索时） | 维护状态 |
|---|---|---|---|---|
| Unco | `LD_PRELOAD`/`DYLD_INSERT_LIBRARIES` 拦截，record/history/undo/redo | 静态/setuid/非 libc 调用依赖官方 README 未全部枚举 | 240 stars；0.2.0；1 tag | 停滞：2019-09-23 最后提交[8] |
| undo（servusdei2018） | `run` 包装；`list/clear/revert` | 未证明捕获任意子进程或跨平台 syscall | 小项目；2024—2025 有提交 | 有维护信号，但项目规模小 |
| edo/undo（edaywalid） | shell hook + LD_PRELOAD；保存硬链接、记录调用、逆序回放 | macOS/musl/WSL 有限；非 libc、特权进程、超预算 | 约 375—402 stars；v0.3.0（2026-08-10）[35] | 活跃早期 |
| ctrlz（Aasthik17） | 目录定时快照；`watch/undo/log/diff` | 远程数据库、API 破坏 | 无可靠 star 数据 | 早期；v1 明确排除外部状态[28] |
| txr | 声明 watch scope + Git 内部存储 + 事务 undo/redo | 全局追踪多属计划；ptrace/eBPF 层标注 planned | 早期 npm 包 | 实验性 |
| backpedal | 事务包装；Git orphan commit/Merkle fallback | 成熟性证据不足；搜索结果混入同名项目 | 难以独立确认 | 无法可靠评级 |
| chronx | daemon、工作目录快照、命令归因、diff/blame/undo | 检索时仅见 PyPI 页面，仓库/star 不可靠 | 0.2.8 | 难以独立确认 |
| Valence Shell | 抽象操作可逆性证明；Rust shell | 证明与实现间无机械化精炼；不是通用 Linux shell | 研究原型 | 非生产就绪 |

**Unco 尤其致命，因为它把问题名称、机制和执行流都占住了。** README 的 `unco record -- cmd`、`unco history`、`unco undo`、`unco redo` 与 2026 年许多产品的 CLI 几乎同构[8]。其弱点也很清楚：最后提交为 2019 年，只有一个 tag，文档没有证明现代 Linux/macOS/Windows 的全部 syscall 可见性。因而 Unco 会杀死“用 LD_PRELOAD 做命令撤销”这一狭义新颖性，却为“解决 Unco 遗留的可移植性、完整性和完整性验证问题”留下空间。

**edo 说明现代项目正把 LD_PRELOAD 做成用户态产品，而不是新发现。** 它把 hardlink 保存、session、journal、redo、storage budget 包装成交互 shell 功能[35]。但 hardlink 只在同一文件系统和同一 inode 有效；若命令用 `O_TRUNC` 截断、写新数据到同一 inode，或跨越挂载移动文件，硬链接保存策略就必须退化为复制，公开宣传不会自动解决存储放大和语义差异。

## 7. 最接近的三条路线各有不同死穴，组合起来仍不等于通用方案

**Unco 胜在概念和结构，弱在覆盖完整性。** 它的 record/undo/redo、libc 拦截和日志模型完整；但 `LD_PRELOAD` 不进入静态链接二进制、setuid/setgid 程序、内核线程、其他 namespace、远程文件系统客户端和直接 syscall。其命令级模型也没有公开解决跨挂载、原子性、符号链接目标、权限/ACL/xattr、进程并发或恢复冲突。

**doover 胜在动作语义和恢复安全，弱在 Agent 生命周期耦合。** 它已处理 bash parser、不可证明命令保守降级、COW/BLAKE3、冲突、原子交换，但仍需 Claude Code 的 PreToolUse/PostToolUse 钩子；不是任何终端、任何 PID、任何包管理器全局透明的 daemon。它主动披露部分目录与 Windows 限制，这比“无边界撤销”宣传更可信[14][17]。

**oops 胜在易用性，弱在覆盖判断发生在命令字符串层。** 它拦截 `rm`、`git reset --hard`、`rsync --delete` 等已识别命令，并预复制受影响文件，属于低摩擦恢复网；但命令名不等于效果。别名、包装脚本、未知工具、非交互执行、目录外写入和网络/daemon 副作用可以绕过其语义。它诚实承认这些限制[16]。

![最接近的路线都缺至少三项核心属性](figures/undoshell_novelty_gap.png)

*图 2：六条最接近路线在“通用命令级撤销”八个构成属性上的覆盖。●明确覆盖；△部分/平台依赖；✕未覆盖。数据来源：Unco[8]、doover[14]、oops[16]、stepback[19]、Claude Code[21]、NILFS2[12]。*

图 2 的工程含义是：单独模仿 Unco、doover 或 oops 只能形成可防御的局部专利点，不能形成完整类别垄断。真正能形成差异的是把捕获、归因、内容存储、冲突分析、跨平台拦截和恢复原子性做成一个可验证整体。

可下载比较数据：[novelty gap CSV](figures/undoshell_data_novelty_gap.csv)。

## 8. 理论上，纯文件工具无法撤销“已经发生的信息泄露和非文件副作用”

**外部世界是不可逆状态机的上限。** 若命令向 API 发送请求、支付、提交到远程 Git、删除云资源、发送邮件、发布消息、修改 LDAP、调用打印机或把密钥传给另一进程，本地文件日志最多恢复本地字节；远程系统可能已确认事务，密钥可能已被日志读取，数据库可能已被提交。即使能保存请求参数和认证凭证，重放“逆操作”也未必幂等，且可能触发第二次费用或权限变更。

**网络访问必须在执行前控制，不能事后撤销。** sandbox-runtime 默认拒绝网络、按域名显式允许；Codex 通过 sandbox + approval policy 共同限定命令、路径和网络[25][26]。这是正确分层：文件恢复是纠正机制，egress policy 是阻止机制。一个声称“任意网络动作都可撤销”的文件工具应被视为虚假广告，除非它拥有协议感知、远程系统授权、幂等逆操作和人工审批。

**多进程、设备与内核状态不在文件系统事务范围内。** `mkfs`、loop device、加载内核模块、修改 `/proc`/`/sys`、打开串口、启动 systemd unit、派生常驻 daemon、修改 Windows 注册表或创建用户，都可能没有可本地重放的文件逆操作。oops 明确把网络副作用、派生 daemon 和其他进程状态列为不可撤销[16]；Snapper 也明确数据库在并发写瞬间可能产生不一致快照[9]。

**“同一 inode 的原地修改”使写前保存不可能完美。** 工具可在 `open(O_TRUNC)` 之前复制内容，但若进程已获得文件描述符，随后持续写入、mmap、fallocate、truncate 或 write 同一块，外部日志只能保存某个时间点的副本。原子替换（`O_CREAT|O_EXCL`、rename-into-place）与覆盖打开（truncate-and-write）会产生不同日志，必须分别恢复。否则恢复可能把一个仍被进程锁定的文件替换掉，破坏 mmap 或文件锁。

**写时复制和 hardlink 也不能消除存储放大。** CoW 能共享未改动块，却不能让活跃数据库保持一致性；NILFS2 的持续检查点会保留旧版本并依赖 cleaner[12]。hardlink 只对“命令执行前、同文件系统、同 inode、尚未被修改”的旧内容有效；跨设备、已截断、mmap 修改和文件锁环境都需额外策略。

## 9. 内容寻址存储只是开始，安全实现必须先锁定目标再读取

**内容寻址对象存储本身不构成新颖性。** 现代备份、Git、dedupe 引擎和 doover 都已使用 SHA-256、BLAKE3 或 Git 对象模型。真正难点是 **secure capture**：保存前状态与允许命令发生必须原子地配合，保存内容前必须解析并锁定真实路径，恢复时必须验证调用者、所有权、权限和当前冲突。否则“安全网”可能成为本地 root/提权路径。

**TOCTOU 是所有“检查—保存—放行”设计的基本攻击类。** CWE-367 描述在 check 和 use 之间资源状态改变而破坏检查结果的情况[33]。对撤销工具，典型窗口是：检查目标是否安全 → 保存目标 → 命令修改目标。攻击者在“检查后、保存前”把目录换成符号链接，就可能让工具读取或备份意料之外的文件。最稳妥缓解是打开文件后不再用路径名操作，优先 `openat(2)`、O_NOFOLLOW、O_PATH、file handle 与 directory fd；保存阶段也不能用字符串路径重复解析。

**CWE-59 的 improper link resolution 会同时破坏捕获和恢复。** 若工具跟随 symlink 备份 `/home/user/config`，而该链接在窗口内被改成 `/etc/shadow`，就可能泄露敏感内容；反之，恢复时若目标已变成 symlink，写入可能跨越安全边界。必须区分 link 本身、link 目标、相对链接的最终锚点，并对跨挂载、绝对链接、中间目录链接和“最终目标在受保护范围外”分别处理。

**LD_PRELOAD 是方便层，不是安全边界。** 静态链接二进制不加载用户库；setuid/setgid 程序通常忽略 `LD_PRELOAD`；进程可调用 `unsetenv`、exec 新的干净环境、进入新 namespace、使用 seccomp、直接 syscall 或加载自带 libc。Unco、edo 一类工具可用于个人恢复，但绝不能声称阻止恶意绕过。

**恢复动作本身会扩大攻击面。** 如果 `undo` 以高权限运行、信任 session 日志、按日志里的模式匹配执行 `mv`/`mkdir`/`chmod`，恶意日志可造成任意路径写入。恢复器必须只接受强类型事件；不把路径拼接进 shell；对绝对/相对/空路径规范化；拒绝跨越受保护边界；验证内容哈希；恢复前检查当前 inode、所有权与权限；并在失败时用 staged dir + rename 保持原状态。

**拒绝服务与存储完整性也是产品要求。** doover 设 5 秒快照上限和 5 GiB 存储预算[14]，oops 默认两小时后清理备份[16]；这些属于必要配额。工具还需持久 journal 校验和、用户唯一存储权限（0700/0600）、崩溃恢复、重复命令压缩、挂载 ID 与 inode 复用检测。没有这些，内容寻址只保证 blob 未被改，不保证日志、目录结构或恢复顺序完整。

## 10. 新颖性取决于能否闭合透明捕获与因果归因，而不是换一个快照后端

### Verdict on novelty：MODERATE

**STRONG 不成立。** “Undo any command”“filesystem mutation journal”“reversible shell”以及 LD_PRELOAD 拦截 + undo/redo 已由 Unco、edo、ctrlz、txr、backpedal、undo-cli、stepback、doover 和 oops 等占先。持续版本化文件系统和 AI checkpoint 又构成更早的系统级/代理级先验。单靠“Git 存储”“定时快照”“拦截 rm”“恢复删除”无法形成强新颖性。

**MODERATE 是合理评级。** 如果交付物同时满足以下全部条件，具有可专利或可发表的产品工程价值：

1. 对任意终端、脚本、CI、交互 shell 和未知二进制透明包裹，无需用户改写命令；
2. Windows/macOS/Linux 各自处理静态链接、setuid、动态库、direct syscall、namespace 与进程树边界；
3. 将命令字符串、PID namespace、进程 ancestry、可执行文件哈希和文件事件绑定为单一事务；
4. 对创建、修改、truncate、rename、link/unlink、chmod/chown/xattr/ACL 建立语义化 inverse plan；
5. 使用内容寻址对象存储、跨挂载引用、quota、retention 与 crash-safe journal；
6. 恢复前用 TOCTOU-safe handle、冲突检测、dry-run 和 staged-swap 保证原子性；
7. 诚实声明网络、数据库、设备、daemon、泄露密钥、远程 API 和跨主机状态不可撤销。

**WEAK 成立的情形是：** 项目只是为 `rm` 设置 alias、使用 Git stash、定时拍摄目录快照、包裹 `Write/Edit` 工具、在 Linux 用 LD_PRELOAD，或要求用户先输入 `undo run "..."`。这些路线每一项都已有明确先例，差异只在于 CLI 名称、UI 或存储格式。

### Closest prior art

1. **Unco（2014/2015 年；2019 年最后提交；0.2.0；1 tag；240 stars）**：直接命中“任意命令 + 文件操作日志 + undo/redo + LD_PRELOAD/DYLD”。最强概念先验，也暴露静态/setuid/跨平台盲区[8]。
2. **doover（2026；doover-core 0.2.1；macOS/Linux/WSL；Apache-2.0）**：最接近的完整产品实现，含 bash parser、BLAKE3、冲突拒绝、原子整体交换、5s/5GiB 限制和 Claude hook 依赖[14][17]。
3. **oops（2026；Go；macOS/Linux；bash/zsh/fish）**：最接近低摩擦终端产品，以破坏性命令识别与预复制恢复，并明确外部状态不可撤销[16]。
4. **Claude Code file checkpointing（2026 文档）**：最接近厂商级 agent 检查点，但仅追踪 Write/Edit/NotebookEdit，不追踪 sed/Bash 全量写[23]。
5. **NILFS2 / Snapper / Time Machine / ZFS**：最接近“任何文件变化都保留旧版本”，但恢复单位是时间点，需要配置，且存在一致性、功能残缺和跨平台差异[9][10][12]。
6. **PersiFS（2005）**：最接近“持续版本化 = 文件永不可丢失”的学术研究，比多数商业宣传更早提出 critique trash、VCS 和周期快照[32]。

### Remaining defensible gap

**最可防御的不是“有没有撤销”，而是“是否能在不修改用户习惯、不依赖容器、不要求 root、不限定 AI 平台、不只在单一 OS 拦截、同时保证安全恢复”。** 可量化的研究目标包括：

- 进程树内所有写事件的捕获率，包括静态链接、setuid、Go/C/Rust 二进制、direct syscall 和 namespace escape；
- 命令到文件事件的 precision/recall，以及 false attribution 率；
- 对 rename、hardlink、symlink、truncate、mmap、fallocate、chown、xattr、ACL 的语义恢复正确率；
- TOCTOU、symlink、path traversal、journal replay 和 quota-exhaustion 安全测试；
- 与 Git、NFS/SMB、FUSE、APFS/Btrfs/XFS/NTFS、云同步目录和加密文件系统的兼容性；
- 恢复冲突的可用性研究：用户是否理解“撤销一条命令会破坏后来依赖”。

最终产品应以 sandbox 和 approval 作为前置控制，以因果日志与时间点快照作为事后恢复，以备份/版本库作为最后兜底。只选其中一层会要么过度承诺，要么在真实 shell 环境中留下致命盲区。

## 引用来源

[1] https://www.git-scm.com/docs/git-stash/2.35.0
> “A stash entry is represented as a commit whose tree records the state of the working directory… Applying the state can fail with conflicts.”

[2] https://crates.io/crates/undo-cli
> “undo saves a project's working tree after shell commands and before Claude Code tools… restore the newest different working tree.”

[3] https://github.com/andreafrancia/trash-cli
> “trash-cli is a command line interface to the freedesktop.org trashcan.”

[4] https://github.com/babarot/gomi
> “gomi… is a simple CLI tool written in Go that adds trash can functionality to the command line.”

[5] https://github.com/kaelzhang/safe-rm
> “safe-rm is a safer alternative to the rm command, providing protection against accidental deletions.”

[6] https://github.com/PhrozenByte/rmtrash
> “Cygwin 环境下的轻量回收站工具。将文件移动到对应盘符的 $RECYCLE.BIN 目录。”

[7] https://git.bytes.zone/nivekuil/rip
> “rip (Rm ImProved)… Instead of unlinking files, it moves them to a safe ‘graveyard’ directory.”

[8] https://github.com/kazuho/unco
> “Unco is a wrapper program that records the changes made to files by programs so that they can be undone laterwards.”

[9] https://doc.opensuse.org/documentation/leap/archive/15.0/reference/html/book.opensuse.reference/cha.snapper.html
> “There is no mechanism to ensure data consistency when creating a snapshot.”

[10] https://support.apple.com/en-gb/guide/mac-help/mh11422/14.0/mac/14.0
> “Select one or more items you want to restore… Restored items return to their original location.”

[11] https://support.microsoft.com/zh-hk/help/17119/windows-7-recover-lost-deleted-files
> “檔案歷史是一個自動儲存檔案副本的備份系統，如果出了問題，就能輕鬆還原。”

[12] https://linuxkernel.org.cn/doc/html/latest/filesystems/nilfs2.html
> “NILFS2 是一个支持持续快照的日志结构文件系统… 用户甚至可以恢复几秒钟前被误覆盖或销毁的文件。”

[13] https://guix.gnu.org/manual/devel/it/html_node/Primi-passi-con-il-sistema.html
> “guix system reconfigure preserves previous system generations… you can always roll back to an earlier generation.”

[14] https://crates.io/crates/doover-core/0.2.1
> “Undo is conflict-checked… doover refuses (exit code 3)… `--force` proceeds anyway; `--dry-run` shows the plan first.”

[15] https://github.com/itsbryanman/backstep
> “Command supervision, change capture, planning, and restoration are not available yet.”

[16] https://oops-cli.com/
> “Not undoable: writes outside that tree (/tmp, $HOME, other mounts) network side effects… spawned daemons.”

[17] https://lib.rs/crates/doover
> “Files are stored once, addressed by BLAKE3 hash, verified again before every restore.”

[18] https://crates.io/crates/undo-cli
> “undo records trees and commits in a private bare Git repository under ~/.local/share/undo/repos/.”

[19] https://github.com/Archerkattri/stepback
> “Snapshots respect .gitignore. Ignored files (build artifacts, .env, node_modules) are not captured or restored.”

[20] https://yadm.io/
> “yadm helps you maintain a single repository of dotfiles, while keeping them where they belong—in $HOME.”

[21] https://www.chezmoi.io/
> “chezmoi helps you manage your personal configuration files… across multiple machines.”

[22] https://github.com/aspiers/stow
> “Stow is a symlink farm manager program…”

[23] https://code.claude.com/docs/zh-CN/agent-sdk/file-checkpointing
> “`rewindFiles()` 不会撤销 `sed -i` 或其他 Bash 命令对文件所做的更改。”

[24] https://cursor.com/zh-Hant/help/ai-features/agent
> “Restoring reverts files only; it does not remove messages from the conversation.”

[25] https://github.com/openai/codex
> “The sandbox defines the technical execution boundary, including where Codex can write, whether it can reach the network…”

[26] https://github.com/anthropics/sandbox-runtime
> “A lightweight sandboxing tool for enforcing filesystem and network restrictions on arbitrary processes.”

[27] https://www.openhands.dev/
> “Agents operate inside secure, isolated execution environments with full auditability.”

[28] https://pkg.go.dev/github.com/Aasthik17/ctrlz
> “This is v1: local filesystem protection on a single machine. It does not yet protect remote databases or API-driven destruction.”

[29] https://www.git-scm.com
> “Git 2.55.0 Release Notes (2026-06-29).”

[30] https://nix.dev/index.html
> “Atomic upgrades and rollbacks.”

[31] https://www.zendot.org/en/posts/andreafrancia-trash-cli
> “Instead of unlinking files outright, it records the original path, deletion date, and permissions.”

[32] https://pdos.lcs.mit.edu/archive/6.824-2005/reports/amdragon.pdf
> “PersiFS is a fully persistent file system, providing access to any past state of the entire file system.”

[33] https://cwe.mitre.org/data/definitions/367.html
> “The product checks the state of a resource before using that resource, but the resource's state can change between the check and the use.”

[34] https://owasp.org/www-community/pages/vulnerabilities/race_conditions
> “TOCTOU: a path is checked then used in a separate operation. The filesystem state may change between them.”

[35] https://cli.masoko.net/tools/undo
> “Undo is a command-line tool that lets you seamlessly revert whatever changes your last shell command made to the filesystem.”
