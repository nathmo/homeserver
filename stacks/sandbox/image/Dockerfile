FROM debian:13
RUN apt-get update && apt-get install -y --no-install-recommends \
      sudo openssh-client ca-certificates curl wget git jq ripgrep unzip less nano \
      iputils-ping dnsutils netcat-openbsd procps \
      build-essential python3-venv python3-pip pipx nodejs npm \
      docker-cli docker-compose docker-buildx \
    && rm -rf /var/lib/apt/lists/* \
    && useradd -u 1000 -m -s /bin/bash agent \
    && echo 'agent ALL=(ALL) NOPASSWD:ALL' > /etc/sudoers.d/agent \
    && python3 -m venv /opt/open-terminal \
    && /opt/open-terminal/bin/pip install --no-cache-dir open-terminal==0.19.4
COPY entrypoint.sh sandbox-reset open-terminal-capped /usr/local/bin/
COPY ssh_config /etc/ssh/ssh_config.d/homelab.conf
COPY --chown=agent:agent README.md /home/agent/README.md
RUN chmod 755 /usr/local/bin/entrypoint.sh /usr/local/bin/sandbox-reset /usr/local/bin/open-terminal-capped
ENV OPEN_TERMINAL_ENABLE_DESKTOP=false OPEN_TERMINAL_ENABLE_BROWSER=false
USER agent
WORKDIR /home/agent
ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
