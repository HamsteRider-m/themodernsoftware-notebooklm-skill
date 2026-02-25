# themodernsoftware-notebooklm

Standalone skill project for crawling weekly resources from `https://themodernsoftware.dev/` and generating deep study outputs in NotebookLM.

## What this project contains

- `themodernsoftware-notebooklm/`: installable skill folder
- `install.sh`: dependency checks and optional `npx skills add` installer

## Quick start

```bash
cd themodernsoftware-notebooklm
./install.sh
```

Install the skill from local path:

```bash
./install.sh --install-skill --skill-source .
```

Or from GitHub repo URL (after you push):

```bash
./install.sh --install-skill --skill-source https://github.com/<you>/<repo>
```
