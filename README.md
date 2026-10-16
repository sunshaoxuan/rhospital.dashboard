# 荣光医院运营统计看板

这是独立于游戏工程的运营看板。统计 API 部署在流式备份节点，只读访问本机 PostgreSQL 副本；ccnode 只提供 SSO、页面和 API 转发。统计快照保存在统计 API 节点的 `data/ops_dashboard.sqlite3`。

## Windows 安装或升级

```powershell
git clone https://github.com/sunshaoxuan/rhospital.dashboard.git
cd rhospital.dashboard
.\install-or-upgrade.ps1
```

以后升级：

```powershell
cd rhospital.dashboard
.\install-or-upgrade.ps1
```

## Linux 安装或升级

```bash
git clone https://github.com/sunshaoxuan/rhospital.dashboard.git
cd rhospital.dashboard
chmod +x install-or-upgrade.sh
./install-or-upgrade.sh
```

以后升级重复运行 `./install-or-upgrade.sh`。

访问地址：

```text
http://<SERVER_IP>:18091/
```

安装脚本会自动检测本机真实 IPv4，并写入 `.env` 的 `DASHBOARD_PUBLIC_IP`。脚本会拒绝 `localhost`、`127.0.0.1`、`0.0.0.0`。默认对外端口是 `18091`，用于避免和本机其他服务冲突。

## 自动恢复

`docker-compose.yml` 使用 `restart: unless-stopped`。只要 Docker Desktop 随系统启动，容器会自动恢复。

停止：

```powershell
docker compose down
```

## 数据边界

