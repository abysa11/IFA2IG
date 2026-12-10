---
name: ifa2ig
description: IFA2IG — Infinity Free AI Image Generator. Use whenever the user asks to create, generate, draw, render or edit an image, picture, illustration, photo, hero image, icon, logo, banner or other visual asset (in any language, e.g. "создай изображение", "сгенерируй картинку", "нарисуй", "отредактируй это изображение"). Picks the best free generator among installed MCP servers, falls back automatically on errors or exhausted free quota, and saves results to ./generated-assets/.
---

# IFA2IG — Infinity Free AI Image Generator

Generate images using **only free tiers**. Never pick a paid model, never top up credits, never rotate accounts or bypass limits. If every free option is unavailable, say so plainly.

Helper (stdlib Python, no install): `H=~/.claude/skills/ifa2ig/scripts/ifa2ig.py`
- `python3 $H status` — which providers are ready / cooling down / missing keys
- `python3 $H cooldown <provider> <seconds> <reason>` — record a failure from an MCP tool
- `python3 $H gen <provider> "<prompt>" WxH <name>` / `chain "<prompt>" WxH <name>` — REST fallbacks
- `python3 $H verify <file>` — confirm a saved file is a real image (uses macOS `sips`)

Keys live in `~/.config/ifa2ig/keys.env` (never print them).

## 1. Don't ask, decide
Infer type, aspect ratio and count from the request. Ask only if the subject itself is missing. Default 1 image, 1024×1024; "hero"/"16:9" → 1344×768 (or 1024×576); "portrait/9:16/story" → 768×1344; "4:3" → 1024×768.

## 2. Write the prompt
Translate to English. One concrete sentence of subject + setting, then style, lighting, composition, camera/medium. No filler words ("masterpiece", "8k"). For text in the image, put the exact words in quotes and keep it short.

## 3. Provider chain (run `python3 $H status` first, skip anything in cooldown)
Try in order; stop at the first success. Tool names are prefixed `mcp__<server>__`.

| # | Provider (cooldown id) | How | Free limit (verified 2026-12-10) |
|---|---|---|---|
| 1 | **nectar** — Pollinations with free key (`mcp:nectar`) | `pollinations_generate_image`, `pollinations_edit_image` (a 403 from `pollinations_check_balance` only means the key lacks the usage permission — ignore it, it is not a generation error) | Free daily "pollen" grant on a free account. Use only models with `paid_only: false`. |
| 2 | **huggingface** — official HF MCP (`mcp:huggingface`) | image Space tools it exposes (e.g. FLUX.1-schnell, Qwen-Image; names like `gr1_..._infer`) | Free HF account ZeroGPU quota (resets daily). |
| 3 | **cloudflare** REST via helper (`cloudflare`) | `python3 $H gen cloudflare ...` | 10,000 neurons/day free (~170 FLUX-schnell 1024² images). |
| 4 | **pollinations-key** REST via helper | `IFA2IG_POLLI_MODEL=<model> python3 $H gen pollinations-key ...` | Same pollen as #1; use when nectar MCP is down. |
| 5 | **together** REST via helper | `python3 $H gen together ...` | `FLUX.1-schnell-Free` model; free status not guaranteed by Together. |
| 6 | **pollinations** — anonymous MCP (`mcp:pollinations`) | `generateImage` with `model: "sana"` | No key. 1 image / 45 s per IP, Sana model, watermark. Last resort. |

If a provider has no key configured (helper returns `no_key`, or an MCP server isn't connected / needs auth), skip it silently and continue.

## 4. Model choice by image type (within free models only)
Tested on the free balance (2026-12-10, same prompt): **`klein` (FLUX.2 klein 4B) is clearly the best** — realistic textures, correct proportions. `zimage` (Z-Image Turbo) is decent but sterile. `flux` (FLUX.1 schnell) looks plastic, with broken geometry: use only as a fallback.
Too expensive for the free balance (402 INSUFFICIENT_BALANCE, ~$0.25/image): `microsoft/mai-image-*`, `flux-2-flex`. Never use them. `kontext` (0.03 pollen) may or may not fit. Never use a model whose `paid_only` is true.

| Type | First choice | Then |
|---|---|---|
| Photorealism, interiors, people, products, ads, hero images | `klein` | `zimage` → HF FLUX/Qwen → Cloudflare FLUX → `flux` |
| Illustration, concept art | `klein` (name the medium: "gouache illustration", "flat vector") | `zimage` → HF → `flux` |
| UI graphics, icons, flat assets | `klein` + "flat vector style, plain solid background, centered" | `zimage` |
| Logos / text in image | HF Qwen-Image (best text) if available, else `klein` | `zimage`. **Always inspect** spelling and geometry; regenerate once if wrong, then tell the user. |
| Edit an existing image | nectar `pollinations_edit_image` with `kontext`, then `klein` (source must be a public URL) | tell the user if no free editor is available |

**Prompt quality matters as much as the model.** Write it like a photo brief: subject and place, a few concrete materials, light ("soft natural daylight"), camera ("full-frame, 35mm lens, eye level"), genre ("editorial architecture photography"). Ask for "realistic textures and proportions". Avoid stacked adjectives.

## 5. Errors → fallback
After each failed MCP call, classify and record it, then move to the next provider:

| Signal | Action |
|---|---|
| HTTP 429, or 402 with `FREE_LIMIT` | `cooldown <id> <Retry-After or 60>` → next |
| 402 `INSUFFICIENT_BALANCE` on one model | the model is too expensive, not the provider exhausted: retry once on the same provider with a cheaper model (`klein` → `zimage` → `flux`). Only if `flux` also fails → `cooldown <id> 86400 quota` → next |
| 402 / "insufficient pollen" / "quota" / "exceeded" | `cooldown <id> 86400 quota` (until reset) → next |
| 502, 503, 504, timeout, network error, model unavailable | retry **once** only if it was a timeout/network error, else `cooldown <id> 300` → next |
| 401 / 403 | `cooldown <id> 86400 auth` → next, and tell the user the key is wrong. Never retry. |
| 400 (bad prompt / size) | fix the parameters once on the same provider, then move on |

The helper does the same automatically for its REST providers and honours `Retry-After`. Never resend a request that already succeeded; after a success, stop the chain (no duplicate images).

## 6. Saving and checking
- Save to `./generated-assets/` in the current project. MCP args: nectar `output_dir: "./generated-assets"`, `filename_prefix: "<slug>"` (edit tool takes the source in `image`); anonymous pollinations `outputPath: "./generated-assets"`. The helper saves there itself.
- File names: short kebab slug of the subject + timestamp, e.g. `coffee-shop-hero-20261210-1530`. Never reuse an existing name.
- Keep the original resolution; don't recompress.
- Run `python3 $H verify <file>` on every result. If it fails, delete the file and treat it as a provider error.
- If an MCP returned only an image (no file) and a URL, download the URL with `curl -sf -o <file>`.

## 7. Report back
Show the image (Read the file), then one line per image: path, provider, model, resolution. For batches ("5 illustrations"), keep one style line shared across prompts and spread requests across providers if you hit rate limits. If all providers fail, list each provider and why (cooldown / no key / quota), and the earliest time one becomes available.
