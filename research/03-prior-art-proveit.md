# proveit 竞争性新颖性研究：声明核验链条已被拆解，完整账本仍未被单工具占据

## 摘要

**结论：新在“组合与边界”，不新在任一元件。**截至2026年11月11日，未发现一个开源CLI同时实现“声明自动抽取＋受控沙盒反证＋固定四态真相表＋逐提交版本化CLAIM LEDGER＋跨提交claim drift＋AI agent最终报告核验”。最接近的项目是 **The Lie Detector**：它把README事实主张抽取为可测假设，生成并两次执行沙盒pytest，输出PROVEN/FALSE/INCONCLUSIVE/UNTESTABLE和SHA-256 `verification_receipt.json` Truth Report；但它不维护跨提交CLAIM LEDGER，不计算claim drift，也不读AI agent报告。[1][2] **单工具最接近的威胁评分0.83/1.00（6项能力）**。完整五段式组合的可比评分仅0.58，而proveit目标为1.00。

第二、第三威胁分别来自agent工作核验：dunstan把agent的handback主张逐项对照PR、commit、JUnit和CI记录，确定性、可离线重算、fail-closed；skeptic-agent对base/head创建隔离worktree，审计测试完整性并重放证据收据。前者核验“记录是否一致”，后者核验“行为证据是否被操纵”，但两者都不自动把任意散文变成可执行检查，也不维护真值账本。[3][4] 因而，proveit若能证明“声明抽取边界、不可执行主张处理、严格无网沙盒、跨提交身份匹配和收据真实性”五件事，仍有MODERATE新颖性；若只是把LLM生成的测试送入容器，再写一份JSON，Verdict应为WEAK。

## 1. 现有技术并非空白，而是已经形成三层能力链

**现有工具已经把“声明—证据—报告”链拆成三块；proveit的难点是把它们无损焊接。**文档执行层覆盖fenced代码与语言原生doctest；接口一致性层检查CLI flag、`--help`、路径、命令和链接；agent核验层则把最终报告对照git与CI记录。proveit提出的是一条跨层编排，而不是某一项新原语。

第一层是文档内可执行片段。Python `doctest`测试docstring中的交互式示例；Sphinx扩展支持`testsetup/testcode/testoutput`组和条件跳过；rustdoc测试Rust文档示例；mdBook当前只运行rustdoc测试。[5][6][7] pytest-codeblocks扫描README中的`python`、`sh`、`bash`、`zsh`块，支持`skip`、`skipif`、`xfail`、跨块合并和expected output；截至2026年6月15日为v0.18.0、122星。[8] shelldoc支持`exitcode`、`timeout`、JUnit XML和CI，但明确承认无超时、无沙盒、同文件共享shell状态；2026年2月5日重启为0.90。[9] markdown-exec 1.12支持多语言、返回码、捕获输出，主要面向MkDocs生成，2026年7月7日为1.12.3、166星。[10] tuttest只能从Markdown/RST抽取片段并交给`bash -`等执行，公开仓库0星、无正式release，维护信号弱。[11]

第二层是接口、引用与文档漂移。docopt2不运行文档，而是让Usage成为parser，并支持生成合法调用、属性测试、`check_compat`兼容性差异；这比“抓`--help`做文本diff”更严格，但仍不是通用文档事实核验。[12] repowise `doc-drift`检查Markdown中的path、link、anchor、command和symbol，给出0.4以上置信度；`--check`在≥0.7置信度时退出1，可建基线、支持`--since auto`。它明确承认“干净运行不代表文档为真，只对可解析引用有意见”。[13] lychee、Vale和markdownlint分别只覆盖链接、风格/术语、Markdown结构；它们不是行为验证器。docdiff、docs-drift等通过`@doc`或签名映射识别过期文档，但“代码改了而文档没改”只是风险信号，不是反证。

第三层是agent报告核验。dunstan读handback中的`headCommit`、`filesChanged`、tests、references，与PR状态、commit、JUnit记录、check runs和deployment交叉；记录可离线重算，无法回答的主张标记为`unverifiable`而不是默认通过。[3] skeptic-agent v0.1.0于2026年10月20日发布，使用detached git worktree隔离base/head，写`receipt.json`、日志和报告；它检查测试是否被删除、跳过、弱化、篡改断言或加入install脚本，并区分“基线上已经失败”与“head引入回归”。[4] 两者组合已经覆盖agent report→行为证据→artifact integrity→receipt，但仍没有从prose自动综合执行oracle。

