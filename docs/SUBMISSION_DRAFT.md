# Hacksgiving submission draft

**Project name:** Day One

**One line:** Give Day One an SDK quickstart and get back a machine where it already works.

**Description:** Day One is a personal agent that does your first day with a new SDK for you. It runs an approved quickstart on a clean Fly Sprite. If a step is missing, it reproduces the failure on a second clean start, asks Ollama for the smallest fix, proves that fix on a fresh machine, then hands you a separate Studio Sprite where the setup already works.

**Sprites connectors used:** Ollama proposes the fix. TypeSafe AI gives typed judgments on what went wrong. Apify, Pinecone and Box each passed a scoped live check through their Fly connectors.

**Supporting details:** The official PyYAML tutorial example fails as written on PyYAML 6. Day One reproduced the TypeError twice on clean Fly Sprites; Ollama proposed `yaml.safe_load`, two fresh Sprites printed the documented output and a Studio Sprite replayed the starter. The upstream markdown-it-py quickstart passed on Fly. On an owned calculator with a missing setup step, Day One reproduced the failure twice and the Ollama fix returned the expected 42 on a clean run. A frozen held-out set recovered 13 of 14 planted defects. All six partner quickstart goals passed on Fly, and each scoped credential or connector grant was refused after it was withdrawn.

## Tagged post draft

> I built Day One for @flydotio Hacksgiving: give it an SDK quickstart and get back a machine where it already works.
>
> It found that the first example in the PyYAML tutorial fails on PyYAML 6, reproduced it twice on clean Sprites, had Ollama propose a one-line fix, proved it on fresh Sprites and handed back a working Studio.
>
> Try it: https://day-one-bvetf.sprites.app

Add the approved code and demo URLs to the post. The form requires an organizer-accessible code link, an accessible demo link and the published tagged post URL. It also asks for the entrant’s name and email. The current GitHub repository is private. The organizer lists the deadline as Sunday, November 29 at 11:59 p.m. Pacific, which is Monday, November 30 at 08:59 WAT. [Event rules](https://fly.io/hacksgiving/) · [Official form](https://docs.google.com/forms/d/e/1FAIpQLSfZ_xearoDOSRXI3VjAbM4BJlObUdxSFO0SDwyZ8G6M2lapRQ/viewform)
