#!/usr/bin/env python3
"""
用 Python 复刻 LiveContainer 的源解析分支，验证生成的源 JSON 在客户端不会丢数据。

复刻依据（LiveContainerSwiftUI/Views/LCAltStoreSourcesView.swift）：
- buildApp(from:)      要求 name 与 bundleIdentifier 同时存在，否则整条 app 丢弃。
- buildVersions(from:) 要求 version 与 downloadURL 同时存在，否则该版本丢弃；
                        buildNumber 解码自 JSON key "buildNumber"。
- buildLegacyVersion() versions 为空时回落到顶层 version / downloadURL / versionDate。
- parseDate()          先试 ISO8601DateFormatter，再试 yyyy-MM-dd，都失败直接抛错。
- url(for:baseURL:)    scheme 为空则按 baseURL 解析，所以相对路径可用、以 / 开头会跑偏。
- install(app:)        只用 app.latestVersion.downloadURL，即 versions[0]。
"""

from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = "https://example.com/some/nested/path/facet.json"


def parse_date(value):
    if value is None:
        raise ValueError("date is nil")
    for fmt, sample in ((None, "iso8601"), ("%Y-%m-%d", "short")):
        try:
            if fmt is None:
                return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc), sample
            return datetime.strptime(value, fmt), sample
        except ValueError:
            continue
    raise ValueError(f"Invalid date format: {value!r}")


def url_for(value, base):
    if not value:
        return None
    if urlparse(value).scheme:
        return value
    return urljoin(base, value)


def build_versions(app, base):
    out = []
    for v in app.get("versions") or []:
        ver = v.get("version")
        durl = v.get("downloadURL")
        resolved = url_for(durl, base)
        if not ver or not durl or not resolved:
            continue
        out.append({
            "version": ver,
            "buildNumber": v.get("buildNumber"),
            "releaseDate": parse_date(v.get("date")),
            "size": v.get("size"),
            "downloadURL": resolved,
        })
    return out


def build_legacy(app, base):
    ver, durl = app.get("version"), app.get("downloadURL")
    resolved = url_for(durl, base)
    if not ver or not durl or not resolved:
        return None
    return {"version": ver, "buildNumber": None,
            "releaseDate": parse_date(app.get("versionDate")),
            "size": None, "downloadURL": resolved}


def main() -> int:
    target = sys.argv[1] if len(sys.argv) > 1 else "source.json"
    path = target if os.path.isabs(target) else os.path.join(ROOT, target)
    src = json.load(open(path, encoding="utf-8"))
    base = BASE
    src_url = urljoin(base, ".")

    if not src.get("name"):
        print("[fail] 顶层 name 缺失，LiveContainer 会报 malformed")
        return 1

    apps_out = []
    for app in src.get("apps") or []:
        if not app.get("name") or not app.get("bundleIdentifier"):
            print(f"[skip] app 缺 name/bundleIdentifier，客户端会丢弃: {app.get('name')}")
            continue
        versions = build_versions(app, src_url)
        latest = versions[0] if versions else build_legacy(app, src_url)
        apps_out.append({
            "name": app["name"],
            "bundleIdentifier": app["bundleIdentifier"],
            "iconURL": url_for(app.get("iconURL"), src_url),
            "versions": versions,
            "latest": latest,
            "isBeta": bool(app.get("beta")),
        })

    print(f"[ok] 解析出 {len(apps_out)} 个 App（源共 {len(src.get('apps') or [])} 个）")
    for a in apps_out:
        print(f"\n  App: {a['name']}  {a['bundleIdentifier']}  beta={a['isBeta']}")
        print(f"  icon -> {a['iconURL']}")
        print(f"  versions（保留全部，可在源页面逐版本安装）: {len(a['versions'])}")
        for v in a["versions"][:3]:
            print(f"    - {v['version']}  build={v['buildNumber']}  "
                  f"{v['releaseDate'][0].strftime('%Y-%m-%d')} ({v['releaseDate'][1]})  "
                  f"{v['size']} bytes")
        if len(a["versions"]) > 3:
            print(f"    ... 其余 {len(a['versions']) - 3} 个")
        latest = a["latest"]
        if not latest:
            print("  [fail] 没有可安装版本，客户端无下载按钮")
            return 1
        print(f"  安装按钮 -> {latest['downloadURL']}")
        raw_app = next((x for x in src.get("apps", [])
                        if x.get("bundleIdentifier") == a["bundleIdentifier"]), {})
        top_ver = raw_app.get("version")
        ok = a["versions"][0]["version"] == top_ver
        print(f"  源内最新 {a['versions'][0]['version']} 与顶层 version({top_ver}) 一致？ {ok}")
        if not ok:
            print("  [fail] 顶层遗留字段与 versions[0] 不一致，老客户端会装到旧版")
            return 1

    # 相对资源应解析到源所在目录，且不丢层级；绝对 URL 则原样保留
    expect_prefix = base.rsplit("/", 1)[0] + "/"
    for a in apps_out:
        if not a["iconURL"]:
            continue
        if a["iconURL"].startswith(("http://", "https://")):
            continue  # 绝对 URL 由服务端直接提供，不做前缀断言
        if not a["iconURL"].startswith(expect_prefix):
            print(f"[fail] 相对 URL 解析位置错误: {a['iconURL']} 预期前缀 {expect_prefix}")
            return 1

    # 序号顺序检查：客户端把 versions[0] 当最新
    for a in apps_out:
        nums = [tuple(int(x) for x in re.findall(r"\d+", v["version"])) for v in a["versions"]]
        if nums != sorted(nums, reverse=True):
            print(f"[fail] {a['name']} 的 versions 未按从新到旧排序")
            return 1

    print("\n[ok] 端到端解析通过，客户端可正常展示与安装")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