![现有候选的能力组合覆盖](figures/proveit_fig_1_coverage.png)
*图1：proveit提出的六维能力组合在候选中没有完整对应；The Lie Detector最接近单工具形态。数据来源：各项目官方文档、README及Registry页面 [1][3][4][8][9][10]*

[竞品能力矩阵CSV](figures/proveit_data_competitor_matrix.csv)

**功能覆盖不能只按“是否运行过代码”判断。**正确问法应是：是否识别主张？是否有独立执行环境？是否保存带指纹的证据？是否跨提交定位同一主张？是否理解agent报告？是否可作为CI gate？图2把三项最接近候选的能力形状并列：The Lie Detector在“抽取＋沙盒＋收据”一侧突出；skeptic-agent与dunstan在“agent报告×行为证据×审计完整性”一侧突出；proveit的真正差异是五边形闭合。

![三类最接近的候选能力形状](figures/proveit_fig_2_radar.png)
*图2：最接近的候选并非均匀覆盖，而是分别占据声明抽取、行为执行与记录核验。数据来源：The Lie Detector、skeptic-agent、dunstan官方说明 [1][3][4]*

## 2. The Lie Detector是单工具层面最接近的威胁

**The Lie Detector已经拿走“README→声明→沙盒→四态判决→收据→报告”的命名空间和心智占位。**它不只是一个测试运行器：冻结commit、抽取主张、分类、精化为可测假设、生成恰好一个pytest harness、在锁摘要容器里执行两次，再把README、harness、日志的SHA-256纳入规范`verification_receipt.json`，最后生成HTML Truth Report。[1] 这种“可重放收据＋four verdicts＋Truth Report”与proveit提案高度重叠，是最需要主动差异化的一段。

| The Lie Detector能力 | proveit提案对应 | 关键差异 |
|---|---|---|
| README事实主张抽取 | README/CHANGELOG可证伪声明抽取 | Lie Detector未承诺CHANGELOG、`proveit:`断言、CLI flag/路径/env提取 |
| 生成并运行pytest harness | 声明→可执行check | 它生成测试，而非仅调度已有命令 |
| 锁定摘要镜像、双重执行 | temp sandbox、timeouts、输出上限 | 提案要求argv-only、无网络；需证明严格性 |
| PROVEN/FALSE/INCONCLUSIVE/UNTESTABLE | VERIFIED/CONTRADICTED/UNTESTABLE/SKIPPED | 语义接近，但“CONTRADICTED”需要独立反证规则 |
| `verification_receipt.json` | `proveit.lock.json` CLAIM LEDGER | 收据不等于跨commit账本；没有claim drift命令 |
| Truth Report、badge、verify | TRUTH TABLE、CI gate | 报告存在，但agent final report不是输入源 |
| LLM抽取与harness生成 | 隐含LLM声明理解 | 两者都受模型误读和prompt漂移影响 |

**它已经解决了最容易演示、也最容易过度营销的部分。**冻结commit和版本化prompt让同版本工具在同一commit上可复现主张；双重执行加control assertion减少“harness错误”与“目标失败”的混淆；收据verify让第三方能重算哈希。这些设计比“运行README代码块”更完整，也是proveit不应回避的既有工作。

**但它没有实现proveit最可辩护的两项创新。**第一，receipt是单次运行记录，不是带claim identity和commit-history的CLAIM LEDGER。没有稳定claim ID、语义指纹或状态迁移，就没有`proveit drift`所承诺的true→false检测。第二，它的输入是README，不是agent report。虽然README和final report都是自然语言，抽取目标不同：README主张需要behavioral oracle，agent报告还需识别完成声明、测试命令、变更文件、issue关闭和evidence artifact，并证明agent没有删测、跳测或伪造计数。因此The Lie Detector不能被称为“已经实现proveit”。

