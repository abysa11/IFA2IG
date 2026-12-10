#!/usr/bin/env python3
"""IFA2IG helper: provider cooldowns, REST fallbacks, image verification.

Stdlib only. Keys: ~/.config/ifa2ig/keys.env. State: ~/.config/ifa2ig/state.json.
Commands:
  status                          show cooldowns and which keys are configured
  available <provider>            exit 0 if provider is not cooling down
  cooldown <provider> <sec> <why> record a cooldown (use after an MCP error)
  clear [provider]                drop cooldowns
  gen <provider> <prompt> [WxH] [name]   one REST attempt, saves to ./generated-assets
  chain <prompt> [WxH] [name]     try REST providers in order, skipping cooldowns
  verify <file>                   check the file is a real image, print size
Testing: IFA2IG_MOCK="cloudflare=429,pollinations-anon=503" simulates errors
without any network call.
"""
import base64, datetime as dt, json, os, re, ssl, subprocess, sys, time, urllib.error, urllib.parse, urllib.request

CFG = os.path.expanduser("~/.config/ifa2ig")
STATE = os.path.join(CFG, "state-mock.json" if os.environ.get("IFA2IG_MOCK") else "state.json")
OUT = os.path.abspath(os.environ.get("IFA2IG_OUT", "generated-assets"))
# Ordered by image quality first, then by how generous the free quota is.
REST_ORDER = ["pollinations-key", "cloudflare-klein", "zhipu", "together", "cloudflare", "replicate", "pollinations-anon"]
# Only models that Pollinations marks paid_only=false (paid by free daily pollen).
POLLI_FREE = {"klein", "zimage", "flux", "kontext"}


def keys():
    k = {}
    p = os.path.join(CFG, "keys.env")
    if os.path.exists(p):
        for line in open(p):
            m = re.match(r"\s*([A-Z_]+)\s*=\s*(.*?)\s*$", line)
            if m and m.group(2) and not line.lstrip().startswith("#"):
                k[m.group(1)] = m.group(2).strip("'\"")
    k.update({x: os.environ[x] for x in os.environ if x in k or x.endswith("_API_KEY") or x.startswith("CLOUDFLARE_")})
    return k


def load():
    try:
        return json.load(open(STATE))
    except Exception:
        return {}


def save(s):
    os.makedirs(CFG, exist_ok=True)
    json.dump(s, open(STATE, "w"), indent=1)


def until_utc_midnight():
    n = dt.datetime.now(dt.timezone.utc)
    return int((n.replace(hour=0, minute=0, second=0, microsecond=0) + dt.timedelta(days=1) - n).total_seconds()) + 60


def set_cooldown(p, sec, why):
    s = load()
    s[p] = {"until": time.time() + int(sec), "why": why}
    save(s)


def cooling(p):
    e = load().get(p)
    return e if e and e["until"] > time.time() else None


def classify(code, body, retry_after):
    """-> (kind, cooldown_seconds). kind: rate_limit|quota|auth|unavailable|bad_request"""
    b = (body or "").lower()
    if code == 402 and "free_limit" in b:
        return "rate_limit", retry_after or 45
    if '"1113"' in b or "余额" in b:  # Zhipu: no balance, sent as HTTP 429
        return "quota", until_utc_midnight()
    if code == 429:
        return "rate_limit", retry_after or 60
    if code == 402 or "quota" in b or "insufficient" in b or "exceeded" in b or "billing" in b \
            or '"1113"' in b or "余额" in b:  # Zhipu 1113 = no balance
        return "quota", until_utc_midnight()
    if code in (401, 403):
        return "auth", 24 * 3600  # wrong key: do not retry, tell the user
    if code in (500, 502, 503, 504, 0):
        return "unavailable", retry_after or 300
    return "bad_request", 0


def _ssl_ctx():
    # python.org builds on macOS ship without CA certs; fall back to the system bundle.
    ctx = ssl.create_default_context()
    if not ctx.get_ca_certs() and os.path.exists("/etc/ssl/cert.pem"):
        ctx.load_verify_locations("/etc/ssl/cert.pem")
    return ctx


SSL = _ssl_ctx()


def http(url, data=None, headers=None, timeout=120, body=None, ctype=None):
    payload = body if body is not None else (json.dumps(data).encode() if data else None)
    req = urllib.request.Request(url, data=payload, headers=headers or {})
    if payload is not None:
        req.add_header("Content-Type", ctype or "application/json")
    req.add_header("User-Agent", "ifa2ig/1.0")
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=SSL) as r:
            return r.status, r.read(), r.headers.get("Content-Type", ""), None
    except urllib.error.HTTPError as e:
        ra = e.headers.get("Retry-After")
        return e.code, e.read(), "", int(ra) if ra and ra.isdigit() else None
    except Exception as e:  # timeout, DNS, connection reset
        return 0, str(e).encode(), "", None


