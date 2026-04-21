# Settimana 6 — Plan Mode, Iteration & CI/CD

## Obiettivi della Settimana

Capire quando usare plan mode vs esecuzione diretta, come iterare efficacemente con TDD e feedback loops, come integrare Claude in pipeline CI/CD con il flag -p e output JSON, e come sfruttare le Message Batches API per processing asincrono.

[Claude Code CI/CD Integration](https://docs.anthropic.com/en/docs/claude-code/ci-cd)
[Message Batches API](https://docs.anthropic.com/en/docs/message-batches)

---

## 1. Plan Mode — Quando Pianificare Prima di Agire

Il **plan mode** è la modalità in cui Claude elabora un piano di azione e lo presenta all'utente per approvazione prima di eseguire qualsiasi cosa. Non è sempre la scelta giusta — a volte agisce da freno inutile.

### Quando usare Plan Mode

```
USA Plan Mode quando:
✓ Il task è ambiguo e potrebbe essere interpretato in modi diversi
✓ Le conseguenze dell'azione sono difficili da invertire (delete, deploy, refactor grande)
✓ Il task coinvolge molti file o componenti — meglio concordare l'approccio prima
✓ L'utente è nuovo al codebase e vuole capire cosa sta per succedere
✓ Stai debuggando un problema complesso con più possibili cause

NON usare Plan Mode quando:
✗ Il task è semplice e inequivocabile ("aggiungi un campo email al modello User")
✗ L'utente ha già descritto l'approccio in dettaglio
✗ Si tratta di operazioni di lettura/analisi senza modifiche
✗ È una modifica molto localizzata e facilmente reversibile
```

```bash
# Attiva plan mode per una sessione
claude --mode plan "Refactora il modulo di autenticazione per supportare OAuth2"

# Attiva plan mode interattivamente
claude> /plan
# Claude ora produce un piano prima di agire

# Esecuzione diretta (default) — senza plan mode
claude "Aggiungi type hints alla funzione calculate_total in billing.py"
```

---

## 2. Iterazione con TDD — Test-Driven Development

Il pattern **TDD con Claude** è molto più efficace dell'approccio "scrivi codice, poi test". Claude può guidare l'intero ciclo red-green-refactor.

```python
# Approccio TDD con Claude — il ciclo corretto

# Step 1: Scrivi il test prima (RED)
def test_calculate_discount():
    """Il test fallisce perché la funzione non esiste ancora."""
    cart = Cart([
        Item("laptop", 1000, qty=1),
        Item("mouse", 50, qty=2)
    ])
    
    # Cliente premium → 15% di sconto
    assert calculate_discount(cart, customer_tier="premium") == 165.0
    
    # Cliente standard → nessuno sconto
    assert calculate_discount(cart, customer_tier="standard") == 0.0
    
    # Carrello vuoto → 0
    assert calculate_discount(Cart([]), customer_tier="premium") == 0.0

# Step 2: Claude implementa la funzione minima che fa passare il test (GREEN)
def calculate_discount(cart: Cart, customer_tier: str) -> float:
    if not cart.items:
        return 0.0
    
    DISCOUNT_RATES = {
        "premium": 0.15,
        "standard": 0.0,
        "enterprise": 0.25
    }
    
    rate = DISCOUNT_RATES.get(customer_tier, 0.0)
    return cart.total * rate

# Step 3: Refactoring (REFACTOR) — Claude migliora il codice mantenendo i test verdi
```

### Pattern Intervista per Iterazione Guidata

```python
# Claude può usare il "pattern intervista" per raccogliere requisiti
# attraverso domande targeted invece di assumere

INTERVIEW_PROMPT = """
Prima di implementare il sistema di notifiche, ho alcune domande:

1. Quali canali di notifica devo supportare? (email, SMS, push, webhook)
2. Le notifiche devono essere inviate in real-time o possono avere un delay?
3. C'è una gerarchia di priorità? (urgente vs normale vs informativo)
4. Come gestisco i retry in caso di fallimento?
5. Devo loggare ogni notifica inviata?

Rispondi a queste domande e poi implementerò il sistema.
"""
```

---

## 3. Claude Code in CI/CD

Integrare Claude nelle pipeline di CI/CD apre scenari potenti: code review automatizzata, validazione della qualità, generazione di changelog, analisi di sicurezza.

### Flag Essenziali per CI/CD

```bash
# -p (--print): output solo il risultato finale, non interattivo
claude -p "Analizza i file modificati in questo PR e genera un summary"

# --output-format json: output strutturato per parsing
claude -p --output-format json "Identifica potenziali bug nei file modificati"

# --json-schema: valida l'output contro uno schema JSON
claude -p --output-format json \
  --json-schema '{"type":"object","properties":{"issues":{"type":"array"}}}' \
  "Trova problemi di sicurezza nel codice"

# Sessione isolata per CI (evita contaminazione da sessioni precedenti)
claude -p --no-resume "Esegui la code review"
```

### Esempio Pipeline GitHub Actions

```yaml
# .github/workflows/claude-review.yml
name: Claude Code Review

on:
  pull_request:
    types: [opened, synchronize]

jobs:
  ai-review:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0

      - name: Get changed files
        id: changes
        run: |
          git diff --name-only origin/main...HEAD > changed_files.txt
          echo "files=$(cat changed_files.txt | tr '\n' ' ')" >> $GITHUB_OUTPUT

      - name: Claude Security Review
        env:
          ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }}
        run: |
          # Analisi sicurezza con output JSON strutturato
          claude -p --output-format json \
            "Esegui una security review dei seguenti file: ${{ steps.changes.outputs.files }}
             Controlla: SQL injection, XSS, hardcoded secrets, insecure dependencies.
             Rispondi in JSON con formato: {issues: [{file, line, severity, description}]}" \
            > security_report.json
          
          # Conta issue critiche
          CRITICAL=$(cat security_report.json | python3 -c "
          import json,sys
          data = json.load(sys.stdin)
          print(len([i for i in data.get('issues',[]) if i.get('severity')=='critical']))
          ")
          
          if [ "$CRITICAL" -gt "0" ]; then
            echo "::error::Trovati $CRITICAL problemi critici di sicurezza"
            cat security_report.json
            exit 1
          fi

      - name: Claude Quality Review
        env:
          ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }}
        run: |
          claude -p "Genera un summary delle modifiche in questo PR in italiano.
                     Formato: breve descrizione, impatto, rischi potenziali.
                     File modificati: ${{ steps.changes.outputs.files }}" \
            > review_summary.txt
          
          # Posta il commento sul PR
          gh pr comment ${{ github.event.pull_request.number }} \
            --body "$(cat review_summary.txt)"
        env:
          GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}
```

---

## 4. Isolamento del Contesto in CI — Generator vs Reviewer

In CI/CD, è una best practice usare **sessioni isolate** con ruoli separati (generator e reviewer) per evitare bias da self-review.

```bash
# SBAGLIATO: Lo stesso agente genera E rivede il codice
claude -p "Scrivi una funzione e poi verifica se è corretta"
# Claude è biased verso la propria generazione

# GIUSTO: Due sessioni isolate con ruoli separati
# Sessione 1: Generator — genera il codice
GENERATED=$(claude -p --no-resume \
  "Implementa la funzione validate_email in Python con regex RFC 5322")

echo "$GENERATED" > generated_code.py

# Sessione 2: Reviewer — rivede il codice generato (contesto fresco)
claude -p --no-resume \
  "Rivedi questa implementazione per correttezza, edge cases e sicurezza:
   $(cat generated_code.py)"
```

```yaml
# In GitHub Actions: due job separati
jobs:
  generate:
    runs-on: ubuntu-latest
    outputs:
      artifact-id: ${{ steps.generate.outputs.artifact-id }}
    steps:
      - name: Generate implementation
        id: generate
        run: claude -p --no-resume "Genera..." > implementation.py

  review:
    needs: generate
    runs-on: ubuntu-latest  # runner fresco, nessun contesto condiviso
    steps:
      - name: Review implementation
        run: claude -p --no-resume "Rivedi questo codice: $(cat implementation.py)"
```

---

## 5. Message Batches API — Processing Asincrono

La **Message Batches API** è progettata per processare grandi volumi di richieste in modo asincrono. Non usi l'API Messages standard ma un'API dedicata che gestisce il processing in background.

### Caratteristiche Chiave

- **50% di risparmio** sui costi rispetto all'API Messages standard
- **Finestra di 24 ore** per il completamento (non per latency-sensitive tasks)
- Ideale per: analisi di grandi dataset, generazione bulk, elaborazione offline

```python
import anthropic
import time

client = anthropic.Anthropic()

# Crea un batch di richieste
def create_analysis_batch(documents: list[str]) -> str:
    """Invia N documenti da analizzare in batch."""
    
    requests = [
        {
            "custom_id": f"doc-{i}",
            "params": {
                "model": "claude-sonnet-4-6",
                "max_tokens": 1024,
                "messages": [{
                    "role": "user",
                    "content": f"Analizza questo documento e identifica i punti chiave:\n\n{doc}"
                }]
            }
        }
        for i, doc in enumerate(documents)
    ]
    
    # Crea il batch
    batch = client.beta.messages.batches.create(requests=requests)
    print(f"Batch creato: {batch.id}")
    return batch.id

def wait_for_batch(batch_id: str) -> list[dict]:
    """Aspetta il completamento del batch e restituisce i risultati."""
    
    while True:
        batch = client.beta.messages.batches.retrieve(batch_id)
        
        if batch.processing_status == "ended":
            break
        
        print(f"Status: {batch.processing_status} — aspetto 30 secondi...")
        time.sleep(30)
    
    # Recupera i risultati
    results = []
    for result in client.beta.messages.batches.results(batch_id):
        if result.result.type == "succeeded":
            results.append({
                "id": result.custom_id,
                "text": result.result.message.content[0].text
            })
        else:
            results.append({
                "id": result.custom_id,
                "error": result.result.error.message
            })
    
    return results

# Uso
docs = ["documento 1...", "documento 2...", "documento 3..."]  # anche migliaia
batch_id = create_analysis_batch(docs)
results = wait_for_batch(batch_id)
```

### Sincrono vs Batch — Quando Usare Quale

```python
# SINCRONO — usa l'API Messages standard quando:
# - L'utente aspetta la risposta in real-time
# - Task urgenti o interattivi
# - Basso volume (1-10 richieste)

response = client.messages.create(
    model="claude-sonnet-4-6",
    max_tokens=1024,
    messages=[{"role": "user", "content": "Risposta immediata?"}]
)

# BATCH — usa Message Batches API quando:
# - Processing offline (nessun utente aspetta)
# - Alto volume (100+ richieste)
# - Lavori notturni, ETL, analisi dati
# - Il 50% di risparmio è significativo

batch_id = create_analysis_batch(thousand_documents)
# Torna domani per i risultati
```

> WARN: La finestra di 24 ore NON significa che i risultati sono pronti in 24 ore. Significa che il batch può richiedere fino a 24 ore per completare. In pratica spesso completa molto prima, ma non puoi garantirlo per task latency-sensitive.

---

## 6. Output JSON Strutturato in CI/CD

Per integrare Claude in pipeline automatizzate, l'output strutturato è essenziale — non puoi fare parsing di testo libero in modo affidabile.

```bash
# Schema per code review strutturata
SCHEMA='{
  "type": "object",
  "properties": {
    "summary": {"type": "string"},
    "issues": {
      "type": "array",
      "items": {
        "type": "object",
        "properties": {
          "file": {"type": "string"},
          "line": {"type": "integer"},
          "severity": {"type": "string", "enum": ["critical", "high", "medium", "low"]},
          "category": {"type": "string", "enum": ["security", "quality", "performance", "style"]},
          "description": {"type": "string"},
          "suggestion": {"type": "string"}
        },
        "required": ["file", "severity", "category", "description"]
      }
    },
    "overall_score": {"type": "integer", "minimum": 0, "maximum": 100},
    "approved": {"type": "boolean"}
  },
  "required": ["summary", "issues", "approved"]
}'

claude -p \
  --output-format json \
  --json-schema "$SCHEMA" \
  "Analizza questo codice e produci una review strutturata: $(cat code.py)"
```

```python
# Parsing e utilizzo del risultato strutturato
import subprocess
import json

result = subprocess.run(
    ["claude", "-p", "--output-format", "json",
     "--json-schema", schema,
     f"Review: {code_content}"],
    capture_output=True, text=True
)

review = json.loads(result.stdout)

if not review["approved"]:
    critical_issues = [i for i in review["issues"] if i["severity"] == "critical"]
    print(f"PR BLOCCATO: {len(critical_issues)} issue critiche")
    for issue in critical_issues:
        print(f"  - {issue['file']}: {issue['description']}")
    sys.exit(1)
```

---

## 7. Riferimenti Web

[Claude Code Headless Mode](https://docs.anthropic.com/en/docs/claude-code/headless-mode)
[Message Batches API](https://docs.anthropic.com/en/api/creating-message-batches)
[GitHub Actions with Claude](https://docs.anthropic.com/en/docs/claude-code/github-actions)
[Structured Output](https://docs.anthropic.com/en/docs/tool-use#json-output)

---

## QUIZ — Verifica le tue Conoscenze

QUIZ_START
Q: Quando è appropriato usare Plan Mode invece dell'esecuzione diretta?
A) Sempre, per sicurezza
B) Mai — rallenta troppo il flusso di lavoro
C) Per task con conseguenze difficili da invertire, ambiguità interpretativa, o che coinvolgono molti componenti
D) Solo per operazioni di lettura, mai per scrittura
ANSWER: C
EXPLANATION: Plan mode è appropriato quando i rischi di un'interpretazione sbagliata sono alti: refactoring grandi, operazioni irreversibili, task ambigui. Per operazioni semplici e inequivocabili, plan mode è overhead inutile.

Q: Qual è il vantaggio del pattern TDD con Claude rispetto all'approccio "codice prima, test dopo"?
A) Claude scrive test migliori perché ha più contesto
B) I test scritti prima definiscono il comportamento atteso in modo verificabile, guidano l'implementazione, e prevengono lo scrivere test che "passano sempre"
C) È più veloce perché Claude fa tutto in un passaggio
D) Non c'è vantaggio reale — è una preferenza stilistica
ANSWER: B
EXPLANATION: Il TDD con Claude funziona perché i test scritti prima definiscono contrattualmente il comportamento atteso. Claude poi implementa solo ciò che serve per far passare i test, evitando over-engineering. I test "post-hoc" spesso testano l'implementazione invece del comportamento.