**The Lie Detector的星标与明确创建日期没有在可核验结果中得到。**检索结果能够确认工具定位、运行机制、收据结构和运行要求，却未能可靠定位同名候选仓库（例如`JackHopkins/lie-detector`是模型诚实性评估，不是本项目）。这不是“不存在”，而是证据不足。项目页面要求Python 3.11+、Docker，并支持Anthropic/OpenAI兼容provider，说明其产物依赖LLM调用；对完全离线、无LLM的场景，proveit仍有明确空间。[2]

## 3. dunstan与skeptic-agent已经切走agent-report核验的两条主路

**dunstan的核心价值是“声明必须结构化，未声明的主张不得伪装成已核验”。**它要求agent在报告中加入`dunstan-handback`块，列出head commit、changed files、test counts、issue references，然后对照PR记录逐项检查。它明确“检查声明的claim是容易部分；在散文中找到claim才是人们失败的地方”，并承认只检查声明块，不检查散文中未声明的主张。[3] 2026年10月发布的0.1.13仍属于早期项目；公开注册表下载为每周291次，但GitHub星标未能可靠取得。

**dunstan证明“确定性record优于自然语言判断”，但它并不执行代码来证明行为。**tests字段直接读取CI的JUnit记录，而不是让agent在本地复算；head mismatch、unreadable artifact、无法回答的`closes`都成为`unverifiable`。这种fail-closed设计值得proveit借鉴：agent只写“所有测试通过”而没有CI记录，不应得VERIFIED。可重算记录、SHA-256构建产物和`verify/rerun`也说明收据不必由区块链或签名保证——内容哈希加可信输入链已经足以防止普通篡改。

**skeptic-agent走的是相反方向：它不读散文，而是重新执行并检查agent是否操纵了证据。**其base/head worktree、可信base配置、check/reproduction、test inventory、skip/lockfile/install-script审计和`receipt.json/report.md/logs`，直接对应“agent声称完成”与“可复现执行结果”的断层。[4] 演示能识别删除测试、跳过测试、改断言、硬编码值四类作弊；`--keep-worktrees`保留快照供检查。其项目说明同时明确“Network access is not blocked in v0.1.”，这恰好暴露出proveit若真正要求无网络、临时环境、输出上限，仍有可验证的工程差异。

**两者组合已经形成“记录一致＋执行诚实”的两条防线。**dunstan判断agent说了什么、仓库记录是否支持；skeptic-agent判断agent是否通过改测试、跳过测试、改配置让CI变绿。然而二者都不解决一个更困难的中间问题：从“CLI接受`--verbose`”“CHANGELOG称修复CVE-2026-1”“agent声称添加幂等重试”推出什么可执行、可反证、不会误报的检查？若proveit不能回答，它只是把dunstan和skeptic-agent包装成自然语言前端。

| Agent核验候选 | Agent散文抽取 | 结构化声明 | 执行/记录核验 | 独立重放 | 版本化真值账本 | 差距 |
|---|---:|---:|---:|---:|---:|---|
| dunstan | 否 | 是 | PR/CI记录 | 是 | 否 | 不生成行为check |
| skeptic-agent | 部分/报告输入 | 可传claims | base/head快照＋收据 | 是 | 否 | 不维护账本与drift |
| The Lie Detector | README散文 | 是 | 沙盒pytest | 收据verify | 否 | 不读agent报告、不跟踪claim身份 |
| proveit目标 | README/CHANGELOG/`proveit:`/agent report | 是 | 沙盒执行 | 是 | 是 | 必须证明抽取与身份匹配 |

## 4. 文档执行与literate programming早有成熟基础，任何“自动运行示例”都已被抢占

**“找到fenced block、执行、比较输出”是几十年前就被解决的问题。**doctest自Python 2.1加入标准库，docstring示例可同时作为文档与测试；`testmod/testfile`使其能覆盖模块和文本文件。Sphinx允许按document group组织setup、test、cleanup，支持`skipif`，并区分doctest-style和code-output-style。[5] 它们明确面向“文档与代码同步”，但不是通用Markdown CLI，也不做claim ledger。

**语言原生工具更严格，却更窄。**rustdoc默认把无语言标记的fenced block当作Rust，包装`fn main()`，并让普通测试以编译成功且未panic为通过；要证明计算，必须写`assert_eq!`等断言。[6] mdBook官方明确“目前仅支持rustdoc测试”，非Rust块和`ignore`块不被测试。[7] 因此“支持Rust文档示例”不能推导为“支持多语言CLI项目”。

