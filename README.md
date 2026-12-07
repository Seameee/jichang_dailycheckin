# ikuuu每日签到

这个脚本只适合这一个机场 😥😥😥😥，当时只是自己拿来用，就写了这一个机场的。我又写了一个通用的（机场只要 Powered by SSPANEL 就可以）请移步 <a href='https://github.com/bighammer-link/jichang_checkin'>此处</a>。

## 推送

支持三种渠道，可同时开启，也可以全部留空不推送：

| 渠道 | 效果 |
| --- | --- |
| **Telegram** | 富文本卡片：状态统计 + 可折叠明细，长消息自动分条 |
| Server酱 | 纯文本 |
| PushPlus | 纯文本 |

不想用某个渠道就把对应的变量留空（或填 `1`，兼容旧写法）。

### Telegram 效果

```
🛰 ikuuu 每日签到
🕗 2026-12-07 06:03 · UTC+8

✅ 成功 2 · 🟡 重复 1 · ❌ 失败 0 · 📮 账号 3

▎✅ alice@gmail.com
▎签到成功
▎🟡 bob@outlook.com
▎您似乎已经签到过了,请勿重复签到
▎✅ carol@qq.com
▎签到成功
#ikuuu
```

> 顶部时间用 `blockquote` 引用块，明细整体收在可展开引用（`<blockquote expandable>`）里，
> 折叠状态下只看统计一眼就够，点开才看每个账号。消息超过 4096 字符自动拆成多条，
> 明细不会被截断；万一 HTML 解析失败会自动降级为纯文本重发一次。

Telegram 参数获取：

1. 找 [@BotFather](https://t.me/BotFather) 发 `/newbot`，拿到 `123456789:AA...` 形式的 **Bot Token**。
2. 把 bot 拉进群/频道，或直接私聊它点一下 Start。
3. 拿 **Chat ID**：私聊可直接用你的数字 ID；群/频道是 `-100...` 开头的负数
   （把 bot 拉进群后访问 `https://api.telegram.org/bot<TOKEN>/getUpdates` 就能看到）。
4. 群里开了「话题」时，把话题的消息链接末尾那串数字填到 `TELEGRAM_THREAD_ID`，否则留空。

### 环境变量一览

| 参数 | 内容 | 变量类型 | 必填 |
| --- | --- | --- | --- |
| `EMAIL` | 账号邮箱，多个用英文逗号分隔 | Variables | 是 |
| `PASSWD` | 账号密码，顺序与 `EMAIL` 一一对应 | Variables | 是 |
| `TELEGRAM_BOT_TOKEN` | Telegram Bot Token | Secrets | 否 |
| `TELEGRAM_CHAT_ID` | 推送目标 Chat ID（群为负数） | Secrets | 否 |
| `TELEGRAM_THREAD_ID` | 群组话题 ID，只在话题里推送时填 | Secrets | 否 |
| `TELEGRAM_SILENT` | 填 `1` 表示静音推送（不响铃），默认响铃 | Variables | 否 |
| `TELEGRAM_MASK_EMAIL` | 填 `1` 表示邮箱脱敏（`al***@gmail.com`） | Variables | 否 |
| `SCKEY` | Server酱密钥 | Secrets | 否 |
| `TOKEN` | PushPlus 密钥 | Secrets | 否 |

# 部署过程

1. 右上角 Fork 此仓库。
2. 到 `Settings` → `Secrets and variables` → `Actions`，按上表的「变量类型」新建参数：
   `EMAIL`/`PASSWD`/`TELEGRAM_SILENT`/`TELEGRAM_MASK_EMAIL` 放 **Variables**，
   Token、Chat ID、`SCKEY`、`TOKEN` 一律放 **Secrets**。
   （`EMAIL`/`PASSWD` 若想改成 Secrets，还要把 `main.yml` 里的 `vars.EMAIL`、`vars.PASSWD`
   对应改成 `secrets.EMAIL`、`secrets.PASSWD`。）
3. 到 `Actions` 里手动运行一次 workflow，之后每天 06:00（UTC+8）自动运行。
4. 到 Run sign 查看签到日志，签到结果会按上面选中的渠道推送。
