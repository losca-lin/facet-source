#!/usr/bin/env python3
"""
生成多个 App 的 AltStore / SideStore / LiveContainer 通用源 JSON。

设计要点
--------
1. 版本与资产以 GitHub Releases API 为权威来源（不信任文件名，见 Facet 的资产命名 bug）。
2. 更新说明优先取"上游自带的作者原文"：
   - Facet   ：仓库 CHANGELOG_ZH-CN.md 按版本切段
   - WQFiles ：仓库自带 source.json 里作者手写的 localizedDescription
   取不到再回落到 release body。
3. 静态资源输出绝对 URL。原因：SideStore 的 JSONDecoder 对 URL 字段直接 baseline
   解码、没有 baseURL 可拼，相对路径会导致图标/头图/截图加载失败。

用法
----
  python3 scripts/gen_source.py --base-url https://<user>.github.io/<repo>/ --out source.json
  python3 scripts/gen_source.py --base-url ... --out facet.json --app facet
"""

from __future__ import annotations

import argparse
import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime, timezone
from typing import Any

UA = {"User-Agent": "altstore-source-generator/2.0", "Accept": "application/vnd.github+json"}

# CI 里必须带 token：GitHub Actions 是共享出口 IP，未认证请求几乎必被限流（403/429）
TOKEN = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""

SOURCE_NAME = "iOS 源"
IDENTIFIER = "com.losca.sideload.source"
TINT = "#5B6CFF"


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------

def _headers(url: str) -> dict:
    headers = dict(UA)
    if TOKEN and "api.github.com" in url:
        headers["Authorization"] = f"Bearer {TOKEN}"
    return headers


