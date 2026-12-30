#!/usr/bin/env python3
"""Local-AI descriptions for the whole Immich library (runs on nautilus).

  1. every photo is captioned from its image (vision model)
  2. every album, text only: a caption for the album, written from all its photo
     captions, then a second description for each photo in the light of it

A photo ends up as:   <your own title>
                      IA: <caption from the image>  Mots-clés : ...
                      Album (<name>) : <description in the light of the album>
An album keeps its description and gets an "IA: " paragraph.

Context comes from Immich's database (read only), writes go through the API, the
model is served by the local Ollama. Progress and every previous description are
kept in state.db, so the job can be stopped and started again at any point, and a
later run only handles what is new. It waits while another model is in use.

  caption.py                     # everything
  caption.py --only "Vias mai 15" --limit 3
  caption.py --revert            # put the previous descriptions back
"""
import argparse, base64, json, os, re, sqlite3, subprocess, sys, time, urllib.error, urllib.request

OLLAMA = "http://127.0.0.1:11434/api"
CTX = 16384   # one size for every call: changing it reloads the model
PETS = {"Boowa": "chien", "Vendredi": "chat", "Mercredi": "chat", "Jeudi": "chat"}
# Camera defaults that are no description of anything.
JUNK = r"^(minolta dsc|back camera|olympus digital camera|sony dsc|dcim.*|\W*)$"
SEASONS = {"hiver": (12, 1, 2, 3), "printemps": (3, 4, 5, 6), "été": (6, 7, 8, 9), "automne": (9, 10, 11, 12)}

PHOTOS_SQL = r"""
select coalesce(json_agg(t), '[]') from (
  select a.id, e.city, e.country, coalesce(e.description,'') description,
    to_char(coalesce(e."dateTimeOriginal", a."fileCreatedAt"), 'YYYY-MM-DD HH24:MI') taken,
    (select json_agg(json_build_object('name', p.name,
        'x', (f."boundingBoxX1"+f."boundingBoxX2")/2.0/nullif(f."imageWidth",0)))
       from asset_face f join person p on p."personGroupId"=f."personGroupId" and p."ownerId"=a."ownerId"
       where f."assetId"=a.id and f."deletedAt" is null and p.name<>'') faces,
    (select json_agg(aa."albumId") from album_asset aa where aa."assetId"=a.id) albums
  from asset a join asset_exif e on e."assetId"=a.id join "user" u on u.id=a."ownerId"
  where u.name=:'owner' and a.type='IMAGE' and a."deletedAt" is null and a.visibility in ('timeline','archive')
    and exists(select 1 from asset_file x where x."assetId"=a.id and x.type='preview')
  order by taken desc, a.id) t;
"""
ALBUMS_SQL = r"""
select coalesce(json_agg(t), '[]') from (
  select id, "albumName" name, coalesce(description,'') description from album
  where "deletedAt" is null order by "albumName", id) t;
"""


def psql(sql, **variables):
    opts = [x for k, v in variables.items() for x in ("-v", f"{k}={v}")]
    out = subprocess.run(["docker", "exec", "-i", "immich_postgres", "psql", "-U", "postgres", "-d", "immich",
                          "-At", "-v", "ON_ERROR_STOP=1", *opts], input=sql, capture_output=True,
                         text=True, check=True).stdout
    return json.loads(out)


