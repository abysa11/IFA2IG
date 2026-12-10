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

## 3. Quality-ranked chain (run `python3 $H status` first, skip anything in cooldown)
Fall back to the **next-best model**, not just any provider: exhaust a tier before dropping to the next one. Stop at the first success. MCP tool names are prefixed `mcp__<server>__`; helper providers run as `python3 $H gen <id> "<prompt>" WxH <slug>`.

| Tier | Model | Providers, in order (cooldown id) | Free limit (verified 2026-12-10) |
|---|---|---|---|
| A — scarce, top quality | Imagen 4, Ideogram v3 Turbo, FLUX 1.1 Pro, FLUX Kontext Pro | helper `replicate` with `IFA2IG_REPLICATE_MODEL=google/imagen-4` / `ideogram-ai/ideogram-v3-turbo` / `black-forest-labs/flux-1.1-pro` / `black-forest-labs/flux-kontext-pro` | Replicate "Try for Free": limited runs, count not published. Then 402 → treat as quota. |
| B — default | FLUX.2 klein 4B | 1) nectar MCP `pollinations_generate_image` `model: "klein"` (`mcp:nectar`) 2) helper `cloudflare-klein` 3) helper `pollinations-key` | Pollinations daily free pollen; Cloudflare 10,000 neurons/day (~95 klein images at 1024²) |
| C | Qwen-Image / FLUX.1-schnell Spaces, Z-Image Turbo, CogView-3-Flash | 1) huggingface MCP image Space tools (`mcp:huggingface`) 2) nectar `model: "zimage"` 3) helper `zhipu` | HF ZeroGPU daily quota; Zhipu lists CogView-3-Flash as free (not confirmed on an official pricing page) |
| D | FLUX.1 schnell | nectar `model: "flux"` → helper `together` → helper `cloudflare` | Together "Free" model, no guarantee; Cloudflare ~170 images/day |
| E — last resort | Sana (watermark) | pollinations MCP `generateImage` `model: "sana"` (`mcp:pollinations`) → helper `pollinations-anon` | no key, 1 image / 45 s per IP |

Use tier A only where it matters, to save its few free runs: text in the image, logos, posters (Ideogram v3 Turbo), or when the user asks for maximum quality / print (Imagen 4). Everything else starts at tier B.
`python3 $H chain ...` walks all helper providers in this quality order automatically; use it when MCP servers are unavailable.

Skip silently any provider with no key (`no_key`) or an MCP server that isn't connected / needs auth.

**Don't silently downgrade.** If the user named a model or a provider, use only that one; if it is unavailable, say so and name the closest free alternative instead of switching. If you had to fall below tier B on your own, say which model produced the image and that it is a fallback.

## 4. Model notes
Tested on the free balance (2026-12-10, same prompt): **FLUX.2 klein is clearly the best everyday model** — realistic textures, correct proportions. Z-Image Turbo is decent but sterile. FLUX.1 schnell looks plastic with broken geometry.
Too expensive for the Pollinations free balance (402 INSUFFICIENT_BALANCE, about 0.25 USD per image): `microsoft/mai-image-*`, `flux-2-flex`. Never use them, nor any `paid_only` model. Never use paid models on any provider.
Rejected after testing: OVHcloud anonymous SDXL now allows 1 request per IP until the yearly reset, so it is useless.

| Type | Start with |
|---|---|
| Photorealism, interiors, people, products, ads, hero images | tier B (klein); Imagen 4 only for "max quality" |
| Illustration, concept art | tier B; name the medium ("gouache illustration", "flat vector") |
| UI graphics, icons, flat assets | tier B + "flat vector style, plain solid background, centered" |
| Logos / posters / text in image | Ideogram v3 Turbo (tier A) → HF Qwen-Image → klein. **Always inspect** spelling and geometry; regenerate once if wrong, then tell the user. |
| Edit an existing image | nectar `pollinations_edit_image` with `kontext`, then `klein` (source must be a public URL); Replicate `flux-kontext-pro` as tier A |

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
| 400 (bad prompt / size) | do **not** switch provider: fix the parameters once and retry; if still 400, show the error to the user |

The helper does the same automatically for its REST providers and honours `Retry-After`. Never resend a request that already succeeded; after a success, stop the chain (no duplicate images).

## 6. Saving and checking
- Save to `./generated-assets/` in the current project. MCP args: nectar `output_dir: "./generated-assets"`, `filename_prefix: "<slug>"` (edit tool takes the source in `image`); anonymous pollinations `outputPath: "./generated-assets"`. The helper saves there itself.
- File names: short kebab slug of the subject + timestamp, e.g. `coffee-shop-hero-20261210-1530`. Never reuse an existing name.
- Keep the original resolution; don't recompress.
- Run `python3 $H verify <file>` on every result. If it fails, delete the file and treat it as a provider error.
- If an MCP returned only an image (no file) and a URL, download the URL with `curl -sf -o <file>`.

## 7. Report back
Show the image (Read the file), then one line per image: path, provider, model, resolution. For batches ("5 illustrations"), keep one style line shared across prompts and spread requests across providers if you hit rate limits. If all providers fail, list each provider and why (cooldown / no key / quota), and the earliest time one becomes available.
