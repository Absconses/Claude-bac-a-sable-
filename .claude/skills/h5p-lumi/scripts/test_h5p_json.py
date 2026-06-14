#!/usr/bin/env python3
"""Valide un fichier content.json H5P : syntaxe + regles propres au type de contenu.

Equivalent Linux/web du script PowerShell Test-H5PJson.ps1.

Un JSON invalide ou incomplet produit un .h5p que Lumi refuse d'importer (ou qui
s'affiche vide). Ce script attrape ces problemes AVANT l'empaquetage.

Usage :
    python3 test_h5p_json.py --path content.json --type timeline --min-events 5 --min-eras 2
    python3 test_h5p_json.py --path content.json --type dialogcards

--type : timeline, multichoice, questionset, truefalse, singlechoiceset, blanks,
         markthewords, dragtext, summary, accordion, dialogcards, flashcards,
         crossword, findthewords, essay, sortparagraphs, questionnaire, chart,
         generic (defaut).

Code de sortie 0 si VALIDE, 1 sinon (pratique pour scripter "corrige jusqu'a VALIDE").
"""
import argparse
import json
import re
import sys

DATE_RE = re.compile(r'^\d{4}(,\d{1,2},\d{1,2})?$')
HTTP_RE = re.compile(r'^https?://')

TYPES = ['timeline', 'multichoice', 'questionset', 'truefalse', 'singlechoiceset',
         'blanks', 'markthewords', 'dragtext', 'summary', 'accordion', 'dialogcards',
         'flashcards', 'crossword', 'findthewords', 'essay', 'sortparagraphs',
         'questionnaire', 'chart', 'generic']


def as_list(v):
    """Reproduit @(...) de PowerShell : None -> [], scalaire -> [scalaire], liste -> liste."""
    if v is None:
        return []
    if isinstance(v, list):
        return v
    return [v]


def need_key(obj, key, as_list_required):
    if not isinstance(obj, dict) or key not in obj:
        return "cle '%s' manquante." % key
    if as_list_required and len(as_list(obj.get(key))) < 1:
        return "'%s' est vide." % key
    return None


