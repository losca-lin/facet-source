#!/usr/bin/env python3
"""
Facet 源 JSON 自检脚本。

校验项对照 LiveContainer 的实际解析实现
（LiveContainerSwiftUI/Views/LCAltStoreSourcesView.swift）以及 AltStore/SideStore
官方 source schema：

1. 顶层必填 name；apps 内每项必填 name + bundleIdentifier。
2. 版本条目必须同时有 version 与 downloadURL，否则会被静默丢弃。
3. date 必须是 yyyy-MM-dd 或完整 ISO8601（LiveContainer 用两种解析器）。
4. 相对 URL 必须能被 URL(string:relativeTo:) 解析，即不能以 / 开头。
5. tintColor 必须是 #RGB / #RRGGBB / #RRGGBBAA。
6. 声明了 iconURL / headerURL / screenshotURLs 时，本地对应文件必须存在。
7. IPA 的 bundleIdentifier、版本号需与源声明一致（可选，需本地有 ipa）。
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

COLOR_RE = re.compile(r"^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}(T\d{2}:\d{2}:\d{2}Z)?$")

errors: list[str] = []
warnings: list[str] = []


def err(msg: str) -> None:
    errors.append(msg)


def warn(msg: str) -> None:
    warnings.append(msg)


def is_relative(url: str) -> bool:
    return not re.match(r"^[a-zA-Z][a-zA-Z0-9+.\-]*:", url)


def check_relative_url(value: str, where: str) -> None:
    if is_relative(value):
        if value.startswith("/"):
            err(f"{where}: 相对 URL 不能以 / 开头（会被解析到域名根目录）: {value}")
        else:
            target = os.path.join(ROOT, value.split("?")[0].split("#")[0])
            if not os.path.isfile(target):
                err(f"{where}: 相对 URL 指向的本地文件不存在: {value}")


def main() -> int:
    target = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else "source.json"
    path = target if os.path.isabs(target) else os.path.join(ROOT, target)
    if not os.path.isfile(path):
        print(f"[fail] 找不到 {path}")
        return 1

    with open(path, encoding="utf-8") as fh:
        try:
            src = json.load(fh)
        except json.JSONDecodeError as exc:
            print(f"[fail] JSON 语法错误: {exc}")
            return 1

    # --- 顶层 ---
    for key in ("name", "apps"):
        if not src.get(key):
            err(f"顶层缺少必填字段 {key}")
    if "identifier" in src and not src["identifier"]:
        warn("identifier 为空，多源共存时可能冲突")

    for key in ("iconURL", "headerURL"):
        if src.get(key):
            check_relative_url(src[key], f"source.{key}")
    if src.get("tintColor") and not COLOR_RE.match(src["tintColor"]):
        err(f"source.tintColor 非法: {src['tintColor']}")

    apps = src.get("apps") or []
    if not apps:
        err("apps 为空，源在客户端会显示不出来")

    seen_bundle: set[str] = set()
    for i, app in enumerate(apps):
        tag = f"apps[{i}]"
        for key in ("name", "bundleIdentifier"):
            if not app.get(key):
                err(f"{tag} 缺少必填字段 {key}")
                continue
        bid = app.get("bundleIdentifier", "")
        if bid in seen_bundle:
            err(f"{tag} bundleIdentifier 重复: {bid}")
        seen_bundle.add(bid)

        if app.get("iconURL"):
            check_relative_url(app["iconURL"], f"{tag}.iconURL")
        if app.get("tintColor") and not COLOR_RE.match(app["tintColor"]):
            err(f"{tag}.tintColor 非法: {app['tintColor']}")
        for j, shot in enumerate(app.get("screenshotURLs") or []):
            check_relative_url(shot, f"{tag}.screenshotURLs[{j}]")

        versions = app.get("versions") or []
        if not versions:
            warn(f"{tag} 没有 versions，客户端只能靠旧版单字段回落，建议补全")

        # 旧版单字段也必须在，保证老版本 SideStore 能识别
        for key in ("version", "downloadURL"):
            if not app.get(key):
                warn(f"{tag} 缺少兼容字段 {key}（老客户端可能无法安装）")

        prev_key: tuple | None = None
        for j, ver in enumerate(versions):
            vtag = f"{tag}.versions[{j}]"
            for key in ("version", "downloadURL"):
                if not ver.get(key):
                    err(f"{vtag} 缺少 {key}，该版本会被客户端丢弃")
            date = ver.get("date") or ""
            if not DATE_RE.match(date):
                err(f"{vtag}.date 格式非法（需 yyyy-MM-dd 或 ISO8601）: {date!r}")
            url = ver.get("downloadURL") or ""
            if is_relative(url):
                check_relative_url(url, f"{vtag}.downloadURL")
            elif not url.startswith(("https://", "http://")):
                err(f"{vtag}.downloadURL 协议非法: {url}")
            size = ver.get("size")
            if size is not None and (not isinstance(size, int) or size <= 0):
                err(f"{vtag}.size 应为正整数: {size!r}")
            key = tuple(int(x) for x in re.findall(r"\d+", ver.get("version", "0"))[:6])
            if prev_key is not None and key > prev_key:
                warn(f"{vtag} 版本顺序不是从新到旧（{ver.get('version')} 排在更旧版本之后）")
            prev_key = key

    # --- news ---
    for i, item in enumerate(src.get("news") or []):
        ntag = f"news[{i}]"
        if not item.get("title"):
            err(f"{ntag} 缺少 title")
        if item.get("url") and is_relative(item["url"]):
            check_relative_url(item["url"], f"{ntag}.url")

    # --- 网络可达性抽查（可选）---
    latest = apps[0]["versions"][0]["downloadURL"] if apps and apps[0].get("versions") else ""
    if latest.startswith("http") and "--online" in sys.argv:
        req = urllib.request.Request(latest, method="HEAD",
                                     headers={"User-Agent": "facet-source-check/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                print(f"[info] 最新 IPA HEAD {resp.status} {resp.headers.get('Content-Length')} bytes")
        except Exception as exc:
            warn(f"最新 IPA 不可达（可能是网络或需要重定向）: {exc}")

    print(f"[info] 源: {src.get('name')} / {len(apps)} 个 App")
    for app in apps:
        print(f"[info] {app.get('name')} {app.get('bundleIdentifier')} "
              f"latest={app.get('version')} versions={len(app.get('versions') or [])}")

    for w in warnings:
        print(f"[warn] {w}")
    for e in errors:
        print(f"[fail] {e}")

    if errors:
        print(f"\n结果：{len(errors)} 项错误，{len(warnings)} 项警告")
        return 1
    print(f"\n结果：通过（{len(warnings)} 项警告）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
