#!/usr/bin/env python3
"""Recherche de vraies images libres de droits sur Wikimedia Commons.

Equivalent Linux/web du script PowerShell Find-WikimediaImages.ps1.

Interroge l'API publique de Wikimedia Commons (generator=search dans l'espace de
noms Fichier) pour ne JAMAIS inventer d'URL : on ne propose que des images qui
existent reellement et dont la licence est connue. A utiliser avant de remplir
les champs "asset" / "media" d'un contenu H5P.

Usage :
    python3 find_wikimedia_images.py --query "Tim Berners-Lee" "ARPANET logical map" --validate
    python3 find_wikimedia_images.py --query "Gutenberg printing press" --limit 5 --json

--query    : un ou plusieurs termes (en ANGLAIS de preference, Commons est indexe en anglais).
--limit    : nombre de candidats par terme (defaut 3).
--validate : teste chaque URL en HTTP HEAD et ne garde que les images repondant 200.
--json     : sortie JSON (usage programmatique).

N'utilise que la bibliotheque standard Python (urllib) : aucune dependance a installer.
"""
import argparse
import json
import re
import sys
import time
import urllib.parse
import urllib.request

UA = "ClaudeCode-H5P-Skill/1.0 (educational content; contact: teacher)"
OK_EXT = re.compile(r'\.(jpg|jpeg|png|gif|svg|webp)$', re.IGNORECASE)
TAG_RE = re.compile(r'<[^>]+>')
WS_RE = re.compile(r'\s+')


def clean_html(s):
    if not s:
        return ""
    return WS_RE.sub(' ', TAG_RE.sub('', s)).strip()


def http_get_json(url, timeout=25):
    req = urllib.request.Request(url, headers={'User-Agent': UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode('utf-8'))


def http_head_status(url, timeout=20):
    req = urllib.request.Request(url, headers={'User-Agent': UA}, method='HEAD')
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.getcode()
    except urllib.error.HTTPError as e:
        return e.code
    except Exception:
        return -1


def main():
    ap = argparse.ArgumentParser(description="Recherche d'images libres Wikimedia Commons")
    ap.add_argument('--query', nargs='+', required=True)
    ap.add_argument('--limit', type=int, default=3)
    ap.add_argument('--validate', action='store_true')
    ap.add_argument('--json', dest='as_json', action='store_true')
    args = ap.parse_args()

    results = []

    for term in args.query:
        enc = urllib.parse.quote(term, safe='')
        api = ("https://commons.wikimedia.org/w/api.php?action=query&generator=search"
               "&gsrsearch=%s&gsrnamespace=6&gsrlimit=%d"
               "&prop=imageinfo&iiprop=url|extmetadata&format=json" % (enc, args.limit))
        try:
            r = http_get_json(api)
        except Exception as e:
            sys.stderr.write("Recherche echouee pour '%s' : %s\n" % (term, e))
            continue

        pages = (r.get('query') or {}).get('pages')
        if not pages:
            sys.stderr.write("Aucun resultat pour '%s'.\n" % term)
            continue

        # pages est un dict ; on trie par 'index' comme le faisait Sort-Object index.
        for p in sorted(pages.values(), key=lambda x: x.get('index', 0)):
            ii_list = p.get('imageinfo')
            if not ii_list:
                continue
            ii = ii_list[0]
            url = ii.get('url', '')
            if not OK_EXT.search(url):
                continue  # ecarte PDF, etc.

            status = None
            if args.validate:
                status = http_head_status(url)
                if status != 200:
                    # 429 = limite de debit (l'image existe quand meme) ; on reessaie une fois.
                    time.sleep(1.2)
                    status = http_head_status(url)
                time.sleep(0.4)  # politesse anti-429
                if status != 200:
                    continue

            extmeta = ii.get('extmetadata') or {}
            results.append({
                'query': term,
                'title': p.get('title'),
                'url': url,
                'license': clean_html((extmeta.get('LicenseShortName') or {}).get('value')),
                'artist': clean_html((extmeta.get('Artist') or {}).get('value')),
                'descriptionUrl': ii.get('descriptionurl'),
                'httpStatus': status,
            })

    if args.as_json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
        return 0

    if not results:
        print("Aucune image exploitable trouvee.")
        return 0
    for x in results:
        print("- %s" % x['title'])
        print("    url     : %s" % x['url'])
        print("    licence : %s" % x['license'])
        if x['artist']:
            print("    auteur  : %s" % x['artist'])
        if args.validate:
            print("    http    : %s" % x['httpStatus'])
        print("")
    print("%d image(s) trouvee(s)." % len(results))
    return 0


if __name__ == '__main__':
    sys.exit(main())