def http(url, body=None, method=None, headers=None, timeout=60):
    req = urllib.request.Request(url, None if body is None else json.dumps(body).encode(),
                                 {"Content-Type": "application/json", **(headers or {})}, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


class Immich:
    def __init__(self, key):
        ips = subprocess.run(["docker", "inspect", "immich_server", "-f",
                              "{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}"],
                             capture_output=True, text=True, check=True).stdout.split()
        self.key = key
        for ip in ips:
            self.base = f"http://{ip}:2283/api"
            try:
                self.call("GET", "/server/ping", timeout=5)
                return
            except OSError:
                pass
        sys.exit("Immich API not reachable")

    def call(self, method, path, body=None, raw=False, timeout=60):
        data = http(self.base + path, body, method, {"x-api-key": self.key}, timeout)
        return data if raw else json.loads(data or "null")


def generate(model, text, images=(), predict=500):
    while True:   # someone else's model is loaded: leave the GPU to them
        others = [m["name"] for m in json.loads(http(OLLAMA + "/ps"))["models"] if m["name"] != model]
        if not others:
            break
        time.sleep(60)
    body = {"model": model, "stream": False, "think": False,
            "options": {"temperature": 0.1, "num_ctx": CTX, "num_predict": predict},
            "messages": [{"role": "user", "content": text,
                          "images": [base64.b64encode(i).decode() for i in images]}]}
    res = json.loads(http(OLLAMA + "/chat", body, timeout=1800))
    out = re.sub(r"\n\s*\n+", "\n", res["message"]["content"].replace("**", "")).strip()
    if res.get("done_reason") != "stop" or not out:
        raise ValueError("empty or cut-off answer")
    return out


def human(description):
    """The part of a description that was not written by this script."""
    return re.split(r"(?:^|\n)IA: ", description)[0].strip()


def title(r):
    mine = human(r["description"])
    return "" if re.match(JUNK, mine, re.I) else mine


def side(x):
    return "" if x is None else " (à gauche)" if x < .38 else " (à droite)" if x > .62 else " (au centre)"


def pet_rule(pets):
    named = " ; ".join(f"le {PETS[p]} sur cette photo s'appelle {p}" for p in pets)
    return (f"Animaux : {named}. " if named else "") + \
        "Tout autre animal est seulement 'un chat', 'un chien', etc., sans nom, même si un titre en donne un. "


def clean(text, taken):
    """Drop keywords that would match half the library or contradict the date."""
    head, sep, words = text.rpartition("Mots-clés")
    if not sep:
        return text
    month = int(taken[5:7])
    keep = []
    for w in words.lstrip(" :").split(","):
        w = w.strip(" .\n")
        if re.search(r"album|photo(thèque)?\b|contextuel|immich|^(auto\b|event\b|famille$|\d{4}(-\d\d-\d\d)?$)", w, re.I):
            continue
        if month not in SEASONS.get(w.lower(), (month,)):
            continue
        keep.append(w)
    return f"{head}Mots-clés : {', '.join(filter(None, keep))}"


def caption_prompt(r, albums, pets):
    faces = sorted(r["faces"] or [], key=lambda f: f["x"] or 0)
    notes = [human(a["description"]) for a in albums]
    facts = [("Personnes reconnues, avec leur position", ", ".join(f["name"] + side(f["x"]) for f in faces)),
             ("Albums", " | ".join(a["name"] for a in albums)),
             ("Notes sur ces albums", " | ".join(n for n in notes if n and not n.startswith("auto:"))),
             ("Date", r["taken"][:10]), ("Lieu", ", ".join(x for x in (r["city"], r["country"]) if x)),
             ("Titre existant", title(r))]
    return ("Décris cette photo en français pour la recherche dans une photothèque familiale : "
            "2 phrases factuelles (sujet, action, décor, objets, animaux), puis une ligne 'Mots-clés :' "
            "avec 5 à 10 mots. Pas d'introduction.\n"
            "N'affirme rien que l'image contredit et n'invente pas (ni liens de parenté, ni espèce ou lieu "
            "incertain). N'ajoute ni région ni pays à un lieu. N'attribue un nom qu'aux positions indiquées. "
            + pet_rule(pets) + "Les mots-clés désignent des choses précises (pas 'famille', 'album', 'photo' "
            "ni la date).\n" + "\n".join(f"- {k} : {v}" for k, v in facts if v))


def listing(album, rows, captions):
    """All descriptions of an album: the shared start of every text-only prompt."""
    lines = []
    for r in sorted(rows, key=lambda r: r["taken"]):
        seen = " ".join(captions[r["id"]].rpartition("Mots-clés")[0].split()) or captions[r["id"]]
        lines.append(f"- {r['taken'][:10]}" + (f" [titre : {title(r)}]" if title(r) else "") + f" {seen[:220]}")
    if len(lines) > 200:   # keep the prompt inside the context window
        lines = [lines[i * len(lines) // 200] for i in range(200)]
    note = human(album["description"])
    places = sorted({", ".join(x for x in (r["city"], r["country"]) if x) for r in rows} - {""})
    people = sorted({f["name"] for r in rows for f in r["faces"] or []})
    facts = [("Nom de l'album", album["name"]), ("Note sur l'album", "" if note.startswith("auto:") else note),
             ("Lieux (GPS)", " ; ".join(places)), ("Personnes reconnues (des humains)", ", ".join(people))]
    return ("Voici les descriptions automatiques des photos d'un album familial, dans l'ordre chronologique. "
            "Elles peuvent contenir des erreurs : ne retiens que ce qui revient ou concorde.\n"
            + "\n".join(f"- {k} : {v}" for k, v in facts if v) + "\nPhotos :\n" + "\n".join(lines) + "\n\n")


RULES = ("Règles strictes : ne cite un lieu que s'il figure dans le nom de l'album, la note, le GPS ou un titre, "
         "écrit tel quel, sans région ni pays ajouté. Ne devine ni liens de parenté ni occasion. ")


def account_prompt(shared):
    return (shared + "Écris la légende de cet album en français : 2 à 5 phrases sur ce qui s'est passé (occasion, "
            "lieux, activités, participants) ou, pour une collection thématique, ce qu'elle rassemble. Pas "
            "d'introduction. " + RULES + "Les animaux sont 'un chat', 'un chien', etc., sans nom, sauf si "
            "l'album s'appelle " + ", ".join(PETS) + ".")


def refine_prompt(shared, story, r, caption, pets):
    return (shared + f"Ce qui s'est passé dans cet album : {story}\n\n"
            f"Une photo de l'album, prise le {r['taken'][:10]}, est décrite ainsi : {caption}\n\n"
            "Écris en français une seconde description de CETTE photo, à la lumière de l'album : 1 ou 2 phrases "
            "qui la situent dans ce qui s'est passé, puis 'Mots-clés :' avec 3 à 6 mots. N'ajoute aucun objet ni "
            "personne absents de sa description. Pas d'introduction. " + RULES + pet_rule(pets))


class State:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.executescript(
            "create table if not exists photo(id text primary key, caption text, refined text, album text,"
            " old text, written text, fails int default 0);"
            "create table if not exists album(id text primary key, size int, story text, old text, written text);")

    def get(self, table, key):
        cur = self.db.execute(f"select * from {table} where id=?", (key,))
        row = cur.fetchone()
        return dict(zip((c[0] for c in cur.description), row)) if row else {}

    def set(self, table, key, **values):
        with self.db:
            self.db.execute(f"insert or ignore into {table}(id) values(?)", (key,))
            self.db.execute(f"update {table} set {', '.join(k + '=?' for k in values)} where id=?",
                            (*values.values(), key))


class Run:
    def __init__(self, api, state, model):
        self.api, self.state, self.model, self.errors = api, state, model, 0

    def attempt(self, label, work):
        """One item; an outage of Immich or Ollama ends the run so systemd retries it."""
        try:
            work()
            self.errors = 0
            return True
        except Exception as e:
            self.errors += 1
            print(f"FAILED {label}: {e}", flush=True)
            if self.errors >= 10:
                sys.exit("10 failures in a row, giving up for now")
            if isinstance(e, urllib.error.URLError) and not isinstance(e, urllib.error.HTTPError):
                time.sleep(60)
            return False

    def write_photo(self, asset):
        rec = self.state.get("photo", asset)
        current = (self.api.call("GET", f"/assets/{asset}").get("exifInfo") or {}).get("description") or ""
        if re.search(r"(^|\n)IA: ", current) and current != rec.get("written"):
            return   # edited by hand since, or not ours: leave it
        old = rec["old"] if rec.get("old") is not None else human(current)
        parts = ["IA: " + rec["caption"]]
        if rec.get("refined"):
            parts.append(f"Album ({rec['album']}) : {rec['refined']}")
        new = "\n\n".join(filter(None, [human(current), "\n".join(parts)]))
        if new == current:
            return
        self.state.set("photo", asset, old=old, written=new)
        self.api.call("PUT", f"/assets/{asset}", {"description": new})

    def caption(self, r, albums, pets):
        def work():
            image = self.api.call("GET", f"/assets/{r['id']}/thumbnail?size=preview", raw=True)
            text = clean(generate(self.model, caption_prompt(r, albums, pets), [image]), r["taken"])
            self.state.set("photo", r["id"], caption=text)
            self.write_photo(r["id"])
        if not self.attempt(r["id"], work):
            self.state.set("photo", r["id"], fails=self.state.get("photo", r["id"]).get("fails", 0) + 1)

    def album(self, album, rows, mine, pets):
        """Caption one album, then refine the photos for which it is the event."""
        captions = {r["id"]: c for r in rows if (c := self.state.get("photo", r["id"]).get("caption"))}
        rows = [r for r in rows if r["id"] in captions]
        if not rows:
            return
        shared = listing(album, rows, captions)
        rec = self.state.get("album", album["id"])
        if rec.get("size") != len(rows):   # new, or photos were added since

            def work():
                story = generate(self.model, account_prompt(shared), predict=600)
                current = self.api.call("GET", f"/albums/{album['id']}?withoutAssets=true")["description"]
                new = "\n\n".join(filter(None, [human(current), "IA: " + story]))
                old = rec["old"] if rec.get("old") is not None else current
                self.state.set("album", album["id"], size=len(rows), story=story, old=old, written=new)
                self.api.call("PATCH", f"/albums/{album['id']}", {"description": new})
                print(f"album {album['name']}: {story}", flush=True)
            self.attempt("album " + album["name"], work)
        story = self.state.get("album", album["id"]).get("story")
        for r in rows:
            if not story or r["id"] not in mine or self.state.get("photo", r["id"]).get("refined"):
                continue

            def work():
                prompt = refine_prompt(shared, story, r, captions[r["id"]], pets.get(r["id"], []))
                text = clean(generate(self.model, prompt, predict=250), r["taken"])
                self.state.set("photo", r["id"], refined=text, album=album["name"])
                self.write_photo(r["id"])
            start = time.time()
            if self.attempt("refine " + r["id"], work):
                print(f"refined {r['id']} [{time.time() - start:.1f}s]", flush=True)

    def revert(self):
        for asset, old, written in self.state.db.execute("select id, old, written from photo where written not null"):
            current = (self.api.call("GET", f"/assets/{asset}").get("exifInfo") or {}).get("description") or ""
            if current == written:   # leave later hand edits alone
                self.api.call("PUT", f"/assets/{asset}", {"description": old})
        for album, old, written in self.state.db.execute("select id, old, written from album where written not null"):
            if self.api.call("GET", f"/albums/{album}?withoutAssets=true")["description"] == written:
                self.api.call("PATCH", f"/albums/{album}", {"description": old})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--owner", default="Nathann")
    ap.add_argument("--model", default="qwen3.5:9b")
    ap.add_argument("--dir", default=os.path.expanduser("~/immich-captions"))
    ap.add_argument("--key-file", help="Immich API key (default: ~/immich-captions/key)")
    ap.add_argument("--only", nargs="+", help="restrict to these albums")
    ap.add_argument("--limit", type=int, help="at most this many photos per album (with --only)")
    ap.add_argument("--revert", action="store_true")
    args = ap.parse_args()
    with open(args.key_file or os.path.join(args.dir, "key"), encoding="utf-8") as f:
        api = Immich(f.read().strip())
    state = State(os.path.join(args.dir, "state.db"))
    run = Run(api, state, args.model)
    if args.revert:
        return run.revert()

    photos, albums = psql(PHOTOS_SQL, owner=args.owner), psql(ALBUMS_SQL)
    by_id = {a["id"]: a for a in albums}
    members, pets, own = {}, {}, {}
    for r in photos:
        r["albums"] = [by_id[i] for i in r["albums"] or [] if i in by_id]
        pets[r["id"]] = sorted({a["name"] for a in r["albums"] if a["name"] in PETS})
        for a in r["albums"]:
            members.setdefault(a["id"], []).append(r)
    # "People · x" and IA trial albums are collections of everything, not events
    albums = [a for a in albums if a["id"] in members and not re.match(r"(People · |IA captions)", a["name"])
              and (not args.only or a["name"] in args.only)]
    for r in photos:   # the event of a photo: its smallest album that is not a pet's
        events = [a for a in r["albums"] if a in albums and a["name"] not in PETS]
        if events:
            own.setdefault(min(events, key=lambda a: len(members[a["id"]]))["id"], set()).add(r["id"])
    if args.only:
        wanted = {r["id"] for a in albums for r in members[a["id"]][:args.limit]}
        photos = [r for r in photos if r["id"] in wanted]
        members = {a["id"]: members[a["id"]][:args.limit] for a in albums}

    todo = []
    for r in photos:
        rec = state.get("photo", r["id"])
        if rec.get("fails", 0) < 3 and (not rec.get("caption") or not re.search(r"(^|\n)IA: ", r["description"])):
            todo.append((r, rec))
    print(f"pass 1: {len(todo)} of {len(photos)} photos", flush=True)
    start = time.time()
    for i, (r, rec) in enumerate(todo, 1):
        if rec.get("caption"):
            run.attempt(r["id"], lambda: run.write_photo(r["id"]))
        else:
            run.caption(r, r["albums"] and [a for a in r["albums"] if not a["name"].startswith(("People · ", "IA "))], pets[r["id"]])
        if i % 100 == 0 or i == len(todo):
            print(f"photo {i}/{len(todo)} {(time.time() - start) / i:.1f}s each", flush=True)

    print(f"pass 2: {len(albums)} albums", flush=True)
    for i, a in enumerate(albums, 1):
        run.album(a, members[a["id"]], own.get(a["id"], set()), pets)
        print(f"album {i}/{len(albums)} done", flush=True)
    print("finished", flush=True)


if __name__ == "__main__":
    main()
