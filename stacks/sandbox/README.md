# sandbox

A workbench for the models in Open WebUI: a Debian 13 container where they
can clone repos, install packages, run code, and manage nautilus.

**It is not a sandbox in the security sense.** It holds the host's Docker
socket, which is root on nautilus, plus whatever SSH access and Portainer
token you give it. Anything the model reads (a web page, a repo, a message)
can steer it, so it can do to the server whatever you can. What limits the
damage is outside this stack: the off-site backups, and who may use the tool
in Open WebUI.

## What the model gets

| | |
| --- | --- |
| Its own container | user `agent`, passwordless `sudo`, git, Python, Node, build tools |
| Every container | the host's Docker: `docker ps / logs / exec / run / compose / build` |
| The machines | `ssh nautilus` (user `nemo`) once you add its key, same for any other machine |
| Your notes | the Obsidian vault (`/mnt/data/notes`) at `~/notes`, read-write; its own notes go in `LLM/` |
| Portainer | the API, with the token you set (optional) |
| A reset button | `sandbox-reset`: back to the image, only `~/.ssh` survives |

[image/README.md](image/README.md) is what the model finds in its home
folder: where things are and the house rules (stacks go through git and
Portainer, ask before deleting data or stopping a service). Edit it to change
how the model behaves, then redeploy.

## Deploy

```sh
cd /srv/homelab && git pull --ff-only
bin/networks && bin/gen-secrets && sudo bin/prepare-dirs
bin/portainer-deploy sandbox
bin/portainer-deploy ai                  # Open WebUI joins the sandbox network
```

Then give it what you want it to have:

1. **SSH to nautilus.** Its public key is printed in the container's log
   (Portainer > sandbox > Logs) and stored in `/srv/appdata/sandbox/ssh/`:

   ```sh
   cat /srv/appdata/sandbox/ssh/id_ed25519.pub >> ~/.ssh/authorized_keys
   ```

   Do the same on every other machine it should reach, and add a `Host` block
   for each in [image/ssh_config](image/ssh_config).
2. **Reset and stack deploys.** Portainer > My account > Access tokens > add
   one named `sandbox`, then `bin/set-secret sandbox PORTAINER_TOKEN`.
   Without it everything works except `sandbox-reset`.

## Connect Open WebUI

Admin Settings > Integrations > Open Terminal > **+**

- URL `http://sandbox:8000`, Auth **Bearer**, API key from `bin/creds sandbox`
- **Restrict it to your own account.** Anyone allowed to use it has root on
  nautilus through the model.

## Everyday

| Want | Do |
| --- | --- |
| Reset it yourself | Portainer > sandbox > Recreate (or ask the model: `sandbox-reset`) |
| Add a tool to the base image | [image/Dockerfile](image/Dockerfile), push, redeploy the stack |
| Take SSH away | remove its line (`llm@sandbox`) from `~/.ssh/authorized_keys` |
| Take everything away | stop the stack; revoke the `sandbox` token in Portainer |
| New API key | Portainer variable `SANDBOX_API_KEY`, update it in Open WebUI |
