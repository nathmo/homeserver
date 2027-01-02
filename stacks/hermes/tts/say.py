#!/usr/bin/env python3
"""say.py TEXT_FILE OUT.wav: local Piper speech, in a French or an English voice to match the text."""
import re, sys, wave
from pathlib import Path

VOICES = {"fr": "fr_FR-siwis-medium", "en": "en_US-lessac-medium"}
FOLDER = Path("/opt/data/cache/piper-voices")
FRENCH = set("le la les un une des du de et est je tu il elle nous vous ils que qui pas ne ce ça cette "
             "pour avec sur dans au aux mais oui non bonjour salut merci voici tes mes ton ta mon ma son sa "
             "suis es sommes peux peut fait très bien aussi donc alors rien plus".split())
ENGLISH = set("the a an and is are am i you he she it we they that which not this these for with on in at to "
              "of but yes no hello hi thanks here your my his her be can do does done very well also so then "
              "nothing more have has was were will would".split())


def language(text):
    words = re.findall(r"[a-zàâçéèêëîïôûùüœ]+", text.lower())
    french = sum(w in FRENCH for w in words) + len(re.findall(r"[àâçéèêëîïôûùœ]", text.lower()))
    french += len(re.findall(r"\b[cdjlmnst]['’](?=[aeiouyéèêh])|\bqu['’]", text.lower()))
    return "fr" if french > sum(w in ENGLISH for w in words) else "en"


def main(source, target):
    from piper import PiperVoice
    from piper.download_voices import download_voice
    text = Path(source).read_text(encoding="utf-8")
    name = VOICES[language(text)]
    if not (FOLDER / f"{name}.onnx").exists():
        FOLDER.mkdir(parents=True, exist_ok=True)
        download_voice(name, FOLDER)
    with wave.open(target, "wb") as out:
        PiperVoice.load(FOLDER / f"{name}.onnx").synthesize_wav(text, out)


if __name__ == "__main__":
    main(*sys.argv[1:3])