def http_get(url: str, timeout: int = 45) -> bytes:
    req = urllib.request.Request(url, headers=_headers(url))
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def http_get_json(url: str) -> Any:
    try:
        return json.loads(http_get(url).decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")[:300]
        hint = ""
        if exc.code in (403, 429):
            hint = ("\n提示：疑似触发 GitHub API 限流。CI 中请确认已设置 GITHUB_TOKEN；"
                    "本地运行请 export GITHUB_TOKEN=<你的 token>。")
        raise SystemExit(f"GitHub API {exc.code}: {url}\n{body}{hint}") from exc


def http_get_text(url: str) -> str:
    """取不到就返回空串（更新说明属可降级内容，不该让整个生成失败）。"""
    try:
        return http_get(url).decode("utf-8", errors="replace")
    except Exception:
        return ""


# ---------------------------------------------------------------------------
# 通用工具
# ---------------------------------------------------------------------------

def parse_version(ver: str) -> tuple[int, ...]:
    """把 0.2.3 之类的版本号转成可比较的元组。"""
    parts = re.findall(r"\d+", ver)
    return tuple(int(p) for p in parts) if parts else (0,)


def semver_from_tag(tag: str) -> str:
    m = re.search(r"(\d+(?:\.\d+)*)", tag)
    return m.group(1) if m else tag.lstrip("vV")


def iso_date(value: str) -> str:
    """GitHub 给的是 ISO8601，侧载客户端只认 yyyy-MM-dd 或完整 ISO8601。统一输出后者。"""
    try:
        dt = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        return dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    except (ValueError, TypeError):
        return value or ""


def truncate(text: str, limit: int = 4000) -> str:
    text = (text or "").strip()
    return text if len(text) <= limit else text[: limit - 1] + "…"


def clean_markdown(text: str) -> str:
    """
    把 changelog 正文整理成适合源页面展示的形式：
    - 去掉首行的「English | 简体中文」面包屑
    - 把 ### / #### 标题降级成加粗（源页面里大标题会显得突兀）
    - 压缩连续空行
    """
    lines = (text or "").strip().splitlines()
    if lines and "English" in lines[0] and "简体中文" in lines[0]:
        lines = lines[1:]
    out: list[str] = []
    for line in lines:
        m = re.match(r"^#{3,6}\s+(.*)$", line.strip())
        out.append(f"**{m.group(1).strip()}**" if m else line)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()


def parse_changelog_sections(text: str) -> dict[str, str]:
    """从 CHANGELOG.md 中切出 {版本号: 该版本正文}。"""
    sections: dict[str, str] = {}
    current: str | None = None
    buf: list[str] = []
    for line in (text or "").splitlines():
        m = re.match(r"^##\s+\[?(\d+(?:\.\d+)*)\]?", line.strip())
        if m:
            if current is not None:
                sections[current] = "\n".join(buf).strip()
            current, buf = m.group(1), []
        elif current is not None:
            buf.append(line)
    if current is not None:
        sections[current] = "\n".join(buf).strip()
    return sections


def pick_ipa(assets: list[dict], prefer: str = "") -> dict | None:
    """
    选择用于侧载的 IPA。

    Facet 存在历史资产命名错误（v0.1.6 / v0.1.8 的资产名写成 Facet_0.1.5.ipa），
    所以不按文件名里的版本号筛选，只排除 TrollStore 专用(.tipa)与 unsigned 变体。
    """
    ipas = [a for a in assets if a["name"].lower().endswith(".ipa")]
    if not ipas:
        ipas = [a for a in assets if a["name"].lower().endswith(".tipa")]
        if not ipas:
            return None

    def score(a: dict) -> tuple:
        name = a["name"].lower()
        bad = "unsigned" in name or "trollstore" in name or name.endswith(".tipa")
        exact = bool(prefer) and a["name"] == prefer
        return (not bad, exact, a["size"])

    return max(ipas, key=score)


# ---------------------------------------------------------------------------
# App 配置
# ---------------------------------------------------------------------------

APPS: dict[str, dict] = {
    "facet": {
        "owner": "huami1314",
        "repo": "Facet",
        "name": "Facet",
        "bundle_id": "com.huami.facet",
        "developer": "huamidev (huami1314)",
        "subtitle": "钱包卡面 · 状态栏 · 系统调整 · 相机隐藏开关",
        "description": (
            "iOS 16.0–27.3 的系统美化与隐藏功能工具箱。\n\n"
            "**注意**：本应用通过 hotd0g 漏洞直接读写系统目录，属于高风险操作。"
            "首次运行请阅读应用内免责声明，并做好设备备份。"
        ),
        "category": "utilities",
        "min_os": "16.0",
        "tint": "#5B6CFF",
        "icon": "assets/icon-1024.png",
        "screenshots": ["assets/shot-tools.png", "assets/shot-statusbar.png", "assets/shot-about.png"],
        # 更新说明来源：仓库中文 changelog，按版本标题切段
        "notes": {"type": "changelog", "path": "CHANGELOG_ZH-CN.md"},
    },
    "wqfiles": {
        "owner": "kolbicz",
        "repo": "WQFiles",
        "name": "WQ Files",
        "bundle_id": "cz.kolbi.wqfiles",
        "developer": "kolbicz",
        "subtitle": "文件浏览器 · 应用数据管理 · 缓存清理",
        "description": (
            "iOS 15.0–27 的文件浏览器、应用数据管理与缓存清理工具。\n\n"
            "可浏览各 App 容器、备份与恢复应用数据、清理缓存与临时文件，"
            "支持 plist / SQLite 查看编辑、十六进制查看、内置 Web 服务。"
            "基于 worse_query 与 hotd0g 沙盒逃逸，无需越狱。\n\n"
            "**注意**：可直接读写其它 App 的数据容器，误删会造成应用数据丢失，操作前请先备份。"
        ),
        "category": "utilities",
        "min_os": "15.0",
        "tint": "#1E8FC7",
        "icon": "assets/wqfiles-1024.png",
        "screenshots": [],
        # 更新说明来源：作者在仓库 source.json 里手写的原文（比 release body 更完整）
        "notes": {"type": "upstream_source", "path": "source.json"},
        # 资产优先级：普通 IPA 优先，避免拿到 TrollStore 专用包
        "prefer_asset": "WQFiles.ipa",
    },
    "gestaltx": {
        "owner": "huami1314",
        "repo": "GestaltX",
        "name": "GestaltX",
        "bundle_id": "com.huami.gestultx",
        "developer": "huamidev (huami1314)",
        "subtitle": "MobileGestalt 编辑 · 地区代码 · 设备预设 · 备份（iPhone / iPad）",
        "description": (
            "适用于 iPhone 与 iPad 的 MobileGestalt 编辑器（iOS / iPadOS 26.0 – 27.4 Beta）。\n\n"
            "可修改地区代码、灵动岛、全天候显示、Apple 智能、Apple Pencil、台前调度等系统功能标记，"
            "支持 CacheExtra 字段编辑、本机备份与逐项还原；iPad 上额外提供 Apple Pencil 与台前调度相关选项。\n\n"
            "**注意**：依赖 worse_query / hotd0g 沙盒逃逸读写系统缓存，修改前请先备份；"
            "重签时需保留主应用与分享扩展共同的 App Group。"
        ),
        "category": "utilities",
        "min_os": "26.0",
        "tint": "#FF9F0A",
        "icon": "https://raw.githubusercontent.com/huami1314/GestaltX/main/GestaltX/Assets.xcassets/AppIcon.appiconset/AppIcon.png",
        "screenshots": [],
        # 上游更新说明：仓库中文 changelog，按版本标题切段
        "notes": {"type": "changelog", "path": "CHANGELOG_ZH-CN.md"},
        # 上游 v1.2.0 的资产误传成 1.2.4 的包，跳过文件名版本号与 tag 不一致的版本
        "skip_asset_version_mismatch": True,
    },
    "wclab": {
        "owner": "huami1314",
        "repo": "WCLab",
        "name": "WCLab",
        "bundle_id": "com.huami.wclab",
        "developer": "huamidev (huami1314)",
        "subtitle": "微信实验室 · 灰度实验开关 · 备份还原（iPhone）",
        "description": (
            "在 iPhone 上直接开关微信灰度实验（液态玻璃、首页搜索、双击未读、半屏相册等），"
            "不注入、不重签微信，也不需要越狱。\n\n"
            "支持远程实验清单、灰度配置导入、键值查看编辑、自动备份、热更新、多开与多账号；"
            "提供 hotd0g（默认）与 worse_query 两条逃逸通道。\n\n"
            "**注意**：写入前请彻底退出微信；依赖 iCloud 云盘与沙盒逃逸，操作前建议先备份。"
        ),
        "category": "utilities",
        "min_os": "16.0",
        "tint": "#07C160",
        "icon": "https://raw.githubusercontent.com/huami1314/WCLab/main/Sources/Assets.xcassets/AppIcon.appiconset/AppIcon.png",
        "screenshots": [],
        # 上游更新说明：仓库 CHANGELOG.md 按版本标题切段
        "notes": {"type": "changelog", "path": "CHANGELOG.md"},
    },
    "redglass": {
        "owner": "anothermio-pixel",
        "repo": "RedGlassSwitch-build-116",
        "name": "RedGlass",
        "bundle_id": "dev.redglass.switch",
        "developer": "anothermio-pixel",
        "subtitle": "小红书液态玻璃 · 实验配置开关（iPhone）",
        "description": (
            "为官方小红书开启液态玻璃（Liquid Glass）界面的独立工具，基于小红书 9.58 / 9580842 配置分析。\n\n"
            "通过调整小红书本地实验配置，尝试启用首页、底栏、消息、个人页、小程序、直播页等已有的玻璃路径，"
            "并提供备份、恢复与只读核对；不修改小红书安装包，不注入代码。\n\n"
            "**注意**：仅适配直板 iPhone；小红书其他版本仅供实验；配置写入成功不代表界面已正确适配，"
            "应用前请先备份，异常时用首次备份恢复。"
        ),
        "category": "utilities",
        "min_os": "26.0",
        "tint": "#FF2442",
        "icon": "https://raw.githubusercontent.com/anothermio-pixel/RedGlassSwitch-build-116/main/native/RedGlassSwitch/Resources/Assets.xcassets/AppIcon.appiconset/AppIcon.png",
        "screenshots": [],
    },
    "dshgo": {
        "owner": "ccch1mneyyy",
        "repo": "dsh-Go",
        "name": "DSH Go",
        "bundle_id": "io.github.ccch1mneyyy.dshgo",
        "developer": "ccch1mneyyy",
        "subtitle": "DeepSeek Harness · 本机 Agent · 远程控制（iPhone / iPad）",
        "description": (
            "把 DeepSeek Harness / Claude Code / Codex 等 Agent 装进口袋的客户端，支持 iPhone 与 iPad（iOS 15.0+）。\n\n"
            "可在本机运行 Agent，也可以远程控制电脑上的会话；内置终端、技能、浏览器、Siri 快捷指令与手机操控等能力。\n\n"
            "**注意**：上游只提供未签名 IPA（约 160–170 MB），需自行重签；包体较大，安装前请留足空间。"
        ),
        "category": "developer",
        "min_os": "15.0",
        "tint": "#4D6BFE",
        "icon": "https://raw.githubusercontent.com/ccch1mneyyy/dsh-Go/main/app/ios/Runner/Assets.xcassets/AppIcon.appiconset/AppIcon-1024.png",
        "screenshots": [],
    },
    "orca": {
        "owner": "Toemeler",
        "repo": "Orca-iOS-ipa",
        "name": "Orca iOS",
        "bundle_id": "org.orca-ios.orcaslicer",
        "developer": "Toemeler",
        "subtitle": "OrcaSlicer iPad 移植 · 3D 打印切片（仅 iPad）",
        "description": (
            "OrcaSlicer 的原生 iPad 移植版，用于在 iPad 上完成 3D 打印切片与局域网发送任务。\n\n"
            "上游 CI 持续产出未签名安装包（约 140 MB），本源直接转发官方 Releases 产物，"
            "安装时由 SideStore / AltStore / LiveContainer 重新签名。\n\n"
            "**注意**：仅支持 iPad（iPadOS 17.0+），不支持 iPhone。"
        ),
        "category": "utilities",
        "min_os": "17.0",
        "tint": "#0A84FF",
        "icon": "https://raw.githubusercontent.com/SoftFever/OrcaSlicer/main/resources/images/OrcaSlicer_192px.png",
        "screenshots": [],
        # 资产优先级：取标准 iPad 包，避免选到体积略大的 -both 变体
        "prefer_asset": "OrcaSlicer-iPad.ipa",
        # 只收录 OrcaSlicer 的构建；仓库里还有 bambulan-test / smoke-ipa 等测试 App
        "tag_prefix": "orcaslicer-ipa-run",
        # 上游 tag 形如 orcaslicer-ipa-run206，真实版本号在 release 的 latest.json 里
        "meta_asset": "latest.json",
    },
    "ipadn": {
        "owner": "mengangs",
        "repo": "ipadn",
        "name": "iPadn",
        "bundle_id": "app.local.iPadn",
        "developer": "mengangs",
        "subtitle": "App Store IPA 下载器 · 历史版本 · 原生安装（iPhone / iPad）",
        "description": (
            "在 iPhone 与 iPad 上搜索、下载、安装你拥有的 App（iOS / iPadOS 16+），"
            "支持历史版本、已下架应用、多地区比价与可选的 TestFlight 下载。\n\n"
            "需要登录自己的 Apple ID 与双重验证；标准版含实时活动与小组件扩展（需 2 个 App ID），"
            "精简版去扩展（只需 1 个 App ID，功能一致）。\n\n"
            "**注意**：公开仓库已归档在 v2.3.5，v2.3.6+ 仅通过作者爱发电 / Telegram 分发；"
            "作者声明没有独立官网，ipadn.cn 为仿冒站点，切勿在非官方渠道输入 Apple 账号密码或验证码。"
            "使用本工具存在 Apple 账号风控风险，建议先用备用账号。"
        ),
        "category": "utilities",
        "min_os": "16.0",
        "tint": "#3A6EA5",
        "icon": "https://raw.githubusercontent.com/mengangs/ipadn/main/docs/images/icon.png",
        "screenshots": [],
        # 更新说明来源：作者在仓库 altstore-source.json 里手写的版本说明
        "notes": {"type": "upstream_source", "path": "altstore-source.json"},
    },
}


def upstream_notes(conf: dict) -> dict[str, tuple[str, str]]:
    """
    返回 {版本号: (说明正文, buildNumber)}。

      changelog        —— 仓库 CHANGELOG.md 按版本标题切段
      upstream_source  —— 仓库自带 AltStore source.json，取作者手写的版本说明
    """
    spec = conf.get("notes") or {}
    kind, path = spec.get("type"), spec.get("path")
    if not kind or not path:
        return {}
    raw = f"https://raw.githubusercontent.com/{conf['owner']}/{conf['repo']}/main/{path}"
    text = http_get_text(raw)
    if not text:
        return {}

    result: dict[str, tuple[str, str]] = {}
    if kind == "changelog":
        for ver, body in parse_changelog_sections(text).items():
            result[ver] = (clean_markdown(body), "")
    elif kind == "upstream_source":
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            return result
        for app in data.get("apps", []):
            if app.get("bundleIdentifier") != conf["bundle_id"]:
                continue
            for v in app.get("versions", []):
                ver = semver_from_tag(str(v.get("version", "")))
                if not ver:
                    continue
                result[ver] = (
                    (v.get("localizedDescription") or "").strip(),
                    str(v.get("buildVersion") or ""),
                )
    return result


def icon_url(base_url: str, icon: str) -> str:
    """图标既可以是仓库内静态资源（相对路径），也可以直接引用上游 raw 绝对地址。"""
    return icon if icon.startswith(("http://", "https://")) else base_url + icon


def build_app(conf: dict, base_url: str, limit: int) -> tuple[dict, list[dict], str]:
    releases = http_get_json(
        f"https://api.github.com/repos/{conf['owner']}/{conf['repo']}/releases?per_page=100"
    )
    notes = upstream_notes(conf)

    versions: list[dict] = []
    release_urls: dict[str, str] = {}
    seen: set[str] = set()
    for rel in releases:
        if rel.get("draft") or rel.get("prerelease"):
            continue
        tag_prefix = conf.get("tag_prefix")
        if tag_prefix and not rel.get("tag_name", "").startswith(tag_prefix):
            continue
        ipa = pick_ipa(rel.get("assets", []), conf.get("prefer_asset", ""))
        if not ipa:
            continue

        ver = semver_from_tag(rel.get("tag_name", ""))
        meta: dict = {}
        meta_name = conf.get("meta_asset")
        if meta_name:
            # 上游 tag 不含语义化版本号时（如 Orca 的 orcaslicer-ipa-run206），
            # 从 release 附带的元数据资产（latest.json）读取真实版本号与 build。
            meta_asset = next((a for a in rel.get("assets", []) if a["name"] == meta_name), None)
            if meta_asset:
                try:
                    meta = json.loads(http_get(meta_asset["browser_download_url"]).decode("utf-8"))
                except Exception:
                    meta = {}
            if meta.get("version"):
                ver = semver_from_tag(str(meta["version"]))

        if not ver or ver in seen:
            continue
        if conf.get("skip_asset_version_mismatch"):
            m = re.search(r"\d+(?:\.\d+)+", ipa["name"])
            if m and semver_from_tag(m.group(0)) != ver:
                print(f"[warn] {conf['name']} {ver} 资产文件名版本不一致，跳过: {ipa['name']}")
                continue
        seen.add(ver)
        release_urls[ver] = rel.get("html_url") or (
            f"https://github.com/{conf['owner']}/{conf['repo']}/releases/tag/v{ver}"
        )

        body, build = notes.get(ver, ("", ""))
        if meta.get("build"):
            build = str(meta["build"])
        if not body:
            body = clean_markdown(rel.get("body", ""))
        if not build:
            build = "1"

        versions.append({
            "version": ver,
            "buildNumber": build,
            "date": iso_date(rel.get("published_at") or rel.get("created_at") or ""),
            "localizedDescription": truncate(body),
            "downloadURL": ipa["browser_download_url"],
            "size": ipa["size"],
            "minOSVersion": conf["min_os"],
        })

    versions.sort(key=lambda v: parse_version(v["version"]), reverse=True)
    if limit > 0:
        versions = versions[:limit]
    if not versions:
        raise SystemExit(f"{conf['name']} 未解析到任何可用版本，请检查 GitHub API 返回")

    latest = versions[0]
    app = {
        "beta": False,
        "name": conf["name"],
        "bundleIdentifier": conf["bundle_id"],
        "developerName": conf["developer"],
        "subtitle": conf["subtitle"],
        "localizedDescription": conf["description"],
        "iconURL": icon_url(base_url, conf["icon"]),
        "tintColor": conf["tint"],
        "category": conf["category"],
        # 兼容旧客户端（versions 为空时才用得上）
        "version": latest["version"],
        "versionDate": latest["date"],
        "versionDescription": latest["localizedDescription"],
        "downloadURL": latest["downloadURL"],
        "size": latest["size"],
        "versions": versions,
    }
    if conf["screenshots"]:
        app["screenshotURLs"] = [base_url + s for s in conf["screenshots"]]
    return app, versions, release_urls.get(latest["version"], "")


def build(base_url: str, out_path: str, limit: int, app_keys: list[str]) -> dict:
    base_url = (base_url.rstrip("/") + "/") if base_url else ""
    if not base_url:
        raise SystemExit("必须提供 --base-url：SideStore 不解相对 URL，静态资源会加载失败")

    apps, news = [], []
    for key in app_keys:
        conf = APPS[key]
        app, versions, latest_url = build_app(conf, base_url, limit)
        apps.append(app)
        latest = versions[0]
        print(f"[ok] {app['name']}: {len(versions)} 个版本，最新 {latest['version']} ({latest['date']})")
        news.append({
            "title": f"{app['name']} {latest['version']} 已发布",
            "identifier": f"{key}-{latest['version']}",
            "caption": "点击查看更新内容",
            "date": latest["date"],
            "tintColor": conf["tint"],
            "notify": True,
            "url": latest_url,
        })

    source = {
        "name": SOURCE_NAME,
        "identifier": IDENTIFIER,
        "subtitle": "iPhone / iPad 非官方侧载源 · 8 款工具",
        "description": (
            "面向 iPhone 与 iPad 的非官方侧载源，聚合 Facet、GestaltX、WCLab、RedGlass、"
            "DSH Go、Orca iOS（OrcaSlicer iPad 版）、iPadn 与 WQ Files。\n"
            "所有 IPA 直接转发各自 GitHub Releases 的官方产物，不做二次打包、不改二进制。\n\n"
            "其中多数工具依赖沙盒逃逸（hotd0g / worse_query）读写系统与其它 App 的数据，"
            "属于高风险操作：请先用备用机验证，操作前备份，卸载前务必在应用内还原所有修改。\n"
            "iPad 设备与 iPhone 使用同一个源地址：GestaltX、Facet、WQ Files、DSH Go、iPadn 原生支持 iPad，"
            "Orca iOS 仅支持 iPad；WCLab 与 RedGlass 仅声明支持 iPhone（iPad 上以兼容模式运行，未验证）。"
        ),
        "iconURL": base_url + "assets/icon-1024.png",
        "headerURL": base_url + "assets/header.png",
        "tintColor": TINT,
        "website": "https://github.com/losca-lin/facet-source",
        "apps": apps,
        "news": news,
    }

    payload = json.dumps(source, ensure_ascii=False, indent=2)
    outdir = os.path.dirname(os.path.abspath(out_path))
    os.makedirs(outdir, exist_ok=True)
    with open(out_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(payload + "\n")
    print(f"[ok] 写入 {out_path}（{os.path.getsize(out_path)} 字节）")
    return source


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="", help="静态资源公网根地址（必填）")
    ap.add_argument("--out", default="source.json", help="输出路径")
    ap.add_argument("--limit", type=int, default=0, help="每个 App 最多保留多少个历史版本（0=全部）")
    ap.add_argument("--app", action="append", choices=sorted(APPS),
                    help="只生成指定 App，可重复；默认全部")
    args = ap.parse_args()

    keys = args.app or list(APPS.keys())
    build(args.base_url or os.environ.get("SOURCE_BASE_URL", ""), args.out, args.limit, keys)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
