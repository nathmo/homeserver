#!/usr/bin/env python3
"""Calendars, tasks and contacts on Radicale (CalDAV/CardDAV), standard library only."""
import argparse, base64, datetime as dt, os, re, sys, time, urllib.error, urllib.parse, urllib.request, uuid
import xml.etree.ElementTree as ET
from pathlib import Path
from zoneinfo import ZoneInfo

BASE = os.environ.get("DAV_URL", "https://dav.home.aperture.blue").rstrip("/")
OWNER = os.environ.get("DAV_OWNER", "nathann")
LOGIN = base64.b64encode(f"iris:{os.environ.get('DAV_PASSWORD', '')}".encode()).decode()
ZONE = ZoneInfo("Europe/Zurich")
BACKUPS = Path(os.environ.get("DAV_BACKUPS", "/opt/data/dav-backups"))
NS = {"d": "DAV:", "c": "urn:ietf:params:xml:ns:caldav", "a": "urn:ietf:params:xml:ns:carddav"}


def request(method, href, body=None, headers={}):
    req = urllib.request.Request(BASE + href, body.encode() if body else None,
                                 {"Authorization": "Basic " + LOGIN, **headers}, method=method)
    with urllib.request.urlopen(req, timeout=60) as reply:
        return reply.read().decode(), reply.headers


def collections():
    body = ('<d:propfind xmlns:d="DAV:"><d:prop><d:displayname/><d:resourcetype/></d:prop></d:propfind>')
    text, _ = request("PROPFIND", f"/{OWNER}/", body, {"Depth": "1"})
    for r in ET.fromstring(text).findall("d:response", NS):
        href = r.findtext("d:href", namespaces=NS)
        kind = r.find(".//d:resourcetype", NS)
        if kind.find("c:calendar", NS) is not None:
            yield href, r.findtext(".//d:displayname", namespaces=NS), "calendar"
        elif kind.find("a:addressbook", NS) is not None:
            yield href, r.findtext(".//d:displayname", namespaces=NS), "contacts"


def collection(name, kind):
    found = [c for c in collections() if c[2] == kind and name in (None, c[1], c[0].strip("/").split("/")[-1])]
    if len(found) != 1:
        sys.exit(f"pick one {kind} collection: " + ", ".join(c[0].strip('/').split('/')[-1] for c in collections() if c[2] == kind))
    return found[0][0]


