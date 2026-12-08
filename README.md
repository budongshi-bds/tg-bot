# tg-bot

Telegram 联系机器人，跑在 Cloudflare Worker + D1 上。

源自 [OrionG-hub/Script-Lib](https://github.com/OrionG-hub/Script-Lib/tree/master/Cloudflare) 的 Cloudflare tg-bot，在此基础上本地改动：

- 题库验证：8 道算术题随机抽，答错 3 次重回验证
- 屏蔽词 + 阈值（1 次即封禁）
- Workers AI 前 5 条消息广告检测，明显广告只拦截该条消息，不封禁、不通知管理员；拦截到广告计数清零
- 解封后通知对方；被封用户发 /start 可申请解封，管理员在话题里收到申请
- 审批开关、白名单（上游功能）；主动解封自动进白名单，白名单免于屏蔽词与 AI 检测

当前版本：v3.85（见 `worker.js` 文件头）

## 部署

```bash
python3 deploy.py worker.js
```

## 需要的绑定（在 Cloudflare 后台设，不进仓库）

- Secrets：`BOT_TOKEN`、`ADMIN_GROUP_ID`、`ADMIN_IDS`、`WORKER_URL`、`TELEGRAM_WEBHOOK_SECRET`、`TURNSTILE_SITE_KEY`、`TURNSTILE_SECRET_KEY`、`RECAPTCHA_SITE_KEY`、`RECAPTCHA_SECRET_KEY`
- D1：`TG_BOT_DB` → 数据库 `tg-bot-db`
- AI：`AI`（Workers AI）

密钥只存在 Cloudflare 里，仓库里没有任何密钥。