- 统计 SQL 只在 `160.16.91.200` 流式备份节点执行，并连接本机只读 PostgreSQL 副本。
- ccnode 通过带 Bearer 令牌的服务端 API 获取统计结果，不再直接连接生产数据库。
- 默认启用 Firebase SSO，复用游戏现有 Firebase 项目登录，只有 `OPS_DASHBOARD_ALLOWED_EMAILS` 中的账号可以访问页面和统计 API；`/healthz` 保持开放给部署健康检查使用。
- 每次数据库连接都会设置 `default_transaction_read_only=on`。
- 统计节点在每次业务查询前检查数据源为只读副本、复制未暂停、接收连接为 streaming、复制心跳不超过120秒；有待回放日志且事务回放延迟超过120秒时拒绝统计。无复制或缺失回放进度也拒绝统计，接口通过 sourceError 显式标记不可用。已完全追平且持续接收心跳的空闲副本仍视为健康。
- /api/source-health 对同步异常返回503；/healthz 仅检查应用存活。生产恢复后的统计连接必须跟随当前副本切换，当前备份节点新副本在127.0.0.1:5433。旧5432副本保留时不能继续用于运营统计。
- 页面每 60 秒刷新当前页签；六个主页签首次进入时独立并发加载，每个页签显示自己的旋转状态，已完成页签可以立即查看。
- 新增菌落实验室独立页签及受限只读接口 `api/bacteria-lab-stats`，展示近7个自然日的结算活跃医院、成功与失败、每医院活跃日结算频率、每日与小时趋势、每日活跃医院数、机会购买人数与次数、元宝消耗、期内复购、机会耗尽请求、医院排行和关卡通关与重玩奖励记录。每日活跃医院按看板时区内有成功或失败结算的医院去重，同院当天多次挑战计1家，包含今天截至刷新时的数据。实际购买来自元宝扣款流水，当前进度来自玩家状态；统计 SQL 仅在备份节点执行。
- 菌落实验室连续失败指标为同一医院两次已观察成功结算之间的失败数，排除窗口内首次成功及尚未成功的尾段，样本可能跨关卡且包含重玩。失败日志缺少关卡号和尝试编号，单关首次通关重试无法还原。日志保留7天，未结算与直接退出未完整记录；购买意向、实际补充机会数量和现金收入无法由现有记录推算。详细需求和验收记录见 docs/features/bacteria-lab-statistics.md。
- 看板页面使用自适应版面，手机宽度下卡片、图表、页签和明细弹窗自动收缩；表格宽度超过卡片可用空间时使用横向滑动查看，避免表头和内容越过卡片边界。
- 看板默认使用浅灰页面底、白色内容面、橙色主强调和青绿色辅助色的亮色主题，并提供亮暗主题切换；用户选择保存在浏览器 `localStorage` 的 `ops-dashboard-theme` 中，图表坐标、图例和提示框会同步更新。
- 道具使用横向条形图的标题会随实际绘图区动态对齐，窗口缩放或分类标签宽度变化时保持标题与条形图起点一致。
- 每 10 分钟保存一次本地每日快照。
- 每日趋势图会用生产库近14日数据覆盖同日本地快照，快照日期按 `OPS_DASHBOARD_TIME_ZONE` 计算，避免早期或错日快照遮盖真实数据。
- 数据库暂不可用时，统计接口返回带 sourceError 的不可用响应。运营总览拒绝把该响应渲染为真实零值，首屏保持占位并显示错误；已加载页面保留最近成功数据及其原更新时间。其他统计页沿用各页的不可用提示。
- 顶部今日收入拆分为 Stripe 和 Steam 两张卡片，分别展示 CNY 金额和已完成订单数。
- 运营总览增加最近 7 日每日氪金医院清单。统计范围为看板时区内今天及前 6 天，Stripe 仅纳入 `COMPLETED` 订单，Steam 仅纳入 `COMPLETED` 且已发货订单，Paddle 作为未产生收益的兜底渠道不纳入统计；完整日期窗口始终保留，收入为零的日期显示金额、医院数和笔数均为零。明细按日期、医院、渠道和币种聚合金额，并同时展示每日汇总、7 日付费医院数、支付笔数和分币种总金额。医院名称下显示医院 ID，新增院长列在院长名下显示关联账号邮箱，缺失时显示占位文本；邮箱仅通过已有受限看板的统计接口返回。每日汇总与医院明细使用相同的固定高度；默认选中最新日期，点击或使用键盘选择左侧日期会筛选右侧明细，右侧按每组订单的最近支付时间倒序展示。
- 每日充值金额图固定展示看板时区内最近 14 个自然日，CNY 无订单的日期补为零，避免横轴跳过零收入日期。图中叠加 CNY 的 14 日移动平均线，每一点使用当日及此前 13 个自然日的金额，包含零收入日；为保证首个可见日期也有完整窗口，统计 API 读取最近 27 天订单，图表仍只显示最近 14 天。
- 运营总览精简为在线、日活、注册、支付收入、最近 7 日付费医院、日趋势和道具使用；元宝购入、元宝消耗、道具购买榜及元宝明细从首页移入独立元宝统计页。
- 日活与注册趋势仅展示看板时区内今天及前 6 天。日活优先采用进入游戏日志，历史快照只补充日志缺失的日期，避免日志保留范围外的旧日期显示为零；日活和注册分别使用左右纵轴。快照写入会提交 SQLite 事务，其他 14 日趋势保持原范围。
- 图表下方提供道具、金钱、声望、公会、注册者统计页签，每页支持 20、50、100 条分页。
- 页面刷新按钮显示当前页签状态；后台加载中的其他页签在页签按钮上独立显示旋转状态。
- 道具页签按全量日志聚合商品购买数量、消耗数量和元宝使用数量；金钱、元宝、声望、公会按当前值从高到低排序；注册者按注册时间从新到旧排序。
- 页面顶部依次提供站点级页签：`运营总览` 展示精简运营指标，`元宝统计` 展示全周期元宝增减和消费点，`特需门诊` 展示常见病特需门诊只读分析，`医托拉人` 展示医托钱包改档后的普通拉人、钱包和名片反拉数据，`跳蚤市场` 展示洗手间交易池的库存、流转和参与医院统计。
- 元宝统计从 `t_log_yuanbao` 最早记录月与版本事件最早月份中的较早月份开始生成。只有版本事件且尚无元宝总账的首发月份保留为零值月份，使月度序列覆盖最初上线到现在。新增量为正向余额变化扣除卫生间匿名交易出售转入，消耗量为负向余额变化扣除卫生间匿名交易购买和公会捐献转出；付费购入量来自 Stripe 已完成订单及 Steam 已完成且发货订单的 `yuanbao_amount`，Paddle 不纳入购入量。月度曲线同时展示新增、消耗、非消耗转移、其中付费购入和净增减。
- 元宝统计提供“包含平台主动赠送元宝”勾选项，默认包含并在浏览器保存选择。平台主动赠送按增加原因中包含“补偿”“赠送”或“礼包”识别；加速任务奖励属于玩家完成任务所得，充值和玩家交易也不归入主动赠送。取消勾选后，累计增加、净变化、月度曲线、当月主要增加事件和增加来源表同步排除这部分影响，消耗口径保持不变。
- 元宝消费点覆盖总账内造成元宝从系统中消失的扣减原因。商店购买合并同一道具的不同购买数量并归为间接消耗，其他造成元宝消失的明确扣减归为直接消耗。卫生间匿名交易属于玩家间转移，公会捐献属于玩家到公会的转移，两者从消费点和消耗总额排除，并按月单列非消耗转移。卫生间匿名交易出售也从新增来源和新增总额排除。页面列出每个消费点的累计消耗、占比、记录数、医院数和首次、最近月份。月度大事件同时展示新增消费点、非消耗转移、当月主要消耗来源、主要增加来源，以及游戏根目录 `CHANGELOG.md` 中的新玩法和新功能上线记录。版本事件按日志实际日期归月，先显示最近两项，其余项目可展开查看；管理后台、部署配置、测试和纯修复条目不归入玩家版本事件。
- 看板携带 `app/data/gameplay_release_events.json` 版本事件快照。游戏更新日志变化后，在看板仓库执行 `python scripts/sync-changelog-events.py C:\workspace\hospital-backend\CHANGELOG.md` 刷新快照，测试、提交并发布看板后生效。
- 医托拉人页签按钱包规则上线后展示普通拉人次数、成功拉走病人数、钱包打开率、生成金币总量、平均每钱包金币、道具掉落率、名片反拉点击和反拉成功；普通拉人使用目标医院日志，钱包指标只归因普通成功拉人，反拉使用名片点击日志和反拉成功日志。
- 医托拉人链路趋势图使用双轴展示，普通拉人走左轴，反拉成功走右轴；钱包生成数和普通拉人次数保持一致，不在顶部卡片和链路趋势图重复展示，只作为打开率分母和明细审计字段保留。
- 医托钱包统计只展示钱包规则上线后的普通拉人、钱包和名片反拉数据，并按好友/非好友和拉走人数段 `1-39`、`40-69`、`70+` 拆分；钱包上线前没有金币或道具掉落机会，页面只展示当前生产规则，不展示旧规则对比。当前生产规则读取 `t_broker_wallet_rule`，钱包读取 `t_broker_wallet_drop`，名片读取 `t_broker_retaliation_voucher`。
- 跳蚤市场页展示当前可售挂单和数量、近 14 日成交频度与数量、玩家买卖医院数、活跃挂单账龄、商品流转 Top、最快消耗、买卖医院 Top 和大街成功捡取；滞销口径为活跃超过 48 小时仍未成交的挂单。
- 跳蚤市场支持道具换物挂单：以 exchange_item_id 识别道具支付，单列当前换物挂单、可售与求换件数、近14日换物成交与买家数，并按卖出道具和支付道具组合展示 Top 30。换物计入原有总挂单与总成交，实际支付道具件数单列，金币和元宝成交额只统计货币支付；降权与最快消耗明细显示实际支付道具、数量及换物单价。详细口径与验收见 docs/features/restroom-item-listing-statistics.md。
- 跳蚤市场页增加当前降权挂单、累计扔到大街和累计被乞丐捡取三组统计。降权明细逐条展示当前活跃挂单的卖家医院、院长、物品、数量、整单售价、计价货币、道具单价或金钱兑换比例及已存在的最低状态，不展示造成降权的查看医院；生产记录没有独立归零原因时省略原因列。入街与捡取按道具和金钱内容分别汇总记录数、数量、参与医院及最近发生时间。
- 最快消耗中，成交耗时使用挂单 `create_time` 到首笔 `PURCHASE` 交易 `create_time` 的秒差，大街捡取耗时使用入街记录 `create_time` 到成功 `STREET_PICKUP` 交易 `create_time` 的秒差；开始和完成时间显示到秒，避免同一分钟内完成时看起来时间完全相同。
- 跳蚤市场成功捡取只统计 `t_toilet_market_transaction` 中 `transaction_type='STREET_PICKUP'` 且 `street_item_id` 非空的记录，排除每日翻找但没有捡到内容的失败尝试；玩家卖家数排除 `listing_source='ADMIN'` 的系统注入挂单，系统注入挂单和数量保留在池子提示中。
- 跳蚤市场统计只读查询 `t_toilet_market_listing`、`t_toilet_market_offer_exposure`、`t_toilet_market_transaction`、`t_toilet_street_item`、`t_hospitals` 和 `t_item_definition`。
- 特需门诊页按北京时间和周三开诊周期展示子页签，最新周排在最前，新一周出现后自动把上一周向后顺延；接口只计算当前选中的一周，其他周在点击后独立加载并缓存。每个周期页签包含周期每日诊断、每小时总览、病历等级分布、具体病历分布、道具奖品发放、后台补偿奖品、资源奖品发放、每周库存消耗、医院行为 Top 30、对账异常和风险提示次数。
- 周期每日诊断按选中周三周期生成 7 天序列，并按 `create_time` 的北京时间日期统计实际发生日；日确诊和累计确诊使用左轴，付费确诊使用右轴；每日表同时列出票消耗、购票和元宝成本。
- 特需门诊道具奖品来自 `reward_items` 道具 JSON 和后台补偿物品批次，并单独展示 Top 图和明细表；名称映射包含病志残页 `1351` 和特需门诊票 `1792`；主账资源来自确诊记录字段，声望读取 `prestige_reward`，资源图中金钱使用独立右轴，避免百万级金钱压住其他资源。
- 后台补偿批次统计只归入奖品口径；例如 `item_id=1792` 的特需门诊票补偿会显示在道具奖品和后台补偿奖品表，并保留批次原因。门诊票流水仅统计 `t_special_clinic_ticket_log`。
- 顶部百分比分为病历池消耗率和残页奖池消耗率；前者使用周三主柜体 `total_diagnoses / initial_total`，后者使用 `prescription_page_awarded_total / prescription_page_budget_total`。
- 特需门诊库存消耗率按周统计，周总量取周三周期主柜体行 `initial_total`，分子取同一主柜体行 `total_diagnoses`，主指标剩余取该主柜体行 `remaining_total`；患者记录按周期汇总保留为 `diagnosis_count_from_record`，周内其他柜体消耗保留为 `weekly_cabinet_diagnoses` 和 `non_canonical_cabinet_diagnoses`，用于发现旧部署留下的日粒度记录差异。
- 特需门诊每周库存消耗展示按业务域分组为病历池、残页奖池、补仓和对账，保留同一周库存快照里的完整字段，减少横向宽表造成的阅读混乱。
- 特需门诊顶部成功诊断卡片使用每周库存 SQL 同一快照里的 `diagnosis_count_from_record`，避免生产写入活跃时多条独立查询造成同屏数字短暂不一致。
- 特需门诊补仓统计镜像产品代码 `maybeReplenishCabinet`：周总量已包含 `replenished_total`，诊期补仓字段来自周三周期柜体行的累计落库值；当前生产库没有补仓流水表，页面不伪造每日历史增量，只展示累计补仓、剩余补仓上限、近 2 小时确诊、预测剩余和按当前公式估算的触发补仓量。
- 特需门诊统计只读查询 `t_special_clinic_patient_record`、`t_special_clinic_ticket_log`、`t_special_clinic_cabinet`、`t_special_clinic_player_state`、`t_backpack`、`t_compensation_batch_record`、`t_log_yuanbao` 和 `t_log_right_bottom`。
- `.env` 和本地 SQLite 文件不应提交到任何仓库。