**通用Markdown执行器的选择已经拥挤。**pytest-codeblocks v0.18.0在2026年6月15日发布，累计下载约294.7万、近30天13.56万；GitHub 122星、380 commit，属于有实际使用信号的项目。[8][14] markdown-exec v1.12.3发布于2026年7月7日，166星、284 commit，维护持续。[10] shelldoc 0.90在2026年2月5日重启维护，支持shell预期输出、退出码、超时和JUnit，但旧文档明确列出无限等待、共享shell会话、无沙盒；项目自己的安全建议就是“在容器/VM中运行”。[9] tuttest只有14 commits、0 release、0星，适合作为抽取原语参考而非生产威胁。

**若proveit把fenced-block执行当作主要卖点，Verdict应立即降为WEAK。**现有工具已经能提取、合并、跳过、比较输出、生成JUnit并接入CI。proveit真正能保留的价值只能是：(a)从非代码散文自动推导精确oracle；(b)把不同来源统一为claim；(c)以严格隔离执行；(d)保存跨版本状态。若其中任何一项退化成“LLM写测试、Docker跑测试”，那么pytest-codeblocks、markdown-exec与The Lie Detector已经覆盖九成。

## 5. doc-rot与flag/help一致性有成熟先验，但绝大多数是“引用检查”，不是“行为证明”

**文档漂移工具最容易与proveit混淆，因为它们都扫描文档、发现变更、输出CI结论。**repowise支持path/link/anchor/command/symbol，给出confidence并明确“has no opinion on prose”；CI可设置0.7阈值、基线和`--since auto`。[13] docdiff用源码`@doc`注解把文档绑定到代码，检查“相关代码变更但文档未变”，并可ack；docs-drift支持参数、返回类型、签名和README代码块漂移，也有`.drift/state.json`。这类工具能发现过期，却不知道文档的句子究竟断言了什么。

**CLI表面一致性尤其容易被误认为声明核验。**docopt2让Usage成为single source of truth，可枚举合法调用、对usage做属性测试并报告破坏性变化；但它是parser generator，不运行目标程序，不检查`--help`输出是否准确，也不证明flag的行为符合文档。[12] 一个CLI可能正确声明`--verbose`，却把verbose实现成no-op；静态Usage和文本diff都抓不到。

**“`--help`输出与文档对比”本质上是文本契约，而不是行为契约。**如果证明目标是“存在该flag”，可用docopt/repowise/CLI测试覆盖；如果证明目标是“该flag按文档改变日志级别”，则需要启动程序并观察日志。proveit应明确把两类claim分别标为“surface check”和“behavioral check”。否则，“VERIFIED”会被用户理解为后者，而系统实际上只完成了前者。

| 工具类别 | 已覆盖 | 明确不覆盖 | 星标/维护 |
|---|---|---|---|
| pytest-codeblocks | README中py/sh/bash/zsh块、expected output、skip/merge、CI | 任意散文、无执行环境、agent报告 | 122星；2026-06-15 [8] |
| markdown-exec | MkDocs多语言代码块执行、返回码 | 以生成内容为主、非独立硬沙盒、无账本 | 166星；2026-07-07 [10] |
| shelldoc | shell预期输出、退出码、超时、JUnit | 无沙盒、共享状态、无claim ledger | 星标未确认；2026-02-05重启 [9] |
| tuttest | RST/Markdown抽取并执行 | 只抽取、无判决、几乎无维护 | 0星；无release [11] |
| docopt2 | Usage解析、调用枚举、属性测试、兼容diff | 不运行目标、不读散文、无账本 | 星标未确认；2026活跃 [12] |
| repowise doc-drift | path/link/anchor/command/symbol、CI基线 | 不判断prose真值、不做沙盒执行 | 星标未确认；2026活跃 [13] |
| lychee / Vale / markdownlint | 链接、风格、Markdown结构 | 不验证代码行为或主张真假 | 各repo差异大；成熟 [13] |

## 6. mutation与property testing不会自动把散文变成可执行声明

