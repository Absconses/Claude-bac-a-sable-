#!/usr/bin/env python3
"""Assemble un fichier .h5p importable dans Lumi a partir d'un gabarit et d'un content.json.

Equivalent Linux/web du script PowerShell Build-H5PPackage.ps1.

Un .h5p est une archive ZIP qui contient : h5p.json (manifeste) + content/content.json
+ un dossier par bibliotheque (le code JS/CSS du type de contenu).

On ne peut PAS fabriquer les bibliotheques a partir de rien. L'astuce robuste :
reutiliser celles d'un GABARIT - une activite du MEME type exportee une fois depuis
Lumi (Menu > Exporter / "Download .h5p"). Cela garantit la compatibilite de version.

Ce script :
  1. extrait le gabarit,
  2. remplace content/content.json par le tien,
  3. met a jour le titre dans h5p.json (langue 'fr') + complete preloadedDependencies
     (closure des bibliotheques reellement utilisees -> evite "Unable to find constructor"),
  4. re-zippe le tout en .h5p avec des separateurs '/' conformes a H5P.

Les images en URL externe (Wikimedia) n'ont PAS besoin d'etre empaquetees : H5P les
charge a distance. Le contenu reste donc leger.

Usage :
    python3 build_h5p_package.py --template assets/templates/gabarit-timeline.h5p \
        --content content.json --output frise-internet.h5p --title "Naissance d'Internet"

Options :
    --keep-media        conserve les medias du content/ du gabarit (par defaut on ne garde
                        que content.json, nos medias etant des URL externes).
    --media a.jpg b.png images a injecter dans content/images/ (types a image embarquee).
    --audio a.mp3       audios a injecter dans content/audios/ (Dictation, Audio...).
"""
import argparse
import json
import os
import re
import shutil
import sys
import tempfile
import zipfile
from collections import deque

LIB_REF_RE = re.compile(r'^(\S+)\s+(\d+)\.(\d+)$')


def collect_used_libraries(node, found):
    """Parcourt recursivement le content et collecte toutes les valeurs 'library' (ex 'H5P.X 1.2')."""
    if node is None:
        return
    if isinstance(node, list):
        for x in node:
            collect_used_libraries(x, found)
        return
    if isinstance(node, dict):
        for k, v in node.items():
            if k == 'library' and isinstance(v, str) and LIB_REF_RE.match(v):
                found.add(v)
            collect_used_libraries(v, found)


def write_text_no_bom(path, text):
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)


def zip_dir_as_h5p(work, output):
    """Re-zippe le dossier work en .h5p avec separateurs '/' (conformite H5P)."""
    if os.path.exists(output):
        os.remove(output)
    with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as zf:
        for root, _dirs, files in os.walk(work):
            for name in files:
                full = os.path.join(root, name)
                rel = os.path.relpath(full, work).replace(os.sep, '/')
                zf.write(full, rel)


