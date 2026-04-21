# Settimana 5 — Claude Code Configuration

## Obiettivi della Settimana

Padroneggiare la gerarchia CLAUDE.md, la sintassi @import, i comandi slash personalizzati, le skill, e le regole path-specific. Questi meccanismi determinano come Claude si comporta nel tuo progetto — conoscerli a fondo è fondamentale sia per l'esame che per l'uso pratico.

[CLAUDE.md Reference](https://docs.anthropic.com/en/docs/claude-code/claude-md)
[Claude Code Settings](https://docs.anthropic.com/en/docs/claude-code/settings)

---

## 1. La Gerarchia CLAUDE.md

CLAUDE.md è il file di configurazione "intelligente" di Claude Code: non è JSON, è testo in linguaggio naturale che Claude legge all'inizio di ogni sessione. Ma non è un file solo — è una gerarchia.

```
Ordine di caricamento (dal più generale al più specifico):
1. ~/.claude/CLAUDE.md          ← regole globali utente
2. /progetto/CLAUDE.md          ← regole del progetto (in git)
3. /progetto/.claude/CLAUDE.md  ← override locali (gitignore)
4. /progetto/src/CLAUDE.md      ← regole specifiche della directory src/
5. /progetto/src/api/CLAUDE.md  ← regole specifiche della directory api/
```

Le regole più specifiche **non sovrascrivono** quelle generali — si **aggiungono**. Claude vede tutto lo stack.

```markdown
# ~/.claude/CLAUDE.md — Regole globali

Sono uno sviluppatore Python senior. Preferisco:
- Type hints su tutte le funzioni
- Docstring in Google style
- pytest per i test
- Nessun print() — usa logging

Quando vedi TODO nei commenti, segnalalo sempre.
```

```markdown
# /progetto/CLAUDE.md — Regole del progetto

## Contesto
Questo è un'API REST in FastAPI per un sistema di e-commerce.

## Stack Tecnico
- FastAPI + Pydantic v2
- PostgreSQL + SQLAlchemy 2.0
- Redis per caching
- Celery per task asincroni

## Convenzioni
- Endpoints in snake_case: /api/v1/get_orders
- Tutti i modelli Pydantic usano model_config = ConfigDict(from_attributes=True)
- I test vanno in tests/unit/ o tests/integration/ (non misti)

## Note di sicurezza
- Non loggare mai dati di carte di credito
- JWT tokens scadono dopo 1 ora — non cambiare questo
```

---

## 2. Sintassi @import — Modulare e Manutenibile

Con `@import` puoi includere file esterni nel CLAUDE.md invece di avere un unico file monolitico.

```markdown
# CLAUDE.md principale

@import .claude/rules/coding-style.md
@import .claude/rules/testing.md
@import .claude/rules/security.md
@import .claude/rules/database.md
```

```
progetto/
├── CLAUDE.md                      ← @import dei moduli
└── .claude/
    └── rules/
        ├── coding-style.md        ← convenzioni codice
        ├── testing.md             ← come scrivere test
        ├── security.md            ← regole di sicurezza
        └── database.md            ← convenzioni DB
```

```markdown
# .claude/rules/security.md

## Regole di Sicurezza (Non Derogabili)

1. Non includere MAI secrets nei commit (API keys, password, token)
2. Usa sempre parameterized queries — nessuna concatenazione SQL
3. Sanitizza sempre l'input utente prima di usarlo in query
4. Le password vanno hashate con bcrypt (mai MD5, SHA1, plain text)
5. HTTPS sempre — nessun HTTP in produzione

## Pattern da Evitare

```python
# MAI fare questo
query = f"SELECT * FROM users WHERE id = {user_id}"  # SQL injection

# Sempre fare questo
query = "SELECT * FROM users WHERE id = :user_id"
db.execute(query, {"user_id": user_id})
```
```

> TIP: La directory `.claude/rules/` è il modo raccomandato per organizzare regole tematiche. Puoi aggiungere nuovi file senza toccare il CLAUDE.md principale.

---

## 3. Regole Path-Specific con YAML Glob

Puoi definire regole che si applicano solo a certi file o directory usando pattern glob nel frontmatter del CLAUDE.md.

```markdown
---
globs:
  - "src/api/**/*.py"
  - "tests/integration/**/*.py"
---

# Regole per API e Test di Integrazione

Quando lavori su file API o test di integrazione:
- Aggiungi sempre rate limiting agli endpoint
- I test devono pulire il database dopo ogni test (use fixtures)
- Documenta i codici di errore HTTP possibili in ogni endpoint
```

```markdown
---
globs:
  - "**/*.sql"
  - "migrations/**"
---

# Regole per File SQL e Migrazioni

- Ogni migrazione deve avere up E down (reversibile)
- Nessuna migrazione senza transazione (BEGIN/COMMIT)
- Aggiungi commento all'inizio di ogni migrazione con: data, autore, scopo
- Non eliminare colonne direttamente — depreca prima, elimina in migrazione successiva
```

---

## 4. Comandi Slash Personalizzati

I comandi slash (`/comando`) sono shortcut per task comuni nel tuo progetto. Puoi crearli in `.claude/commands/`.

```
.claude/
└── commands/
    ├── review.md          → /review
    ├── test-gen.md        → /test-gen
    ├── deploy-check.md    → /deploy-check
    └── db-migrate.md      → /db-migrate
```

```markdown
<!-- .claude/commands/review.md -->
Esegui una code review completa dei file modificati:

1. Controlla per vulnerabilità di sicurezza (SQL injection, XSS, CSRF)
2. Verifica che tutti i nuovi metodi pubblici abbiano type hints
3. Controlla che i test coprano i casi edge principali
4. Segnala qualsiasi violazione delle convenzioni in CLAUDE.md
5. Suggerisci ottimizzazioni di performance se rilevanti

Formato output:
- [SECURITY] per problemi di sicurezza (bloccante)
- [QUALITY] per problemi di qualità del codice
- [TEST] per copertura test insufficiente
- [PERF] per suggerimenti di performance
```

```markdown
<!-- .claude/commands/test-gen.md -->
Genera test unitari per il file $ARGUMENTS:

1. Analizza tutte le funzioni pubbliche
2. Crea test per: happy path, edge cases, error cases
3. Usa pytest con fixtures dove appropriato
4. Metti i test in tests/unit/ con nome test_{nome_file}.py
5. Aggiungi docstring ai test che spiegano cosa testano

Assicurati che i test siano eseguibili con: pytest tests/unit/test_{nome_file}.py
```

Uso dal terminale:
```
claude> /review
claude> /test-gen src/api/orders.py
```

---

## 5. Skill vs Comandi Slash — La Differenza

Questa distinzione è spesso confusa all'esame. Le **skill** sono più potenti dei comandi slash.

| Caratteristica | Comando Slash | Skill |
|---------------|---------------|-------|
| File | `.claude/commands/*.md` | `.claude/skills/*.md` |
| Tool access | Eredita dalla sessione | Definisce `allowed-tools` |
| Contesto | Stesso contesto | Può usare `context: fork` |
| Argomenti | `$ARGUMENTS` | Definisce `argument-hint` |
| Iterazioni | Singola | Può essere multi-step |

```markdown
---
description: Genera e valida una migrazione database
context: fork
allowed-tools: Bash, Read, Write, Edit
argument-hint: "nome_migrazione (es: add_user_preferences)"
---

# Skill: Database Migration Generator

Crea una migrazione Alembic completa per: $ARGUMENTS

Steps:
1. Analizza i modelli esistenti in src/models/
2. Genera il file di migrazione in migrations/versions/
3. Valida che abbia sia upgrade() che downgrade()
4. Testa la migrazione con alembic upgrade head
5. Se il test fallisce, rollback e riporta l'errore
```

> NOTE: `context: fork` crea un contesto isolato per la skill. Le modifiche non "contaminano" la sessione principale. Ideale per task sperimentali o rischiosi.

---

## 6. Il Frontmatter delle Skill

Le skill usano frontmatter YAML per configurare il loro comportamento.

```markdown
---
description: Analizza le performance dell'applicazione e suggerisce ottimizzazioni
context: fork           # crea contesto isolato (vs "main" per usare il contesto corrente)
allowed-tools:          # solo questi tool possono essere usati dalla skill
  - Bash
  - Read
  - Grep
  - Glob
argument-hint: "componente da analizzare (es: database, api, frontend)"
---

# Performance Analyzer Skill

Analizza le performance di: $ARGUMENTS

...
```

```python
# allowed-tools restringe cosa può fare la skill
# Esempio: una skill di "dry run" che NON può scrivere file

---
description: Simula operazioni senza modificare nulla
context: fork
allowed-tools:          # nessun Write/Edit — solo lettura e analisi
  - Bash(pytest *)
  - Read
  - Grep
  - Glob
---
```

---

## 7. Esempio Completo: Setup CLAUDE.md per un Progetto Team

```
my-saas-api/
├── CLAUDE.md
├── .claude/
│   ├── rules/
│   │   ├── style.md
│   │   ├── testing.md
│   │   ├── security.md
│   │   └── git.md
│   ├── commands/
│   │   ├── review.md
│   │   ├── sprint-start.md
│   │   └── release-check.md
│   ├── skills/
│   │   ├── generate-migration.md
│   │   ├── analyze-perf.md
│   │   └── security-audit.md
│   └── settings.json
```

```markdown
# CLAUDE.md

## Progetto: My SaaS API

Stack: FastAPI, PostgreSQL, Redis, Docker
Ambiente: Python 3.12, pytest, Black, mypy

## Regole Importate

@import .claude/rules/style.md
@import .claude/rules/testing.md
@import .claude/rules/security.md
@import .claude/rules/git.md

## Quick Reference

- Run tests: `pytest tests/ -x`
- Format: `black src/ && isort src/`
- Type check: `mypy src/`
- DB migrate: `/generate-migration nome_migrazione`
```

---

## 8. Riferimenti Web

[CLAUDE.md File Format](https://docs.anthropic.com/en/docs/claude-code/claude-md)
[Custom Slash Commands](https://docs.anthropic.com/en/docs/claude-code/slash-commands)
[Skills Documentation](https://docs.anthropic.com/en/docs/claude-code/skills)
[Settings and Permissions](https://docs.anthropic.com/en/docs/claude-code/settings)

---

## QUIZ — Verifica le tue Conoscenze

QUIZ_START
Q: In quale ordine vengono caricati i file CLAUDE.md?
A) Prima il più specifico (directory corrente) poi il più generale (globale)
B) Solo il CLAUDE.md nella root del progetto
C) Dal più generale (globale utente) al più specifico (directory corrente) — tutti si sommano
D) L'ordine è casuale e dipende dal sistema operativo
ANSWER: C
EXPLANATION: CLAUDE.md si carica in ordine gerarchico: globale utente → root progetto → .claude/ locale → subdirectory. Le regole si sommano — quelle più specifiche non sostituiscono le generali. Claude vede l'intero stack di regole.

Q: Cosa fa la sintassi @import in CLAUDE.md?
A) Importa variabili d'ambiente nel contesto
B) Include il contenuto di un file esterno nel CLAUDE.md, permettendo modularizzazione delle regole
C) Importa tools da un file di configurazione
D) Carica un template di prompt da un file esterno
ANSWER: B
EXPLANATION: @import include letteralmente il contenuto del file referenziato, permettendo di dividere un CLAUDE.md grande in moduli tematici (sicurezza, testing, stile, ecc.) nella directory .claude/rules/.

