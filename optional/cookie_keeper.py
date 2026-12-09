#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 整理者：like-tbmost（适配 dailycheckin-lite 独立目录部署）
"""
青龙 Cookie 守护任务
- 检测 B站 / 飞牛Nas论坛 cookie 是否仍然有效
- B站 cookie 剩余有效期不足阈值时提前预警
- 异常时通过 Server酱（config.json 中的 SCKEY）推送提醒
- 支持 apply-bili 子命令写入新的 B站 cookie（自动备份、保留其它字段）

用法:
  python3 cookie_keeper.py            # 常规检测
  python3 cookie_keeper.py --always   # 无论是否异常都推送
  python3 cookie_keeper.py apply-bili "<cookie字符串>"
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

SCRIPT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.getenv("DAILYCHECKIN_CONFIG", os.path.join(SCRIPT_DIR, "config.json"))
STATE = os.getenv("COOKIE_KEEPER_STATE", os.path.join(SCRIPT_DIR, "cookie_keeper_state.json"))
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36")
WARN_DAYS = 30


def load_cfg(path=CONFIG):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_cfg(cfg, path=CONFIG):
    try:
        with open(path, encoding="utf-8") as f:
            backup = f.read()
        bak_path = "%s.bak.%s" % (path, time.strftime("%Y%m%d-%H%M%S"))
        with open(bak_path, "w", encoding="utf-8") as f:
            f.write(backup)
        print("[cfg] 已备份到 %s" % bak_path)
    except Exception as e:
        print("[cfg] 备份失败: %s" % e)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)
    print("[cfg] 已写入 %s" % path)


def http(url, cookie=None, headers=None, timeout=25):
    req = urllib.request.Request(url)
    req.add_header("User-Agent", UA)
    if cookie:
        req.add_header("Cookie", cookie)
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "ignore")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "ignore")
    except Exception as e:
        return -1, str(e)


def check_bili(cookie):
    info = {"name": "Bilibili", "ok": False, "detail": "", "exp": None, "days_left": None}
    st, body = http("https://api.bilibili.com/x/web-interface/nav", cookie,
                    {"Referer": "https://www.bilibili.com/"})
    if st != 200:
        info["detail"] = "网络异常 HTTP %s" % st
        return info
    try:
        j = json.loads(body)
        d = j.get("data") or {}
        info["ok"] = j.get("code") == 0 and bool(d.get("isLogin"))
        info["uname"] = d.get("uname") or ""
        info["detail"] = "code=%s isLogin=%s%s" % (
            j.get("code"), d.get("isLogin"),
            (" uname=" + info["uname"]) if info["uname"] else "")
    except Exception:
        info["detail"] = "响应解析失败: %s" % body[:120]

    m = re.search(r"SESSDATA=([^;]+)", cookie or "")
    if m:
        parts = urllib.parse.unquote(m.group(1)).split(",")
        if len(parts) > 1 and parts[1].isdigit():
            info["exp"] = int(parts[1])
            info["days_left"] = round((info["exp"] - time.time()) / 86400.0, 1)
    return info


def check_fnnas(cookie):
    info = {"name": "飞牛Nas论坛", "ok": False, "detail": ""}
    st, body = http("https://club.fnnas.com/plugin.php?id=zqlj_sign", cookie,
                    {"Referer": "https://club.fnnas.com/portal.php"})
    if st != 200:
        info["detail"] = "网络异常 HTTP %s" % st
        return info
    info["ok"] = "我的打卡动态" in body
    info["detail"] = "HTTP 200, 页面含个人打卡区块=%s" % info["ok"]
    return info


def ensure_bili_patch():
    """为 dailycheckin 的 B站模块打防御补丁：
    B站分区视频接口已废弃(返回 -404 且 data 为 null)，原代码直接把 data 当字典用会崩。
    这里把几处易崩取值改为兜底写法；幂等，可重复执行。"""
    try:
        import dailycheckin_lite.bilibili.main as m
    except Exception as e:
        print("[patch] 无法导入 dailycheckin，跳过: %s" % e)
        return False
    path = m.__file__
    if path.endswith(".pyc"):
        path = path[:-1]
    try:
        with open(path, encoding="utf-8") as f:
            src = f.read()
    except Exception as e:
        print("[patch] 读取模块失败: %s" % e)
        return False

    patches = [
        # 分区视频接口已废弃(-404)，换成仍可用的 newlist 接口
        ('url = "https://api.bilibili.com/x/web-interface/dynamic/region?ps=" + str(num) + "&rid=" + str(rid)',
         'url = "https://api.bilibili.com/x/web-interface/newlist?ps=" + str(num) + "&pn=1&rid=" + str(rid)'),
        ('for one in ret.get("data", {}).get("archives", [])',
         'for one in ((ret.get("data") or {}).get("archives") or [])'),
        ('for following in following_list.get("data", {}).get("list"):',
         'for following in ((following_list.get("data") or {}).get("list") or []):'),
        ('session.get(url=url).json().get("data").get("list")',
         '(session.get(url=url).json().get("data") or {}).get("list", [])'),
        ('aid = aid_list[0].get("aid")\n            cid = aid_list[0].get("cid")\n'
         '            title = aid_list[0].get("title")',
         '_first = aid_list[0] if aid_list else {"aid": 0, "cid": 0, "title": ""}\n'
         '            aid = _first.get("aid")\n            cid = _first.get("cid")\n'
         '            title = _first.get("title")'),
        # 没有视频时不调用观看/分享接口，避免非 JSON 响应导致解析异常
        ('report_ret = self.report_task(session=session, bili_jct=bili_jct, aid=aid, cid=cid)',
         'report_ret = self.report_task(session=session, bili_jct=bili_jct, aid=aid, cid=cid) '
         'if aid else {"code": -1}'),
        ('share_ret = self.share_task(session=session, bili_jct=bili_jct, aid=aid)',
         'share_ret = self.share_task(session=session, bili_jct=bili_jct, aid=aid) '
         'if aid else {"code": -1}'),
        # 非大会员跳过权益领取（十几条无用请求易触发风控），并对接口异常兜底
        ('welfare_list = vip_privilege_my_ret.get("data", {}).get("list", [])',
         'welfare_list = (vip_privilege_my_ret.get("data") or {}).get("list") or []\n'
         '            if vip_type != 2:\n                welfare_list = []'),
        ('        post_data = {"type": receive_type, "csrf": bili_jct}\n'
         '        ret = session.post(url=url, data=post_data).json()',
         '        post_data = {"type": receive_type, "csrf": bili_jct}\n'
         '        try:\n            ret = session.post(url=url, data=post_data).json()\n'
         '        except Exception:\n            ret = {"code": -1, "message": "权益接口非JSON响应"}'),
    ]
    applied = 0
    for old, new in patches:
        # new 已存在说明补丁已在位；避免因 new 包含 old 而反复叠加
        if old in src and new not in src:
            src = src.replace(old, new)
            applied += 1
    if applied:
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(src)
            print("[patch] 已修正 dailycheckin B站模块 %d 处: %s" % (applied, path))
        except Exception as e:
            print("[patch] 写入失败: %s" % e)
            return False
    else:
        print("[patch] B站模块已是安全版本，无需修正")

    # 上游若改了接口地址，说明补丁没匹配上，签到很可能再次报错
    if "web-interface/dynamic/region" in src:
        print("[patch] 警告：上游代码结构已变化，补丁未生效，签到可能失败")
        return False
    return True


def push(cfg, title, md):
    key = (cfg.get("SCKEY") or "").strip()
    if not key:
        print("[push] config.json 未配置 SCKEY，跳过推送")
        return False
    data = urllib.parse.urlencode({"text": title[:32], "desp": md}).encode()
    req = urllib.request.Request("https://sctapi.ftqq.com/%s.send" % key, data=data)
    req.add_header("Content-Type", "application/x-www-form-urlencoded")
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            body = r.read().decode("utf-8", "ignore")
        print("[push] Server酱响应: %s" % body[:200])
        return '"code":0' in body or '"code": 0' in body
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "ignore")
        print("[push] HTTP %s: %s" % (e.code, detail[:200]))
        return False
    except Exception as e:
        print("[push] 推送失败: %s" % e)
        return False


def do_check(always=False):
    cfg = load_cfg()
    patch_ok = ensure_bili_patch()
    issues = []
    if not patch_ok:
        issues.append("**B站签到模块补丁未能生效**（dailycheckin 可能已更新到新版本），"
                      "B站签到很可能再次报错，需要人工处理。")

    bili = check_bili(cfg.get("BILIBILI", [{}])[0].get("cookie", ""))
    print("[B站] 有效=%s | %s | 剩余=%s 天" % (bili["ok"], bili["detail"], bili["days_left"]))
    if not bili["ok"]:
        issues.append("**B站 cookie 已失效**，需要重新扫码登录（否则签到会失败）\n\n> %s" % bili["detail"])
    elif bili["days_left"] is not None and bili["days_left"] < WARN_DAYS:
        issues.append("**B站 cookie 即将过期**，剩余约 %s 天（到期时间 %s）\n\n建议尽快重新扫码登录一次。" % (
            bili["days_left"], time.strftime("%Y-%m-%d %H:%M", time.localtime(bili["exp"]))))

    fn = check_fnnas(cfg.get("FNNASCLUB", [{}])[0].get("cookie", ""))
    print("[飞牛] 有效=%s | %s" % (fn["ok"], fn["detail"]))
    if not fn["ok"]:
        issues.append("**飞牛论坛 cookie 已失效**，需要重新登录抓取（否则打卡会失败）\n\n> %s" % fn["detail"])

    now = time.strftime("%Y-%m-%d %H:%M:%S")
    summary = ("B站: %s（剩余 %s 天）\n\n飞牛论坛: %s\n\n检查时间: %s" % (
        "正常" if bili["ok"] else "失效",
        bili["days_left"] if bili["days_left"] is not None else "未知",
        "正常" if fn["ok"] else "失效", now))

    print("\n===== 检测汇总 =====")
    print(summary)
    print("===== 异常项 %d =====" % len(issues))
    for i in issues:
        print("- " + i.replace("\n", " "))

    if issues or always:
        title = "青龙签到 Cookie 告警" if issues else "青龙签到 Cookie 巡检正常"
        md = "## 需要处理\n\n" + "\n\n".join(issues) + "\n\n---\n\n" + summary if issues else summary
        push(cfg, title, md)
    else:
        print("[push] 全部正常，静默跳过推送")

    state = {
        "last_check": now,
        "bilibili": bili,
        "fnnasclub": fn,
        "issues": len(issues),
    }
    try:
        with open(STATE, "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print("[state] 写入失败: %s" % e)

    return 0 if not issues else 1


def apply_bili(new_cookie):
    cfg = load_cfg()
    cfg["BILIBILI"][0]["cookie"] = new_cookie.strip()
    save_cfg(cfg)
    info = check_bili(new_cookie)
    print("[verify] 有效=%s | %s" % (info["ok"], info["detail"]))
    return 0 if info["ok"] else 1


if __name__ == "__main__":
    args = sys.argv[1:]
    if args and args[0] == "patch":
        sys.exit(0 if ensure_bili_patch() else 1)
    if args and args[0] == "apply-bili":
        if len(args) < 2:
            print("用法: cookie_keeper.py apply-bili \"<cookie>\"")
            sys.exit(2)
        sys.exit(apply_bili(args[1]))
    sys.exit(do_check(always="--always" in args))
