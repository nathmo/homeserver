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
| Messenger | `@facebookbot:aperture.blue` | `login facebook`, then cookies (see below) |
| Instagram | `@instagrambot:aperture.blue` | `login instagram`, then cookies (see below) |
| Slack | `@slackbot:aperture.blue` | `login token`, then token + cookie from app.slack.com (bot explains) |
| Discord | `@discordbot:aperture.blue` | QR code from the Discord app |
| Telegram | `@telegrambot:aperture.blue` | phone number (after enabling, see below) |

Each person's chats are only visible in their own Matrix account.

### Cookies for Messenger / Instagram
1. Private browser window, log in to facebook.com (or instagram.com).
2. F12 > Network, filter `graphql`, click around until requests appear.
3. Right-click one > Copy > **Copy as cURL (bash / POSIX)**, not the cmd / Windows variant.
4. Paste it to the bot as one message, then close the window **without logging out**.

Instagram cookies only work with the Instagram bot, Facebook ones with the Facebook bot.

## Add a bridge to a running install
```sh
stacks/matrix/setup.sh instagram slack   # only the new ones: re-running an existing bridge renews its tokens
docker restart synapse                   # picks up the new registrations
```
Then deploy the stack.

## Telegram bridge (prepared)
1. https://my.telegram.org > API development tools > create an app.
2. `bin/set-secret matrix TELEGRAM_API_ID TELEGRAM_API_HASH`
3. `stacks/matrix/setup.sh telegram`
4. Portainer > Stacks > matrix > Environment: add `COMPOSE_PROFILES=telegram`, update the stack.

## Rebuild from scratch
`stacks/matrix/setup.sh` regenerates configs if missing (keeps existing ones), then deploy.
Everything (signing key, bridge configs) lives in /srv/appdata/matrix, copied nightly to tank/appdata.
