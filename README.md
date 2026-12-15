# iOS 侧载源 · Facet & WQ Files

两个 iOS 工具的非官方 AltStore / SideStore / LiveContainer 源，直接转发上游 GitHub Releases
的官方 IPA，不做二次打包、不改二进制。

| App | 版本 | 系统要求 | 上游 |
|---|---|---|---|
| **Facet** | 0.2.3 | iOS 16.0–27.3 RC | [huami1314/Facet](https://github.com/huami1314/Facet) |
| **WQ Files** | 0.9.72 | iOS 15.0–27 | [kolbicz/WQFiles](https://github.com/kolbicz/WQFiles) |

> 本项目与两位作者无关，仅做分发聚合。所有代码与 IPA 版权归原作者，均遵循 GPL-3.0。

---

## 快速开始

**源地址（已上线）：**

```
https://losca-lin.github.io/facet-source/source.json
```

引导页：<https://losca-lin.github.io/facet-source/>

三种添加方式，任选其一：

| 方式 | 操作 |
|---|---|
| **LiveContainer** | 打开引导页点「一键添加到 LiveContainer」；或手动 设置 → 源 → `+` → 粘贴源地址 |
| **SideStore / AltStore** | Browse → Sources → `+` → 粘贴源地址 |
| **直接装** | 从各自 Releases 页面下载 `.ipa`，用任意签名工具安装 |

---

## 装完没权限？这步最容易踩

两个工具都靠沙盒逃逸读写系统目录，签名方式和 iCloud 状态都会直接影响权限是否拿到：

1. **签名 Bundle ID 必须与描述文件的 App ID 匹配**
   LiveContainer 里点对应 App → 右上角修改 → 勾选「使用证书的 Bundle ID」。
   用通配符证书时保持原值即可（Facet `com.huami.facet` / WQ Files `cz.kolbi.wqfiles`）；
   用显式 App ID 证书时会自动改成证书里的那个 ID。
2. **iOS 27 上必须开启 iCloud 云盘**
   设置 → Apple 账户 → iCloud → iCloud 云盘（打开），然后进「文件」App 的 iCloud 云盘里随便新建一个文件夹或文件。
   hotd0g 用 iCloud 做书签载体，未开启时拿不到访问权限。
3. **不要用 TrollStore 直接装**
   实测 TrollStore 签名缺 Siri 相关权限，会报「未连接 / 拿不到访问权限」。

---

## 风险提示

Facet 会修改 `/private/var/mobile/Library` 下的系统文件（钱包卡面、状态栏归档、通话录音提示音等）：

- 已有实测反馈改状态栏后导致 SpringBoard 崩溃、进入恢复模式；
- hotd0g 是 2026-12-11 才公开的 0day，Apple 修复后工具即失效，iOS 27.3 正式版可能已修；
- 建议先用备用机验证，操作前备份，**卸载 Facet 前务必先在应用内还原所有修改项**。

本仓库只负责分发 IPA 和整理说明，不对使用后果负责。

---

## 仓库结构

```
facet-source/
├── source.json                # 源文件，含 Facet 与 WQ Files（自动生成，勿手改）
├── index.html                 # 引导页，带 livecontainer:// 一键添加
├── assets/
│   ├── icon-1024.png          # Facet 图标（兼源图标）
│   ├── wqfiles-1024.png       # WQ Files 图标
│   ├── header.png             # 源页面头图
│   └── shot-*.png             # Facet 截图
├── scripts/
│   ├── gen_source.py          # 从 GitHub Releases 生成 source.json（APPS 配置驱动）
│   ├── validate_source.py     # 按 AltStore schema + LC 解析规则自检
│   └── mock_livecontainer.py  # 复刻 LiveContainer 解码分支做端到端验证
└── .github/workflows/update.yml
```

---

## 本地维护

```bash
# 生成全部 App（必须带 --base-url，静态资源才会输出绝对地址）
python3 scripts/gen_source.py --base-url https://losca-lin.github.io/facet-source/ --out source.json

# 只生成某一个 App
python3 scripts/gen_source.py --base-url https://losca-lin.github.io/facet-source/ --app wqfiles --out wq.json

# 每个 App 只保留最近 10 个版本
python3 scripts/gen_source.py --base-url https://losca-lin.github.io/facet-source/ --limit 10 --out source.json

# 自检 + 端到端解析验证
python3 scripts/validate_source.py source.json --online
python3 scripts/mock_livecontainer.py source.json
```

新增 App：在 `scripts/gen_source.py` 的 `APPS` 字典里加一条配置（owner/repo/bundle_id/icon
以及更新说明来源），无需改其它代码。

GitHub Actions 每 6 小时自动跑一次，检测到上游新版本会提交更新。作者发版很密集（一天十几个），
如需更实时可把 `update.yml` 里的 cron 改成每小时。

---

## 实现说明

源的字段结构严格对齐 LiveContainer 的解析实现
（`LiveContainerSwiftUI/Views/LCAltStoreSourcesView.swift`）：

- `apps[].versions[]` 是主渲染路径，每一项必须有 `version` + `downloadURL`，否则**该版本被静默丢弃**；
  `buildNumber` 解码自 JSON key `buildNumber`（不是 `buildVersion`）。
- `date` 先按 ISO8601 解析，失败再按 `yyyy-MM-dd`，两者都不中直接抛错——所以生成时统一输出 ISO8601。
- 顶层 `version` / `downloadURL` / `versionDate` 保留，作为 `versions` 为空时老客户端的回落路径。
- 相对 URL 会被 `URL(string:relativeTo: baseURL)` 解析，因此**不能以 `/` 开头**，否则会跳到域名根目录。
- 但 SideStore 的 `JSONDecoder` 对 URL 字段直接做 baseline 解码、没有 base 可拼，相对路径会导致
  图标/截图加载失败。所以线上源统一使用 `--base-url` 输出绝对地址。
- 安装动作只取 `app.versions[0].downloadURL`，所以 `versions` 必须从新到旧排序。

上游有一个已知的资产命名问题：`v0.1.6` 和 `v0.1.8` 的资产名写成 `Facet_0.1.5.ipa`，
但解包核对 `Info.plist` 后确认实际版本分别是 0.1.6 和 0.1.8。生成脚本按 tag 取版本号、不信任文件名，
所以源里这两条记录是正确的。