**mutation testing验证的是“现有测试是否敏感”，而不是“文档主张是否可证伪”。**Stryker、PIT、mutmut等改变代码中的运算符、常量或语句，若测试失败则mutant被kill；它不读取README、不生成check，也不能检测未实现的需求。用它证明“测试套件有意义”成立，用它证明“agent最终报告为真”不成立。

**property-based testing更接近，但还需要一个把自然语言绑定到property skeleton的语义层。**Hypothesis为Python提供状态兼容和框架集成，但其文档只说明它尽量兼容pytest/unittest/Django等，并不声称能从Markdown抽取主张。[15] LLM从文档生成Hypothesis测试的研究与ARATest表明，prose-to-property路径确实存在：ARATest把科研claim绑定到typed property skeleton，得到holds/violated/inconclusive和replayable witness；2026年的Progress则从Javadoc/代码上下文生成可执行jqwik property，再用搜索式测试寻找反例。前者面向科研artifact，后者面向Java单元属性，都不是通用CLI账本。

**property测试能补足反证，却不能补足主张发现。**一个property只能验证它已被明确编码的关系。若README写“重试是幂等的”，但没有property、没有状态观察点，PBT不会自动产生oracle；若已存在oracle，mutation testing只能衡量其敏感度。proveit若声称“从自然语言生成property”，应把核心贡献定位为自然语言→可执行property compiler，而不是把Hypothesis、Stryker作为自身功能。

## 7. “claim ledger”和“truth table”并非空白概念，但可核验的跨版本实现仍然稀少

**“Claim ledger”已有若干局部实现，名称本身不是新颖点。**2026年ClaimLedger技术报告将ledger形式化为claims、dependency edges、evidence bindings、confidence order、lifecycle state和event history，并强调确定性审计核心与执行分离；其主要场景是AI辅助科研证据维护，且作者明确“系统保证一致性，不保证真理”。[16] 另有报告审计型ClaimLedger把claim、evidence dossier、人工accept/replace/reject/waive和交付门禁相连；还有团队“claims ledger”仅记录谁声称、谁纠正、谁放行，用于治理和度量。这些项目证明ledger是可复用抽象，也意味着proveit必须说明它不同于“证据登记册＋审批流”。

**“truth table”在The Lie Detector中已有最接近的同名结果。**它的PROVEN/FALSE/INCONCLUSIVE/UNTESTABLE与proveit的VERIFIED/CONTRADICTED/UNTESTABLE/SKIPPED非常接近；badge依据counts计算，并可重新验证收据。[1] 因此“真相表”不是差异化词汇。proveit只有把表格变成commit-indexed、stable-ID-indexed、可diff的状态机，才获得新语义。

**“claim drift”最接近的实现是doc-drift基线、docs-drift状态和dunstan的head mismatch，而非语义主张翻转。**repowise的`--baseline`与`--fail-on-baseline-growth`能让新增drift失败；docs-drift记录review state；dunstan要求handback的headCommit与当前HEAD一致。三者都能发现“记录变化”，却不能回答“同一句‘支持OIDC’从真变假”。若proveit不能稳定匹配claim，drift只会表现为ID漂移和重跑噪声。

## 8. 三候选维护快照显示：成熟文档执行器存在，agent账本仍处在原型期

**维护状态应分为“成熟元件”和“新鲜原型”，不能用同一套星标口径。**pytest-codeblocks和markdown-exec有近年持续发布、上百星、数百commit；shelldoc经历长期停滞后于2026年重启；tuttest几乎无采用信号。The Lie Detector、skeptic-agent、dunstan都在2025—2026窗口出现，且后两者版本仍低于1.0。星标在此并不足以证明生态锁定，也不能否定它们已占据接口心智。

![成熟文档执行器与新生agent核验项目并存](figures/proveit_fig_3_maintenance.png)
*图3：文档执行器已有持续维护案例；agent核验项目截至检索日仍是2026年出现的新工具。数据来源：PyPI、npm、Registry与仓库发布页面 [4][8][10]*

[维护快照CSV](figures/proveit_data_maintenance_snapshot.csv)

