# artex

[ARTEX](https://github.com/BaaRai/ARTEX) is a penetration tester driven by an
LLM: you give it a target and a goal, a planner breaks it into steps, and
workers run real tools (nmap, curl, Python, browsers) in a throwaway container
per task. Every finding links to the captured HTTP request and response that
proves it. At https://artex.home.aperture.blue.

**Only point it at systems you own or have written permission to test.**
Scans leave from your home IP. A task's web traffic goes through its egress
proxy, which checks it against the task's scope and records it. Raw
connections from its tools (nmap, a Python socket) are **not** limited: ARTEX
logs `EGRESS ENFORCEMENT IS OFF` at start because upstream's egress-guard
overlay (`docker-compose.egress.yml`) is not set up here. Until it is, a task
can reach anything nautilus can, the LAN included. Watch what it does.

## How it runs

| Container | Does |
| --- | --- |
| `artex` | web console + API (Traefik → :8787), recording proxy (:8788, task proxies only) |
| `artex-runner` | starts a worker + egress proxy per task. **Holds the host's Docker socket** |
| `artex-db` | Postgres (`homelab.pgdump`: dumped nightly with the other databases) |
| `artex-images` | one-shot: pulls the worker images at each deploy, then exits |
| `artex-task-*` | per task, created and removed by the runner (not in compose) |

Data in `/srv/appdata/artex`: `data/` (tasks, evidence), `keys/` (login
signing key + `secret.key`, which encrypts the LLM keys in the database: a
dump without it restores without those secrets), `postgres/`.

## Deploy

```sh
bin/gen-secrets && bin/prepare-dirs && bin/portainer-deploy artex
docker logs artex 2>&1 | grep -i "setup token"
```

Open https://artex.home.aperture.blue, paste the setup token, choose the
console password (keep it in Vaultwarden). The token only protects that first
claim; restarting does not reset the password.

## LLM

System → LLM in the console. One profile per provider; several give failover.

- **Local (Ollama):** format `Ollama`, base URL `http://ollama:11434/v1`, then
  pick the model with ↻. Keeps targets and findings on nautilus. Agent work
  needs long context and good tool calling: `qwen4:35b-a3b` is the best fit
  of what is installed, and it is slow at ~19 tok/s.
- **Remote (OpenAI-compatible):** format `OpenAI`, base URL ending in `/v1`,
  the key. Much faster and better, but the provider sees the target, the
  traffic and every finding. Set `ARTEX_TASK_BUDGET_TOKENS` to cap a runaway
  task.

## Upgrade

The five `0.7.2` in compose.yaml (three images, two anchors) move together.
Diff upstream's `docker-compose.ghcr.yml` between the two tags for new
variables first, then redeploy: `artex-images` pulls the new worker images.
