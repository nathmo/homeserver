#!/usr/bin/env python3
"""SpiderFoot scans through its web UI's JSON endpoints, standard library only."""
import argparse, base64, html, json, os, sys, time, urllib.error, urllib.parse, urllib.request

BASE = os.environ.get("SPIDERFOOT_URL", "https://spiderfoot.home.aperture.blue").rstrip("/")
LOGIN = base64.b64encode(f"admin:{os.environ.get('SPIDERFOOT_PASSWORD', '')}".encode()).decode()


# the group names in SpiderFoot's modules are capitalised, "all" is not
USECASES = {"passive": "Passive", "footprint": "Footprint", "investigate": "Investigate", "all": "all"}


def call(path, params=None, post=False):
    query = urllib.parse.urlencode(params or {})
    url = BASE + path + ("" if post or not query else "?" + query)
    request = urllib.request.Request(url, query.encode() if post else None,
                                     {"Authorization": "Basic " + LOGIN, "Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=120) as reply:
        text = reply.read().decode()
    return json.loads(text) if text.strip() else None


def check(answer):
    if isinstance(answer, dict) and "error" in answer:
        sys.exit(f"spiderfoot: {answer['error']}")
    return answer


def scans(_):
    rows = call("/scanlist")
    for row in rows:
        risks = " ".join(f"{k}={v}" for k, v in row[8].items() if v)
        print(f"{row[0]}  {row[6]:<16} {row[3]}  {row[7]:>6} results  {row[1]} ({row[2]}) {risks}")

    print(f"({len(rows)} scans)")


def start(args):
    def launch(target):
        return call("/startscan", {"scanname": args.name, "scantarget": target, "modulelist": args.modules,
                                 "typelist": "", "usecase": "" if args.modules else USECASES[args.usecase]}, post=True)

    answer = launch(args.target)
    # SpiderFoot only takes a username or a person's name in quotes.
    if answer and answer[1] == "Unrecognised target type.":
        answer = launch(f'"{args.target}"')
    if not answer or answer[0] != "SUCCESS":
        sys.exit(f"spiderfoot: {answer[1] if answer else 'no answer'}")
    print("started, scan id", answer[1])


def status(args):
    info = call("/scanstatus", {"id": args.id})
    if not info:
        sys.exit("spiderfoot: no such scan")
    print(f"{info[0]} ({info[1]}): {info[5]}; started {info[3]}; findings by risk: {info[6]}")
    print("type (count, unique)")
    for row in call("/scansummary", {"id": args.id, "by": "type"}):
        print(f"  {row[0]:<40} {row[3]:>6} {row[4]:>6}  {row[1]}")
    for row in call("/scancorrelations", {"id": args.id}):
        print(f"correlation [{row[3]}] {row[1]}")


def show(rows, args):
    for row in rows[args.offset:args.offset + args.limit]:
        yield row
    print(f"({args.offset + 1}-{min(args.offset + args.limit, len(rows))} of {len(rows)})")


def results(args):
    rows = check(call("/scaneventresults", {"id": args.id, "eventType": args.type}))
    for row in show(rows, args):
        print(f"{row[10]} | {html.unescape(row[1])[:400]} | from {html.unescape(row[2])[:100]} | {row[3]}")


def search(args):
    # SpiderFoot wants two criteria and answers nothing to a text alone: one search per scan.
    rows = [(scan[1], row) for scan in call("/scanlist")
            for row in check(call("/search", {"id": scan[0], "value": f"*{args.text}*"}, post=True)) or []]
    for name, row in show(rows, args):
        print(f"{name}: " + " | ".join(html.unescape(str(v))[:200] for v in row[:8]))


def stop(args):
    # a stop sent while the scan starts is overwritten by "RUNNING"
    for _ in range(24):
        info = call("/scanstatus", {"id": args.id})
        if not info or info[5] not in ("CREATED", "INITIALIZING", "STARTING"):
            break
        time.sleep(5)
    check(call("/stopscan", {"id": args.id}))
    print("stop requested")


def delete(args):
    check(call("/scandelete", {"id": args.id}))
    print("deleted")


def api(args):
    answer = call(args.path, dict(p.split("=", 1) for p in args.params), post=args.post)
    print(json.dumps(answer, indent=1)[:30000])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)

    def command(function, name, *words, paged=False):
        sub = commands.add_parser(name)
        sub.set_defaults(run=function)
        for word in words:
            sub.add_argument(word)
        if paged:
            sub.add_argument("--limit", type=int, default=100)
            sub.add_argument("--offset", type=int, default=0)
        return sub

    command(scans, "list")
    sub = command(start, "scan", "name", "target")
    sub.add_argument("--usecase", default="passive", choices=list(USECASES))
    sub.add_argument("--modules", default="", help="comma separated sfp_ names, instead of a use case")
    command(status, "status", "id")
    command(results, "results", "id", paged=True).add_argument("--type", default="ALL")
    command(search, "search", "text", paged=True)
    command(stop, "stop", "id")
    command(delete, "delete", "id")
    sub = command(api, "api", "path")
    sub.add_argument("params", nargs="*", help="key=value")
    sub.add_argument("--post", action="store_true")
    args = parser.parse_args()
    try:
        args.run(args)
    except urllib.error.URLError as error:
        sys.exit(f"spiderfoot: {error}")


if __name__ == "__main__":
    main()