| 候选 | 首次公开/最新版本 | 星标 | 状态判断 |
|---|---|---:|---|
| pytest-codeblocks | 2026-06-15 / 0.18.0 | 122 | 成熟维护 |
| markdown-exec | 2026-07-07 / 1.12.3 | 166 | 成熟维护 |
| shelldoc | 2026-02-05 / 0.90 | 未确认 | 重启维护 |
| The Lie Detector | 候选确切仓库未确认 | 未确认 | 能力威胁高、采用证据不足 |
| dunstan | 2026-10-15 / 0.1.13 | 未确认 | 新项目；持续发布 |
| skeptic-agent | 2026-10-20 / 0.1.0 | 未确认 | 新项目；概念完整 |
| tuttest | 无正式release | 0 | 停滞/弱维护 |

**新项目不等于弱证据，但“只有概念完整”意味着proveit仍有工程窗口。**skeptic-agent已经把cheat-catch demo、CI exit、artifact manifest和hash receipt串成闭环；dunstan已有spec、JSON Schema、record格式和GitHub Action。proveit若以“更严格隔离＋更多声明源＋跨版本状态”进入，仍有真实产品空间；若只追求把同样收据换个名字，则缺乏生存理由。

## 9. Blunt answer：没有完整组合，单工具最接近者是The Lie Detector，组合威胁更接近三件套

**直接回答：没有任何找到的工具组合了全部六项。**声明提取有doctest/pytest-codeblocks/The Lie Detector；隔离执行有容器化pytest、shelldoc、markdown-exec；真相表与收据有The Lie Detector和skeptic-agent；跨提交drift有doc-drift基线但不做语义claim；agent报告核验有dunstan和skeptic-agent；CI gate则是几乎所有工具的标配。把这些拼接起来不等于存在一个统一工具，但足以证明proposeit不是零先验领域。

**单工具最接近的威胁是The Lie Detector，约83%接近。**它覆盖“README事实主张→可执行harness→双重沙盒→four-verdict→带指纹收据→HTML Truth Report→verify”。它缺`proveit:`断言、CHANGELOG/agent报告抽取、CLI flag/路径/env的显式策略、跨commit CLAIM LEDGER和`drift`。差距有五项，但其中三项是扩展，不是范式不同；因此不能靠“它也运行文档示例”就宣称无竞争。

**第二威胁是skeptic-agent＋dunstan的组合，约83%接近但覆盖不同。**dunstan提供结构化handback×PR/commit/JUnit/CI，fail-closed，记录可重算；skeptic-agent提供base/head worktree、测试完整性审计、隐藏oracle和收据。二者联合已能抓住“agent报告未实施”“测试被删”“断言被改”“基线本来就失败”。proveit若从prose自动生成这些检查，才构成更高层价值；若只是把这些命令串起来，就没有产品护城河。

**第三威胁是pytest-codeblocks＋markdown-exec＋repowise＋dunstan的拼装。**这个组合不需要新CLI：文档执行已有替代品，接口/引用漂移已有替代品，agent报告可由dunstan验证。它的缺点是配置碎片化、没有统一claim身份和跨commit真值；优点是完全开源、成熟、可调试。proveit必须量化这一整合价值，例如“一条命令覆盖N类输入，claim身份保持稳定，drift无需手写映射”，否则团队会直接选择成熟部件。

## 10. 五个最难的工程问题都不在CLI UX，而在语义和信任边界

**1）声明抽取的最大失败不是语法，而是“散文到底断言了什么”。**“handles Unicode”“installs with pip”“faster than v1”分别是behavioral、installation、benchmark claim，需要的oracle完全不同。The Lie Detector已经承认aspirational/behavioral-proxy claim只能标记为UNTESTABLE而不执行。[1] proveit必须建立source-span、claim type、oracle template、required artifact、uncertainty和non-coverage四元组；否则，任何可执行块都会被误判为完整文档覆盖。

**2）严格argv-only、无网、超时和输出上限不是默认可得的安全属性。**shelldoc明确没有沙盒，markdown-exec面向内容生成；skeptic-agentv0.1也明确没有阻断网络。[4][9] 仅用Docker镜像仍可能继承runner网络、挂载、DNS、环境变量、secrets、本地缓存和并发副作用。proveit应默认Linux namespaces/cgroups或虚拟机、显式网络deny、tmpfs、无持久挂载、用户命名空间隔离、资源/进程数限制，并对`--help`等必要网络豁免做allowlist。更关键的是证明sandbox escape的攻击模型，而不是宣称“temp sandbox”。

