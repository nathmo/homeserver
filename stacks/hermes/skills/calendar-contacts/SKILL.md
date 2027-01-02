---
name: calendar-contacts
description: Read, add, change and delete the user's calendar events, tasks and contacts (Radicale, synced to their phone and PC).
version: 1.0.0
---

# Calendar, tasks and contacts

Run with the terminal tool:

    D=/opt/data/skills/homelab/calendar-contacts/dav.py
    python3 $D collections                       # calendars and address book
    python3 $D events --days 14                  # what is coming (recurring ones expanded)
    python3 $D events --from 2027-03-01 --days 31
    python3 $D find dentist                      # events, tasks and contacts containing a text
    python3 $D show <href>                       # the raw item
    python3 $D add-event nathann-perso "Dentist" "2027-01-12 14:30" --minutes 45 --location "Lausanne"
    python3 $D add-event anniversaires "Trip" 2027-02-01          # all day
    python3 $D add-task taches "Renew passport" --due 2027-03-01
    python3 $D add-contact "Jane Doe" --phone +41790000000 --email j@x.ch
    python3 $D replace <href> /tmp/new.ics       # whole item, edited from `show`
    python3 $D delete <href>

Times are Europe/Zurich.

## Rules
- These sync to the user's phone. Before changing or deleting anything, say which
  item and what will change, and wait for the user's yes. Adding something they
  just asked for needs no confirmation.
- Never change or delete several items in one go unless the user listed them.
- Before adding a contact, `find` the name and number: never create a second
  contact for the same person; edit the existing one.
- To edit, `show` the item, change only the needed lines, keep the UID, `replace`.
- The previous version of every replaced or deleted item is saved in
  /opt/data/dav-backups/.