def items(href, kind, span=None):
    """(href, text) of every item; with a time span, events only, recurrences expanded."""
    if kind == "contacts":
        tag, data, query = "a:addressbook-query", "<a:address-data/>", ""
    else:
        tag, query = "c:calendar-query", '<c:filter><c:comp-filter name="VCALENDAR"/></c:filter>'
        data = "<c:calendar-data/>"
        if span:
            start, end = (t.astimezone(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ") for t in span)
            data = f'<c:calendar-data><c:expand start="{start}" end="{end}"/></c:calendar-data>'
            query = ('<c:filter><c:comp-filter name="VCALENDAR"><c:comp-filter name="VEVENT">'
                     f'<c:time-range start="{start}" end="{end}"/></c:comp-filter></c:comp-filter></c:filter>')
    body = (f'<{tag} xmlns:d="DAV:" xmlns:c="{NS["c"]}" xmlns:a="{NS["a"]}">'
            f"<d:prop><d:getetag/>{data}</d:prop>{query}</{tag}>")
    text, _ = request("REPORT", href, body, {"Depth": "1", "Content-Type": "application/xml"})
    for r in ET.fromstring(text).findall("d:response", NS):
        value = r.find(".//c:calendar-data", NS)
        if value is None:
            value = r.find(".//a:address-data", NS)
        if value is not None and value.text:
            yield r.findtext("d:href", namespaces=NS), value.text


def unfold(text):
    return re.sub(r"\r?\n[ \t]", "", text).splitlines()


def fields(lines):
    out = {}
    for line in lines:
        key, _, value = line.partition(":")
        out.setdefault(key.split(";")[0].split(".")[-1], []).append(value.replace("\\,", ",").replace("\\n", " "))
    return out


def blocks(text, name):
    for found in re.findall(rf"BEGIN:{name}\r?\n(.*?)END:{name}", text, re.S):
        yield fields(unfold(found))


def local(value):
    if len(value) == 8:
        return f"{value[:4]}-{value[4:6]}-{value[6:]}"
    when = dt.datetime.strptime(value[:15], "%Y%m%dT%H%M%S")
    if value.endswith("Z"):
        when = when.replace(tzinfo=dt.timezone.utc).astimezone(ZONE)
    return when.strftime("%Y-%m-%d %H:%M")


def summary(href, text):
    one = lambda f, k: f.get(k, [""])[0]
    for card in blocks(text, "VCARD"):
        return f"{one(card, 'FN')} | {', '.join(card.get('TEL', []))} | {', '.join(card.get('EMAIL', []))} | {href}"
    for kind, key in (("VEVENT", "DTSTART"), ("VTODO", "DUE")):
        for e in blocks(text, kind):
            when = local(one(e, key)) if one(e, key) else "no date"
            status = f" [{one(e, 'STATUS')}]" if kind == "VTODO" and one(e, "STATUS") else ""
            return f"{when} | {one(e, 'SUMMARY')}{status} | {one(e, 'LOCATION')} | {href}"
    return href


def escape(value):
    return value.replace("\\", "\\\\").replace("\r", "").replace("\n", "\\n").replace(",", "\\,").replace(";", "\\;")


def stamp(value):
    return value.astimezone(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def parse_when(value):
    if len(value) == 10:
        return dt.date.fromisoformat(value)
    return dt.datetime.fromisoformat(value).replace(tzinfo=ZONE)


def create(folder, extension, text, uid):
    href = f"{folder}{uid}.{extension}"
    kind = "text/calendar" if extension == "ics" else "text/vcard"
    request("PUT", href, text, {"Content-Type": kind + "; charset=utf-8", "If-None-Match": "*"})
    print("created:", summary(href, text))


def calendar(folder, kind, lines, uid):
    body = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//iris//EN", f"BEGIN:{kind}", f"UID:{uid}",
            f"DTSTAMP:{stamp(dt.datetime.now(ZONE))}", *lines, f"END:{kind}", "END:VCALENDAR", ""]
    create(folder, "ics", "\r\n".join(body), uid)


def backup(href):
    """Save the current version before it is changed; returns its etag."""
    text, headers = request("GET", urllib.parse.quote(href, safe="/%@"))
    BACKUPS.mkdir(parents=True, exist_ok=True)
    (BACKUPS / f"{time.strftime('%Y%m%d-%H%M%S')}-{href.rstrip('/').split('/')[-1]}").write_text(text, newline="")
    return headers["ETag"]


def item(href):
    if not re.fullmatch(rf"/{OWNER}/[^/]+/[^/]+\.(ics|vcf)", href):
        sys.exit("give the href of one item, as printed by events or find")
    return href


def main():
    p = argparse.ArgumentParser(description=__doc__)
    s = p.add_subparsers(dest="cmd", required=True)
    s.add_parser("collections")
    e = s.add_parser("events"); e.add_argument("--from", dest="start"); e.add_argument("--days", type=int, default=7)
    f = s.add_parser("find"); f.add_argument("text")
    for name in ("show", "delete"):
        s.add_parser(name).add_argument("href")
    r = s.add_parser("replace"); r.add_argument("href"); r.add_argument("file")
    a = s.add_parser("add-event"); a.add_argument("calendar"); a.add_argument("title"); a.add_argument("start")
    a.add_argument("--minutes", type=int, default=60); a.add_argument("--location"); a.add_argument("--notes")
    t = s.add_parser("add-task"); t.add_argument("calendar"); t.add_argument("title"); t.add_argument("--due")
    c = s.add_parser("add-contact"); c.add_argument("name"); c.add_argument("--phone", action="append", default=[])
    c.add_argument("--email", action="append", default=[]); c.add_argument("--birthday")
    args = p.parse_args()
    uid = str(uuid.uuid4())

    if args.cmd == "collections":
        for href, name, kind in collections():
            print(f"{kind:9} {href.strip('/').split('/')[-1]:40} {name}")
    elif args.cmd == "events":
        start = dt.datetime.fromisoformat(args.start).replace(tzinfo=ZONE) if args.start else \
            dt.datetime.now(ZONE).replace(hour=0, minute=0, second=0, microsecond=0)
        span, rows = (start, start + dt.timedelta(days=args.days)), []
        for href, name, kind in collections():
            if kind == "calendar":
                for item_href, text in items(href, kind, span):
                    for e in re.findall(r"BEGIN:VEVENT\r?\n.*?END:VEVENT", text, re.S):
                        rows.append(f"{summary(item_href, e)}  ({name})")
        print("\n".join(sorted(rows)) or "nothing")
    elif args.cmd == "find":
        needle, count = args.text.casefold(), 0
        for href, name, kind in collections():
            for item_href, text in items(href, kind):
                plain = "\n".join(unfold(text))
                plain = re.sub(r"(?m)^PHOTO.*$", "", plain)
                if needle in plain.casefold() and count < 40:
                    print(f"{summary(item_href, text)}  ({name})")
                    count += 1
        print(f"{count} found")
    elif args.cmd == "show":
        text = request("GET", urllib.parse.quote(item(args.href), safe="/%@"))[0]
        print(re.sub(r"(?m)^(PHOTO[^:]*:).*(\r?\n[ \t].*)*", r"\1(picture left out)", text))
    elif args.cmd == "delete":
        etag = backup(item(args.href))
        request("DELETE", urllib.parse.quote(args.href, safe="/%@"), headers={"If-Match": etag})
        print("deleted", args.href)
    elif args.cmd == "replace":
        new = Path(args.file).read_text()
        if "(picture left out)" in new:      # keep the picture the model did not see
            old = request("GET", urllib.parse.quote(item(args.href), safe="/%@"))[0]
            photo = re.search(r"(?m)^PHOTO.*(?:\r?\n[ \t].*)*", old)
            new = re.sub(r"(?m)^PHOTO[^:]*:\(picture left out\)", lambda _: photo.group(0), new)
        etag = backup(item(args.href))
        kind = "text/calendar" if args.href.endswith(".ics") else "text/vcard"
        request("PUT", urllib.parse.quote(args.href, safe="/%@"), new,
                {"If-Match": etag, "Content-Type": kind + "; charset=utf-8"})
        print("replaced", args.href)
    elif args.cmd == "add-event":
        start = parse_when(args.start)
        if isinstance(start, dt.datetime):
            lines = [f"DTSTART:{stamp(start)}", f"DTEND:{stamp(start + dt.timedelta(minutes=args.minutes))}"]
        else:
            lines = [f"DTSTART;VALUE=DATE:{start:%Y%m%d}", f"DTEND;VALUE=DATE:{start + dt.timedelta(days=1):%Y%m%d}"]
        lines.append(f"SUMMARY:{escape(args.title)}")
        lines += [f"LOCATION:{escape(args.location)}"] if args.location else []
        lines += [f"DESCRIPTION:{escape(args.notes)}"] if args.notes else []
        calendar(collection(args.calendar, "calendar"), "VEVENT", lines, uid)
    elif args.cmd == "add-task":
        due = [f"DUE;VALUE=DATE:{dt.date.fromisoformat(args.due):%Y%m%d}"] if args.due else []
        calendar(collection(args.calendar, "calendar"), "VTODO", [f"SUMMARY:{escape(args.title)}", *due], uid)
    else:
        parts = args.name.rsplit(" ", 1)
        family, given = (parts[1], parts[0]) if len(parts) == 2 else ("", parts[0])
        lines = ["BEGIN:VCARD", "VERSION:3.0", f"UID:{uid}", f"FN:{escape(args.name)}",
                 f"N:{escape(family)};{escape(given)};;;",
                 *[f"TEL;TYPE=CELL:{escape(v)}" for v in args.phone],
                 *[f"EMAIL:{escape(v)}" for v in args.email],
                 *([f"BDAY:{dt.date.fromisoformat(args.birthday):%Y-%m-%d}"] if args.birthday else []),
                 "END:VCARD", ""]
        create(collection(None, "contacts"), "vcf", "\r\n".join(lines), uid)


if __name__ == "__main__":
    try:
        main()
    except urllib.error.HTTPError as error:
        sys.exit(f"Radicale said {error.code} {error.reason}"
                 + (" (changed meanwhile: show it again)" if error.code == 412 else ""))
