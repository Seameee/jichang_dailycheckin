#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ikuuu 每日签到（支持 Telegram 富文本 / Server酱 / PushPlus 通知）

登录方式二选一：
  1) COOKIE：浏览器登录后复制整串 Cookie，最稳（站点登录有人机验证时必须用它）
  2) EMAIL + PASSWD：站点未开人机验证时可用
"""

import html
import os
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import requests

# ── 配置：账号 ──
# EMAIL / PASSWD：多个用英文逗号分隔，顺序一一对应
# COOKIE：多个用双分号 ;; 分隔（cookie 自身含逗号，故不用逗号切）
emails = [x.strip() for x in os.environ.get('EMAIL', '').split(',') if x.strip()]
passwords = [x.strip() for x in os.environ.get('PASSWD', '').split(',') if x.strip()]
cookies = [x.strip() for x in (os.environ.get('COOKIE') or '').split(';;') if x.strip()]

# ── 配置：站点域名（会不定时更换，按顺序探测；可用 SITE_DOMAIN 覆盖） ──
DOMAIN_CANDIDATES = [x.strip() for x in (
    os.environ.get('SITE_DOMAIN') or 'ikuuu.top,ikuuu.pw,ikuuu.one'
).split(',') if x.strip()]

# ── 配置：通知渠道（不想用的渠道留空即可；填 1 也算关闭，兼容旧用法） ──
SCKEY = (os.environ.get('SCKEY') or '').strip()
TOKEN = (os.environ.get('TOKEN') or '').strip()

TG_TOKEN = (os.environ.get('TELEGRAM_BOT_TOKEN') or '').strip()
TG_CHAT_ID = (os.environ.get('TELEGRAM_CHAT_ID') or '').strip()
TG_THREAD_ID = (os.environ.get('TELEGRAM_THREAD_ID') or '').strip()   # 群组话题 ID，可选
TG_SILENT = (os.environ.get('TELEGRAM_SILENT') or '').strip().lower() in ('1', 'true', 'yes', 'on')
TG_MASK_EMAIL = (os.environ.get('TELEGRAM_MASK_EMAIL') or '').strip().lower() in ('1', 'true', 'yes', 'on')

SCKEY_ON = bool(SCKEY) and SCKEY != '1'
TOKEN_ON = bool(TOKEN) and TOKEN != '1'
TG_ON = bool(TG_TOKEN) and bool(TG_CHAT_ID) and TG_TOKEN != '1'

SITE_NAME = 'ikuuu'
TZ = timezone(timedelta(hours=8))          # 统一按 UTC+8 展示时间

UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')
BASE_HEADERS = {'user-agent': UA, 'accept-language': 'zh-CN,zh;q=0.9'}


# ══════════════════════════ 站点与登录 ══════════════════════════
def resolve_base():
    """探测可用面板域名：域名分发页会带「最新域名」字样，直接跳过"""
    for raw in DOMAIN_CANDIDATES:
        url = raw if raw.startswith('http') else 'https://' + raw
        url = url.rstrip('/')
        try:
            resp = requests.get(url + '/auth/login', headers=BASE_HEADERS, timeout=12)
        except Exception as exc:                   # noqa: BLE001
            print('[域名] %s 不可达：%s' % (url, exc))
            continue
        if resp.status_code == 200 and '最新域名' not in resp.text:
            print('[域名] 使用 %s' % url)
            return url
        print('[域名] %s 是域名分发页或不可用，跳过' % url)
    return None


def normalize_cookie(raw):
    c = raw.strip()
    if c.lower().startswith('cookie:'):
        c = c[7:].strip()
    return c


def checkin_by_cookie(base, cookie, label):
    """用整串 Cookie 直接签到（绕过登录与人机验证）"""
    session = requests.session()
    session.headers.update(BASE_HEADERS)
    session.headers.update({
        'cookie': normalize_cookie(cookie),
        'origin': base,
        'referer': base + '/user',
        'x-requested-with': 'XMLHttpRequest',
    })
    try:
        resp = session.post(base + '/user/checkin', timeout=20, allow_redirects=False)
    except Exception as exc:                       # noqa: BLE001
        return {'email': label, 'status': 'fail', 'detail': '签到请求异常：%s' % exc}

    if resp.status_code in (301, 302, 303, 307, 308):
        return {'email': label, 'status': 'fail',
                'detail': 'COOKIE 已失效，请重新复制（跳到 %s）' % (resp.headers.get('location') or '登录页')}
    try:
        data = resp.json()
    except Exception:                              # noqa: BLE001
        return {'email': label, 'status': 'fail',
                'detail': '签到响应异常：HTTP %d' % resp.status_code}

    detail = str(data.get('msg', data))
    print('[%s] %s' % (label, detail))
    return {'email': label, 'status': classify(detail), 'detail': detail}


def checkin_by_password(base, email, passwd):
    """账号密码登录（站点开启极验人机验证时会失败，请改用 COOKIE）"""
    session = requests.session()
    host = base.split('://', 1)[-1]
    payload = {
        'host': host,
        'phase': 'password',
        'email': email,
        'passwd': passwd,
        'remember_me': 'on',
        'pageLoadedAt': str(int(time.time() * 1000)),
    }
    headers = dict(BASE_HEADERS, origin=base, referer=base + '/auth/login',
                   **{'content-type': 'application/x-www-form-urlencoded'})
    try:
        print('[%s] 进行登录...' % email)
        resp = session.post(base + '/auth/login', headers=headers, data=payload,
                            timeout=20, allow_redirects=False)
        try:
            data = resp.json()
        except Exception:                          # noqa: BLE001
            return {'email': email, 'status': 'fail',
                    'detail': '登录响应异常：HTTP %d（域名可能已更换）' % resp.status_code}

        result = str(data.get('result') or '')
        msg = str(data.get('msg') or result or '登录失败')
        print('[%s] %s' % (email, msg))
        if result == 'captcha_failed' or data.get('phase') == 'captcha':
            return {'email': email, 'status': 'fail',
                    'detail': '登录需要人机验证（极验），请改用 COOKIE 方式（见 README）'}
        if not (data.get('ret') in (1, '1') or result in ('ok', 'success') or result == ''):
            return {'email': email, 'status': 'fail', 'detail': msg}

        check = session.post(base + '/user/checkin', headers=headers, data={'host': host},
                             timeout=20, allow_redirects=False)
        try:
            cdata = check.json()
        except Exception:                          # noqa: BLE001
            return {'email': email, 'status': 'fail',
                    'detail': '签到响应异常：HTTP %d' % check.status_code}
        detail = str(cdata.get('msg', cdata))
        print('[%s] %s' % (email, detail))
        return {'email': email, 'status': classify(detail), 'detail': detail}
    except Exception as exc:                       # noqa: BLE001
        print('[%s] 登录/签到异常：%s' % (email, exc))
        return {'email': email, 'status': 'fail', 'detail': '签到失败：%s' % exc}


# ══════════════════════════ 结果整理 ══════════════════════════
def mask(email):
    """a***@gmail.com 脱敏（仅 Telegram 渠道，可用 TELEGRAM_MASK_EMAIL 开启）"""
    if not TG_MASK_EMAIL or '@' not in email:
        return email
    name, domain = email.split('@', 1)
    keep = name[:2] if len(name) > 2 else name[:1]
    return '%s***@%s' % (keep, domain)


def classify(msg):
    """把面板返回的文案归成三态：success / duplicate / fail

    面板的成功文案有两种：早期「签到成功」，现在「你获得了 42 MB流量」。
    """
    m = msg or ''
    if ('已经' in m and '签到' in m) or '重复' in m or '已签到' in m:
        return 'duplicate'
    if any(k in m for k in ('失败', '错误', '无效', '异常', '未登录')):
        return 'fail'
    if any(k in m for k in ('成功', '获得', '领取', '签到完成')):
        return 'success'
    return 'fail'


ICON = {'success': '✅', 'duplicate': '🟡', 'fail': '❌'}
LABEL = {'success': '成功', 'duplicate': '重复', 'fail': '失败'}


def summarize(results):
    counts = {'success': 0, 'duplicate': 0, 'fail': 0}
    for r in results:
        counts[r['status']] += 1
    return counts


def plain_report(results):
    """纯文本版：给 Server酱 / PushPlus，也给 Telegram 解析失败时兜底"""
    counts = summarize(results)
    lines = ['%s 签到结果：成功 %d，重复 %d，失败 %d' % (
        SITE_NAME, counts['success'], counts['duplicate'], counts['fail'])]
    for r in results:
        lines.append('- %s：%s（%s）' % (r['email'], r['status'], r['detail']))
    return '\n'.join(lines)


# ══════════════════════════ Telegram 富文本（Bot API 10.3+） ══════════════════════════
# sendRichMessage 支持标题 / 列表 / 表格 / 可折叠 details 块，比 sendMessage 的 HTML 子集强；
# 若 Bot API 版本不支持，自动回退到 sendMessage + HTML + 纯文本。
RICH_LIMIT = 30000        # Rich Message 上限 32768 字符，留余量
RICH_ITEMS = 240          # 每条最多放多少条明细（块数上限 500）
TG_LIMIT = 3800           # 回退路径单条上限（sendMessage 上限 4096）
OPEN_TAG = '<blockquote expandable>'
CLOSE_TAG = '</blockquote>'
MD_ESCAPE = set('\\*_~`|#[]<>=')


def md_escape(text):
    """行内安全：转义 Markdown 控制字符，换行压成空格"""
    return ''.join('\\' + c if c in MD_ESCAPE else (' ' if c in '\r\n' else c)
                   for c in text)


def rich_stat_line(counts):
    fail = '==%d==' % counts['fail'] if counts['fail'] else '0'   # 有失败就高亮
    return '**✅ 成功 %d** ｜ **🟡 重复 %d** ｜ **❌ 失败 %s**' % (
        counts['success'], counts['duplicate'], fail)


def rich_item(r):
    return '- %s **%s**　%s' % (
        ICON[r['status']],
        md_escape(mask(r['email'])),
        md_escape(r['detail'] or LABEL[r['status']]),
    )


def rich_head(results):
    counts = summarize(results)
    now = datetime.now(TZ).strftime('%Y-%m-%d %H:%M')
    return '\n'.join([
        '# 🛰 %s 每日签到' % md_escape(SITE_NAME),
        '',
        rich_stat_line(counts) + ' ｜ 📮 **%d** 个账号' % len(results),
        '🕗 %s · UTC+8' % now,
        '',
        '<details open><summary>📋 签到明细</summary>',
        '',
    ])


def rich_messages(results):
    """Rich Markdown 正文；账号多时自动分条，保证明细完整不截断"""
    head = rich_head(results)
    tail = '\n\n</details>'
    items = [rich_item(r) for r in results]

    groups, cur, size = [], [], 0
    for it in items:
        if cur and (size + len(it) > RICH_LIMIT or len(cur) >= RICH_ITEMS):
            groups.append(cur)
            cur, size = [], 0
        cur.append(it)
        size += len(it) + 1
    groups.append(cur)

    return [head + '\n' + '\n'.join(g) + tail for g in groups]


# ── 回退路径：sendMessage + HTML 子集 ──
def tg_header(counts, total):
    now = datetime.now(TZ).strftime('%Y-%m-%d %H:%M')
    return (
        '🛰 <b>{site} 每日签到</b>\n'
        '<blockquote>🕗 {now} · UTC+8</blockquote>\n'
        '\n'
        '✅ 成功 <b>{ok}</b> · 🟡 重复 <b>{dup}</b> · ❌ 失败 <b>{fail}</b> · 📮 账号 <b>{total}</b>\n'
        '\n'
    ).format(site=html.escape(SITE_NAME), now=now,
             ok=counts['success'], dup=counts['duplicate'],
             fail=counts['fail'], total=total)


def tg_item(r):
    """每个账号一个明细块：状态图标 + 邮箱 + 等宽字体的原始返回文案"""
    return '{icon} <b>{mail}</b>\n<code>{msg}</code>'.format(
        icon=ICON[r['status']],
        mail=html.escape(mask(r['email'])),
        msg=html.escape(r['detail'] or LABEL[r['status']]),
    )


def tg_messages(results):
    """拼 HTML 消息；账号多时自动分条，保证明细完整不截断"""
    counts = summarize(results)
    head = tg_header(counts, len(results))
    foot = '\n<i>#%s</i>' % SITE_NAME.lower()
    blocks = [tg_item(r) for r in results]
    overhead = len(head) + len(OPEN_TAG) + len(CLOSE_TAG) + len(foot)

    groups, cur, size = [], [], 0
    for b in blocks:
        if cur and size + len(b) + overhead > TG_LIMIT:
            groups.append(cur)
            cur, size = [], 0
        cur.append(b)
        size += len(b) + 2
    groups.append(cur)

    return [head + OPEN_TAG + '\n\n'.join(g) + CLOSE_TAG + foot for g in groups]


def push_telegram(results):
    """优先 Rich Message（Bot API 10.3+），不可用时回退 HTML"""
    if not TG_ON:
        print('未配置 Telegram 通知，跳过')
        return
    if _push_rich(results):
        return
    print('[Telegram] 富文本不可用，回退 sendMessage HTML')
    _push_html(results)


def _push_rich(results):
    api = 'https://api.telegram.org/bot%s/sendRichMessage' % TG_TOKEN
    payload = {'chat_id': TG_CHAT_ID, 'disable_notification': TG_SILENT}
    if TG_THREAD_ID.isdigit():
        payload['message_thread_id'] = int(TG_THREAD_ID)

    for idx, md in enumerate(rich_messages(results)):
        body = dict(payload, rich_message={'markdown': md, 'skip_entity_detection': True})
        ok, _desc = _tg_post(api, body, label='Rich Message')
        if not ok:
            return idx > 0     # 首条就失败才回退，避免同一份结果发两遍
        time.sleep(0.6)        # 多条之间轻微间隔，避开限速
    return True


def _push_html(results):
    api = 'https://api.telegram.org/bot%s/sendMessage' % TG_TOKEN
    payload = {
        'chat_id': TG_CHAT_ID,
        'parse_mode': 'HTML',
        'disable_web_page_preview': True,
        'disable_notification': TG_SILENT,
    }
    if TG_THREAD_ID.isdigit():
        payload['message_thread_id'] = int(TG_THREAD_ID)

    for text in tg_messages(results):
        ok, _desc = _tg_post(api, dict(payload, text=text), label='HTML')
        if not ok:
            plain = dict(payload, text=plain_report(results))
            plain.pop('parse_mode', None)
            _tg_post(api, plain, label='纯文本')
            break
        time.sleep(0.6)


def _tg_post(api, body, label='HTML'):
    """返回 (ok, description)"""
    try:
        resp = requests.post(api, json=body, timeout=20)
        data = resp.json()
    except Exception as exc:                      # noqa: BLE001 网络/解析异常都走这里
        print('[Telegram] %s 发送异常：%s' % (label, exc))
        return False, str(exc)
    if data.get('ok'):
        print('[Telegram] %s 推送成功' % label)
        return True, ''
    desc = str(data.get('description', data))
    print('[Telegram] %s 推送失败：%s' % (label, desc))
    return False, desc


# ══════════════════════════ 旧渠道（纯文本） ══════════════════════════
def push_legacy(content):
    if SCKEY_ON:
        url = 'https://sctapi.ftqq.com/{}.send?title={}&desp={}'.format(
            SCKEY, quote('%s签到' % SITE_NAME), quote(content))
        try:
            requests.post(url, timeout=20)
            print('Server酱推送完成')
        except Exception as exc:                  # noqa: BLE001
            print('Server酱推送异常：%s' % exc)
    elif TOKEN_ON:
        headers = {'Content-Type': 'application/json'}
        payload = {'token': TOKEN, 'title': '%s签到' % SITE_NAME,
                   'content': content, 'template': 'json'}
        try:
            resp = requests.post('https://www.pushplus.plus/send', json=payload,
                                 headers=headers, timeout=20).json()
            print('push+推送成功' if resp.get('code') == 200 else 'push+推送失败')
        except Exception as exc:                  # noqa: BLE001
            print('push+推送异常：%s' % exc)
    else:
        print('未使用 Server酱 / PushPlus 推送')


# ══════════════════════════ 主流程 ══════════════════════════
def channel_state():
    return '通知渠道：Telegram=%s｜Server酱=%s｜PushPlus=%s' % (
        '开' if TG_ON else '关',
        '开' if SCKEY_ON else '关',
        '开' if TOKEN_ON else '关',
    )


def build_tasks():
    """账号列表：有 COOKIE 的走 cookie，没有的走账号密码"""
    labels = list(emails)
    if not labels and cookies:
        labels = ['账号%d' % (i + 1) for i in range(len(cookies))]
    tasks = []
    for i, label in enumerate(labels):
        cookie = cookies[i] if i < len(cookies) else ''
        passwd = passwords[i] if i < len(passwords) else ''
        tasks.append((label, cookie, passwd))
    return tasks


def main():
    print(channel_state())
    tasks = build_tasks()
    if not tasks:
        print('未配置账号，退出。')
        print('请到仓库 Settings → Secrets and variables → Actions 添加 COOKIE'
              '（推荐）或 EMAIL + PASSWD。')
        return

    base = resolve_base()
    if not base:
        results = [{'email': label, 'status': 'fail',
                    'detail': '域名全部不可用：%s' % ', '.join(DOMAIN_CANDIDATES)}
                   for label, _, _ in tasks]
    else:
        results = []
        for label, cookie, passwd in tasks:
            if cookie:
                results.append(checkin_by_cookie(base, cookie, label))
            elif passwd:
                results.append(checkin_by_password(base, label, passwd))
            else:
                results.append({'email': label, 'status': 'fail',
                                'detail': '缺少 COOKIE 或 PASSWD'})

    report = plain_report(results)
    counts = summarize(results)
    print('\n汇总：成功 %d / 重复 %d / 失败 %d'
          % (counts['success'], counts['duplicate'], counts['fail']))
    for r in results:
        print('  %s %s：%s' % (ICON[r['status']], r['email'], r['detail']))

    push_telegram(results)
    push_legacy(report)


if __name__ == '__main__':
    main()
