# dailycheckin-lite · 青龙面板精简版

> 只保留 **BILIBILI（哔哩哔哩）／ALIYUN（阿里云盘）／FNNASCLUB（飞牛 NAS 论坛）／YOUDAO（有道云笔记）** 四个签到模块。
> 由 **[@like-tbmost](https://github.com/like-tbmost)** 从 `dailycheckin` 整理，专注青龙面板部署与分享。

---

## ⚠️ 安全说明

- `config.json` 里是你的 **Cookie（等同于账号登录态）**，仓库已通过 `.gitignore` 屏蔽，**绝对不要提交或公开**。
- 本仓库只提供占位示例 `config.example.json`，里面不含任何真实账号信息。
- Cookie 泄露导致的账号异常，责任自负。

---

## 一、为什么做这个精简版

原版 `dailycheckin` 支持几十个站点，一次运行会全部请求。实际使用中常见的问题是：部分站点接口变更或需要额外配置，每天在日志里刷一堆失败，既干扰排查也拉长执行时间。

本版本只保留当前**确实能稳定跑通**的四个模块：

| 模块 | 站点 | 配置项 |
| --- | --- | --- |
| `BILIBILI` | 哔哩哔哩（漫画/直播签到、投币、观看/分享任务等） | `cookie`、`coin_num`、`coin_type`、`silver2coin` |
| `ALIYUN` | 阿里云盘签到领容量 | `refresh_token` |
| `FNNASCLUB` | 飞牛 NAS 论坛打卡 | `cookie` |
| `YOUDAO` | 有道云笔记空间奖励 | `cookie` |

代码来源于 `pip install dailycheckin` 安装到青龙容器内的包，已把 B 站模块的历史修复（新接口 `newlist`、空列表兜底、非大会员跳过权益领取等）**直接固化进源码**，不再依赖外部补丁脚本。

---

## 二、青龙面板部署

### 1. 导入脚本

青龙面板 → **脚本管理 → 新建仓库**，填入本仓库地址；或在脚本目录新建文件夹并上传全部文件。

假设导入后目录为 `/ql/data/scripts/dailycheckin-lite-qinglong/`：

```
/ql/data/scripts/dailycheckin-lite-qinglong/
├── dailycheckin.sh          # 定时任务执行入口
├── config.example.json      # 配置示例（只读参考）
├── requirements.txt
├── dailycheckin_lite/       # 四个签到模块的源码
│   ├── main.py
│   ├── configs.py
│   ├── aliyun/main.py
│   ├── bilibili/main.py
│   ├── fnnasclub/main.py
│   ├── youdao/main.py
│   └── utils/message.py
└── optional/cookie_keeper.py  # 可选：Cookie 有效性巡检
```

脚本使用**自身所在目录**作为项目根目录，放在任意子目录都能运行。

### 2. 填配置

复制示例为真实配置：

```sh
cd /ql/data/scripts/dailycheckin-lite-qinglong
cp config.example.json config.json
```

然后编辑 `config.json`，把里面的占位值换成你自己的。获取方式：

- **B 站**：浏览器登录 bilibili.com → F12 → Network → 随便点一个 api 请求 → 复制请求头里的完整 `Cookie`（必须含 `SESSDATA` 和 `bili_jct`）。
- **阿里云盘**：填入 `refresh_token`（不是 Cookie）。安卓端抓包或抓登录接口返回里的 `refresh_token` 字段；该值长期有效，程序会自动用它换取 access_token。
- **飞牛论坛**：登录 club.fnnas.com → F12 → 复制请求头里的完整 `Cookie`。
- **有道云笔记**：浏览器登录 note.youdao.com → F12 → 复制请求头里的完整 `Cookie`（必须含 `YNOTE_PERS`）。

> 也可以直接在青龙面板的「配置文件管理」里编辑 `config.json`，效果一样。

### 3. 新建定时任务

青龙面板 → **定时任务 → 新建任务**：

- **名称**：`dailycheckin-lite`
- **命令**：
  ```sh
  sh /ql/data/scripts/dailycheckin-lite-qinglong/dailycheckin.sh
  ```
- **定时规则**：例如 `46 8 * * *`（每天 08:46），按你希望的时间设置

先点一次「运行」手动测试，日志里应看到：

```
当前版本: 1.1.0
使用配置文件路径: ...
「Bilibili」账号数 : 1
「阿里云盘」账号数 : 1
「飞牛Nas论坛」账号数 : 1
「有道云笔记」账号数 : 1
...
```

如果显示账号数为 0，说明 `config.json` 里的 Cookie 还是 `xxxxxx` 占位符，或配置文件放错了位置。

### 4. 多账号

每个模块都是数组，**一个对象就是一个账号**，继续往数组里追加即可：

```json
{
  "BILIBILI": [
    {"coin_num": 0, "coin_type": 1, "cookie": "第一个B站账号的完整Cookie", "silver2coin": false},
    {"coin_num": 0, "coin_type": 1, "cookie": "第二个B站账号的完整Cookie", "silver2coin": false}
  ],
  "ALIYUN": [
    {"refresh_token": "第一个阿里云盘账号的refresh_token"},
    {"refresh_token": "第二个阿里云盘账号的refresh_token"}
  ],
  "FNNASCLUB": [
    {"cookie": "第一个飞牛账号Cookie"},
    {"cookie": "第二个飞牛账号Cookie"}
  ],
  "YOUDAO": [
    {"cookie": "第一个有道账号Cookie"},
    {"cookie": "第二个有道账号Cookie"}
  ]
}
```

账号按数组顺序**依次执行**，不会并发。`coin_num` 是每日投币数，`0` 表示不投币；`silver2coin` 为 `true` 时尝试瓜子换硬币（余额不足会提示，不影响整体）。

### 5. 推送通知（可选）

在 `config.json` 顶层填入任一推送凭据即可，留空则只在青龙日志里看结果：

| 渠道 | 字段 |
| --- | --- |
| Server 酱（旧版） | `SCKEY` |
| Server 酱 Turbo | `SENDKEY` |
| 企业微信机器人 / Telegram / Bark / PushPlus 等 | 见 `dailycheckin_lite/utils/message.py` 的 `push_message()`，字段名与原版一致 |

`MERGE_PUSH` 控制是否把全部账号结果合并成一条推送。

---

## 三、可选：Cookie 有效性巡检（B 站 / 飞牛）

青龙面板新建一个任务，每天在签到前跑一次，Cookie 快过期或失效时会通过 Server 酱提醒：

```sh
python3 /ql/data/scripts/dailycheckin-lite-qinglong/optional/cookie_keeper.py
```

- 默认读取同目录的 `config.json`；若配置文件在别处，设置环境变量 `DAILYCHECKIN_CONFIG` 指向它。
- 手动更新 B 站 Cookie：
  ```sh
  python3 /ql/data/scripts/dailycheckin-lite-qinglong/optional/cookie_keeper.py apply-bili "<新的完整Cookie>"
  ```
  会自动备份 `config.json` 再写入。
- 本精简版源码已内置 B 站模块修复，巡检脚本不需要再给 pip 包打补丁。

---

## 四、可选：脚本自动更新（青龙定时任务）

原版青龙有一个名为 **`Dailycheckin（脚本更新）`** 的定时任务，每天 0 点执行 `pip3 install dailycheckin --upgrade` 来升级 pip 安装的包。**精简版不要照搬这条命令**——精简版的源码已经放在本仓库里、不依赖 pip 安装的 `dailycheckin` 包，pip 升级对它是无效的。精简版的更新方式是拉取本仓库的最新代码，两种方式任选其一：

### 方式 A：青龙「脚本管理 → 新建仓库」自带更新（推荐）

如果你是按第二章第 1 步用「新建仓库」导入本仓库的，青龙在仓库列表里自带「更新」按钮，也可设置定时拉取，无需再单独建任务。

### 方式 B：新建定时更新任务

如果你是手动上传或 `git clone` 部署的，可以新建一个定时任务，每天自动拉取最新代码：

- **名称**：`Dailycheckin-Lite（脚本更新）`
- **命令**：
  ```sh
  cd /ql/data/scripts/dailycheckin-lite-qinglong && git pull origin master
  ```
- **定时规则**：`0 0 * * *`（每天 0 点，与原版任务一致）

> 更新只会覆盖仓库内的源码文件；`config.json` 已在 `.gitignore` 中，不会被覆盖，你的 Cookie 配置保持原样。若本地手动改过源码导致 `git pull` 冲突，先看青龙日志再手动处理。

---

## 五、本地运行

环境：**Python 3.8+**

```bash
git clone https://github.com/like-tbmost/dailycheckin-lite-qinglong.git
cd dailycheckin-lite-qinglong
python3 -m pip install -r requirements.txt
cp config.example.json config.json   # 然后填入自己的 Cookie
sh dailycheckin.sh
```

---

## 📄 版权归属说明

- 本项目的签到模块源代码基于开源项目 **[Sitoi/dailycheckin](https://github.com/Sitoi/dailycheckin)**，原作者 **Sitoi**，采用 **MIT License** 开源，版权归原作者所有。
- 本仓库由 **[@like-tbmost](https://github.com/like-tbmost)** 整理，仅做**精简（只保留 BILIBILI / ALIYUN / FNNASCLUB / YOUDAO）、青龙部署适配、独立包改造与文档补充**，并已将源码中的作者/项目地址信息替换为整理者信息；原源码著作权仍归原作者 Sitoi。
- 原项目完整版权声明与许可条款见 [`LICENSE`](LICENSE) 文件，该声明与条款在任何分发中均予保留。
- 本仓库为个人使用整理分享，如有侵权请联系删除。
