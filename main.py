#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ikuuu 每日签到（支持 Telegram 富文本 / Server酱 / PushPlus 通知）"""

import html
import json
import os
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import requests

# ── 配置：账号（多个用英文逗号分隔，EMAIL 与 PASSWD 一一对应） ──
emails = [x.strip() for x in os.environ.get('EMAIL', '').split(',') if x.strip()]
passwords = [x.strip() for x in os.environ.get('PASSWD', '').split(',') if x.strip()]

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

# 会不定时更新域名，记得 Sync fork
login_url = 'https://ikuuu.one/auth/login'
check_url = 'https://ikuuu.one/user/checkin'
info_url = 'https://ikuuu.one/user/profile'

header = {
    'origin': 'https://ikuuu.one',
    'user-agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/109.0.0.0 Safari/537.36',
}

TZ = timezone(timedelta(hours=8))          # 面板时间统一按 UTC+8 展示
SITE_NAME = 'ikuuu'


# ══════════════════════════ 结果整理 ══════════════════════════
def mask(email):
    """a***@gmail.com 脱敏（仅 Telegram 渠道，可用 TELEGRAM_MASK_EMAIL 开启）"""
    if not TG_MASK_EMAIL or '@' not in email:
        return email
    name, domain = email.split('@', 1)
    keep = name[:2] if len(name) > 2 else name[:1]
    return '%s***@%s' % (keep, domain)


def classify(msg):
    """把面板返回的文案归成三态：success / duplicate / fail"""
    m = msg or ''
    if ('已经' in m and '签到' in m) or '重复' in m:
        return 'duplicate'
    if '成功' in m and '失败' not in m:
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


# ══════════════════════════ Telegram 富文本 ══════════════════════════
TG_LIMIT = 3800          # Telegram 单条上限 4096，留出富文本标签余量
OPEN_TAG = '<blockquote expandable>'
CLOSE_TAG = '</blockquote>'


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
    """拼 Telegram HTML 消息；账号多时自动分条，保证明细完整不截断"""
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
    """发送到 Telegram；HTML 解析失败时自动降级为纯文本重发一次"""
    if not TG_ON:
        print('未配置 Telegram 通知，跳过')
        return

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
        body = dict(payload, text=text)
        ok = _tg_post(api, body, label='HTML')
        if not ok:
            body = dict(payload, text=plain_report(results))
            body.pop('parse_mode', None)
            _tg_post(api, body, label='纯文本')
            break
        time.sleep(0.6)          # 多条之间轻微间隔，避开 30 msg/s 限速


def _tg_post(api, body, label='HTML'):
    try:
        resp = requests.post(api, json=body, timeout=20)
        data = resp.json()
    except Exception as exc:                      # noqa: BLE001 网络/解析异常都走这里
        print('[Telegram] %s 发送异常：%s' % (label, exc))
        return False
    if data.get('ok'):
        print('[Telegram] %s 推送成功' % label)
        return True
    print('[Telegram] %s 推送失败：%s' % (label, data.get('description', data)))
    return False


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
def checkin_one(email, passwd):
    """登录 + 签到，返回结果字典（任何异常都收敛成 fail，不影响其他账号）"""
    session = requests.session()
    try:
        print('[%s] 进行登录...' % email)
        resp = json.loads(session.post(url=login_url, headers=header,
                                       data={'email': email, 'passwd': passwd}).text)
        print(resp.get('msg', resp))
        if resp.get('ret') not in (1, '1', None) and '成功' not in str(resp.get('msg', '')):
            return {'email': email, 'status': 'fail', 'detail': str(resp.get('msg', '登录失败'))}

        result = json.loads(session.post(url=check_url, headers=header).text)
        detail = str(result.get('msg', result))
        print(detail)
        return {'email': email, 'status': classify(detail), 'detail': detail}
    except Exception as exc:                      # noqa: BLE001
        print('[%s] 签到异常：%s' % (email, exc))
        return {'email': email, 'status': 'fail', 'detail': '签到失败：%s' % exc}


def channel_state():
    return '通知渠道：Telegram=%s｜Server酱=%s｜PushPlus=%s' % (
        '开' if TG_ON else '关',
        '开' if SCKEY_ON else '关',
        '开' if TOKEN_ON else '关',
    )


def main():
    print(channel_state())
    if not emails or not passwords:
        print('未配置 EMAIL / PASSWD，退出。')
        print('请到仓库 Settings → Secrets and variables → Actions 添加 EMAIL 与 PASSWD'
              '（两个都填会按逗号拆分，顺序一一对应）。')
        return
    if len(emails) != len(passwords):
        print('警告：EMAIL(%d) 与 PASSWD(%d) 数量不一致，按较短的一方执行'
              % (len(emails), len(passwords)))

    results = [checkin_one(e, p) for e, p in zip(emails, passwords)]

    counts = summarize(results)
    print('\n汇总：成功 %d / 重复 %d / 失败 %d' % (counts['success'], counts['duplicate'], counts['fail']))

    push_telegram(results)
    push_legacy(plain_report(results))


if __name__ == '__main__':
    main()
