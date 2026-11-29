# Hacksgiving submission draft

**Project name:** Day One

**One line** — Paste a Python quickstart and see whether it works on a clean Fly Sprite.

**Form description** — Day One runs a Python example from the documentation you choose on a clean Fly Sprite. If it fails, Ollama proposes a small repair, Day One tests it after another restore, and you can download the working example with hash-pinned dependencies.

**Sprites connectors used** — Ollama proposes repairs. A Fly Custom API connector lets the public site submit a reviewed example to the private controller. TypeSafe AI, Apify, Pinecone and Box were also exercised in separate project workflows.

**Supporting details:** The official PyYAML tutorial example fails as written on PyYAML 6. Day One reproduced the TypeError twice on clean Fly Sprites; Ollama proposed `yaml.safe_load`, two fresh Sprites printed the documented output and a Studio Sprite replayed the starter. The upstream markdown-it-py quickstart passed on Fly. On an owned calculator with a missing setup step, Day One reproduced the failure twice and the Ollama fix returned the expected 42 on a clean run. A frozen held-out set recovered 13 of 14 planted defects. All six partner quickstart goals passed on Fly, and each scoped credential or connector grant was refused after it was withdrawn.

## Tagged post draft

> I built Day One for @flydotio Hacksgiving. Paste a Python quickstart and watch it run on a clean Fly Sprite.
>
> The official PyYAML example failed on its first run. Ollama proposed a one-line change. Day One restored the Sprite, matched the tutorial’s output and gave me a starter zip.
>
> [Try the PyYAML tutorial](https://day-one-bvetf.sprites.app/quickstart)

Add the approved code and demo URLs to the post. The form requires an organizer-accessible code link, an accessible demo link and the published tagged post URL. It also asks for the entrant’s name and email. The current GitHub repository is private. The organizer lists the deadline as Sunday, November 29 at 11:59 p.m. Pacific, which is Monday, November 30 at 08:59 WAT. [Event rules](https://fly.io/hacksgiving/) · [Official form](https://docs.google.com/forms/d/e/1FAIpQLSfZ_xearoDOSRXI3VjAbM4BJlObUdxSFO0SDwyZ8G6M2lapRQ/viewform)
