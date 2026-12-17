# Ropeman

> Map a repository from your coding agent. Ropeman extracts every file, symbol and import without a model, your agent names the parts, and a verifier checks each name against the code.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/viewer-dark.png">
  <img alt="The Ropeman viewer on the FastAPI repository: five named parts such as Framework core library and Documentation code examples, each with a file count, a one-line role and, where it has them, key symbols" src="docs/images/viewer-light.png">
</picture>

**Live**: [https://ropeman.dev](https://ropeman.dev) · [Gallery](https://ropeman.dev/explore) · [한국어](./README-KO.md)

Ropeman is an agent skill that turns a repository into a map you can drill into. `ropeman map` extracts every file, symbol and import with tree-sitter, without a model. Ropeman splits each folder into its subfolders and the files directly in it, your coding agent names each part, and a deterministic verifier checks every name against the code before the viewer shows it. In the viewer, click a part to go inside it and click a file to read its source.

<br>

## How it works

```mermaid
flowchart LR
  A["ropeman map<br/>files, symbols, imports<br/>(no model)"] --> B["Your agent<br/>names each part"]
  B --> C["Verifier<br/>checks the names"]
  C -- "fails: fix" --> B
  C -- "passes" --> D["Viewer<br/>drill down, read source"]
  C -- "fails twice:<br/>folder names" --> D
```

![Drilling into the FastAPI map: the top level, then Framework core library, then Core app, routing and responses, then routing.py opens in the code viewer](docs/images/drilldown.gif)

The FastAPI map from the [gallery](https://ropeman.dev/explore/fastapi), opened two levels down to a file.

<br>

## Install and first run

Install the `ropeman` command, then save the skill in the folder your agent loads skills from. Run the `curl` line for your agent:

```bash
npm install -g @ropeman/bridge@0.7.1     # the ropeman command, Node 22 or later

# Claude Code (tested)
curl --create-dirs -fsSLo ~/.claude/skills/ropeman/SKILL.md https://raw.githubusercontent.com/yoonsooc/ropeman/bridge-v0.7.1/skill/ropeman/SKILL.md
# Codex (not tested)
curl --create-dirs -fsSLo ~/.agents/skills/ropeman/SKILL.md https://raw.githubusercontent.com/yoonsooc/ropeman/bridge-v0.7.1/skill/ropeman/SKILL.md
# Gemini CLI (not tested)
curl --create-dirs -fsSLo ~/.gemini/skills/ropeman/SKILL.md https://raw.githubusercontent.com/yoonsooc/ropeman/bridge-v0.7.1/skill/ropeman/SKILL.md
# Cursor (not tested)
curl --create-dirs -fsSLo ~/.cursor/skills/ropeman/SKILL.md https://raw.githubusercontent.com/yoonsooc/ropeman/bridge-v0.7.1/skill/ropeman/SKILL.md
```

Then ask your agent to "map this repo". It builds the map, names the top two levels, checks them, starts `ropeman serve` and gives you a `http://127.0.0.1:9800/bridge#token=…` address. Open it in your browser: click a folder to drill down, click a file to read its source. [The work folder](https://ropeman.dev/docs/en/getting-started#the-work-folder) shows which files the agent and `ropeman serve` keep, and which of them you can edit.

To run serve without the skill, run `ropeman serve --root . --local` in the project folder and open the address it prints. Without `--local`, open https://ropeman.dev/bridge instead and paste the token from `~/.ropeman/bridge-token`. [bridge/README.md](bridge/README.md) covers the flags, the token and the security checks.

For another agent, save the file as `ropeman/SKILL.md` in the folder that agent loads skills from. If your agent has no skill support, paste the text of `SKILL.md` into the conversation. The details are in [`skill/README.md`](skill/README.md).

<br>

## Design decisions

- **No model reads your code to build the structure.**
  - Tree-sitter extracts it, and the prompts carry paths, counts, symbol names and import counts, never function bodies or comments ([`skeletonExtractor.ts`](src/lib/services/skeletonExtractor.ts), [`naming.ts`](bridge/src/naming.ts)).
  - Your agent opens a source file only when paths and symbols leave a part's role unclear.
  - Ropeman never reads a real `.env` file ([`languageDetector.ts`](src/lib/utils/languageDetector.ts)).
- **The agent you already use names the map.**
  - Deeper folders go to a worker CLI you have, or back to your agent.
  - This path needs no API key ([ADR-25](docs/adr/0025-agent-names-the-map.md)).
- **Every name is checked against the code.**
  - Each file sits in exactly one part.
  - Each key symbol is declared in its part.
  - The evidence for each link matches a relation in the code, down to the line.
  - A level that fails keeps its folder names ([`mapVerifier.ts`](src/lib/services/mapVerifier.ts)).
- **The map opens one folder level at a time.**
  - A chain of folders that each hold a single folder collapses into one node ([ADR-30](docs/adr/0030-collapse-single-child-folder-chains.md)).
  - The coverage report counts every file and says why any file was skipped ([`coverage.ts`](src/lib/types/coverage.ts)).
- **Your source does not pass through Ropeman's servers.**
  - `ropeman serve` listens on `127.0.0.1` behind a token, Host and Origin checks ([`auth.ts`](bridge/src/auth.ts)).
  - It can also host the viewer itself, for Safari and for browsers that block the connection ([ADR-23](docs/adr/0023-bridge-first-delivery.md)).

One `ropeman.json` is what the viewer draws, what `ropeman verify` checks, and what the gallery maps were made from ([ADR-24](docs/adr/0024-ropeman-map-format.md)). [How Ropeman differs](https://ropeman.dev/docs/en/how-it-differs) explains each point in a paragraph.

<br>

## How it is built

One maintainer builds Ropeman with AI coding agents, inside written rules, git hooks and reviews:

- [AGENTS.md](AGENTS.md) holds the rules every agent reads: layout, conventions, tests, and when a change needs a decision record.
- Git hooks run lint and formatting, block a commit that changes a service or store whose test file is missing, and check commits for private terms before they are pushed.
- Each feature or fix is committed, reviewed by a different model from the one that wrote it, and fixed in a separate commit. The review reports are in [.spec/reviews/](.spec/reviews/) (Korean), and [.spec/README.md](.spec/README.md) is the way in.
- [docs/HARNESS-EVAL.md](docs/HARNESS-EVAL.md) (Korean) evaluates these rules, hooks and checks, and tracks what has changed since.

<br>

## Limits

- The skill is tested with Claude Code only. Codex, Gemini CLI and Cursor load skills from the folders above according to their own documentation, but Ropeman has not been tested with them.
- The commands are for macOS, Linux and WSL shells.
- The verifier checks that names agree with the code. It cannot tell whether a description is a good one; that is still the agent's judgment.

<br>

## Browser app (earlier version)

Before the agent skill, Ropeman was a browser app, and it stays available at ropeman.dev without an install: open a folder or a GitHub repository, or open a `ropeman.json`.

### Overview

The browser app parses a codebase in the browser and asks an AI model to group its files by role. The main canvas shows those groups and the dependencies between them, so you see the architecture before the file tree, which stays in a side panel. Demo mode needs no install and no account.

Open a folder and you get a diagram. Double-click a group to drill down, and the AI analyzes that group's inner structure on request.

### Features

- AI analysis that turns the skeleton into an architecture diagram
- Recursive drill-down into any node
- Three AI modes, described below
- WASM AST parsing in the browser, so only skeletons reach the AI
- 14 languages: Python, JavaScript, TypeScript, Go, Rust, Java, C, C++, Ruby, PHP, Swift, Kotlin, C# and Scala
- Public GitHub repositories load by URL, without a clone
- Code viewer with syntax highlighting and split view
- Code snippet analysis: paste code and analyze it directly
- Analysis cache in the Cache API, kept across sessions
- Full-text and semantic search with Orama

The browser app reads at most 2,000 files, 500 KB each and 50 MB in total.

### AI modes

The browser app has three AI modes:

1. **Demo**
   - It is free and needs no setup.
   - Requests go through Ropeman's edge proxy, which rate-limits them, to the Google Gemini free tier.
   - Google may use free-tier inputs to improve its products.
2. **API Key (BYOK)**
   - It uses your own Google Gemini, Anthropic or OpenAI key.
   - The key stays in the browser (localStorage).
   - Gemini requests go straight to Google.
   - Anthropic and OpenAI requests pass through Ropeman's edge proxy because of browser restrictions, and the proxy does not store keys.
3. **Browser AI**
   - It runs a model in the browser with WebGPU through web-llm.
   - After the one-time model download, analysis runs offline.
   - This mode is experimental.

**Bridge mode** is not one of these modes. It is the viewer for the agent skill's map, which `ropeman serve` hosts on `127.0.0.1` or which https://ropeman.dev/bridge opens over `ws://127.0.0.1:9800`. [Install and first run](#install-and-first-run) shows how to start it.

### Caching

| Data              | Storage           | Key                |
| ----------------- | ----------------- | ------------------ |
| Semantic analysis | Cache API         | `ropeman/semantic` |
| Chat responses    | IndexedDB (Orama) | `ropeman-cache`    |
| WebGPU models     | Cache API         | `webllm/*`         |

### Keyboard shortcuts

| Shortcut       | Action                            |
| -------------- | --------------------------------- |
| `Ctrl+K`       | Search                            |
| `Ctrl+Shift+D` | Toggle theme                      |
| `Ctrl+Shift+V` | Toggle sidebar (Files / Semantic) |
| `Ctrl+B`       | Toggle sidebar                    |
| `Ctrl+W`       | Close tab                         |
| `Ctrl+\`       | Toggle split view                 |
| `Esc`          | Close modal                       |

### Browser requirements

- A Chromium browser (Chrome, Edge) supports the full File System Access API and is recommended.
- Firefox and Safari can only read a folder through drag and drop.
- Browser AI mode needs a browser with WebGPU.

<br>

## Development

### Tech stack

| Area            | Technology                         |
| --------------- | ---------------------------------- |
| Framework       | SvelteKit + Svelte 5 (runes)       |
| Graph Rendering | @xyflow/svelte (SvelteFlow)        |
| Graph Layout    | @dagrejs/dagre                     |
| AST Parsing     | web-tree-sitter (WASM, Web Worker) |
| Search          | @orama/orama                       |
| WebGPU AI       | @mlc-ai/web-llm                    |
| Edge Proxy      | Cloudflare Workers                 |
| Testing         | Vitest + Playwright                |
| Build           | Vite v6                            |
| Deploy          | Cloudflare Pages                   |

### Getting started

```bash
git clone https://github.com/yoonsooc/ropeman.git
cd ropeman
npm ci
npm run dev
```

Open [http://localhost:5173](http://localhost:5173) in Chrome or Edge. Folder picking uses the File System Access API, which only Chromium browsers support in full.

| Command                     | Description                                             |
| --------------------------- | ------------------------------------------------------- |
| `npm run dev`               | Start dev server                                        |
| `npm run build`             | Production build                                        |
| `npm run preview`           | Build, then serve it with Cloudflare Pages on port 8788 |
| `npm run test:unit`         | Run unit tests (Vitest)                                 |
| `npm run test:e2e`          | Run E2E tests (Playwright)                              |
| `npm run lint`              | Lint with ESLint                                        |
| `npm run format`            | Format with Prettier                                    |
| `npm run deploy`            | Deploy Pages app to Cloudflare                          |
| `npm run deploy:edge:demo`  | Deploy edge demo Worker                                 |
| `npm run deploy:edge:proxy` | Deploy edge proxy Worker                                |

Before you contribute, read [CONTRIBUTING.md](CONTRIBUTING.md) for setup and what a pull request needs, and [AGENTS.md](AGENTS.md) for the repository layout, conventions, tests, and when a change needs an ADR. Coding agents read AGENTS.md too.

### Architecture

```
src/lib/
  stores/       # Svelte 5 rune singletons (module-level)
  services/     # Pure functions, AI adapter, caching
  components/   # Svelte 5 components ($props pattern)
  workers/      # Web Workers (AST parser, web-llm)
  types/        # TypeScript interfaces
  utils/        # Utilities (language detection, etc.)

bridge/         # @ropeman/bridge: the ropeman serve, map and verify commands
packages/core/  # Node extraction core used by ropeman map
skill/          # The agent skill users install

workers/
  src/          # Cloudflare Workers (proxy, demo, explore, share)

experiments/
  code-qa-eval/ # Python retrieval experiment, not part of the app or bridge
```

The browser app's data flow:

1. User drops a folder (File System Access API)
2. Parser Worker (web-tree-sitter WASM) extracts AST skeletons per file
3. AI adapter sends skeletons to the selected AI track
4. Response is parsed into semantic nodes/edges and rendered via SvelteFlow
5. The Cache API keeps results, so reopening a project skips the AI call

<br>

## Contributing and security

Contributions are welcome, and [CONTRIBUTING.md](CONTRIBUTING.md) explains how. Report a vulnerability privately as [SECURITY.md](SECURITY.md) describes, not in a public issue. Bridge releases are listed in [bridge/CHANGELOG.md](bridge/CHANGELOG.md).

<br>

## License

[MIT](LICENSE) © 2026 Yoonsoo Chang