Q: Qual è la differenza principale tra un comando slash e una skill?
A) Non c'è differenza — sono sinonimi
B) Le skill sono più potenti: possono definire allowed-tools, usare context:fork per isolamento, e sono configurabili con frontmatter YAML
C) I comandi slash supportano argomenti, le skill no
D) Le skill sono solo per operazioni di scrittura file
ANSWER: B
EXPLANATION: Le skill hanno un frontmatter YAML che permette di configurare: allowed-tools (restringe l'accesso ai tool), context:fork (contesto isolato), argument-hint (suggerimento argomenti). I comandi slash sono più semplici: un template di prompt con $ARGUMENTS.

Q: Cosa fa "context: fork" nel frontmatter di una skill?
A) Crea una copia dell'intero repository
B) Crea un contesto di conversazione isolato per la skill — le modifiche non interferiscono con la sessione principale
C) Fork del processo Python che esegue la skill
D) Crea un branch git separato per le modifiche della skill
ANSWER: B
EXPLANATION: context:fork crea una sessione separata per la skill. Questo è utile per task sperimentali, operazioni rischiose, o quando vuoi che la skill parta da un contesto pulito senza la storia della conversazione corrente.

Q: Come si usa $ARGUMENTS nei comandi slash e nelle skill?
A) È il percorso del file corrente aperto in editor
B) È sostituito con il testo passato dopo il nome del comando (es: /test-gen src/api.py → $ARGUMENTS = "src/api.py")
C) È una lista di tutti i file nel progetto
D) È sempre vuoto — solo per compatibilità
ANSWER: B
EXPLANATION: $ARGUMENTS viene sostituito con ciò che l'utente scrive dopo il comando slash. In /test-gen src/api/orders.py, $ARGUMENTS diventa "src/api/orders.py". Questo permette ai comandi di essere parametrici.

