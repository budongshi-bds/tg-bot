# tg-bot 部署指南

Telegram 联系机器人，跑在 Cloudflare Worker + D1 + Workers AI 上。当前版本 **v3.79**（`worker.js` 文件头）。

架构：用户私聊机器人 → Worker 收 Telegram webhook → 验证通过后消息转进管理群的话题 → 管理员在话题里回复 → 转回用户。

---

## 1. 准备

| 准备项 | 做法 |
|---|---|
| Cloudflare 账号 | 免费版即可，[dash.cloudflare.com](https://dash.cloudflare.com) |
| Telegram 机器人 | 找 [@BotFather](https://t.me/BotFather)，`/newbot`，拿到 `BOT_TOKEN` |
| 管理群 | 新建一个超级群 → 群设置打开「话题」（Topics）→ 把机器人拉进群并设为管理员（需要发消息、管理话题、删除消息权限） |
| 自己的 user ID | 找 [@userinfobot](https://t.me/userinfobot) 拿数字 ID |

管理群必须是开了话题的超级群，机器人靠 `createForumTopic` 给每个联系人建一个话题。`ADMIN_IDS` 填自己的 user ID，多个管理员用英文逗号隔开；其中主管理员能用 `/start` 面板、`/review`、`/whitelist`、`/reset`。

## 2. 建 D1 数据库

Cloudflare 后台 → 存储和数据库 → D1 → 创建数据库，名字 `tg-bot-db`（名字可自定，绑定的时候对应上就行）。

**表不用手动建**：Worker 第一次收到请求时自动建表并补字段（`config`、`users`、`messages`、`processed_updates`、`rate_limits` 及索引）。部署完访问一次 Worker 地址就能触发。

## 3. 建 Worker 并绑资源

### 方式一：后台粘贴（最简单）

Workers 和 Pages → 创建 Worker → 把 `worker.js` 的内容粘贴进去 → 部署。然后在 Worker 的「设置 → 绑定」里加：

- **D1 数据库**：变量名 `TG_BOT_DB` → 选 `tg-bot-db`
- **Workers AI**：添加绑定 → Workers AI，变量名 `AI`
- **Secrets**（设置 → 变量 → 加密变量）：

| Secret | 值 |
|---|---|
| `BOT_TOKEN` | @BotFather 给的 token |
| `ADMIN_GROUP_ID` | 管理群 ID（负数，如 `-100xxxxxxxxxx`） |
| `ADMIN_IDS` | 自己的 user ID，多个用英文逗号隔开 |
| `WORKER_URL` | 部署后 Worker 的地址，如 `https://tg-bot.xxx.workers.dev`（不要带末尾斜杠） |
| `TELEGRAM_WEBHOOK_SECRET` | 自己编一个随机字符串（建议 32 位以上），第 4 步要用同一个 |
| `TURNSTILE_SITE_KEY` | 第 5 步拿到的 Site Key |
| `TURNSTILE_SECRET_KEY` | 第 5 步拿到的 Secret Key |
| `RECAPTCHA_SITE_KEY` / `RECAPTCHA_SECRET_KEY` | 只有 `captcha_mode` 改成 `recaptcha` 时才需要 |

### 方式二：Wrangler

```toml
# wrangler.toml
name = "telegram"
main = "worker.js"
compatibility_date = "2025-11-27"

[[d1_databases]]
binding = "TG_BOT_DB"
database_name = "tg-bot-db"
database_id = "<你的 D1 数据库 ID>"

[ai]
binding = "AI"
```

```bash
npx wrangler deploy
npx wrangler secret put BOT_TOKEN
npx wrangler secret put ADMIN_GROUP_ID
# 其余 Secret 同理逐个 put
```

### 方式三：本仓库的部署脚本

```bash
python3 deploy.py worker.js
```

`deploy.py` 用 Cloudflare API 直接推代码，Secret 绑定以 `inherit` 方式沿用已存的值，只更新代码和 D1、AI 绑定。需要一枚有 Workers 编辑权限的 API Token。

## 4. 接 Telegram webhook

```bash
curl -s "https://api.telegram.org/bot<BOT_TOKEN>/setWebhook" \
  -d "url=https://<worker>.workers.dev/" \
  -d "secret_token=<TELEGRAM_WEBHOOK_SECRET>"
```

检查：

```bash
curl -s "https://api.telegram.org/bot<BOT_TOKEN>/getWebhookInfo"
```

应显示 `url` 是你的 Worker 地址、`pending_update_count` 为 0、`last_error_message` 为空。

**注意**：webhook secret 必须 Worker 绑定和 Telegram 两边一致，否则所有更新都返回 403，机器人收不到任何消息。丢了就重新生成一个，两边一起改。

## 5. Turnstile 人机验证

1. Cloudflare 后台 → Turnstile → 添加站点：名字随意，**域名填 Worker 的域名**（如 `tg-bot.xxx.workers.dev`），模式选 Managed。
2. 拿到 Site Key 和 Secret Key，分别填进 `TURNSTILE_SITE_KEY` / `TURNSTILE_SECRET_KEY`。
3. **关键**：如果以后 Worker 改名或换域名，必须同步做两件事，否则验证会坏：
   - 改 `WORKER_URL` 密钥为新地址；
   - 把新域名加进 Turnstile 站点的域名白名单。
   
   只做一件就会出问题：地址没改，验证按钮打开的是旧地址的空白页；域名没加白名单，验证框报「无法连接到网站」。

不想用人机验证：D1 里把 `enable_verify` 设为 `false`（见第 6 节）。

## 6. D1 配置项（config 表）

所有配置都在 D1 的 `config` 表（`key` / `value` 两列），没写的项走代码默认值。**改完最长 60 秒生效**（Worker 有配置缓存）。

改法：Cloudflare 后台 → D1 → `tg-bot-db` → 控制台，执行 SQL：

```sql
INSERT OR REPLACE INTO config (key, value) VALUES ('enable_contact_review', 'true');
```

### 常用配置

| key | 含义 | 默认值 | 备注 |
|---|---|---|---|
| `welcome_msg` | 欢迎语 | `欢迎 {name}！使用前请先完成验证。` | 支持 `{name}` 占位 |
| `enable_verify` | 开网页人机验证 | `true` | 关了跳过 Turnstile |
| `captcha_mode` | `turnstile` 或 `recaptcha` | `turnstile` | |
| `enable_qa_verify` | 开题库问答 | `true` | 关了验证完直接进下一步 |
| `verif_bank` | 题库，JSON 数组 `[{"q":"...","a":"..."}]` | 内置 8 道算术题 | 每人随机抽一题 |
| `verif_q` / `verif_a` | 题库为空时的备用题 | `1+1=?` / `3` | |
| `qa_max_attempts` | 答错几次重回验证 | `3` | |
| `enable_contact_review` | 开人工审批，陌生人先进待审批队列 | **默认关** | 没写就是关，要开必须显式设 `true` |
| `block_keywords` | 屏蔽词，JSON 数组 | `[]` | 命中即计一次违规 |
| `block_threshold` | 命中几次封禁 | `5` | 建议设 `1` |
| `ai_ad_check_enabled` | 开 Workers AI 广告检测 | 默认关 | 设 `true` 开启 |
| `ai_ad_check_count` | 每人验证后查几条消息 | `5` | 拦截到广告时计数清零，重新算 5 条 | |
| `ai_ad_min_confidence` | AI 判定广告的置信度阈值 | `0.7` | |
| `ai_ad_model` | 检测用的模型 | `@cf/meta/llama-3.1-8b-instruct-fp8-fast` | |
| `authorized_admins` | 额外管理员，JSON 数组 | `[]` | 除 `ADMIN_IDS` 外的管理账号 |
| `busy_mode` / `busy_msg` | 非营业时间模式及回复 | `false` | |
| `enable_rate_limits` | 限流总开关 | 默认开 | 写 `false` 关闭 |
| `enable_*_forwarding` | 各类消息转发开关（图片/链接/文字/频道/转发/音频/贴纸等） | 基本全 `true` | |
| `backup_group_id` | 消息备份频道/群组 ID | 空 | |

限流值（写死在代码里）：私聊每人 6 条/2 秒，全局 250 条/10 秒；网页验证每 IP 30 次/分钟，每账号 10 次/分钟；管理员绕过审批与限流。

### 推荐的初始配置

```sql
INSERT OR REPLACE INTO config (key, value) VALUES
  ('enable_contact_review', 'true'),
  ('block_threshold', '1'),
  ('block_keywords', '["佩佩蛙","weooo","群发器","群发","自动过验证","全自动秒过","白嫖","秒过99%","0门槛","提高你的业务效率"]'),
  ('ai_ad_check_enabled', 'true'),
  ('ai_ad_check_count', '5'),
  ('ai_ad_min_confidence', '0.7');
```

`verif_bank` 不写就用内置的 8 道算术题；想换题就用同样格式写自己的 `[{"q":"...","a":"..."}]`。

## 7. 验证部署

1. 打开 `https://<worker>.workers.dev/`，应显示 `Bot v3.79 Active`。
2. 用一个普通账号给机器人发 `/start`，应收到欢迎语和「点击进行验证」按钮；点开应显示 Turnstile 复选框（「请验证您是真人」），而不是「无法连接到网站」。
3. 完成验证 → 按配置走题库/审批 → 发一条消息，管理群里出现该用户的话题和消息。
4. 管理员在话题里回复，用户应收到回复。
5. `getWebhookInfo` 的 `pending_update_count` 为 0。

## 8. 日常管理

主管理员私聊机器人：

- `/start`：打开管理面板（开关验证、题库、审批、限流等）
- `/review`：待审批用户列表；`/review approve <用户ID>` 通过，`/review reject <用户ID>` 拒绝
- `/whitelist add <用户ID>`：白名单直通，跳过验证和审批；`list` 查看，`remove <用户ID>` 移出
- `/reset <用户ID>`：重置某人的验证和审批状态
- `/help`：帮助

在用户话题里（管理员）：

- `/ban` / `/unban`：封禁 / 解封当前话题的用户
- `/card`：重发身份卡片；`/terminate`：结束会话
- `/del`、`/del N`、`/del all`：删除消息

解封流程：被封用户发 `/start` 申请解封 → 管理员在该用户话题里收到「🔓 用户申请解封」卡片 → 点「执行解封」→ 对方收到「✅ 你已被解封」通知。1 小时内重复申请只回对方，不再打扰管理员。解封时会自动取消静音，并把 AI 检测计数清零（放回来的人重新走前 5 条检测）。解封时对方自动进入白名单，屏蔽词与 AI 检测不再拦他；想移出白名单在 `/start` 面板 → 白名单里移出。

## 9. 常见问题

- **机器人不回消息**：先查 `getWebhookInfo`，看 `pending_update_count` 和 `last_error_message`。403 是 webhook secret 两边不一致；404 是 webhook URL 不对（Worker 可能改名了）。
- **验证页打不开 / 空白页**：`WORKER_URL` 密钥不是当前 Worker 地址，改成新的。
- **验证框报「无法连接到网站」**：Turnstile 站点的域名白名单没加当前 Worker 域名。
- **配置改了不生效**：等 60 秒，Worker 有缓存。
- **审批没生效**：`enable_contact_review` 默认关，必须显式设为 `true`。
- **用户验证完发不出去消息**：看他的 `admission_state`，`pending` 的要先在 `/review` 里审批。
- **换了 Worker 名字**：同步改三处：`WORKER_URL` 密钥、Turnstile 域名白名单、Telegram webhook URL。
- **webhook secret 丢了**：重新生成一个，Worker 绑定和 Telegram 两边一起改。
- **AI 检测相关**：只查验证后前 5 条文字消息（带文字说明的图片也查，纯图片不查）；D1 的 `ai_ad_last_attempt` / `ai_ad_last_ok` / `ai_ad_last_error` / `ai_ad_last_raw` 可以看最近一次检测的结果；免费额度 10,000 neurons/天，每次检测约 1.3–1.8 neurons。
- **D1 数据备份**：定期用 `wrangler d1 export tg-bot-db` 或后台导出备份。

## 10. 更新

改完 `worker.js` 后重新部署（三种方式见第 3 节），然后打开 `https://<worker>.workers.dev/` 核对版本号变了，再用普通账号走一遍 `/start` 验证流程。
