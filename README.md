# ikuuu每日签到

这个脚本只适合这一个机场 😥😥😥😥，当时只是自己拿来用，就写了这一个机场的。我又写了一个通用的（机场只要 Powered by SSPANEL 就可以）请移步 <a href='https://github.com/bighammer-link/jichang_checkin'>此处</a>。

## ⚠️ 2026-12 变更：登录多了极验人机验证

站点现在的登录接口要过 Geetest v4 滑块，**用 EMAIL + PASSWD 在服务器上登录必然失败**（返回
`captcha_failed`）。请改用 **COOKIE 方式**：浏览器登录一次，把 Cookie 存进 Secret，脚本直接带
Cookie 调 `/user/checkin`，完全绕开登录和验证码。

### 怎么拿 Cookie

1. 浏览器打开面板（`https://ikuuu.top` 或 `https://ikuuu.pw`），正常登录进去。
2. F12 → Network（网络）→ 刷新一下 → 点任意一条 `ikuuu.top` 的请求 → **Request Headers**。
3. 复制整行 `Cookie:` 后面的内容，形如 `uid=1234; key=9f8a...; PHPSESSID=...`。
4. 粘贴到仓库 Secret `COOKIE`。多个账号用 **两个分号 `;;`** 分隔，顺序与 `EMAIL` 一致：

```
uid=1111; key=aaa...;; uid=2222; key=bbb...
```

Cookie 过期（一般几周到几个月）后签到会失败，通知里会直接写 `COOKIE 已失效，请重新复制`，
重新抓一次覆盖 Secret 即可。

## 推送

支持三种渠道，可同时开启，也可以全部留空不推送：

| 渠道 | 效果 |
| --- | --- |
| **Telegram** | 富文本卡片：状态统计 + 可折叠明细，长消息自动分条 |
| Server酱 | 纯文本 |
| PushPlus | 纯文本 |

不想用某个渠道就把对应的变量留空（或填 `1`，兼容旧写法）。

### Telegram 效果

用的是 Bot API 10.3 新增的 [Rich Messages](https://core.telegram.org/bots/api#rich-messages)
（`sendRichMessage`），支持标题、列表、可折叠块，比普通 `sendMessage` 的 HTML 子集强得多：

```
# ikuuu 每日签到

**成功 2** ｜ **重复 1** ｜ **失败 ==1==** ｜ 账号 **4**
2026-12-07 20:40 · UTC+8

<details open><summary>签到明细</summary>

- **alice@gmail.com**　成功 · 你获得了 42 MB流量
- **bob@outlook.com**　成功 · 你获得了 38 MB流量
- **cathy@qq.com**　重复 · 您似乎已经签到过了...
- **dave@163.com**　失败 · COOKIE 已失效，请重新复制

</details>
```

> 渲染出来是：一级标题 + 一行统计（**有失败的次数会高亮**）+ 可折叠的明细卡片，
> 全篇只用文字和排版，不带 emoji。
> 明细超过 32768 字符或 240 条会自动拆成多条消息，不做截断。
> 若 Bot API 版本不支持 `sendRichMessage`，会自动回退到 `sendMessage` + HTML
> （标题 + 引用块时间 + `<blockquote expandable>` 明细），再失败回退纯文本。

Telegram 参数获取：

1. 找 [@BotFather](https://t.me/BotFather) 发 `/newbot`，拿到 `123456789:AA...` 形式的 **Bot Token**。
2. 把 bot 拉进群/频道，或直接私聊它点一下 Start。
3. 拿 **Chat ID**：私聊可直接用你的数字 ID；群/频道是 `-100...` 开头的负数
   （把 bot 拉进群后访问 `https://api.telegram.org/bot<TOKEN>/getUpdates` 就能看到）。
4. 群里开了「话题」时，把话题的消息链接末尾那串数字填到 `TELEGRAM_THREAD_ID`，否则留空。

## 域名

站点域名会不定期更换。脚本内置 `ikuuu.top, ikuuu.pw, ikuuu.one` 依次探测，自动跳过域名分发页
（那些「iKuuuVPN最新域名」页面），日志里会打印实际使用的域名。

想手动指定就设 `SITE_DOMAIN`（可写多个用逗号分隔，按顺序尝试）。

## 环境变量一览

| 参数 | 内容 | 变量类型 | 必填 |
| --- | --- | --- | --- |
| `COOKIE` | 浏览器 Cookie 整串，多账号用 `;;` 分隔 | Secrets | 推荐 |
| `EMAIL` | 账号邮箱，多个用英文逗号分隔 | Secrets | 可选 |
| `PASSWD` | 账号密码，顺序与 `EMAIL` 一一对应 | Secrets | 可选 |
| `SITE_DOMAIN` | 覆盖默认域名，如 `ikuuu.top,ikuuu.pw` | Variables | 否 |
| `TELEGRAM_BOT_TOKEN` | Telegram Bot Token | Secrets | 否 |
| `TELEGRAM_CHAT_ID` | 推送目标 Chat ID（群为负数） | Secrets | 否 |
| `TELEGRAM_THREAD_ID` | 群组话题 ID，只在话题里推送时填 | Secrets | 否 |
| `TELEGRAM_SILENT` | 填 `1` 表示静音推送（不响铃），默认响铃 | Variables / Secrets | 否 |
| `TELEGRAM_MASK_EMAIL` | 填 `1` 表示邮箱脱敏（`al***@gmail.com`） | Variables / Secrets | 否 |
| `SCKEY` | Server酱密钥 | Secrets | 否 |
| `TOKEN` | PushPlus 密钥 | Secrets | 否 |

> `COOKIE` 与 `EMAIL`/`PASSWD` 可混用：某一账号有 Cookie 就走 Cookie，没有才尝试账号密码。

# 部署过程

1. 右上角 Fork 此仓库。
2. 到 `Settings` → `Secrets and variables` → `Actions` 新建参数。全部放 **Secrets** 即可：
   workflow 里每个变量都写成 `secrets.X || vars.X`，放 Secrets 或 Variables 都能读到（Secrets 优先）。
3. 至少配一个 `COOKIE`（见上文获取方法），Telegram 渠道再加 `TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID`。
4. 到 `Actions` 里手动运行一次 workflow，之后每天 06:00（UTC+8）自动运行。
5. 到 Run sign 查看签到日志，签到结果会按上面选中的渠道推送。