def main():
    ap = argparse.ArgumentParser(description="Empaquette un .h5p a partir d'un gabarit")
    ap.add_argument('--template', required=True)
    ap.add_argument('--content', required=True)
    ap.add_argument('--output', required=True)
    ap.add_argument('--title')
    ap.add_argument('--keep-media', action='store_true')
    ap.add_argument('--media', nargs='*', default=[])
    ap.add_argument('--audio', nargs='*', default=[])
    args = ap.parse_args()

    for f in (args.template, args.content):
        if not os.path.exists(f):
            raise SystemExit("Fichier introuvable : %s" % f)

    title = args.title or os.path.splitext(os.path.basename(args.output))[0]

    work = tempfile.mkdtemp(prefix='h5pbuild_')
    try:
        # 1) Extraction du gabarit
        with zipfile.ZipFile(args.template, 'r') as zf:
            zf.extractall(work)

        manifest_path = os.path.join(work, 'h5p.json')
        if not os.path.exists(manifest_path):
            raise SystemExit("Gabarit invalide : h5p.json absent. Ce n'est pas un .h5p valide.")

        # 2) content/content.json
        content_dir = os.path.join(work, 'content')
        if not os.path.exists(content_dir):
            os.makedirs(content_dir)
        if not args.keep_media:
            for entry in os.listdir(content_dir):
                p = os.path.join(content_dir, entry)
                shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)

        with open(args.content, 'r', encoding='utf-8') as f:
            content_raw = f.read()
        content_obj = json.loads(content_raw)  # leve une erreur si invalide
        write_text_no_bom(os.path.join(content_dir, 'content.json'), content_raw)

        # Injecter medias / audios fournis
        if args.media:
            img_dir = os.path.join(content_dir, 'images')
            os.makedirs(img_dir, exist_ok=True)
            for mf in args.media:
                if os.path.exists(mf):
                    shutil.copy(mf, img_dir)
                else:
                    sys.stderr.write("Media introuvable : %s\n" % mf)
        if args.audio:
            aud_dir = os.path.join(content_dir, 'audios')
            os.makedirs(aud_dir, exist_ok=True)
            for af in args.audio:
                if os.path.exists(af):
                    shutil.copy(af, aud_dir)
                else:
                    sys.stderr.write("Audio introuvable : %s\n" % af)

        # 3) Manifeste : titre + langue + closure des dependances
        with open(manifest_path, 'r', encoding='utf-8') as f:
            manifest = json.load(f)
        manifest['title'] = title
        manifest['language'] = 'fr'

        # Closure : toutes les bibliotheques utilisees + leurs preloadedDependencies presentes.
        used = set()
        collect_used_libraries(content_obj, used)
        queue = deque(used)
        closure = set()
        while queue:
            cur = queue.popleft()
            if cur in closure:
                continue
            closure.add(cur)
            m = LIB_REF_RE.match(cur)
            if m:
                folder = "%s-%s.%s" % (m.group(1), m.group(2), m.group(3))
                lj = os.path.join(work, folder, 'library.json')
                if os.path.exists(lj):
                    with open(lj, 'r', encoding='utf-8') as f:
                        ljson = json.load(f)
                    for d in (ljson.get('preloadedDependencies') or []):
                        if d.get('machineName'):
                            queue.append("%s %s.%s" % (d['machineName'], d['majorVersion'], d['minorVersion']))

        existing = set()
        dep_list = []
        for d in (manifest.get('preloadedDependencies') or []):
            if d.get('machineName'):
                existing.add("%s %s.%s" % (d['machineName'], d['majorVersion'], d['minorVersion']))
            dep_list.append(d)
        added = 0
        for c in closure:
            if c in existing:
                continue
            m = LIB_REF_RE.match(c)
            if m and os.path.isdir(os.path.join(work, "%s-%s.%s" % (m.group(1), m.group(2), m.group(3)))):
                dep_list.append({'machineName': m.group(1),
                                 'majorVersion': int(m.group(2)),
                                 'minorVersion': int(m.group(3))})
                existing.add(c)
                added += 1
        manifest['preloadedDependencies'] = dep_list
        if added:
            print("   + %d bibliotheque(s) ajoutee(s) au manifeste (sous-modules utilises)." % added)

        write_text_no_bom(manifest_path, json.dumps(manifest, ensure_ascii=False, separators=(',', ':')))
        main_lib = manifest.get('mainLibrary')

        # 4) Re-zip
        zip_dir_as_h5p(work, args.output)

        size_ko = round(os.path.getsize(args.output) / 1024, 1)
        print("[OK] Paquet cree : %s (%s Ko)" % (args.output, size_ko))
        print("   Type principal : %s" % main_lib)
        print("   Titre          : %s" % title)
        print("   -> Importe-le dans Lumi via : Fichier > Ouvrir (ou glisser-deposer).")
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == '__main__':
    main()