Q: Cosa fa il flag -p (--print) in Claude Code?
A) Stampa la configurazione corrente
B) Esegue Claude in modalità non-interattiva, outputtando solo il risultato finale — ideale per CI/CD
C) Abilita il debug printing dettagliato
D) Forza l'output in plain text senza formatting
ANSWER: B
EXPLANATION: -p/--print esegue Claude headless (non-interattivo), outputta solo il risultato finale (no spinner, no UI), e termina dopo. È il modo corretto per usare Claude in script e pipeline CI/CD.

Q: Perché è importante usare sessioni isolate separate per "generator" e "reviewer" in CI/CD?
A) Per ridurre i costi API
B) Perché Claude non può generare e rivedere nello stesso contesto
C) Per evitare il bias da self-review — un agente tende a non criticare ciò che ha appena generato
D) Per aumentare la velocità di processing
ANSWER: C
EXPLANATION: Self-review bias è reale anche per i modelli AI. Un agente che genera codice e poi lo rivede nello stesso contesto tende a trovare meno problemi rispetto a un agente che parte da un contesto fresco. Due sessioni separate garantiscono una review più obiettiva.

Q: Qual è il risparmio sui costi della Message Batches API rispetto all'API Messages standard?
A) 10%
B) 25%
C) 50%
D) 75%
ANSWER: C
EXPLANATION: La Message Batches API offre il 50% di sconto rispetto all'API Messages standard. Il trade-off è la latenza: invece di una risposta in pochi secondi, puoi aspettare fino a 24 ore.

