# Internal judging comparison · November 29

Fly requires a personal agent that runs on a Sprite and uses a Sprites connector. The organizers have not supplied weights for these six dimensions. The scores below are my estimates of what a judge can see and verify. The target is 98. A difference of several points can disappear with a different reviewer or a failed first click. [Event rules](https://fly.io/hacksgiving/)

| Dimension | Points | Evidence for full credit |
| --- | ---: | --- |
| Originality | 15 | A distinctive recurring job, a memorable demonstration and a reason to return. |
| Practical usefulness | 25 | A stranger completes their own real task, takes the result away and benefits from a later action. |
| Sprite integration | 20 | The result depends on isolation, state, restore or wake. The demonstration makes this observable. |
| Connector depth | 15 | Connectors materially change the outcome in the main workflow, through narrow permissions with useful failure behavior. |
| Technical execution | 15 | Reproducible evidence, independent checks, controlled errors and recovery. |
| Presentation | 10 | The first screen explains the benefit, the shortest path works and the result is legible on mobile. |

I assigned roughly half credit for a credible implementation, three quarters for a documented demonstration, and up to full credit for repeatability, meaningful follow-up and evidence of limitations. The same standard applies to all entries. I inspected the seven pinned READMEs, repository trees and a relevant implementation or verifier from each. I opened the published landing pages for the six that advertised a live Sprite. I did not run competitors’ paid workflows or independently validate their provider transactions. Day One has deeper first-hand testing and is subject to a builder’s bias.

| Project | Originality /15 | Use /25 | Sprite /20 | Connectors /15 | Execution /15 | Presentation /10 | /100 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Salvor | 14 | 23 | 19 | 14 | 13 | 9 | 92 |
| Scapegoat | 14 | 20 | 19 | 14 | 14 | 9 | 90 |
| Airlock | 12 | 23 | 18 | 14 | 13 | 9 | 89 |
| Probate | 15 | 18 | 19 | 12 | 14 | 9 | 87 |
| Day One | 13 | 21 | 19 | 10 | 14 | 8 | 85 |
| Family Three | 14 | 20 | 17 | 13 | 10 | 8 | 82 |
| Canary | 11 | 21 | 18 | 11 | 12 | 8 | 81 |
| Heir | 14 | 17 | 16 | 10 | 12 | 7 | 76 |

**Salvor.** A receipt has a personal outcome people can value in dollars. Its watch summary and published evidence connect an Apify wake, price check, Pinecone match and email to that outcome. Some listings exceeded a provider quota. Day One’s source check is useful, but the anonymous visitor must return to see it. [Implementation](https://github.com/0xkinno/salvor/blob/f32f627fc/src/home/watch.ts) · [Proof](https://slv-home-b6y6f.sprites.app/proof)

**Scapegoat.** One uncomfortable email gives the entire story a human stake. The film, witness inbox and judge script tell the same story. The author distinguishes an owned demonstration from a customer exchange and documents a skipped Box check. Day One’s strongest corresponding artifact is the starter the visitor can run. [Verifier](https://github.com/iamdflame/scapegoat/blob/5613b97ab/scripts/judge.ts) · [Film](https://sin-confessor-b6wbw.sprites.app/film)

**Airlock.** A filing decision takes a document from extraction to a real destination. Three connectors serve that task. Its controller/chamber split gives visitors a visible reason for isolation. Day One has comparable separation and a stronger literal-output check, but only some of its partner integrations participate in visitor runs. [Pipeline](https://github.com/FilippoGalli001/airlock/blob/38134fc6d/ctrl/pipeline.py) · [Demo](https://airlock-ctrl-jmgx.sprites.app)

**Probate.** An agent dies and leaves an inheritance. That premise makes persistent memory and its risks easy to remember. Its verifier and README distinguish a real accelerated run from simulation. Day One delivers a more immediately usable personal artifact. Its long-term benefit is less obvious on a first visit. [Verifier](https://github.com/harshbhx/probate/blob/7cf9412b5/scripts/verify_real_run.py) · [Courthouse](https://probate-courthouse-bonez.sprites.app)

**Family Three.** A visitor chooses among three working apps, then sees the family grow. The user decision, lineage and checkpoint all reinforce one another. Day One needs fewer decisions, but an engineer must recognize why a correct tutorial output matters. [Checkpoint implementation](https://github.com/exbald/family-three/blob/c8113a668/server/checkpoints.mjs) · [Demo](https://ft-family-b6ykp.sprites.app)

**Canary.** Concrete before/after evidence and a downloadable recording make the two-Sprite boundary legible. It offers an immediately recognizable job for developers. The public materials give less evidence of ongoing personal follow-up. [Repository and recording](https://github.com/newtorob/canary-hacksgiving/tree/24b03287b) · [Demo](https://canary-hub-bwklh.sprites.app)

**Heir.** Learning a permanent gate from a real mistake is a strong example of agent memory. Its learned-gate checks and terminal recording provide focused evidence. A nontechnical judge has a narrower hands-on entry point. [Learning checks](https://github.com/piiiico/heir/blob/c370790dc/src/learn.ts) · [Recording and scope](https://github.com/piiiico/heir/tree/c370790dc)

**New entries.** A GitHub search sorted by recent updates surfaced Pocket Alembic, Department of Other Lives and Cryo among 35 results reviewed. Pocket Alembic revisits a plan when a contributor adds new information. Department of Other Lives turns a complex system into an interactive detective game. Cryo demonstrates process continuity after restarting an agent. These are additional persistence and presentation benchmarks. The search covers repositories discoverable by keyword and cannot establish a complete field or a winning percentile. [Pocket Alembic](https://github.com/azigler/pocket-alembic/tree/c7955b1ae0) · [Department of Other Lives](https://github.com/OpeyemiMoses/department-of-other-lives/tree/7ab4679295) · [Cryo](https://github.com/miracle352/cryo/tree/76999922da)

Day One earns its strongest marks for reproducing a third-party failure on a real machine, testing a bounded repair after restore and giving the visitor the exact checked program. The main gaps to 98 are narrow Python and package support, ongoing Watch coverage limited to reviewed sources, separate partner qualifications, and the lack of independent first-time user observations. The frozen 13/14 recovery result measures controlled cases and has no direct conversion into a judging score. [Acceptance evidence](OPTION_B_ACCEPTANCE.md) · [Frozen evaluation](HELD_OUT_EVALUATION.md)