Q: Le regole path-specific con glob nel frontmatter di CLAUDE.md: quando vengono applicate?
A) Sempre, indipendentemente dal file su cui Claude sta lavorando
B) Solo quando Claude modifica file che corrispondono ai pattern glob specificati
C) Solo alla prima apertura del file
D) Solo se Claude lo decide autonomamente
ANSWER: B
EXPLANATION: Le regole path-specific vengono attivate automaticamente quando Claude lavora su file che corrispondono ai pattern glob nel frontmatter. Questo permette regole diverse per api/ vs migrations/ vs tests/ nello stesso progetto.

Q: Dove vanno i file di comando slash personalizzati?
A) ~/.claude/commands/
B) /progetto/commands/
C) /progetto/.claude/commands/
D) ~/.claude/skills/
ANSWER: C
EXPLANATION: I comandi slash personalizzati del progetto vanno in .claude/commands/ nella root del progetto. I file .md in quella directory diventano automaticamente disponibili come /nome-file.

Q: Qual è il vantaggio di allowed-tools in una skill?
A) Aumenta la velocità di esecuzione della skill
B) Restringe i tool usabili dalla skill al minimo necessario — principio del least privilege
C) Aumenta la qualità dei risultati
D) Permette l'accesso a tool premium di Claude
ANSWER: B
EXPLANATION: Specificare allowed-tools restringe cosa la skill può fare. Una skill di "analisi senza modifiche" con allowed-tools: [Read, Grep, Glob] NON può accidentalmente modificare file, anche se il modello decidesse di farlo. È enforcement programmatico delle capability della skill.

Q: Quanti livelli di CLAUDE.md può avere un progetto?
A) Massimo 2 (globale + progetto)
B) Massimo 3 (globale + progetto + locale)
C) Illimitati — ogni subdirectory può avere il suo CLAUDE.md
D) Massimo 5
ANSWER: C
EXPLANATION: Non c'è un limite al numero di livelli. Puoi avere CLAUDE.md in ogni subdirectory del progetto. Claude carica tutti quelli pertinenti alla directory corrente, in ordine gerarchico dal più generale al più specifico.

Q: In quale scenario è più utile organizzare le regole CLAUDE.md con @import in file separati invece di un unico file?
A) Quando il progetto è piccolo con un solo sviluppatore
B) Quando le regole sono poche e semplici
C) In progetti team con regole complesse — separa le responsabilità (sicurezza, testing, stile) e permette aggiornamenti modulari
D) @import è deprecato — usare sempre un unico file
ANSWER: C
EXPLANATION: La modularizzazione con @import è preziosa in team dove diverse persone gestiscono diversi aspetti: il security team gestisce .claude/rules/security.md, il QA gestisce testing.md, ecc. Ogni file può essere aggiornato indipendentemente senza toccare il CLAUDE.md principale.
QUIZ_END