Q: La Message Batches API è appropriata per quale scenario?
A) Un chatbot in tempo reale che risponde all'utente
B) Un'analisi notturna di 10.000 documenti dove i risultati servono al mattino
C) La generazione urgente di un report richiesto dal CEO in 5 minuti
D) Il completamento automatico in un editor di testo
ANSWER: B
EXPLANATION: La Message Batches API è per task "latency-tolerant" — dove aspettare ore è accettabile in cambio del 50% di risparmio. L'analisi notturna batch è il caso d'uso perfetto. I task real-time (chatbot, completamento, report urgente) richiedono l'API Messages standard.

Q: Cosa significa "finestra di 24 ore" nella Message Batches API?
A) I risultati sono garantiti entro 24 ore
B) Il batch scade dopo 24 ore se non completato
C) Puoi richiedere i risultati solo dopo 24 ore di attesa
D) Puoi inviare richieste al batch per 24 ore dopo la creazione
ANSWER: B
EXPLANATION: La finestra di 24 ore è il tempo massimo — non garantito. Il batch può completare molto prima. Il punto è che NON puoi garantire la latenza, quindi è inadatto per scenari real-time dove l'utente aspetta.

Q: Come si specifica il formato di output JSON strutturato in un comando Claude Code per CI/CD?
A) Aggiungendo "output as JSON" nel prompt
B) Usando --output-format json e opzionalmente --json-schema con il JSON Schema di validazione
C) Impostando la variabile CLAUDE_OUTPUT_FORMAT=json
D) È automatico se il prompt contiene la parola "JSON"
ANSWER: B
EXPLANATION: --output-format json forza l'output in formato JSON. --json-schema (opzionale) valida che l'output rispetti lo schema specificato. Senza questi flag, Claude produce testo libero che non è parse-able in modo affidabile.

