# home stack

Home Assistant, the Matter server (matter.js) and ESPHome, all on host networking.

## First start

1. Open `http://192.168.3.10:8123` (direct, not through Traefik yet) and create the owner account.
2. Settings > System > Network > HTTP server:
   - turn on **Trust X-Forwarded-For**
   - **Trusted proxies**: `172.16.0.0/12`
   Since HA 2026.8 this is set in the UI, not in `configuration.yaml`.
3. From now on use `https://ha.home.aperture.blue`.
4. Settings > Devices > Add integration:
   - **Matter**: server URL `ws://localhost:5580/ws`
   - **IKEA DIRIGERA** (Matter bridge): pair through the Matter integration
   - **IKEA TRÅDFRI**: enter the gateway's IP and the security code on its label
   - **Wyoming**: `127.0.0.1` ports 10300 (whisper), 10200 (piper), 10400 (openwakeword)
   - **Ollama**: `http://127.0.0.1:11434`