## 端口

默认对外端口是 `18091`，容器内部端口是 `8091`。如需更改对外端口，修改 `.env` 中的 `DASHBOARD_PUBLIC_PORT`。

## ccnode 简单发布流程

目标访问地址：

```text
https://ccnode.briconbric.com/rhdashboard/
```

远端固定目录：

```text
/rhdashboard
```

### 首次远端准备

远端 `/rhdashboard/.env` 必须保留在 ccnode 服务器本地，不随代码发布。站点运行在 ccnode，统计数据通过备份节点 API 获取。至少需要配置真实值：

```env
DASHBOARD_PUBLIC_IP=127.0.0.1
DASHBOARD_PUBLIC_PORT=18091
OPS_DASHBOARD_TIME_ZONE=Asia/Tokyo
OPS_DASHBOARD_QUERY_TIMEOUT_SECONDS=10
OPS_DASHBOARD_STATS_API_URL=http://statistics-tunnel:18092
OPS_DASHBOARD_STATS_API_TOKEN=<SHARED_RANDOM_TOKEN>
OPS_DASHBOARD_STATS_API_TIMEOUT_SECONDS=30
OPS_DASHBOARD_URL_PREFIX=/rhdashboard
OPS_DASHBOARD_AUTH_MODE=firebase
OPS_DASHBOARD_ALLOWED_EMAILS=sunshaoxuan@gmail.com
OPS_DASHBOARD_SECRET_KEY=<LONG_RANDOM_SECRET>
OPS_DASHBOARD_FIREBASE_PROJECT_ID=r-hospital-c8069
```