Q: Nel ciclo TDD red-green-refactor con Claude, qual è l'ordine corretto?
A) Implementa → Testa → Refactora
B) Refactora → Testa → Implementa
C) Scrivi il test (RED) → Implementa il minimo per passarlo (GREEN) → Migliora il codice mantenendo i test verdi (REFACTOR)
D) Testa → Implementa → Testa di nuovo
ANSWER: C
EXPLANATION: RED: scrivi un test che fallisce (la feature non esiste ancora). GREEN: scrivi il codice minimo per farlo passare. REFACTOR: migliora il codice (struttura, performance, leggibilità) senza rompere i test. Questo ciclo garantisce che il codice sia sempre testato.

Q: Qual è la differenza tra --output-format json e --json-schema in Claude Code CLI?
A) Sono la stessa cosa con nomi diversi
B) --output-format json dice a Claude di rispondere in JSON; --json-schema specifica la struttura esatta che l'output deve rispettare (validazione)
C) --output-format json è per output semplici, --json-schema per output complessi
D) --json-schema sostituisce --output-format json nelle versioni recenti
ANSWER: B
EXPLANATION: --output-format json istruisce Claude a produrre JSON. --json-schema aggiunge una validazione: se l'output non corrisponde allo schema, Claude corregge fino a conformarsi. Insieme garantiscono output strutturato e affidabile per il parsing automatizzato.
QUIZ_END