**3）verdict语义必须区分“反证”“失败”“不可执行”。**CONTRADICTED要求独立oracle观察到与claim相反行为；普通异常、安装失败、超时、环境缺失只能算UNVERIFIED/UNTESTABLE。The Lie Detector用control assertion和双重执行减少harness误判，这是正确方向。[1] proveit还应保存oracle version、runtime version、镜像digest、命令argv、exit code、stdout/stderr截断、wall time、resource usage、网络策略与claim source span。VERIFIED不应表示“永远为真”，而应表示“在指定scope、inputs、oracle和runtime下通过”。

**4）跨commit drift的核心是claim identity，而不是逐行diff。**同一CLI把`--verbose`改名成`--debug`，应识别为flag迁移；把幂等性改成best-effort重试，应识别为语义翻转；格式化、重排或harness重构则不应触发claim drift。若仅hash文本，锁文件会持续churn；若过度归一化，又会合并两个真正不同的claim。最合理方案是stable claim ID＋canonical claim tuple＋语义指纹＋别名/retire事件，并允许人工review identity change。dunstan的head mismatch和doc-drift基线只能作为弱先验。

**5）receipt证明完整性，不证明真实性或作者身份。**skeptic-agent明确说receipt hash不是签名，能检测内容变化，不能证明谁生成了收据。[4] proveit需区分三层：内容寻址artifact、可验证来源（git commit、CI workflow、runner identity、签名provenance）和claim truth（执行结果）。网络阻断和沙盒策略必须由receipt记录并验证，否则一个修改过策略的本地运行仍可声称VERIFIED。若提供“可信运行服务”，还应让任何第三方按同一commit和工具版本复跑并比较verdict，而非依赖单个服务签名。

## 11. 新颖性判定：MODERATE，且必须从“配置层创新”升级为“语义层创新”

**Verdict：MODERATE。**这不是WEAK，因为The Lie Detector没有CLAIM LEDGER和claim drift，dunstan不执行行为oracle，skeptic-agent不抽取散文或维护真值账本；完整五段式组合尚未被找到。这也不是STRONG，因为每一段都有成熟先验，且The Lie Detector已几乎占住“README声明→沙盒→四态判决→Truth Report”的表述。若proveit不能证明其在声明语义、claim identity、严格隔离和收据信任上超越现有项目，评价会迅速退到WEAK。

**最值得做的是统一claim identity，而不是统一命令。**建议核心数据模型至少包含：

```text
ClaimID
  source {repo, commit, path, byte_span, author/source_kind}
  subject {binary|CLI flag|env var|version|API|behavioral property}
  statement {canonical normalized claim}
  scope {OS, arch, runtime, dependencies, inputs}
  oracle {type, argv, expected relation, control check, timeout, resource limits}
  evidence {artifact hashes, runtime policy hash, exit status, output hash, witness}
  verdict {VERIFIED|CONTRADICTED|UNVERIFIABLE|UNTESTABLE|SKIPPED}
  identity_event {created|merged|renamed|retired|flipped}
```

**产品化时，应先收缩声明宇宙。**第一版只支持三类高价值claim：fenced可执行示例、CLI surface claim、agent结构化handback。自然语言断言应由“建议oracle＋必须review”完成，不能默认自动执行。`proveit: assert exitcode=0`可以进入第一阶段；`proveit: idempotent retries`必须要求人工确认或显式property file。CHANGELOG版本字符串可用正则提取，但“fixes X”是否修复需要issue/commit/reproduction映射，不应仅凭changelog文本通过。

**最可信的demot将是攻击现有验证器，而不是展示更多绿色check。**可构造：README保留错误输出、agent删除测试后声称全部通过、CI配置被弱化、命令在无网环境需要外部依赖、commit A和B只重排文档。若proveit能正确输出CONTRADICTED/UNVERIFIABLE并解释，而The Lie Detector/skeptic-agent/dunstan各自只覆盖其中一部分，它就有实质新颖性。若演示仅运行无害的`python -c`和`echo`，竞争风险仍然很高。

## 12. 最终判断与行动建议