Firebase Authentication 的已获授权网域需要包含 `ccnode.briconbric.com`。`OPS_DASHBOARD_URL_PREFIX=/rhdashboard` 用于登录拦截、登录成功回跳和退出登录链接，不能省略。

ccnode 通过 Compose 内的 `statistics-tunnel` 服务连接统计节点。专用 SSH 私钥保存在 `/rhdashboard/ssh/statistics-api`，已校验的主机公钥保存在 `/rhdashboard/ssh/statistics-api.known_hosts`，两者都只保留在服务器本地。备份节点的对应 `authorized_keys` 条目限制来源为 ccnode，并且只能转发到 `127.0.0.1:18092`。Dashboard 容器只访问 Compose 内部地址 `http://statistics-tunnel:18092`。

隧道使用 10 秒保活探测并由 Docker 自动重启。Dashboard 对只读 GET 请求配置连接池和有限重试，用于吸收短时 SSH 链路重连。启用远端统计 API 后，ccnode 不再启动本地数据库快照采样线程，也不需要任何 `PROD_DB_*` 变量。

首次使用 `/rhdashboard/` 子路径访问时，需要在 ccnode 的 nginx 上追加 location：

```bash
cd /rhdashboard
sh scripts/configure-ccnode-nginx-rhdashboard.sh
```