def multipart(fields):
    b = "ifa2ig" + str(int(time.time() * 1000))
    body = "".join(f'--{b}\r\nContent-Disposition: form-data; name="{n}"\r\n\r\n{v}\r\n' for n, v in fields.items())
    return (body + f"--{b}--\r\n").encode(), f"multipart/form-data; boundary={b}"


def aspect(w, h):
    r = w / h
    return min(["1:1", "16:9", "9:16", "4:3", "3:4", "3:2", "2:3"],
               key=lambda a: abs(r - int(a.split(":")[0]) / int(a.split(":")[1])))


# Replicate "Try for Free" collection models (limited free runs, count not published).
REPLICATE_FREE = {"google/imagen-4", "black-forest-labs/flux-1.1-pro", "ideogram-ai/ideogram-v3-turbo",
                  "black-forest-labs/flux-kontext-pro"}


def call(provider, prompt, w, h, k):
    if provider == "cloudflare-klein":
        url = f"https://api.cloudflare.com/client/v4/accounts/{k['CLOUDFLARE_ACCOUNT_ID']}/ai/run/@cf/black-forest-labs/flux-2-klein-4b"
        body, ct = multipart({"prompt": prompt, "width": w, "height": h})
        return "flux-2-klein-4b", http(url, headers={"Authorization": "Bearer " + k["CLOUDFLARE_API_TOKEN"]}, body=body, ctype=ct)
    if provider == "zhipu":
        size = min(["1024x1024", "768x1344", "1344x768", "864x1152", "1152x864", "1440x720", "720x1440"],
                   key=lambda s: abs(int(s.split("x")[0]) / int(s.split("x")[1]) - w / h))
        return "cogview-3-flash", http("https://open.bigmodel.cn/api/paas/v4/images/generations",
            {"model": "cogview-3-flash", "prompt": prompt, "size": size}, {"Authorization": "Bearer " + k["ZHIPU_API_KEY"]})
    if provider == "replicate":
        model = os.environ.get("IFA2IG_REPLICATE_MODEL", "google/imagen-4")
        if model not in REPLICATE_FREE:
            sys.exit(f"model {model} is not in the Try-for-Free list {sorted(REPLICATE_FREE)}")
        return model, http(f"https://api.replicate.com/v1/models/{model}/predictions",
            {"input": {"prompt": prompt, "aspect_ratio": aspect(w, h)}},
            {"Authorization": "Bearer " + k["REPLICATE_API_TOKEN"], "Prefer": "wait"}, timeout=180)
    if provider == "pollinations-anon":
        q = urllib.parse.urlencode({"width": w, "height": h, "nologo": "true", "private": "true"})
        return "sana", http(f"https://image.pollinations.ai/prompt/{urllib.parse.quote(prompt)}?{q}")
    if provider == "pollinations-key":
        model = os.environ.get("IFA2IG_POLLI_MODEL", "klein")
        if model not in POLLI_FREE:
            sys.exit(f"model {model} is not in the free list {sorted(POLLI_FREE)}")
        q = urllib.parse.urlencode({"model": model, "width": w, "height": h, "nologo": "true", "private": "true"})
        return model, http(f"https://gen.pollinations.ai/image/{urllib.parse.quote(prompt)}?{q}",
                           headers={"Authorization": "Bearer " + k["POLLINATIONS_API_KEY"]})
    if provider == "cloudflare":
        url = f"https://api.cloudflare.com/client/v4/accounts/{k['CLOUDFLARE_ACCOUNT_ID']}/ai/run/@cf/black-forest-labs/flux-1-schnell"
        return "flux-1-schnell", http(url, {"prompt": prompt, "steps": 4}, {"Authorization": "Bearer " + k["CLOUDFLARE_API_TOKEN"]})
    if provider == "together":
        return "FLUX.1-schnell-Free", http("https://api.together.xyz/v1/images/generations",
            {"model": "black-forest-labs/FLUX.1-schnell-Free", "prompt": prompt, "width": w, "height": h,
             "steps": 4, "n": 1, "response_format": "b64_json"}, {"Authorization": "Bearer " + k["TOGETHER_API_KEY"]})
    sys.exit(f"unknown provider {provider}")


CF = ["CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN"]
NEEDS = {"pollinations-key": ["POLLINATIONS_API_KEY"], "cloudflare-klein": CF, "cloudflare": CF,
         "together": ["TOGETHER_API_KEY"], "zhipu": ["ZHIPU_API_KEY"], "replicate": ["REPLICATE_API_TOKEN"],
         "pollinations-anon": []}


def to_bytes(status, raw, ctype):
    if ctype.startswith("image/"):
        return raw
    j = json.loads(raw)
    if "status" in j and "output" in j:  # Replicate prediction
        if j["status"] != "succeeded":
            raise RuntimeError(f"replicate status {j['status']}: {j.get('error')}")
        out = j["output"]
        url = out[0] if isinstance(out, list) else out
    else:
        d = (j.get("data") or [{}])[0]
        b64 = (j.get("result") or {}).get("image") or d.get("b64_json")
        if b64:
            return base64.b64decode(b64)
        url = d.get("url")
    s, data, _, _ = http(url, timeout=120)
    if s != 200:
        raise RuntimeError(f"download failed HTTP {s}")
    return data


