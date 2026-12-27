# iOS 源 · 多工具侧载源

面向 **iPhone 与 iPad** 的非官方 AltStore / SideStore / LiveContainer 源，聚合 8 款常用侧载工具，
直接转发上游 GitHub Releases 的官方 IPA，**不做二次打包、不改二进制**。

| App | Bundle ID | 支持设备 | 系统要求 | 上游 |
|---|---|---|---|---|
| **Facet** | `com.huami.facet` | iPhone / iPad | iOS 16.0–27.3 RC | [huami1314/Facet](https://github.com/huami1314/Facet) |
| **GestaltX** | `com.huami.gestultx` | iPhone / iPad | iOS / iPadOS 26.0–27.4 Beta | [huami1314/GestaltX](https://github.com/huami1314/GestaltX) |
| **WCLab** | `com.huami.wclab` | iPhone（iPad 兼容模式） | iOS 16.0–27.3 RC | [huami1314/WCLab](https://github.com/huami1314/WCLab) |
| **RedGlass** | `dev.redglass.switch` | iPhone（iPad 兼容模式） | iOS 26.0+ | [anothermio-pixel/RedGlassSwitch-build-116](https://github.com/anothermio-pixel/RedGlassSwitch-build-116) |
| **DSH Go** | `io.github.ccch1mneyyy.dshgo` | iPhone / iPad | iOS 15.0+ | [ccch1mneyyy/dsh-Go](https://github.com/ccch1mneyyy/dsh-Go) |
| **Orca iOS** | `org.orca-ios.orcaslicer` | 仅 iPad | iPadOS 17.0+ | [Toemeler/Orca-iOS-ipa](https://github.com/Toemeler/Orca-iOS-ipa) |
| **iPadn** | `app.local.iPadn` | iPhone / iPad | iOS / iPadOS 16.0+ | [mengangs/ipadn](https://github.com/mengangs/ipadn) |
| **WQ Files** | `cz.kolbi.wqfiles` | iPhone / iPad | iOS 15.0–27 | [kolbicz/WQFiles](https://github.com/kolbicz/WQFiles) |

> 版本号、下载地址与更新说明以自动生成的 `source.json` 为准。
> iPadn 公开仓库停留在 v2.3.5 归档，v2.3.6+ 仅通过作者爱发电 / Telegram 分发；作者声明没有独立官网，`ipadn.cn` 是仿冒站点。
> 列表收录了截图里的 7 款工具（闲鱼为 App Store 官方应用，没有可侧载 IPA，未收录）以及 iPadn，共 8 款。
> 本项目与各作者无关，仅做分发聚合。所有代码与 IPA 版权归原作者（GPL-3.0 等）。

---

## 快速开始

**源地址（iPhone 与 iPad 通用）：**

```
https://losca-lin.github.io/facet-source/source.json
```

引导页：<https://losca-lin.github.io/facet-source/>

| 方式 | 操作 |
|---|---|
| **LiveContainer** | 打开引导页点「一键添加到 LiveContainer」；或手动 设置 → 源 → `+` → 粘贴源地址 |
| **SideStore / AltStore** | Browse → Sources → `+` → 粘贴源地址 |
| **直接装** | 从各自 Releases 页面下载 `.ipa`，用任意签名工具安装 |

> **一键添加没反应？** `livecontainer://source?url=...` 只能由 Safari 唤起。在微信 / 应用内嵌浏览器里打开本页时自定义 scheme 会被拦截，
> 请改用 Safari 打开引导页再点，或直接复制源地址，到 LiveContainer 底部「源」页右上角 `+` 手动粘贴添加（3.8.17+ 的源管理器在「源」标签页）。
> 手动添加后，源分组默认是折叠的，点一下「iOS 源」标题即可展开 8 个 App。

---

## iPad 支持

源地址、引导页对 iPhone 与 iPad **完全相同**，在 iPad 上用 LiveContainer / SideStore / AltStore
添加同一个源即可，无需单独配置。

| App | iPad 情况 |
|---|---|
| **Orca iOS** | **仅 iPad**（iPadOS 17.0+），是 OrcaSlicer 的原生 iPad 移植，iPhone 装不上 |
| **GestaltX** | 原生支持 iPad，含 Apple Pencil、台前调度等 iPad 专属选项 |
| **Facet** | 原生支持 iPad（`TARGETED_DEVICE_FAMILY = 1,2`） |
| **WQ Files** | 原生支持 iPad（`UIDeviceFamily = 1,2`） |
| **DSH Go** | 原生支持 iPad（`TARGETED_DEVICE_FAMILY = 1,2`） |
| **iPadn** | 原生支持 iPad（`TARGETED_DEVICE_FAMILY = 1,2`，应用本身就叫 iPadn，支持搜索/下载/安装 iPhone 与 iPad 应用） |
| **WCLab** | 仅声明 iPhone；在 iPad 上以兼容模式运行，未验证 |
| **RedGlass** | 仅声明 iPhone；上游 README 明确「仅直板 iPhone」，iPad 上不受支持 |

iPad 上同样要注意：

1. **签名 Bundle ID 与证书匹配**：LiveContainer 里点对应 App → 右上角修改 → 勾选「使用证书的 Bundle ID」，
   通配符证书保持原值即可。
2. **开启 iCloud 云盘**：GestaltX / WCLab / Facet 等依赖 hotd0g 的工具在 iPadOS 27 上仍需 iCloud 云盘做载体，
   开启后进「文件」App 的 iCloud 云盘里随便新建一个文件夹或文件。
3. **GestaltX 的 App Group**：主应用与分享扩展必须签入至少一个相同 App Group；
   LiveContainer 内使用时按上游 README 保留一个额外的非活动空 App Group。
4. **重签保留扩展**：DSH Go、GestaltX 带分享扩展 / 小组件，重签时不要只签主应用。

---

## 装完没权限？这步最容易踩

这些工具大多靠沙盒逃逸读写系统目录，签名方式和 iCloud 状态都会直接影响权限是否拿到：

1. **签名 Bundle ID 必须与描述文件的 App ID 匹配**
   LiveContainer 里点对应 App → 右上角修改 → 勾选「使用证书的 Bundle ID」。
   用通配符证书时保持原值即可（各 App 的 Bundle ID 见上表）；用显式 App ID 证书时会自动改成证书里的那个 ID。
2. **iOS 27 上必须开启 iCloud 云盘**
   设置 → Apple 账户 → iCloud → iCloud 云盘（打开），然后进「文件」App 的 iCloud 云盘里随便新建一个文件夹或文件。
   hotd0g 用 iCloud 做书签载体，未开启时拿不到访问权限。
3. **不要用 TrollStore 直接装**
   实测 TrollStore 签名缺 Siri 相关权限，会报「未连接 / 拿不到访问权限」（WCLab 的 `.tipa` 除外，它用 ldid 伪签）。
   Facet / WCLab / RedGlass / WQ Files 请用 SideStore / AltStore / LiveContainer 签名。
4. **未签名 IPA**：DSH Go、Orca iOS、RedGlass 上游发布的就是未签名包，由客户端重签后安装即可，
   首次安装体积较大（DSH Go 约 160–170 MB，Orca iOS 约 140 MB）。

---

## 风险提示

这些工具多数会修改系统或其它 App 的数据，不是普通 App：

- **Facet** 会修改 `/private/var/mobile/Library` 下的系统文件，已有实测反馈改状态栏后导致 SpringBoard 崩溃、卡恢复模式；
- **GestaltX** 直接写 MobileGestalt 缓存，错误字段可能导致白苹果，务必先备份；
- **RedGlass / WCLab** 会改写小红书 / 微信的本地配置，配置写入成功不代表界面或功能已正确适配；
- **Orca iOS / DSH Go** 本身不做系统修改，但体积大、未签名，需自行承担重签风险；
- **iPadn** 需要登录自己的 Apple ID（含双重验证），存在账号风控风险，建议先用备用账号；只从 GitHub 官方仓库 / 作者爱发电 / Telegram 获取安装包，切勿在 `ipadn.cn` 等仿冒站点输入账号密码或验证码；
- hotd0g 是 2026-12-11 才公开的 0day，Apple 修复后工具即失效，iOS 27.3 正式版可能已修；
- 建议先用备用机验证，操作前备份，**卸载前务必先在应用内还原所有修改**。

本仓库只负责分发 IPA 和整理说明，不对使用后果负责。

---

## 仓库结构

```
facet-source/
├── source.json                # 源文件，含全部 App（自动生成，勿手改）
├── index.html                 # 引导页，带 livecontainer:// 一键添加
├── assets/
│   ├── icon-1024.png          # 源图标（Facet 图标）
│   ├── header.png             # 源页面头图
│   ├── wqfiles-1024.png       # WQ Files 图标
│   └── shot-*.png             # Facet 截图
│   （GestaltX / WCLab / RedGlass / DSH Go / Orca iOS / iPadn 图标直接引用上游 raw 地址）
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
python3 scripts/gen_source.py --base-url https://losca-lin.github.io/facet-source/ --app orca --out orca.json

# 每个 App 只保留最近 10 个版本
python3 scripts/gen_source.py --base-url https://losca-lin.github.io/facet-source/ --limit 10 --out source.json

# 自检 + 端到端解析验证
python3 scripts/validate_source.py source.json --online
python3 scripts/mock_livecontainer.py source.json
```

新增 App：在 `scripts/gen_source.py` 的 `APPS` 字典里加一条配置（owner/repo/bundle_id/icon
以及更新说明来源），无需改其它代码。

GitHub Actions 每小时自动跑一次，检测到上游新版本会提交更新。作者发版很密集（Facet、WCLab、DSH Go
一天多个版本），需要更实时可把 `update.yml` 里的 cron 调密。

配置项说明：

| 字段 | 作用 |
|---|---|
| `notes` | 更新说明来源：`changelog`（仓库 CHANGELOG 按版本切段）或 `upstream_source`（上游自带 source.json） |
| `prefer_asset` | 同版本多个 IPA 时优先选中的资产名（如 Orca 取 `OrcaSlicer-iPad.ipa`） |
| `tag_prefix` | 只收录指定前缀的 release tag（如 Orca 只取 `orcaslicer-ipa-run*`，跳过 `bambulan-test-*` 等测试 App） |
| `meta_asset` | tag 不含语义化版本号时，从 release 附带的 JSON 资产（如 Orca 的 `latest.json`）读取真实版本号与 build |
| `skip_asset_version_mismatch` | 资产文件名里的版本号与 tag 不一致时跳过该版本（GestaltX v1.2.0 资产误传为 1.2.4） |

---

## 实现说明

源的字段结构严格对齐 LiveContainer 的解析实现
（`LiveContainerSwiftUI/Views/LCAltStoreSourcesView.swift`）以及 AltStore / SideStore 官方 schema：

- `apps[].versions[]` 是主渲染路径，每一项必须有 `version` + `downloadURL`，否则**该版本被静默丢弃**；
  `buildNumber` 解码自 JSON key `buildNumber`（不是 `buildVersion`）。
- `date` 先按 ISO8601 解析，失败再按 `yyyy-MM-dd`，两者都不中直接抛错——所以生成时统一输出 ISO8601。
- 顶层 `version` / `downloadURL` / `versionDate` 保留，作为 `versions` 为空时老客户端的回落路径。
- 相对 URL 会被 `URL(string:relativeTo: baseURL)` 解析，因此**不能以 `/` 开头**，否则会跳到域名根目录。
- 但 SideStore 的 `JSONDecoder` 对 URL 字段直接做 baseline 解码、没有 base 可拼，相对路径会导致
  图标/截图加载失败。所以线上源统一使用 `--base-url` 输出绝对地址。
- 安装动作只取 `app.versions[0].downloadURL`，所以 `versions` 必须从新到旧排序。
- iPad 支持来自各 App 自身的 `UIDeviceFamily` / `TARGETED_DEVICE_FAMILY`，AltStore 源协议没有单独的
  设备族字段；本仓库在 `subtitle`、顶部描述与 README 中明确标注每个 App 的设备支持情况。

上游的资产命名问题：Facet 的 `v0.1.6` / `v0.1.8` 资产名写成 `Facet_0.1.5.ipa`（实际版本正确），
GestaltX 的 `v1.2.0` 资产误传成 `GestaltX_1.2.4.ipa`。生成脚本按 tag 取版本号、不信任文件名；
GestaltX 这条用 `skip_asset_version_mismatch` 直接跳过，避免把 1.2.4 的包挂在 1.2.0 下面。
