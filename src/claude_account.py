#!/usr/bin/env python3
"""Sceglie il token di abbonamento senza cambiare CLAUDE_CONFIG_DIR."""
import argparse
import getpass
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import stat
import sys
import tempfile


class AccountError(Exception):
    pass


def store():
    return Path.home() / ".local/share/claude-subscriptions"


def account_path(name):
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,47}", name):
        raise AccountError("Nome non valido: usa lettere minuscole, numeri, - e _ (max 48).")
    return store() / (name + ".token")


def check_private(path, directory=False):
    info = path.lstat()
    valid_type = stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode)
    if not valid_type or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise AccountError(f"Permessi non sicuri o link simbolico: {path}. Servono 700 per la cartella e 600 per i token.")


def validate_token(token):
    if (not token.startswith("sk-ant-oat") or not 32 <= len(token) <= 16384
            or not token.isascii() or any(c.isspace() for c in token)):
        raise AccountError("Token non valido: incolla soltanto il token prodotto da claude setup-token.")
    return token


def save_token(name, token, replace=False):
    target = account_path(name)
    token = validate_token(token)
    root = store()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    check_private(root, directory=True)
    # Le credenziali non devono finire accanto allo script, neppure tramite link.
    repo = Path(__file__).resolve().parent.parent
    if root.resolve().is_relative_to(repo):
        raise AccountError("La cartella dei token non puo' stare nel repository.")
    if target.exists() or target.is_symlink():
        check_private(target)
        if not replace:
            raise AccountError("Account gia' presente. Per rinnovarlo usa add NOME --replace.")
    fd, tmp = tempfile.mkstemp(prefix=".token-", dir=root)
    try:
        with os.fdopen(fd, "w") as out:
            out.write(token + "\n")
            out.flush()
            os.fsync(out.fileno())
        if replace:
            os.replace(tmp, target)
        else:
            # Creazione esclusiva: due add simultanei non si sovrascrivono.
            os.link(tmp, target)
    finally:
        Path(tmp).unlink(missing_ok=True)