def unique_path(name, ext):
    os.makedirs(OUT, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "-", (name or "image").lower()).strip("-")[:48] or "image"
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    p, i = os.path.join(OUT, f"{slug}-{stamp}.{ext}"), 2
    while os.path.exists(p):
        p, i = os.path.join(OUT, f"{slug}-{stamp}-{i}.{ext}"), i + 1
    return p


def verify(path):
    r = subprocess.run(["sips", "-g", "pixelWidth", "-g", "pixelHeight", "-g", "format", path], capture_output=True, text=True)
    vals = dict(re.findall(r"(pixelWidth|pixelHeight|format):\s*(\S+)", r.stdout))
    if r.returncode or "pixelWidth" not in vals:
        return None
    return {"width": int(vals["pixelWidth"]), "height": int(vals["pixelHeight"]), "format": vals.get("format")}


def gen(provider, prompt, size="1024x1024", name=None):
    k = keys()
    if cooling(provider):
        return {"ok": False, "provider": provider, "kind": "cooldown", "detail": cooling(provider)}
    missing = [x for x in NEEDS[provider] if not k.get(x)]
    if missing:
        return {"ok": False, "provider": provider, "kind": "no_key", "detail": missing}
    w, h = (int(x) for x in size.lower().split("x"))
    mock = dict(x.split("=") for x in os.environ.get("IFA2IG_MOCK", "").split(",") if "=" in x)
    attempts = 2  # one extra try only for network errors / timeouts
    for a in range(attempts):
        if provider in mock:
            model, (status, raw, ctype, ra) = "mock", (int(mock[provider]), b'{"mock":true}', "", None)
        else:
            model, (status, raw, ctype, ra) = call(provider, prompt, w, h, k)
        if status in (200, 201):
            try:
                data = to_bytes(status, raw, ctype)
            except Exception as e:  # provider said OK but gave no usable image
                set_cooldown(provider, 300, f"no image: {e}")
                return {"ok": False, "provider": provider, "kind": "unavailable", "detail": str(e)[:300]}
            ext = "png" if data[:4] == b"\x89PNG" else "webp" if data[8:12] == b"WEBP" else "jpg"
            path = unique_path(name or prompt, ext)
            open(path, "wb").write(data)
            info = verify(path)
            if not info:
                os.remove(path)
                return {"ok": False, "provider": provider, "kind": "bad_image"}
            return {"ok": True, "provider": provider, "model": model, "file": path, **info}
        kind, cd = classify(status, raw.decode("utf-8", "replace"), ra)
        if status == 0 and a + 1 < attempts:
            time.sleep(3)
            continue
        if cd:
            set_cooldown(provider, cd, f"{kind} (HTTP {status})")
        return {"ok": False, "provider": provider, "kind": kind, "http": status, "cooldown_s": cd,
                "detail": raw.decode("utf-8", "replace")[:300]}


def main(a):
    cmd = a[0] if a else "status"
    if cmd == "status":
        k = keys()
        for p in REST_ORDER + ["mcp:nectar", "mcp:huggingface", "mcp:pollinations"]:
            c = cooling(p)
            key = "n/a" if p.startswith("mcp:") else ("ok" if all(k.get(x) for x in NEEDS[p]) else "missing key")
            print(f"{p:20} key={key:12} " + (f"COOLDOWN {int(c['until'] - time.time())}s ({c['why']})" if c else "ready"))
    elif cmd == "available":
        sys.exit(1 if cooling(a[1]) else 0)
    elif cmd == "cooldown":
        set_cooldown(a[1], int(a[2]), " ".join(a[3:]) or "manual")
    elif cmd == "clear":
        s = load()
        [s.pop(p, None) for p in (a[1:] or list(s))]
        save(s)
    elif cmd == "gen":
        print(json.dumps(gen(a[1], a[2], *(a[3:5])), ensure_ascii=False))
    elif cmd == "chain":
        tried = []
        for p in REST_ORDER:
            r = gen(p, a[1], *(a[2:4]))
            tried.append({x: r.get(x) for x in ("provider", "kind", "http")})
            if r["ok"]:
                r["tried"] = tried
                print(json.dumps(r, ensure_ascii=False))
                return
        print(json.dumps({"ok": False, "kind": "all_failed", "tried": tried}, ensure_ascii=False))
        sys.exit(2)
    elif cmd == "verify":
        r = verify(a[1])
        print(json.dumps(r) if r else "NOT AN IMAGE")
        sys.exit(0 if r else 1)


if __name__ == "__main__":
    main(sys.argv[1:])
