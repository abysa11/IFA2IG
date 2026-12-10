```
 █████╗ ██████╗ ██╗   ██╗███████╗ █████╗
██╔══██╗██╔══██╗╚██╗ ██╔╝██╔════╝██╔══██╗
███████║██████╔╝ ╚████╔╝ ███████╗███████║
██╔══██║██╔══██╗  ╚██╔╝  ╚════██║██╔══██║
██║  ██║██████╔╝   ██║   ███████║██║  ██║
╚═╝  ╚═╝╚═════╝    ╚═╝   ╚══════╝╚═╝  ╚═╝

╦╔═╗╔═╗╔═╗╦╔═╗
║╠╣ ╠═╣╔═╝║║ ╦
╩╚  ╩ ╩╚═╝╩╚═╝
```

**IFA2IG — Infinity Free AI Image Generator.** Free image generation inside Claude Code: ask for an image in plain words, and Claude picks the best free generator, switches to the next one on errors or exhausted quota, and saves the file to `./generated-assets/`.

No app and no server of its own: only existing MCP servers plus one Claude Code skill.

![Example: FLUX.2 klein on the free Pollinations tier](docs/example-flux2-klein.jpg)

*FLUX.2 klein, free Pollinations tier, 1024×768.*

## Generators

Order of use, best first. Every limit below was checked on 2026-12-10.

| # | Provider | How it connects | Models | Free limit | Key |
|---|---|---|---|---|---|
| 1 | Pollinations | MCP [`@pinkpixel/nectar-mcp`](https://github.com/pinkpixel-dev/nectar-mcp) | FLUX.2 klein (default), Z-Image Turbo, FLUX.1 schnell, Kontext (edits) | daily free pollen balance | [enter.pollinations.ai/keys](https://enter.pollinations.ai/keys) |
| 2 | Hugging Face | official MCP `https://huggingface.co/mcp?login` | Spaces such as FLUX.1-schnell, Qwen-Image | daily ZeroGPU quota | free account, OAuth |
| 3 | Cloudflare Workers AI | REST via the skill helper | FLUX.1 schnell | 10,000 neurons/day (about 170 images at 1024²) | [API token](https://dash.cloudflare.com/profile/api-tokens) + Account ID |
| 4 | Together AI | REST via the skill helper | FLUX.1-schnell-Free | labelled free; Together gives no guarantee | [API key](https://api.together.ai/settings/api-keys) |
| 5 | Pollinations, no key | MCP [`@pinkpixel/mcpollinations`](https://github.com/pinkpixel-dev/MCPollinations) | Sana only | 1 image / 45 s per IP, watermark | none |

On the free balance, MAI-Image and FLUX.2 flex are rejected as too expensive (about $0.25 per image), so the skill never picks them. Paid-only models are never used.

## Install

Requires Claude Code, Node.js 20+ and Python 3 (macOS: the helper uses `sips` to check images).

1. Install the skill:

```bash
git clone https://github.com/abysa11/IFA2IG.git && mkdir -p ~/.claude/skills && cp -R IFA2IG/skill/ifa2ig ~/.claude/skills/
```

2. Create the keys file and fill in what you have (empty = provider skipped):

```bash
mkdir -p ~/.config/ifa2ig && cp IFA2IG/keys.env.example ~/.config/ifa2ig/keys.env && chmod 600 ~/.config/ifa2ig/keys.env
```

3. Add the MCP servers (replace `sk_...` with your Pollinations key):

```bash
claude mcp add --scope user --transport stdio nectar --env POLLINATIONS_API_KEY=sk_... --env NECTAR_OUTPUT_DIR=./generated-assets -- npx -y @pinkpixel/nectar-mcp@1.1.0
```

```bash
claude mcp add --scope user --transport http huggingface "https://huggingface.co/mcp?login"
```

```bash
claude mcp add --scope user --transport stdio pollinations --env OUTPUT_DIR=./generated-assets -- npx -y @pinkpixel/mcpollinations@1.3.1
```

Then run `/mcp` in Claude Code to sign in to Hugging Face.

## Use

Open a new Claude Code session in any project and ask:

- "Create a realistic image of a modern coffee shop"
- "Make a 16:9 hero image for my landing page"
- "Generate 5 illustrations for my site"

Claude picks the model by image type, writes the prompt, falls back on 429/402/5xx/timeouts (honouring `Retry-After`), checks that the file is a real image, and reports the path, provider, model and resolution.

Check providers and cooldowns:

```bash
python3 ~/.claude/skills/ifa2ig/scripts/ifa2ig.py status
```

Test the fallback without any network calls:

```bash
IFA2IG_MOCK="cloudflare=429,pollinations-anon=503" python3 ~/.claude/skills/ifa2ig/scripts/ifa2ig.py chain "test" 512x512
```

## Free-only policy

IFA2IG never pays for generations, never tops up balances, and never rotates accounts or works around rate limits. When every free provider is exhausted, it says so and tells you when the earliest one resets.

## Files

| Path | Purpose |
|---|---|
| `skill/ifa2ig/SKILL.md` | provider order, model choice by image type, error handling |
| `skill/ifa2ig/scripts/ifa2ig.py` | cooldowns, REST fallbacks, image check (stdlib only) |
| `keys.env.example` | keys template, copy to `~/.config/ifa2ig/keys.env` |

© 2026 ABYSA. All rights reserved.
