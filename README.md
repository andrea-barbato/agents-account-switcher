# Claude Account Switcher

[Italiano](#italiano) · [English](#english)

## Italiano

Scegli quale abbonamento Claude Code usare dal terminale, mantenendo la stessa
cronologia locale, configurazione, memoria, hook e plugin. Un account corrisponde
a un token registrato; nomi come `claude0` e `claude1` sono etichette scelte da te.

```bash
claude0 --resume
claude1 --resume
```

Gli alias consigliati includono `CLAUDE_CODE_DISABLE_AGENT_VIEW=1`, per avviare
Claude in primo piano. Una vecchia sessione in background conserva infatti il
proprio accesso: collegarsi a quel processo non ne cambia l'abbonamento.

### 1. Requisiti e installazione

Requisiti: Linux con Bash (per esempio Ubuntu 22.04 o successivo), Python 3.10+,
Git e Claude Code installato e disponibile come `claude` nel `PATH`.
Non servono pacchetti Python aggiuntivi. I test automatici girano su Linux;
l'installer non e' destinato a PowerShell o CMD su Windows.

Da un terminale Bash libero, su ciascun PC:

```bash
git clone https://github.com/andrea-barbato/agents-account-switcher.git ~/coding/agents-account-switcher
cd ~/coding/agents-account-switcher
./install.sh
```

Puoi anche clonarlo con Git usando un metodo di autenticazione gia' configurato.
L'installer crea `~/.local/bin/claude-account` come link allo script del checkout.
Mantieni quindi il checkout nella sua cartella.

Se il comando esiste gia', l'installer si ferma. Per sostituirlo (per esempio una vecchia
copia dello script) con questo repository:

```bash
./install.sh --replace
```

L'opzione conserva il vecchio comando o link in una cartella di backup accanto
al comando installato. Non sposta token o chat, non modifica gli alias e non
ferma sessioni in esecuzione. Puoi scegliere un'altra destinazione con
`./install.sh --bin-dir /percorso/bin`.

Verifica:

```bash
command -v claude
command -v claude-account
claude-account --help
```

Se `~/.local/bin` non e' nel PATH, aggiungi in fondo a `~/.bashrc` questa riga:

```bash
export PATH="$HOME/.local/bin:$PATH"
```

Poi esegui `source ~/.bashrc` nel terminale Bash. Non scrivere questi comandi
dentro il prompt di Claude.

### 2. Registra i due abbonamenti

Per il primo account:

```bash
claude setup-token
claude-account add claude0
```

`setup-token` apre il flusso ufficiale nel browser. Scegli l'account aziendale
corretto e copia il token generato. Quando `add` lo richiede, incollalo nel
terminale: l'input e' nascosto. Il token non va scritto nella riga del comando,
nel codice o in una chat con un agente.

Ripeti scegliendo l'altro account nel browser:

```bash
claude setup-token
claude-account add claude1
claude-account list
```

Controlla il browser: se resta autenticato sul primo account, potresti generare
due token della stessa azienda. Profili browser separati aiutano a distinguerli.
Il comando `list` mostra solo i nomi registrati. Lo script controlla il formato
del token, ma non verifica online il proprietario, il piano o la validita'.

Se gli account sono gia' registrati con questi nomi, passa agli alias: non serve
rigenerare i token o migrare i dati per usare il nuovo repository.

### 3. Alias permanenti per tutti i terminali del tuo utente

Apri un terminale al prompt Bash, per esempio `andrea@pc:~$`.
Puoi incollare **tutto il blocco insieme**:

```bash
cat >> ~/.bashrc <<'EOF'

# Claude: abbonamenti senza agent view
alias claude0='CLAUDE_CODE_DISABLE_AGENT_VIEW=1 claude-account claude0'
alias claude1='CLAUDE_CODE_DISABLE_AGENT_VIEW=1 claude-account claude1'
EOF

source ~/.bashrc
```

`EOF` deve restare su una riga da sola, senza spazi davanti. Se necessario premi
Invio alla fine del blocco. Le definizioni aggiunte in fondo prevalgono su alias
precedenti con lo stesso nome. Ripetere il blocco aggiunge copie delle righe;
puoi invece modificare le righe esistenti con `nano ~/.bashrc`.

Verifica il risultato **nel terminale che userai**:

```bash
type claude0 claude1
```

Deve mostrare gli alias con `CLAUDE_CODE_DISABLE_AGENT_VIEW=1` e il rispettivo
nome passato a `claude-account`. I nuovi terminali Bash e pannelli tmux li
caricano automaticamente. Nei pannelli gia' aperti esegui `source ~/.bashrc`
quando sei tornato al prompt Bash. Questo non cambia i processi Claude gia'
avviati. Gli alias non si esportano con `export`.

La configurazione vale per il tuo utente sul PC dove modifichi il file. Ripetila
su ogni PC; non cambia gli alias degli altri utenti. Gli script non interattivi
e i servizi non caricano normalmente gli alias di Bash.

Per un terzo account registrato come `claude2`, aggiungi analogamente:

```bash
alias claude2='CLAUDE_CODE_DISABLE_AGENT_VIEW=1 claude-account claude2'
```

Salva anche questa riga in `~/.bashrc` e ricaricalo.

### 4. Uso quotidiano

Dalla cartella del progetto:

```bash
cd ~/coding/mio-progetto
claude0                         # nuova conversazione con il primo account
claude1 --resume                # scegli una conversazione esistente
claude1 -c                      # continua l'ultima in questa directory
claude0 --model sonnet          # gli argomenti passano a Claude
```

La cronologia resta nella cartella Claude gia' in uso, normalmente `~/.claude`.
Puoi iniziare una conversazione con un account e riprenderla con l'altro.
Il contesto della conversazione ripresa viene inviato usando l'accesso selezionato:
scegli consapevolmente l'account quando il contesto contiene materiale aziendale.

I processi aperti in due pannelli tmux possono usare account diversi. Continua
una stessa chat in un solo processo alla volta. Il token viene scelto all'avvio:
cambiare un file o un alias non lo cambia dentro un processo gia' attivo.

Senza alias, il comando equivalente e':

```bash
CLAUDE_CODE_DISABLE_AGENT_VIEW=1 claude-account claude1 --resume
```

Il launcher da solo non disabilita agent view: sono gli alias sopra a impostare
la variabile per i rispettivi processi. Per disabilitarla anche per il normale
`claude` o per avvii da servizi, puoi aggiungere `"disableAgentView": true`
all'oggetto JSON esistente in `~/.claude/settings.json`, mantenendo le altre
impostazioni. Questa operazione non ferma le vecchie sessioni in background.

### 5. Una vecchia sessione continua a usare il vecchio account

Se compare `Opening the background session (...)`, Claude si sta collegando a
un processo gia' avviato. L'ambiente del nuovo comando non sostituisce quello
del processo esistente. Anche un token appena rinnovato non cambia quel processo.

Quando la sessione ha finito il suo lavoro, puoi terminarla dall'interno con
`/stop`. In agent view, `/exit` e il distacco dal terminale lasciano invece il
processo in background attivo.

Da Bash puoi identificare le sessioni del progetto e fermare quella corretta:

```bash
claude agents --cwd "$PWD" --json
claude stop JOB_ID
claude1 --resume SESSION_ID
```

Sostituisci i segnaposto: `JOB_ID` e' l'identificativo del job mostrato da agent
view (puo' essere breve), `SESSION_ID` e' quello della conversazione. Possono
essere diversi. Gli alias della sezione precedente impediscono nuovi agganci
automatici ad agent view durante la ripresa. La cronologia salvata rimane
disponibile. Non fermare una sessione al lavoro solo per cambiare account.

### 6. Sostituisci o rinnova un token

Nel terminale del PC da aggiornare:

```bash
claude setup-token
claude-account add claude1 --replace
```

Scegli l'account corretto nel browser e incolla il nuovo token quando richiesto.
Il nome resta `claude1`; gli alias continuano a funzionare. Per usarlo, chiudi
la vecchia sessione quando ha finito e riprendi la conversazione. Le altre copie
del token sugli altri PC non vengono aggiornate automaticamente.

Secondo la documentazione Anthropic, `setup-token` genera un token di durata
annuale; scadenza, revoca o modifiche di accesso possono richiedere un rinnovo.
Lo script non rinnova i token e `--replace` non conserva automaticamente il
precedente: se ti serve un backup, conservalo separatamente con accesso privato.

### 7. Uso su piu' PC e via SSH/tmux

Installa questo repository e gli alias su ciascun PC. Puoi generare i token su
ciascuno oppure registrare gli stessi token gia' validi con `claude-account add`
dal terminale del PC di destinazione. Eventuali trasferimenti devono avvenire
tramite un canale protetto, come SSH/SCP, mantenendo cartella 700 e file 600.

I file dei token sono:

```text
~/.local/share/claude-subscriptions/claude0.token
~/.local/share/claude-subscriptions/claude1.token
```

Non vanno nel repository. Lo script non sincronizza token, chat o codice fra
computer. La cronologia condivisa fra account e' **locale a ciascun PC**;
eventuali sistemi di sincronizzazione delle chat restano separati.

In SSH lancia il comando sul PC che deve eseguire Claude. In una sessione tmux
gia' aperta ricarica gli alias nel suo prompt Bash: ricaricarli in un altro
terminale non modifica quella shell.

### 8. Bridge Telegram e app

I bridge compatibili avviano direttamente `claude-account NOME_ACCOUNT`, senza
passare per gli alias. `claude-account list` e' l'interfaccia per elencare i nomi;
il formato e la cartella dei token sono gli stessi della versione precedente.

In [agents-telegram-discord-bridge](https://github.com/andrea-barbato/agents-telegram-discord-bridge), `/subscription` → Claude → account sceglie quello dei
nuovi avvii sul PC del bot. `/language it` e `/language en` cambiano la lingua
delle spiegazioni. Il launcher qui non installa, aggiorna o riavvia i bridge.
Gli alias non influenzano le sessioni aperte dal servizio: se vuoi disabilitare
agent view anche in quei contesti, usa l'impostazione Claude descritta sopra e
gestisci separatamente le sessioni gia' aperte.

### 8b. Profili con login completo (connettori claude.ai)

I token di `setup-token` non abilitano i connettori di claude.ai ne' Remote
Control. Per averli su un abbonamento serve un login completo (`/login`), che
Claude Code salva in `CLAUDE_CONFIG_DIR/.credentials.json`. Il launcher ha
quindi due modalita':

```bash
claude-account --token claude1          # token setup-token (predefinito: equivale a claude-account claude1)
claude-account --login claude1          # profilo con login completo; al primo avvio esegui /login
claude-account --login list             # elenca i profili (list da solo elenca i token)
```

Con `--login` il launcher crea per l'account una cartella di configurazione
propria. Al primo `/login` copia il link mostrato nel terminale nel browser (o
profilo/contenitore) collegato all'account giusto: se il profilo risulta sullo
stesso account della configurazione base, il launcher lo segnala a ogni avvio.

La cartella e' `~/.local/share/claude-subscriptions/profiles/NOME` (700). Restano
separati solo credenziali, `.claude.json` (identita' e cache dell'account) e lo
stato di runtime. Cronologia e memoria (`projects/`, `history.jsonl`,
`file-history/`), `settings.json`, `CLAUDE.md`, skill, plugin, hook, agenti e
comandi sono link simbolici alla configurazione base (`~/.claude`): Claude Code
scrive seguendo il link, quindi `--resume` vede le stesse chat con entrambi gli
account. Al primo avvio `.claude.json` viene inizializzato copiando solo MCP
locali, fiducia nei progetti e onboarding da `~/.claude.json`; gli MCP aggiunti
in seguito con `claude mcp add -s user` vanno aggiunti anche nel profilo.

Un file scritto attraverso uno di questi link, pero', per Claude Code e' un file
fuori dalla cartella di lavoro raggiunto da un link: chiede il permesso ogni
volta, anche in modalita' auto, con il solo Si'/No, e ne' le regole ne' un hook
"allow" lo scavalcano. Succede soprattutto con la memoria automatica, che Claude
Code mette sotto `projects/` del profilo: una sessione senza nessuno davanti
resta ferma su quella domanda. Per questo il launcher aggiunge a ogni sessione
di un profilo, con `--settings`, l'hook PreToolUse `src/percorsi_dei_profili.py`.
Una chiamata Read, Write, Edit, MultiEdit, NotebookEdit o Bash che passa da un
link del profilo viene fermata prima della domanda, e il modello riceve lo
stesso percorso nella cartella base, senza link, che usa da li' in poi. I
ricordi della memoria automatica (`projects/*/memory/*.md` della base) scritti
dal percorso vero passano senza chiedere, come senza profilo. L'hook non cambia
l'input da se': in modalita' auto un input cambiato da un hook annulla il
giudizio del classificatore. Anche per questo `--settings` resta riservato al
launcher, tranne per le regole della modalita' auto (sezione 9): il launcher le
unisce al proprio.

Se un file condiviso nel profilo diventa una copia separata invece di un link,
il launcher si ferma senza sovrascrivere nulla: unisci a mano il contenuto nella
cartella base e rimuovi la copia. Esempio di alias:

```bash
alias claude11='CLAUDE_CODE_DISABLE_AGENT_VIEW=1 claude-account --login claude1'
```

### 9. Diagnosi e limiti

| Sintomo | Controllo |
| --- | --- |
| Comando non trovato | `command -v claude-account`, PATH e link creato dall'installer |
| `Saltato ...` o `giro di exec` | Nel PATH c'e' un `claude` che rimanda a `claude-account` (link a `claude1` o al launcher): il launcher lo salta e usa il `claude` successivo; se non ne trova, togli quel link dal PATH |
| Account assente | `claude-account list` sul PC che esegue Claude |
| Alias sospetto | `type claude0 claude1` nello stesso terminale del problema |
| Si apre la vecchia sessione | Segui la sezione sulle sessioni in background |
| Token rifiutato con 401 | Rigeneralo per l'account corretto e registralo con `--replace` |
| Chiave API o provider concorrente | Il launcher indica nomi di variabili o file da controllare, senza mostrare i valori |
| Permessi non sicuri | La cartella dei token deve essere 700 e i file 600, appartenenti al tuo utente |
| `/usage` non legge il piano | I token `setup-token` hanno permessi limitati; non implica da solo che l'inferenza non funzioni |

`claude-account claude1 auth status` controlla quale metodo il client dichiara
di usare. Non prova da solo che un token sia valido online o appartenga
all'azienda attesa; l'etichetta `claude1` non e' un'identita' verificata.

Il launcher non esegue richieste online preventive e non sostituisce i controlli
di Claude/Anthropic. In particolare non puo' garantire l'assenza di un fallback
interno o di dati di identita' obsoleti nelle versioni del client. Controlla
l'account effettivo quando configuri un nuovo token. Lo script interrompe
l'avvio se manca il token locale o rileva una delle fonti concorrenti controllate.

I token di `setup-token` non supportano Remote Control e i connettori collegati
su claude.ai; i normali MCP configurati localmente restano disponibili.
`--bare` e `--settings` non sono supportati dal launcher, con una sola eccezione:
un JSON scritto nel comando con la sola voce `autoMode`, per dare a una singola
sessione regole in piu' della modalita' auto. Ogni lista deve contenere
`"$defaults"`, cosi' le regole di serie di Claude Code restano:

```bash
claude-account NOME --permission-mode auto \
  --settings '{"autoMode": {"allow": ["$defaults", "Il deploy su staging si puo fare"]}}'
```

Un percorso di file o qualunque altra voce fermano l'avvio. Le policy aziendali
continuano a essere applicate da Claude Code. Non inserire `/login` in una
sessione avviata con un token se vuoi mantenerne la scelta corrente.

### 10. Aggiornamenti, rimozione e test

Per aggiornare il codice nel checkout gia' installato:

```bash
cd ~/coding/agents-account-switcher
git pull --ff-only
```

Il link punta al checkout, quindi i nuovi avvii useranno il codice aggiornato.
Le sessioni gia' avviate continuano a funzionare. Per rimuovere il comando,
controlla `readlink ~/.local/bin/claude-account`, elimina solo quel link se punta
a questo checkout e rimuovi gli alias dal tuo `.bashrc`. Token e cronologia
restano sul disco finche' non li gestisci separatamente.

Test offline, con soli token finti e cartelle temporanee:

```bash
bash -n install.sh
PYTHONPATH=src python3 -B -m unittest discover -s tests -v
```

Non sono richieste credenziali vere e non vengono avviate conversazioni Claude.

### Riferimenti ufficiali

- [Token a lunga durata e relativi limiti](https://code.claude.com/docs/en/authentication#generate-a-long-lived-token)
- [Precedenza delle credenziali](https://code.claude.com/docs/en/authentication#authentication-precedence)
- [Disabilitare agent view](https://code.claude.com/docs/en/agent-view#turn-off-agent-view)
- [Distacco e arresto di una sessione](https://code.claude.com/docs/en/agent-view#attach-to-a-session)
- [Riferimento CLI](https://code.claude.com/docs/en/cli-reference)

## English

Choose a Claude Code subscription while keeping the same local history,
settings, memory, hooks and plugins. This repository contains the standalone
launcher extracted from the Ubuntu configuration repository. Account labels
such as `claude0` and `claude1` are chosen by the user; they are not verified
provider identities.

### Install and register accounts

Requires Linux, Bash, Python 3.10+ and Claude Code in PATH. Clone the
repository:

```bash
git clone https://github.com/andrea-barbato/agents-account-switcher.git ~/coding/agents-account-switcher
cd ~/coding/agents-account-switcher
./install.sh
```

The installer creates `~/.local/bin/claude-account` as a symlink to the checkout.
Use `./install.sh --replace` to back up and replace an existing command, including
an older copy of the script. Tokens and history are not moved.
Keep `~/.local/bin` in PATH; the installer does not edit your shell files.

Generate one token per subscription, choosing the correct account in the browser:

```bash
claude setup-token
claude-account add claude0
claude setup-token
claude-account add claude1
claude-account list
```

Paste each token at the hidden prompt. Never put it in command arguments, Git,
logs or a chat. If accounts already exist, do not regenerate them just to change
the installation. The same token directory and CLI are used.

### Permanent Bash aliases

Paste the entire block into a free Bash terminal, not into Claude:

```bash
cat >> ~/.bashrc <<'EOF'

# Claude subscriptions without agent view
alias claude0='CLAUDE_CODE_DISABLE_AGENT_VIEW=1 claude-account claude0'
alias claude1='CLAUDE_CODE_DISABLE_AGENT_VIEW=1 claude-account claude1'
EOF

source ~/.bashrc
type claude0 claude1
```

Keep `EOF` alone on its line. The last definitions override earlier aliases.
Repeating the block adds duplicate lines; alternatively edit the existing lines.
Repeat on every PC. New Bash terminals and tmux panes load the aliases; existing
panes need `source ~/.bashrc` when back at their Bash prompt. Aliases are local
to your user and are not inherited by non-interactive services.

From the project directory use `claude0`, `claude1 --resume` or `claude1 -c`.
Arguments pass through to Claude. Accounts share history on that PC; the launcher
does not synchronize history or tokens across computers. Do not run the same
conversation concurrently in multiple processes.

### Background sessions and token replacement

A process already running in the background keeps its original credentials.
`--resume` may attach to it, ignoring the new launcher's environment. The aliases
disable agent view for new processes; the launcher itself does not set that flag.
An existing background session still needs to be stopped when its work is done:
use `/stop` inside it, or identify its job with
`claude agents --cwd "$PWD" --json`, then `claude stop JOB_ID`.
Resume the conversation with `claude1 --resume SESSION_ID`. The job ID and the
conversation ID can differ. `/exit` detaches and leaves a background session alive.

For all launch contexts, including services that do not read aliases, add
`"disableAgentView": true` to the existing `~/.claude/settings.json` object if
desired, keeping other settings. This does not stop existing background sessions.

To replace a saved token:

```bash
claude setup-token
claude-account add claude1 --replace
```

Choose the intended account in the browser. Existing processes keep their old
token until restarted. Replacement does not create an automatic token backup;
other PCs are not updated automatically. Reuse valid tokens through a secure
transfer or hidden registration prompt on each destination PC as needed.

### Storage, integration and limits

Tokens live outside this repository in
`~/.local/share/claude-subscriptions/NAME.token`: directory mode 700, files 600.
The launcher preserves `CLAUDE_CONFIG_DIR` and passes the selected token through
`CLAUDE_CODE_OAUTH_TOKEN` to the child process. It validates local storage and
checks for known conflicting authentication settings before starting Claude.
It does not check token ownership/validity online or control internal client
fallbacks. Client-reported status or a locally cached account name alone is not
proof of the billed identity.

Compatible Telegram/app bridges call `claude-account NAME` directly. Their
`/subscription` menus can discover names via `claude-account list`; Bash aliases
do not affect service launches. Bridge installation is separate. This repository
does not install bridges or change their shared selection.

Anthropic documents one-year setup tokens, subject to expiry, revocation and
access changes. These tokens cannot establish Remote Control or fetch claude.ai
connectors; local MCP servers remain available. `/usage` may be unavailable due
to limited token scopes. The launcher rejects `--bare` and `--settings`, except
for inline JSON holding only `autoMode` (auto mode rules for that one session),
with `"$defaults"` in every list; file paths and any other key are refused.
When looking up `claude` it skips any PATH entry that leads back to
`claude-account` (a link to the launcher itself, or a small script such as a
`claude1` wrapper that calls it), which would otherwise exec in an endless loop;
if no real `claude` follows, it stops and names the offending link.

For claude.ai connectors and Remote Control use a full-login profile:
`claude-account --login NAME` (vs. the default `--token NAME`) launches Claude with its own `CLAUDE_CONFIG_DIR`
in `~/.local/share/claude-subscriptions/profiles/NAME`; run `/login` there once.
Only credentials, `.claude.json` and runtime state are separate; history,
memory, settings, CLAUDE.md, skills, plugins and hooks are symlinks to the base
config, so `--resume` sees the same chats. The profile's `.claude.json` is seeded
once with local MCP servers, project trust and onboarding state. A shared entry
that turned into a standalone copy stops the launch instead of being
overwritten, and a profile logged into the same account as the base config is
flagged at every launch. `claude-account --login list` lists profiles (`list`
alone stays token-only for bridges).

For detailed troubleshooting, multi-PC/tmux usage and update/removal steps, see
the numbered Italian guide above. Official references are linked there.

### Tests

```bash
bash -n install.sh
PYTHONPATH=src python3 -B -m unittest discover -s tests -v
```

Tests use fake tokens and temporary directories. They make no provider requests
and do not touch real Claude sessions or credentials.
