#!/usr/bin/env python3
"""Read the user's Matrix chats through the read-only matrix-reader proxy."""
import argparse, datetime, json, os, sys, urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor

BASE = os.environ.get("MATRIX_READER_URL", "http://matrix-reader:8008") + "/_matrix/client/v3"


def call(path, body=None):
    req = urllib.request.Request(BASE + path, None if body is None else json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=60))


def room(room_id):
    return "/rooms/" + urllib.parse.quote(room_id)


def members(room_id):
    joined = call(room(room_id) + "/joined_members")["joined"]
    return {uid: m.get("display_name") or uid for uid, m in joined.items()}


def name(room_id):
    try:
        return call(room(room_id) + "/state/m.room.name")["name"]
    except (urllib.error.HTTPError, KeyError):
        return ", ".join(list(members(room_id).values())[:4])


def messages(room_id, limit):
    query = urllib.parse.urlencode({"dir": "b", "limit": limit,
                                    "filter": json.dumps({"types": ["m.room.message"]})})
    return call(room(room_id) + "/messages?" + query)["chunk"]


def when(ts):
    return datetime.datetime.fromtimestamp(ts / 1000).strftime("%Y-%m-%d %H:%M")


def line(event, names):
    content = event.get("content", {})
    text = content.get("body", "")
    if content.get("msgtype") not in ("m.text", "m.notice", "m.emote"):
        text = f"[{content.get('msgtype', 'deleted')}] {text}"
    return f"{when(event['origin_server_ts'])}  {names.get(event['sender'], event['sender'])}: {text}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("rooms"); p.add_argument("filter", nargs="?"); p.add_argument("-n", type=int, default=30)
    p = sub.add_parser("read"); p.add_argument("room"); p.add_argument("-n", type=int, default=40)
    p = sub.add_parser("search"); p.add_argument("term"); p.add_argument("-n", type=int, default=20)
    args = parser.parse_args()

    if args.cmd == "rooms":
        with ThreadPoolExecutor(8) as pool:
            ids = call("/joined_rooms")["joined_rooms"]
            rooms = list(zip(ids, pool.map(name, ids)))
            if args.filter:
                rooms = [r for r in rooms if args.filter.lower() in r[1].lower()]
            last = pool.map(lambda r: messages(r[0], 1), rooms)
            rows = sorted(((m[0]["origin_server_ts"] if m else 0, i, n) for (i, n), m in zip(rooms, last)), reverse=True)
        for ts, room_id, room_name in rows[:args.n]:
            print(f"{when(ts) if ts else '-':16}  {room_id}  {room_name}")
    elif args.cmd == "read":
        names = members(args.room)
        for event in reversed(messages(args.room, args.n)):
            print(line(event, names))
    else:
        found = call("/search", {"search_categories": {"room_events": {
            "search_term": args.term, "order_by": "recent", "filter": {"limit": args.n}}}})
        names = {}
        for hit in found["search_categories"]["room_events"]["results"]:
            event = hit["result"]
            rid = event["room_id"]
            names.setdefault(rid, name(rid))
            print(f"[{names[rid]}  {rid}]  {line(event, {})}")


if __name__ == "__main__":
    try:
        main()
    except urllib.error.HTTPError as e:
        sys.exit(f"Matrix said {e.code}: {e.read().decode()[:300]}"
                 + ("\nThe user has to run bin/hermes-matrix-login on nautilus." if e.code == 401 else ""))
