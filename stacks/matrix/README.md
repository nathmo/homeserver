# matrix

Synapse for `aperture.blue` (users look like `@name:aperture.blue`), federation off,
no public sign-up. Element web at https://chat.home.aperture.blue.
Apps (Element X, FluffyChat…): homeserver `https://matrix.home.aperture.blue`.

## Create accounts (one per person)
```sh
ssh nemo@192.168.3.10
docker exec -it synapse register_new_matrix_user -c /data/homeserver.yaml http://localhost:8008
# answer "yes" to "Make admin" for yourself. Create @admin too if you want bridge admin rights on a separate account.
```
Bridges give admin rights to `@admin:aperture.blue` and normal use to every
`aperture.blue` account (`bridge.permissions` in each bridge's config.yaml).

## Connect your messengers (each person, from their own account)
Start a chat with the bot, send `login`, follow the instructions:

| Network | Bot | Login |
| --- | --- | --- |
| WhatsApp | `@whatsappbot:aperture.blue` | QR code from the WhatsApp app (Linked devices) |
| Signal | `@signalbot:aperture.blue` | QR code from the Signal app (Linked devices) |
| Messenger / Instagram | `@facebookbot:aperture.blue` | cookies from a logged-in browser (bot explains) |
| Discord | `@discordbot:aperture.blue` | QR code from the Discord app |
| Telegram | `@telegrambot:aperture.blue` | phone number (after enabling, see below) |

Each person's chats are only visible in their own Matrix account.

## Telegram bridge (prepared)
1. https://my.telegram.org > API development tools > create an app.
2. `bin/set-secret matrix TELEGRAM_API_ID TELEGRAM_API_HASH`
3. `stacks/matrix/setup.sh telegram`
4. Portainer > Stacks > matrix > Environment: add `COMPOSE_PROFILES=telegram`, update the stack.

## Rebuild from scratch
`stacks/matrix/setup.sh` regenerates configs if missing (keeps existing ones), then deploy.
Everything (signing key, bridge configs) lives in /srv/appdata/matrix, copied nightly to tank/appdata.
