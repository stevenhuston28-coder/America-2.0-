# America 2.0: a local civic stack

Tools for a pilot of a local "civic stack" in Fargo, North Dakota: public permit data, a neighborhood forum, and a public record of what residents asked for and what the city did.

## What's here

**Start with `civic-app/`.** It's the real, working website: a neighbor forum, local news, housing project comment pages and a public permit clock. Its [README](civic-app/README.md) explains how to run it on your computer and how to put it online.

| Folder | What it is |
|---|---|
| `civic-app/` | The working web app (Python + Flask). Runs on its own; uses the Fargo CSVs below for the permit clock. |
| `fargo-dashboard/` | Dashboard page built on two exports from the City of Fargo permit portal (downloaded December 12, 2026). Shows homes in issued permits and how long open commercial plan reviews have waited. |
| `fargo-dashboard/data/` | The two CSV exports, unchanged. |
| `permit-dashboard-prototype/` | The first "permit clock" prototype, using made-up sample data (`gen.py` generates it). |
| `civic-stack-demo/` | A working demo of the forum layer: a weekly digest, moderation queue, project tracker and "you were heard" notes. Sample data only. |

The older pages in the other folders are written for the Claude artifacts runtime (`dash.*` and `claude.use('db')`), so they won't run as plain static HTML without a small adapter.

## Limits of the Fargo data

- The issued-permits export has no application date, so it can't yet measure time from application to permit. A public records request for those dates is the next step.
- The "filed the same month" figure reads the permit number's first four digits as year and month filed. That's an inference, not something the city states.
- About 345 commercial reviews filed from 2019 to 2025 still show as open. Most are probably records nobody closed.

## Plans

- A local civic stack: design and pilot plan: https://claude.ai/artifact/5r5NP3ipYUTXURTBZirGUD
- Rebuilding trust: a whole-system plan: https://claude.ai/artifact/EtJUBn9wC3o6QhUfP2xk74