def main():
    ap = argparse.ArgumentParser(description="Validation H5P content.json")
    ap.add_argument('--path', required=True)
    ap.add_argument('--type', default='generic', choices=TYPES)
    ap.add_argument('--min-events', type=int, default=5)
    ap.add_argument('--min-eras', type=int, default=2)
    args = ap.parse_args()

    problems = []
    ok = []

    # --- 1) Syntaxe ---
    try:
        with open(args.path, 'r', encoding='utf-8') as f:
            raw = f.read()
    except FileNotFoundError:
        print("[X] Fichier introuvable : %s" % args.path)
        return 1
    try:
        o = json.loads(raw)
        ok.append("JSON syntaxiquement valide (parse reussi)")
    except json.JSONDecodeError as e:
        print("[X] JSON INVALIDE : %s" % e)
        return 1

    t = args.type
    if t == 'timeline':
        tl = o.get('timeline') if isinstance(o, dict) else None
        if not tl:
            problems.append("Cle racine 'timeline' absente.")
        else:
            if not tl.get('headline'):
                problems.append("'headline' (titre) manquant.")
            else:
                ok.append("Titre present")
            dates = as_list(tl.get('date'))
            eras = as_list(tl.get('era'))
            if len(dates) < args.min_events:
                problems.append("Seulement %d evenement(s) (min : %d)." % (len(dates), args.min_events))
            else:
                ok.append("%d evenements (>= %d)" % (len(dates), args.min_events))
            if len(eras) < args.min_eras:
                problems.append("Seulement %d periode(s) (min : %d)." % (len(eras), args.min_eras))
            else:
                ok.append("%d periodes (>= %d)" % (len(eras), args.min_eras))
            for i, d in enumerate(dates, 1):
                if not d.get('startDate'):
                    problems.append("Evenement %d : 'startDate' manquant." % i)
                elif not DATE_RE.match(str(d['startDate'])):
                    problems.append("Evenement %d : startDate '%s' au mauvais format (YYYY ou YYYY,MM,DD)." % (i, d['startDate']))
                if not d.get('headline'):
                    problems.append("Evenement %d : 'headline' manquant." % i)
                media = (d.get('asset') or {}).get('media')
                if media and not HTTP_RE.match(str(media)):
                    problems.append("Evenement %d : asset.media n'est pas une URL http(s)." % i)
            for j, e in enumerate(eras, 1):
                if e.get('startDate') and not DATE_RE.match(str(e['startDate'])):
                    problems.append("Periode %d : startDate au mauvais format." % j)
                if e.get('endDate') and not DATE_RE.match(str(e['endDate'])):
                    problems.append("Periode %d : endDate au mauvais format." % j)
            cover = (tl.get('asset') or {}).get('media')
            if cover and not HTTP_RE.match(str(cover)):
                problems.append("Couverture : media n'est pas une URL http(s).")

    elif t == 'multichoice':
        if not o.get('question'):
            problems.append("'question' manquante.")
        else:
            ok.append("Question presente")
        ans = as_list(o.get('answers'))
        if len(ans) < 1:
            problems.append("Aucune reponse ('answers' vide).")
        else:
            ok.append("%d reponses" % len(ans))
        correct = len([a for a in ans if a.get('correct') is True])
        if correct < 1:
            problems.append("Aucune reponse correcte (au moins une 'correct': true requise).")
        else:
            ok.append("%d reponse(s) correcte(s)" % correct)

    else:
        req = {
            'questionset':     {'questions': True},
            'truefalse':       {'question': False, 'correct': False},
            'singlechoiceset': {'choices': True},
            'blanks':          {'questions': True},
            'markthewords':    {'taskDescription': False, 'textField': False},
            'dragtext':        {'taskDescription': False, 'textField': False},
            'summary':         {'summaries': True},
            'accordion':       {'panels': True},
            'dialogcards':     {'dialogs': True},
            'flashcards':      {'cards': True},
            'crossword':       {'words': True},
            'findthewords':    {'taskDescription': False, 'wordList': False},
            'essay':           {'taskDescription': False, 'keywords': True},
            'sortparagraphs':  {'taskDescription': False, 'paragraphs': True},
            'questionnaire':   {'questionnaireElements': True},
            'chart':           {'graphMode': False, 'listOfTypes': True},
        }
        if t == 'generic':
            ok.append("Validation generique uniquement (syntaxe). Precise --type pour des controles metier.")
        elif t in req:
            for k, lst in req[t].items():
                msg = need_key(o, k, lst)
                if msg:
                    problems.append(msg)
                else:
                    ok.append("'%s' present" % k)
            if t == 'truefalse':
                if o.get('correct') and str(o['correct']) not in ('true', 'false'):
                    problems.append("'correct' doit valoir \"true\" ou \"false\".")
            elif t == 'singlechoiceset':
                for c in as_list(o.get('choices')):
                    if len(as_list(c.get('answers'))) < 2:
                        problems.append("Une question a moins de 2 reponses.")
                        break
            elif t == 'crossword':
                if len(as_list(o.get('words'))) < 2:
                    problems.append("Mets au moins 2 mots.")
            elif t == 'questionset':
                for q in as_list(o.get('questions')):
                    if not q.get('library'):
                        problems.append("Une question du Quiz n'a pas de 'library'.")
                        break
            elif t == 'blanks':
                if not re.search(r'\*[^*]+\*', raw):
                    problems.append("Aucun trou *...* detecte.")
            elif t == 'markthewords':
                if o.get('textField') and not re.search(r'\*[^*]+\*', o['textField']):
                    problems.append("Aucun mot *...* a cliquer detecte.")
            elif t == 'dragtext':
                if o.get('textField') and not re.search(r'\*[^*]+\*', o['textField']):
                    problems.append("Aucun mot *...* a glisser detecte.")
            elif t == 'chart':
                if o.get('graphMode') and str(o['graphMode']) not in ('pieChart', 'barChart'):
                    problems.append("graphMode doit valoir 'pieChart' ou 'barChart'.")
            elif t == 'sortparagraphs':
                if len(as_list(o.get('paragraphs'))) < 2:
                    problems.append("Mets au moins 2 paragraphes.")

    # --- 3) Rapport ---
    print("===== Validation H5P (%s) : %s =====" % (t, args.path))
    for m in ok:
        print("  [OK] %s" % m)
    for p in problems:
        print("  [X]  %s" % p)
    print("")
    if not problems:
        print("RESULTAT : [OK] VALIDE - pret pour l'empaquetage.")
        return 0
    print("RESULTAT : [X] %d probleme(s) a corriger." % len(problems))
    return 1


if __name__ == '__main__':
    sys.exit(main())
