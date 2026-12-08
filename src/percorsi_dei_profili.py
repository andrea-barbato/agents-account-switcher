#!/usr/bin/env python3
"""Hook PreToolUse che il launcher aggiunge alle sessioni dei profili (`claude-account --login`).

Un profilo condivide projects/, plans/, skills/... con la configurazione base attraverso link simbolici,
e Claude Code ci mette anche la memoria automatica (PROFILO/projects/CARTELLA/memory/). Per Claude Code un
file scritto attraverso uno di quei link e' un file fuori dalla cartella di lavoro raggiunto da un link:
chiede ogni volta, anche in modalita' auto, e ne' le regole ne' un hook "allow" lo scavalcano. Una
sessione senza nessuno davanti resta ferma su quella domanda per ore.

L'hook ferma la chiamata che passa da quei link prima che Claude Code chieda e restituisce al modello lo
stesso percorso senza link: il modello rifa' la chiamata e non c'e' niente da chiedere. Non cambia l'input
da se': in modalita' auto un input cambiato da un hook annulla il giudizio del classificatore. Per i
ricordi della memoria automatica (un .md dentro BASE/projects/CARTELLA/memory/), dal percorso vero,
risponde "allow", come Claude Code fa da se' per la memoria senza profilo. Le letture di Glob e Grep non
chiedono e restano libere.

Uso (lo scrive il launcher in --settings): percorsi_dei_profili.py CARTELLA_DEI_PROFILI CARTELLA_BASE,
col JSON dell'hook su stdin. Qualunque errore: nessuna uscita, e la chiamata va avanti com'era.
"""
import json
import os
import re
import sys

CAMPI = ("file_path", "notebook_path")
CHIEDE = ("Read", "Write", "Edit", "MultiEdit", "NotebookEdit")
RICORDI = ("Write", "Edit", "MultiEdit")


def scorciatoie(profili):
    """I modi di scrivere la cartella dei profili: assoluta, con ~ e con $HOME."""
    forme = [profili]
    casa = os.path.expanduser("~")
    if profili.startswith(casa + os.sep):
        resto = profili[len(casa):]
        forme += ["~" + resto, "$HOME" + resto, "${HOME}" + resto]
    return forme


def nel_profilo(profili):
    """L'espressione che trova PROFILI/PROFILO/NOME nel testo: NOME e' il link condiviso."""
    radici = "|".join(re.escape(f) for f in scorciatoie(profili))
    return re.compile(r"(?:%s)/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)(?![A-Za-z0-9_.-])" % radici)


def senza_link(testo, profili):
    """Il testo coi percorsi dei profili che passano da un link sostituiti dal percorso vero."""
    def vero(m):
        profilo, nome = m.group(1), m.group(2)
        if profilo in (".", "..") or nome in (".", ".."):
            return m.group(0)
        link = os.path.join(profili, profilo, nome)
        return os.path.realpath(link) if os.path.islink(link) else m.group(0)
    return nel_profilo(profili).sub(vero, testo)


def ricordo(percorso, base):
    """Un .md dentro BASE/projects/CARTELLA/memory/, scritto senza link e senza ".."."""
    if not isinstance(percorso, str) or not os.path.isabs(percorso) or not percorso.endswith(".md"):
        return False
    if any(p in (".", "..") for p in percorso.split("/")):
        return False
    progetti = os.path.realpath(os.path.join(base, "projects"))
    if os.path.realpath(percorso) != percorso:
        return False
    resto = os.path.relpath(percorso, progetti).split(os.sep)
    return len(resto) >= 3 and resto[0] not in (".", "..") and resto[1] == "memory"


def decisione(tipo, motivo):
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": tipo,
                                   "permissionDecisionReason": motivo}}


def giudica(dati, profili, base):
    """La risposta dell'hook a una chiamata, o None per lasciarla com'e'."""
    strumento, ingresso = dati.get("tool_name"), dati.get("tool_input")
    if not isinstance(ingresso, dict):
        return None
    if strumento == "Bash":
        comando = ingresso.get("command")
        if isinstance(comando, str):
            nuovo = senza_link(comando, profili)
            if nuovo != comando:
                return decisione("deny", "Il comando passa dal link di un profilo di claude-account: Claude Code "
                                 "chiederebbe il permesso, e magari nessuno e' davanti a rispondere. Rilancialo "
                                 "identico col percorso vero, senza link:\n" + nuovo)
        return None
    if strumento not in CHIEDE:
        return None
    for campo in CAMPI:
        valore = ingresso.get(campo)
        if isinstance(valore, str):
            nuovo = senza_link(valore, profili)
            if nuovo != valore:
                return decisione("deny", f"{valore} passa dal link di un profilo di claude-account: Claude Code "
                                 f"chiederebbe il permesso, e magari nessuno e' davanti a rispondere. E' lo stesso "
                                 f"file: rifai la chiamata con {campo} = {nuovo}, e usa il percorso senza link "
                                 f"anche dopo (memoria automatica compresa).")
    if strumento in RICORDI and ricordo(ingresso.get("file_path"), base):
        return decisione("allow", "memoria automatica (projects/*/memory/*.md della configurazione base)")
    return None


def main(argv):
    if len(argv) != 3:
        return
    risposta = giudica(json.load(sys.stdin), argv[1], argv[2])
    if risposta is not None:
        json.dump(risposta, sys.stdout)


if __name__ == "__main__":
    try:
        main(sys.argv)
    except Exception:  # un hook rotto non deve fermare il lavoro
        pass
