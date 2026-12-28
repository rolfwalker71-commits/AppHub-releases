#!/usr/bin/env python3
"""Builds index.json for the App-Hub from catalog.json and the newest GitHub releases.

Package name, versionCode, minSdk and signing certificate are read from the APK itself.
The first certificate seen per app is pinned in pins.json. If a later release has another
package name or certificate, the previous entry stays in the index and the run fails.
"""
import hashlib, io, json, os, re, subprocess, sys, tempfile, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

TOKEN = os.environ.get("GITHUB_TOKEN", "")
MAX_APK = 300 * 1024 * 1024


def tool(name):
    tools = sorted((Path(os.environ["ANDROID_HOME"]) / "build-tools").glob(f"*/{name}"),
                   key=lambda p: [int(x) for x in re.findall(r"\d+", p.parent.name)])
    return str(tools[-1])


def get(url, api=False):
    req = urllib.request.Request(url, headers={"User-Agent": "apphub-index"})
    if api:
        req.add_header("Accept", "application/vnd.github+json")
        if TOKEN:
            req.add_unredirected_header("Authorization", f"Bearer {TOKEN}")
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read(MAX_APK)


def load(path, default):
    p = Path(path)
    return json.loads(p.read_text("utf-8")) if p.exists() else default


def dump(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", "utf-8")


def code_of(name):
    m = re.findall(r"(\d{10})(?!\d)", name)
    return int(m[-1]) if m else 0


def pick(releases, pattern):
    """Newest published release: highest 10-digit build number in the APK name."""
    best = None
    for rel in releases:
        if rel["draft"] or rel["prerelease"]:
            continue
        for a in rel["assets"]:
            if re.search(pattern, a["name"]) and code_of(a["name"]):
                if best is None or code_of(a["name"]) > code_of(best[1]["name"]):
                    best = (rel, a)
    return best


def inspect(apk):
    badging = subprocess.run([tool("aapt2"), "dump", "badging", apk], check=True, capture_output=True, text=True).stdout
    pkg = re.search(r"^package: name='([^']+)' versionCode='(\d+)' versionName='([^']*)'", badging, re.M)
    sdk = re.search(r"^(?:minSdkVersion|sdkVersion):'(\d+)'", badging, re.M)
    certs = subprocess.run([tool("apksigner"), "verify", "--print-certs", apk], check=True, capture_output=True, text=True).stdout
    cert = re.search(r"certificate SHA-256 digest: ([0-9a-f]{64})", certs)
    return dict(pkg=pkg[1], code=int(pkg[2]), version=pkg[3], minSdk=int(sdk[1]), cert=cert[1])


def icon(app, rel):
    out = Path("icons") / f"{app['id']}.png"
    asset = next((a for n in ("icon.png", "AppIcon.png") for a in rel["assets"] if a["name"] == n), None)
    if asset:
        from PIL import Image
        img = Image.open(io.BytesIO(get(asset["browser_download_url"]))).convert("RGBA")
        img.thumbnail((192, 192))
        out.parent.mkdir(exist_ok=True)
        img.save(out, optimize=True)
    return str(out) if out.exists() else ""


def entry(app, old, pin):
    rels = json.loads(get(f"https://api.github.com/repos/{app['repo']}/releases?per_page=30", api=True))
    found = pick(rels, app["apk"])
    if not found:
        return None, None
    rel, asset = found
    sha = (asset.get("digest") or "").removeprefix("sha256:")
    if old and sha and old["sha256"] == sha:
        facts = {k: old[k] for k in ("pkg", "code", "version", "minSdk", "cert", "sha256", "icon")}
    else:
        data = get(asset["browser_download_url"])
        real = hashlib.sha256(data).hexdigest()
        if sha and sha != real:
            raise ValueError("checksum differs from GitHub")
        with tempfile.NamedTemporaryFile(suffix=".apk") as f:
            f.write(data)
            f.flush()
            facts = inspect(f.name)
        if pin and (pin["pkg"], pin["cert"]) != (facts["pkg"], facts["cert"]):
            raise ValueError(f"package or certificate changed: {facts['pkg']} {facts['cert']}")
        facts.update(sha256=real, icon=icon(app, rel))
    base = {k: app[k] for k in ("id", "name", "desc", "group", "family", "repo")}
    base.update(device=app.get("device", "phone"), self=app.get("self", False), **facts, size=asset["size"],
                url=asset["browser_download_url"], published=rel["published_at"], notes=(rel["body"] or "").strip()[:4000])
    return base, dict(pkg=facts["pkg"], cert=facts["cert"])


def main():
    catalog = load("catalog.json", {})["apps"]
    old = load("index.json", {"apps": []})
    pins = load("pins.json", {})
    before = {a["id"]: a for a in old["apps"]}
    problems, apps = [], []

    def work(app):
        try:
            return entry(app, before.get(app["id"]), pins.get(app["id"]))
        except Exception as e:  # one broken app must not hide the others
            detail = getattr(e, "stderr", "") or ""
            problems.append(f"{app['id']}: {e} {detail}".strip())
            return before.get(app["id"]), None

    with ThreadPoolExecutor(4) as pool:
        for app, (e, pin) in zip(catalog, pool.map(work, catalog)):
            if e is None:
                print(f"{app['id']}: no release")
                continue
            apps.append(e)
            if pin:
                pins.setdefault(app["id"], pin)
            print(f"{e['id']}: {e['version']} ({e['code']})")
    if apps != old["apps"]:
        dump("index.json", {"schema": 1, "apps": apps})
    dump("pins.json", dict(sorted(pins.items())))
    for p in problems:
        print(f"::error::{p}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
