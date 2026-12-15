#!/usr/bin/env python3
"""
生成 Facet 的 AltStore / SideStore / LiveContainer 通用源 JSON。

数据全部来自 GitHub Releases API 与仓库内的 CHANGELOG_ZH-CN.md，
不依赖第三方服务，只使用 Python 标准库。

用法：
  python3 scripts/gen_source.py --base-url https://<user>.github.io/<repo>/
  python3 scripts/gen_source.py --base-url https://raw.githubusercontent.com/<user>/<repo>/main
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from typing import Any

OWNER = "huami1314"
REPO = "Facet"
API = f"https://api.github.com/repos/{OWNER}/{REPO}"
RAW = f"https://raw.githubusercontent.com/{OWNER}/{REPO}"

SOURCE_NAME = "Facet 源"
IDENTIFIER = "com.huami.facet.source"
TINT = "#5B6CFF"
BUNDLE_ID = "com.huami.facet"
MIN_OS = "16.0"

UA = {"User-Agent": "facet-altstore-source-generator/1.0", "Accept": "application/vnd.github+json"}

# CI 里必须带 token：GitHub Actions 是共享出口 IP，未认证请求几乎必被限流（403/429）
TOKEN = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""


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
            hint = ("\n提示：疑似触发 GitHub API 限流。CI 中请确认已设置 GITHUB_TOKEN 环境变量"
                    "（Actions 会自动注入）；本地运行请设置 export GITHUB_TOKEN=<你的 token>。")
        raise SystemExit(f"GitHub API {exc.code}: {body}{hint}") from exc


def http_get_text(url: str) -> str:
    try:
        return http_get(url).decode("utf-8", errors="replace")
    except Exception:
        return ""


def parse_version(ver: str) -> tuple[int, ...]:
    """把 0.2.3 之类的版本号转成可比较的元组。"""
    parts = re.findall(r"\d+", ver)
    return tuple(int(p) for p in parts) if parts else (0,)


def semver_from_tag(tag: str) -> str:
    m = re.search(r"(\d+(?:\.\d+)*)", tag)
    return m.group(1) if m else tag.lstrip("vV")


def pick_ipa(assets: list[dict]) -> dict | None:
    """
    选择用于侧载的 IPA。

    仓库里存在历史资产命名错误（v0.1.6 / v0.1.8 的资产名写成 Facet_0.1.5.ipa），
    因此这里不按名字里的版本号筛选，只排除 TrollStore 专用与 unsigned 变体。
    """
    ipas = [a for a in assets if a["name"].lower().endswith(".ipa")]
    if not ipas:
        return None
    preferred = [
        a for a in ipas
        if "unsigned" not in a["name"].lower() and "trollstore" not in a["name"].lower()
    ]
    pool = preferred or ipas
    # 稳定排序：优先带版本号命名的资产，其次体积最大的
    pool.sort(key=lambda a: (bool(re.search(r"\d+\.\d+", a["name"])), a["size"]), reverse=True)
    return pool[0]


def parse_changelog_sections(text: str) -> dict[str, str]:
    """从 CHANGELOG_ZH-CN.md 中切出 {版本号: 该版本的中文正文}。"""
    sections: dict[str, str] = {}
    current: str | None = None
    buf: list[str] = []
    for line in text.splitlines():
        m = re.match(r"^##\s+\[?(\d+(?:\.\d+)*)\]?", line.strip())
        if m:
            if current is not None:
                sections[current] = "\n".join(buf).strip()
            current = m.group(1)
            buf = []
        elif current is not None:
            buf.append(line)
    if current is not None:
        sections[current] = "\n".join(buf).strip()
    return sections


def iso_date(value: str) -> str:
    """GitHub 给的是 ISO8601，AltStore 只认 yyyy-MM-dd 或完整 ISO8601。这里统一成 ISO8601。"""
    try:
        dt = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        return dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return value


def truncate(text: str, limit: int = 4000) -> str:
    text = text.strip()
    return text if len(text) <= limit else text[: limit - 1] + "…"


def clean_markdown(text: str) -> str:
    """
    把 changelog 正文整理成适合源页面展示的形式：
    - 去掉首行的「English | 简体中文」面包屑
    - 把 ### / #### 标题降级成加粗（源页面里大标题会显得突兀）
    - 压缩连续空行
    """
    lines = text.strip().splitlines()
    if lines and ("English" in lines[0] and "简体中文" in lines[0]):
        lines = lines[1:]
    out: list[str] = []
    for line in lines:
        m = re.match(r"^#{3,6}\s+(.*)$", line.strip())
        out.append(f"**{m.group(1).strip()}**" if m else line)
    text = "\n".join(out)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text


def build(base_url: str, out_path: str, limit_versions: int) -> dict:
    """
    生成源 JSON。

    base_url 建议显式指定（如 https://<user>.github.io/<repo>/），此时静态资源输出绝对 URL。
    原因：LiveContainer 会用 URL(string:relativeTo:) 拼接相对路径，但 SideStore 的
    JSONDecoder 对 URL 字段直接做 baseline 解码，没有 base 可拼，相对路径会导致
    图标/头图/截图无法加载。因此部署场景下统一用绝对 URL 更稳妥。

    base_url 为空时输出相对 URL（仅适用于能正确解析相对路径的客户端）。
    """
    base_url = (base_url.rstrip("/") + "/") if base_url else ""
    releases = http_get_json(f"{API}/releases?per_page=100")

    # 中文 changelog（每页都取一份并合并，保证历史版本也有中文说明）
    zh_sections: dict[str, str] = {}
    changelog_zh = http_get_text(f"{RAW}/main/CHANGELOG_ZH-CN.md")
    zh_sections.update(parse_changelog_sections(changelog_zh))

    versions: list[dict] = []
    seen: set[str] = set()

    for rel in releases:
        if rel.get("draft"):
            continue
        ver = semver_from_tag(rel.get("tag_name", ""))
        if not ver or ver in seen:
            continue
        ipa = pick_ipa(rel.get("assets", []))
        if not ipa:
            continue
        seen.add(ver)

        body_zh = zh_sections.get(ver, "").strip()
        notes = body_zh or rel.get("body", "").strip()

        # 历史版本的中文 changelog 若缺失，单独从该 tag 拉一次
        if not body_zh:
            extra = http_get_text(f"{RAW}/v{ver}/CHANGELOG_ZH-CN.md")
            body_zh = parse_changelog_sections(extra).get(ver, "").strip()
            notes = body_zh or notes

        versions.append({
            "version": ver,
            "buildNumber": "",
            "date": iso_date(rel.get("published_at") or rel.get("created_at") or ""),
            "localizedDescription": truncate(clean_markdown(notes)),
            "downloadURL": ipa["browser_download_url"],
            "size": ipa["size"],
            "minOSVersion": MIN_OS,
        })

    versions.sort(key=lambda v: parse_version(v["version"]), reverse=True)
    if limit_versions > 0:
        versions = versions[:limit_versions]
    if not versions:
        raise SystemExit("未解析到任何可用版本，请检查 GitHub API 返回")
    for v in versions:
        v["buildNumber"] = "1"

    latest = versions[0]
    source = {
        "name": SOURCE_NAME,
        "identifier": IDENTIFIER,
        "subtitle": "Facet — iOS 系统美化与隐藏开关工具箱",
        "description": (
            "Facet 的非官方侧载源，由社区自动构建，直接转发 GitHub Releases 官方产物。\n\n"
            "Facet 支持钱包卡面、自定义图标、角标、状态栏覆盖、相机隐藏开关、系统调整、"
            "通话录音提示音、快捷指令与 iOS 18+ 控制中心小组件，兼容 iOS 16.0–27.3 RC。\n\n"
            "安装前请确认：使用通配符证书（Wildcard）或与 com.huami.facet 匹配的 App ID；"
            "侧载后需在 Facet 内按提示授权。本应用会修改系统级文件，操作前务必备份设备。"
        ),
        "iconURL": f"{base_url}assets/icon-1024.png",
        "headerURL": f"{base_url}assets/header.png",
        "tintColor": TINT,
        "website": f"https://github.com/{OWNER}/{REPO}",
        "apps": [
            {
                "beta": False,
                "name": "Facet",
                "bundleIdentifier": BUNDLE_ID,
                "developerName": "huamidev (huami1314)",
                "subtitle": "钱包卡面 · 状态栏 · 系统调整 · 相机隐藏开关",
                "localizedDescription": (
                    "iOS 16.0–27.3 的系统美化与隐藏功能工具箱。\n\n"
                    "**注意**：本应用通过 hotd0g 漏洞直接读写系统目录，属于高风险操作。"
                    "首次运行请阅读应用内免责声明，并做好设备备份。"
                ),
                "iconURL": f"{base_url}assets/icon-1024.png",
                "tintColor": TINT,
                "category": "utilities",
                "screenshotURLs": [
                    f"{base_url}assets/shot-tools.png",
                    f"{base_url}assets/shot-statusbar.png",
                    f"{base_url}assets/shot-about.png",
                ],
                "version": latest["version"],
                "versionDate": latest["date"],
                "versionDescription": latest["localizedDescription"],
                "downloadURL": latest["downloadURL"],
                "size": latest["size"],
                "versions": versions,
            }
        ],
        "news": [
            {
                "title": f"Facet {latest['version']} 已发布",
                "identifier": f"facet-{latest['version']}",
                "caption": "点击查看更新内容",
                "date": latest["date"],
                "tintColor": TINT,
                "notify": True,
                "url": f"https://github.com/{OWNER}/{REPO}/releases/tag/v{latest['version']}",
            }
        ],
    }

    payload = json.dumps(source, ensure_ascii=False, indent=2)
    os.makedirs(os.path.dirname(os.path.abspath(out_path)) or ".", exist_ok=True)
    with open(out_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(payload + "\n")

    print(f"[ok] 写入 {out_path}")
    print(f"[ok] 版本数 {len(versions)}，最新 {latest['version']} ({latest['date']})")
    print(f"[ok] 大小 {os.path.getsize(out_path)} 字节")
    return source


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="", help="源 JSON 与静态资源的公网根地址")
    ap.add_argument("--out", default="facet.json", help="输出路径")
    ap.add_argument("--limit", type=int, default=0, help="最多保留多少个历史版本（0 表示全部）")
    args = ap.parse_args()

    base = args.base_url or os.environ.get("SOURCE_BASE_URL", "")
    if base:
        base = base.rstrip("/") + "/"
    else:
        print("[info] 未指定 --base-url，输出相对 URL（随 facet.json 位置解析）", file=sys.stderr)

    build(base, args.out, args.limit)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
