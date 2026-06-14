#!/usr/bin/env python3
"""Greffe des bibliotheques H5P (et leurs dependances runtime) d'un gabarit vers un autre.

Equivalent Linux/web du script PowerShell Graft-H5PLibraries.ps1.

Enrichit un gabarit pauvre (ex: une Game Map qui n'embarque que TrueFalse) avec d'autres
types d'exercices (MultiChoice, Blanks, DragText, MarkTheWords, SingleChoiceSet...) en :
  1) copiant les DOSSIERS de bibliotheques manquants depuis un gabarit source riche
     (typiquement gabarit-column.h5p, qui contient ~64 bibliotheques) ;
  2) suivant en BFS les preloadedDependencies de chaque lib pour ne rien oublier ;
  3) reconstruisant preloadedDependencies de h5p.json a partir des library.json (autoritaire),
     donc SANS entree vide {machineName:""} qui ferait planter le chargement.

Usage :
    python3 graft_h5p_libraries.py \
        --target assets/templates/gabarit-gamemap-working.h5p \
        --source assets/templates/gabarit-column.h5p \
        --libraries H5P.MultiChoice-1.16 H5P.Blanks-1.14 H5P.DragText-1.10 \
        --output assets/templates/gabarit-gamemap-multi.h5p
"""
import argparse
import json
import os
import shutil
import sys
import tempfile
import zipfile
from collections import OrderedDict, deque


def get_lib_deps(root, folder):
    """Renvoie les preloadedDependencies (format 'Name-maj.min') listees dans library.json."""
    lj = os.path.join(root, folder, 'library.json')
    if not os.path.exists(lj):
        return []
    with open(lj, 'r', encoding='utf-8') as f:
        j = json.load(f)
    out = []
    for d in (j.get('preloadedDependencies') or []):
        if d and d.get('machineName'):
            out.append("%s-%s.%s" % (d['machineName'], d['majorVersion'], d['minorVersion']))
    return out


def main():
    ap = argparse.ArgumentParser(description="Greffe de bibliotheques H5P entre gabarits")
    ap.add_argument('--target', required=True, help="Gabarit a enrichir (.h5p)")
    ap.add_argument('--source', required=True, help="Gabarit riche fournissant les libs (.h5p)")
    ap.add_argument('--libraries', nargs='+', required=True, help="Dossiers de libs, ex H5P.MultiChoice-1.16")
    ap.add_argument('--output', required=True)
    args = ap.parse_args()

    work = tempfile.mkdtemp(prefix='h5pgraft_')
    src = tempfile.mkdtemp(prefix='h5pgraft_src_')
    try:
        with zipfile.ZipFile(args.target, 'r') as zf:
            zf.extractall(work)
        with zipfile.ZipFile(args.source, 'r') as zf:
            zf.extractall(src)

        # --- BFS : fermeture des dependances runtime ---
        needed = OrderedDict()
        queue = deque(args.libraries)
        while queue:
            cur = queue.popleft()
            if cur in needed:
                continue
            if not os.path.isdir(os.path.join(src, cur)):
                sys.stderr.write("Bibliotheque absente du source : %s\n" % cur)
                continue
            needed[cur] = True
            for d in get_lib_deps(src, cur):
                if d not in needed:
                    queue.append(d)

        # --- Copie des dossiers manquants ---
        copied = 0
        for f in needed:
            dest = os.path.join(work, f)
            if not os.path.exists(dest):
                shutil.copytree(os.path.join(src, f), dest)
                copied += 1

        # --- h5p.json : union des preloadedDependencies (lues depuis library.json = autoritaire) ---
        h5p_path = os.path.join(work, 'h5p.json')
        with open(h5p_path, 'r', encoding='utf-8') as f:
            h5p = json.load(f)
        dep_set = OrderedDict()
        for d in (h5p.get('preloadedDependencies') or []):
            if d and d.get('machineName'):
                key = "%s-%s.%s" % (d['machineName'], d['majorVersion'], d['minorVersion'])
                dep_set[key] = {'machineName': d['machineName'],
                                'majorVersion': d['majorVersion'],
                                'minorVersion': d['minorVersion']}
        for f in needed:
            lj = os.path.join(src, f, 'library.json')
            if not os.path.exists(lj):
                continue
            with open(lj, 'r', encoding='utf-8') as fh:
                j = json.load(fh)
            key = "%s-%s.%s" % (j['machineName'], j['majorVersion'], j['minorVersion'])
            dep_set[key] = {'machineName': j['machineName'],
                            'majorVersion': j['majorVersion'],
                            'minorVersion': j['minorVersion']}
        h5p['preloadedDependencies'] = list(dep_set.values())
        if 'embedTypes' in h5p and not isinstance(h5p['embedTypes'], list):
            h5p['embedTypes'] = [h5p['embedTypes']]
        with open(h5p_path, 'w', encoding='utf-8') as f:
            f.write(json.dumps(h5p, ensure_ascii=False, separators=(',', ':')))  # SANS BOM

        # --- Re-zip (separateurs '/' obligatoires pour H5P) ---
        if os.path.exists(args.output):
            os.remove(args.output)
        with zipfile.ZipFile(args.output, 'w', zipfile.ZIP_DEFLATED) as zf:
            for root, _dirs, files in os.walk(work):
                for name in files:
                    full = os.path.join(root, name)
                    rel = os.path.relpath(full, work).replace(os.sep, '/')
                    zf.write(full, rel)

        print("Greffe OK -> %s" % args.output)
        print("Dossiers copies : %d | preloadedDependencies : %d" % (copied, len(h5p['preloadedDependencies'])))
        print("Libs runtime : " + ', '.join(dep_set.keys()))
    finally:
        shutil.rmtree(work, ignore_errors=True)
        shutil.rmtree(src, ignore_errors=True)


if __name__ == '__main__':
    main()