def read_token(name):
    target = account_path(name)
    try:
        check_private(store(), directory=True)
        fd = os.open(target, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        raise AccountError(f"Account {name} assente. Usa: claude-account add {name}") from None
    with os.fdopen(fd) as source:
        info = os.fstat(source.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise AccountError("Il file del token deve essere regolare, tuo e con permessi 600.")
        return validate_token(source.read(16385).strip())


# Queste fonti possono prevalere sul token scelto e addebitare un altro account.
AUTH_ENV = {
    "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL",
    "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_USE_FOUNDRY",
    "ANTHROPIC_PROFILE", "ANTHROPIC_FEDERATION_RULE_ID", "ANTHROPIC_ORGANIZATION_ID",
}


def check_settings(path):
    if not path.exists():
        return
    try:
        data = json.loads(path.read_text())
        if not isinstance(data, dict):
            raise ValueError()
        env = data.get("env") or {}
        if not isinstance(env, dict):
            raise ValueError()
    except (OSError, ValueError):
        raise AccountError(f"Impossibile controllare le impostazioni: {path}") from None
    if data.get("apiKeyHelper") or any(env.get(key) for key in AUTH_ENV | {"CLAUDE_CODE_OAUTH_TOKEN"}):
        raise AccountError(f"Autenticazione concorrente in {path}. Rimuovila prima di scegliere un abbonamento.")
    if data.get("forceLoginMethod") == "gateway":
        raise AccountError(f"Gateway richiesto in {path}: questo script usa abbonamenti diretti.")


# Un wrapper come claude1 e' uno script di poche righe; il vero Claude Code e' un
# binario o un bundle ben piu' grande e non viene mai letto per intero.
WRAPPER_MAX_BYTES = 64 * 1024


def leads_back_here(candidate):
    """Vero se candidate non e' Claude Code ma riporta a claude-account."""
    try:
        if os.path.samefile(candidate, __file__):
            return True
    except OSError:
        pass
    real = os.path.realpath(candidate)
    if not os.path.isfile(real):
        return False
    try:
        with open(real, "rb") as source:
            head = source.read(WRAPPER_MAX_BYTES + 1)
    except OSError:
        return False
    return (head.startswith(b"#!") and len(head) <= WRAPPER_MAX_BYTES
            and b"claude-account" in head)


def find_claude():
    # Niente segni nell'ambiente: Claude puo' lanciare claude1 in una sessione
    # figlia e un segno ereditato bloccherebbe quel lancio legittimo.
    path = os.environ.get("PATH", os.defpath)
    loops = []
    for folder in dict.fromkeys(path.split(os.pathsep) if path else ()):
        candidate = shutil.which("claude", path=folder or os.curdir)
        if candidate is None:
            continue
        if leads_back_here(candidate):
            loops.append(candidate)
            continue
        for skipped in loops:
            print(f"Saltato {skipped}: rimanda a claude-account (giro di exec).", file=sys.stderr)
        return candidate
    if loops:
        raise AccountError(
            "Nessun vero claude nel PATH: ogni claude trovato rimanda a claude-account e lanciarlo "
            "creerebbe un giro di exec senza fine:\n  - "
            + "\n  - ".join(f"{link} -> {os.path.realpath(link)}" for link in loops)
            + "\nTogli questo link dal PATH (o la sua cartella), oppure metti nel PATH il vero claude.")
    raise AccountError("claude non trovato nel PATH.")


AUTO_MODE_LISTS = {"environment", "allow", "soft_deny", "hard_deny"}


def auto_mode_settings(value):
    """Il solo --settings accettato da chi chiama: regole della modalita' auto in piu', scritte nel comando.

    Niente percorsi di file: il contenuto potrebbe cambiare dopo il controllo. "$defaults" in ogni lista,
    perche' senza le regole di serie di Claude Code sparirebbero.
    """
    try:
        data = json.loads(value)
    except ValueError:
        data = None
    rules = data.get("autoMode") if isinstance(data, dict) and set(data) == {"autoMode"} else None
    if (not isinstance(rules, dict) or not rules or not set(rules) <= AUTO_MODE_LISTS
            or any(not isinstance(entries, list) or "$defaults" not in entries
                   or not all(isinstance(entry, str) for entry in entries) for entries in rules.values())):
        raise AccountError("--settings non supportato, tranne un JSON con la sola voce autoMode e "
                           "\"$defaults\" in ogni lista: il resto puo' cambiare l'autenticazione.")
    return {"autoMode": rules}


def split_settings(args):
    """Separa l'eventuale --settings di chi chiama dagli altri argomenti."""
    settings, rest, pending = {}, [], list(args)
    while pending:
        arg = pending.pop(0)
        flag, equals, value = arg.partition("=")
        if flag == "--bare":
            raise AccountError("--bare non supportato: puo' cambiare l'autenticazione.")
        if flag != "--settings":
            rest.append(arg)
            continue
        if settings:
            raise AccountError("--settings una volta sola.")
        # Dopo un "--" sarebbe testo del prompt: si rifiuta, come prima.
        if "--" in rest:
            raise AccountError("--settings non supportato dopo \"--\".")
        if not equals:
            value = pending.pop(0) if pending else ""
        settings = auto_mode_settings(value)
    return settings, rest


def launch(name, args):
    token = read_token(name)
    conflicts = sorted(key for key in AUTH_ENV if os.environ.get(key))
    if conflicts:
        raise AccountError("Variabili concorrenti da verificare/rimuovere: " + ", ".join(conflicts))
    # File di impostazioni aggiuntivi potrebbero rimpiazzare il token selezionato.
    settings, args = split_settings(args)
    config = Path(os.environ.get("CLAUDE_CONFIG_DIR", str(Path.home() / ".claude")))
    check_settings(config / "settings.json")
    check_settings(Path("/etc/claude-code/managed-settings.json"))
    for folder in (Path.cwd(), *Path.cwd().parents):
        for filename in ("settings.json", "settings.local.json"):
            check_settings(folder / ".claude" / filename)
    executable = find_claude()
    env = os.environ.copy()
    env["CLAUDE_CODE_OAUTH_TOKEN"] = token
    print(f"Abbonamento selezionato: {name}; configurazione: {config}", file=sys.stderr)
    extra = ["--settings", json.dumps(settings)] if settings else []
    os.execve(executable, [executable, *extra, *args], env)


# Profili con login completo (/login): servono per connettori claude.ai e Remote
# Control, che i token di setup-token non abilitano. Ogni profilo ha una propria
# CLAUDE_CONFIG_DIR con credenziali e .claude.json separati; tutto cio' che
# riguarda chat, memoria e configurazione resta condiviso con la cartella base
# tramite link simbolici (Claude Code scrive seguendo il link).
SHARED_DIRS = (
    "projects", "file-history", "session-env", "todos", "tasks", "plans",
    "paste-cache", "image-cache", "chat-exports", "downloads", "skills",
    "plugins", "agents", "commands", "output-styles", "hooks", "bin", "ide",
)
SHARED_FILES = (
    "settings.json", "CLAUDE.md", "keybindings.json", "history.jsonl",
    "statusline-command.sh",
)
# Chiavi di ~/.claude.json copiate una sola volta alla creazione del profilo:
# niente identita', cache dell'account o stato delle sessioni.
SEED_KEYS = (
    "mcpServers", "projects", "hasCompletedOnboarding", "lastOnboardingVersion",
    "lastReleaseNotesSeen", "theme", "editorMode", "autoConnectIde",
    "respectGitignore", "autoUpdates", "autoUpdatesProtectedForNative",
    "installMethod", "githubRepoPaths",
)


def profiles_root():
    return store() / "profiles"


def profile_paths_settings(base, extra=None):
    """--settings per le sessioni di un profilo: l'hook che tiene i percorsi fuori dai link condivisi.

    Un file scritto attraverso un link del profilo (la memoria automatica sta sotto projects/) fa chiedere
    a Claude Code il permesso ogni volta, anche in modalita' auto: l'hook ferma la chiamata e rida' al
    modello lo stesso percorso senza link (src/percorsi_dei_profili.py).
    """
    hook = Path(__file__).resolve().with_name("percorsi_dei_profili.py")
    command = " ".join(shlex.quote(part) for part in (
        sys.executable or "python3", "-I", "-S", str(hook), str(profiles_root()), str(base)))
    return json.dumps({**(extra or {}), "hooks": {"PreToolUse": [{
        "matcher": "Read|Write|Edit|MultiEdit|NotebookEdit|Bash",
        "hooks": [{"type": "command", "command": command, "timeout": 10}]}]}})


def base_config():
    default = Path.home() / ".claude"
    configured = os.environ.get("CLAUDE_CONFIG_DIR")
    if not configured:
        return default
    path = Path(configured).expanduser()
    # Avviato da una sessione di un profilo: la base resta quella condivisa.
    if path.resolve().is_relative_to(profiles_root().resolve()):
        return default
    return path


def global_config_path(config):
    # Con CLAUDE_CONFIG_DIR il file sta nella cartella; senza, in ~/.claude.json.
    inside = config / ".claude.json"
    if not inside.exists() and config == Path.home() / ".claude":
        return Path.home() / ".claude.json"
    return inside


def link_shared(profile, base):
    problems = []
    for name in SHARED_DIRS + SHARED_FILES:
        target = base / name
        link = profile / name
        if name in SHARED_DIRS:
            if target.is_symlink() and not target.exists():
                problems.append(f"{target} e' un link interrotto")
                continue
            target.mkdir(mode=0o700, exist_ok=True)
        if link.is_symlink():
            if os.readlink(link) != str(target):
                problems.append(f"{link} punta a {os.readlink(link)} invece di {target}")
        elif link.exists():
            # Mai sovrascrivere: potrebbe contenere modifiche non ancora condivise.
            problems.append(f"{link} e' una copia separata, non un link a {target}")
        else:
            # Per i file un link a un target non ancora esistente va bene:
            # Claude Code lo crea alla prima scrittura.
            link.symlink_to(target)
    if problems:
        raise AccountError("Profilo non allineato con la configurazione condivisa:\n  - "
                           + "\n  - ".join(problems)
                           + "\nUnisci a mano il contenuto nella cartella condivisa, poi rimuovi la copia.")


def seed_global_config(profile, base):
    target = profile / ".claude.json"
    if target.exists() or target.is_symlink():
        return
    source = global_config_path(base)
    data = {}
    if source.exists():
        try:
            loaded = json.loads(source.read_text())
        except (OSError, ValueError):
            raise AccountError(f"Impossibile leggere {source} per preparare il profilo.") from None
        if isinstance(loaded, dict):
            data = {key: loaded[key] for key in SEED_KEYS if key in loaded}
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as out:
        json.dump(data, out, indent=2)
        out.write("\n")


def account_identity(path):
    # Solo i dati pubblici dell'account in .claude.json, mai le credenziali.
    try:
        account = json.loads(path.read_text()).get("oauthAccount") or {}
    except (OSError, ValueError, AttributeError):
        return None
    return account.get("accountUuid") or account.get("emailAddress")


def same_account(profile_config, base_config_file):
    mine = account_identity(profile_config)
    return mine is not None and mine == account_identity(base_config_file)


def prepare_profile(name):
    account_path(name)  # stessa validazione del nome
    base = base_config()
    if not base.is_dir():
        raise AccountError(f"Cartella di configurazione base assente: {base}")
    root = store()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    check_private(root, directory=True)
    profiles_root().mkdir(mode=0o700, exist_ok=True)
    check_private(profiles_root(), directory=True)
    profile = profiles_root() / name
    profile.mkdir(mode=0o700, exist_ok=True)
    check_private(profile, directory=True)
    link_shared(profile, base)
    seed_global_config(profile, base)
    return profile, base


def launch_profile(name, args):
    conflicts = sorted(key for key in AUTH_ENV if os.environ.get(key))
    if conflicts:
        raise AccountError("Variabili concorrenti da verificare/rimuovere: " + ", ".join(conflicts))
    settings, args = split_settings(args)
    profile, base = prepare_profile(name)
    check_settings(profile / "settings.json")
    check_settings(Path("/etc/claude-code/managed-settings.json"))
    for folder in (Path.cwd(), *Path.cwd().parents):
        for filename in ("settings.json", "settings.local.json"):
            check_settings(folder / ".claude" / filename)
    executable = find_claude()
    env = os.environ.copy()
    env.pop("CLAUDE_CODE_OAUTH_TOKEN", None)  # deve valere il login del profilo
    env["CLAUDE_CONFIG_DIR"] = str(profile)
    print(f"Profilo con login completo: {name}; configurazione: {profile} (condivisa con {base})",
          file=sys.stderr)
    if not (profile / ".credentials.json").exists():
        print("Primo avvio: esegui /login e scegli l'account corretto nel browser.", file=sys.stderr)
    elif same_account(profile / ".claude.json", global_config_path(base)):
        print("ATTENZIONE: il profilo ha lo stesso account della configurazione base. "
              "Esegui /logout e poi /login, aprendo il link nel browser collegato all'altro account.",
              file=sys.stderr)
    # --settings prima degli argomenti: dopo un "--" sarebbe testo del prompt. E' l'unico: le regole
    # autoMode di chi chiama sono gia' uscite dagli argomenti ed entrano qui.
    os.execve(executable, [executable, "--settings", profile_paths_settings(base, settings), *args], env)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    # --token (predefinito, compatibile con i bridge) oppure --login (profilo completo).
    mode = "token"
    if argv[:1] in (["--token"], ["--login"]):
        mode, argv = argv[0][2:], argv[1:]
    parser = argparse.ArgumentParser(
        prog="claude-account",
        description=__doc__,
        epilog="Uso: claude-account [--token] NOME [argomenti Claude, es. --resume]\n"
               "     claude-account --login NOME [argomenti Claude]   login completo: connettori claude.ai\n"
               "     claude-account add NOME | list | --login list",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("account", help="nome account, add oppure list")
    parsed, args = parser.parse_known_args(argv)
    if parsed.account == "add":
        if mode == "login":
            parser.error("--login non usa token: avvia claude-account --login NOME ed esegui /login")
        add = argparse.ArgumentParser(prog="claude-account add")
        add.add_argument("name")
        add.add_argument("--replace", action="store_true")
        options = add.parse_args(args)
        account_path(options.name)
        if not sys.stdin.isatty() or not sys.stderr.isatty():
            raise AccountError("add richiede un terminale interattivo; non passare token negli argomenti.")
        print("Genera il token con claude setup-token scegliendo l'account desiderato nel browser.")
        token = getpass.getpass("Incolla il token (input nascosto): ")
        save_token(options.name, token, options.replace)
        print(f"Salvato {options.name}. Avvio: claude-account {options.name} --resume")
    elif parsed.account == "list":
        if args:
            parser.error("list non accetta argomenti")
        # Senza --login l'output resta solo i nomi dei token: i bridge lo leggono.
        folder, pattern = (profiles_root(), "*") if mode == "login" else (store(), "*.token")
        if folder.exists():
            check_private(folder, directory=True)
            for path in sorted(folder.glob(pattern)):
                print(path.stem if mode == "token" else path.name)
    else:
        if args[:1] == ["--"]:
            args = args[1:]
        (launch_profile if mode == "login" else launch)(parsed.account, args)


if __name__ == "__main__":
    try:
        main()
    except (AccountError, OSError) as error:
        print(f"Errore: {error}", file=sys.stderr)
        sys.exit(1)
    except (KeyboardInterrupt, EOFError):
        print("\nOperazione annullata.", file=sys.stderr)
        sys.exit(130)