**不建议把项目宣传成“首个让文档可执行的工具”，可以宣传成“首个把文档、接口、commit和agent报告统一进可漂移版本化claim账本的执行验证器”——但只有在实现之后。**前一半已经被doctest、pytest-codeblocks、markdown-exec、shelldoc、rustdoc、mdBook、docopt2和repowise直接反驳；后一半目前只有局部证据：The Lie Detector有收据和真相表，dunstan和skeptic-agent有记录核验与重放，但没有发现统一版本化claim ledger。

**竞争优先级应重新排序。**P0是The Lie Detector，因为它直接争夺README事实主张、沙盒和truth report；P1是skeptic-agent与dunstan，它们共同定义了agent completion claim与独立执行证据的验收标准；P2是pytest-codeblocks、markdown-exec、shelldoc，它们决定fenced-block层是否值得重写；P3是repowise/docopt2，它们决定“flag/help/doc drift”应自建还是组合。

**建议的最小差异化MVP不是大而全CLI，而是三个可独立验证能力。**第一，`claim-import`统一导入The Lie Detector式主张、dunstan handback、结构化agent报告和手工`proveit:`断言；第二，`prove`在可证明策略下运行，并输出不能伪造的execution policy与artifact receipt；第三，`drift`用stable claim identity比较两提交，只报告真正的verdict翻转。这样可以复用现有fenced-block runners和CI，避免重新造轮子，同时把真正未解决的问题做成核心产品。

## 引用来源

[1] https://www.theliedetector.dev/
> “Every factual claim in a README ... is extracted, classified, refined into a precise testable hypothesis, turned into exactly one sandboxed pytest harness, executed twice ... and adjudicated to one of four verdicts.”

[2] https://www.theliedetector.dev/run-guide
> “Python 3.11+ ... Git ... Docker a running daemon; the sandbox image is pinned by digest, never by tag ... An LLM credential Anthropic or an OpenAI-compatible provider.”

[3] https://www.npmjs.com/package/dunstan
> “Dunstan checks each claim against the pull request, its commits and its CI runs, and reports the verdict as a check run. Every verdict comes with a record.”

[4] https://socket.dev/npm/package/skeptic-agent
> “Skeptic creates detached git worktrees for base and head ... Every run writes an immutable-by-content record: ... receipt.json, report.md, and raw logs.”

[5] https://www.sphinx-doc.org/en/master/usage/extensions/doctest.html
> “This extension allows you to test such code snippets in the documentation ... the doctest builder will collect them and run them as doctest tests.”

[6] https://doc.rust-lang.org/rustdoc/write-documentation/documentation-tests.html
> “Documentation tests ... makes sure that examples within your documentation are up to date and working.”

[7] https://rust-lang.github.io/mdBook/cli/test.html
> “mdBook supports a test command that will run all available tests in a book. At the moment, only Rust tests are supported.”

[8] https://github.com/nschloe/pytest-codeblocks
> “This is pytest-codeblocks, a pytest plugin for testing code blocks from README files. It supports Python and shell code.”

[9] https://github.com/mirkoboehm/shelldoc
> “No sandboxing: Commands can modify the filesystem, network, and system state. Use containers or VMs when testing untrusted documentation.”

[10] https://github.com/pawamoy/markdown-exec
> “Markdown Exec ... bash, console, md, markdown, py, python, pycon, pyodide, sh, tree ... plugin: markdown-exec.”

[11] https://github.com/AdamOlech/tuttest
> “It provides an interface for extracting code snippets embedded in RST and Markdown files.”

[12] https://pypi.org/project/docopt2/
> “check_compat ... reports the changes that would break callers ... Compatibility checking Your usage message is your interface.”

[13] https://repowise.dev/docs/intelligence/doc-drift
> “A clean run does not mean your documentation is true. It means every reference repowise could resolve, resolved. It has no opinion on prose.”

[14] https://pepy.tech/project/pytest-codeblocks
> “pytest-codeblocks ... latest version is 0.18.0, released Jun 15, 2026 ... total 2,947,127 downloads ... last 30 days 135,585.”

[15] https://hypothesis.readthedocs.io/en/latest/compatibility.html
> “pytest ... The main interaction ... is fixtures. pytest fixtures are automatically passed to @given tests, as usual.”

[16] https://neusym.ai/papers/claimledger
> “The system enforces consistency, not truth. Its contribution is a reviewable claim-state machine that remains useful when the generator is unreliable.”