该脚本会写入 ccnode 的 nginx 配置，再执行 `nginx -t` 和 reload。

### 统计 API 节点

统计服务固定部署在 `160.16.91.200:/home/ubuntu/rhospital-statistics`，容器使用 host network 访问 `127.0.0.1:5433` 的当前流式只读副本。节点 `.env` 至少配置：

```env
PROD_DB_URL=postgresql://127.0.0.1:5433/hospital
PROD_DB_USERNAME=<READ_ONLY_USER>
PROD_DB_PASSWORD=<READ_ONLY_PASSWORD>
OPS_DASHBOARD_SERVICE_MODE=statistics_api
OPS_DASHBOARD_STATS_API_TOKEN=<SHARED_RANDOM_TOKEN>
OPS_DASHBOARD_TIME_ZONE=Asia/Tokyo
OPS_DASHBOARD_QUERY_TIMEOUT_SECONDS=10
```

同一个令牌写入 ccnode 和统计节点。当前节点上游网络只开放 SSH，ccnode 通过受限端口转发访问统计 API。主机防火墙继续把 `18092` 限制为 ccnode 公网 IP 和本机访问，作为额外保护：

```bash
sudo sh scripts/configure-statistics-api-firewall.sh 203.24.89.50 18092
```

本地提交完成后先发布统计节点，再发布 ccnode：

```powershell
.\scripts\deploy-statistics-node.ps1
.\scripts\deploy-ccnode.ps1
```

日常发布会复用 `/rhdashboard/ssh` 下的专用密钥。`remote-update.sh` 在启动容器前检查私钥和主机公钥，缺少任一文件都会停止发布，避免 Dashboard 在无统计链路的状态下替换线上容器。

### 日常发布

在 Windows 本地仓库提交代码后运行：

```powershell
.\scripts\deploy-ccnode.ps1
```

发布脚本执行顺序：

1. 编译 Python 文件。
2. 运行单元测试。
3. 构建本地 Docker 镜像。
4. 将镜像保存为 `.release/*.tar`。
5. 推送当前 git 分支到 `origin`。
6. 上传镜像包、`docker-compose.yml` 和远端更新脚本到 `/rhdashboard/releases/<tag>/`。
7. 远端 `docker load` 镜像并用 `docker compose up -d --no-build` 更新容器。
8. 检查 `http://127.0.0.1:18091/healthz`。
9. 清理不再使用的旧镜像。

如只想演练上传和远端更新，不推送 git：

```powershell
.\scripts\deploy-ccnode.ps1 -SkipGitPush
```

### 回滚

远端镜像以提交号和 UTC 时间组成标签。需要回滚时，在 ccnode 上指定旧标签启动：

```bash
cd /rhdashboard
DASHBOARD_IMAGE=hospital-ops-dashboard:<OLD_TAG> docker compose up -d --no-build
```

如 nginx 配置需要回滚，使用脚本输出的备份文件恢复 ccnode 配置，随后执行：

```bash
nginx -t && systemctl reload nginx
```
