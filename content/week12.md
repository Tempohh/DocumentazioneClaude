# Settimana 12 — Final Exam Prep

## Obiettivi della Settimana

Consolidare tutto il materiale delle settimane precedenti, rivedere i pattern anti-pattern più testati all'esame, fare due practice exam completi con timing, e identificare gli ultimi punti deboli. Non impari cose nuove — cementi ciò che sai.

[Exam Guide Ufficiale](https://claudecertifications.com/claude-certified-architect/exam-guide)
[Anti-Patterns Cheatsheet](https://claudecertifications.com/resources/anti-patterns)

---

## 1. Mappa Completa dei Cinque Domini

| Dominio | Peso stimato | Argomenti Chiave | Settimane |
|---------|-------------|------------------|-----------|
| D1: Agentic Systems | ~25% | Loop, multi-agent, tool use, hooks | 1-4 |
| D2: Claude Code Config | ~20% | CLAUDE.md, skills, CI/CD | 5-6 |
| D3: Prompt Engineering | ~20% | Structured output, few-shot, validation | 7-8 |
| D4: Context & Reliability | ~20% | Context mgmt, provenance, error handling | 9-10 |
| D5: Architecture | ~15% | MCP, session design, scalability | 4, 6, 10 |

---

## 2. Anti-Pattern Compendium — I 18 Più Testati

Studia questi con cura. Gli anti-pattern sono i distractori nelle domande a scelta multipla.

### Anti-pattern 1: Terminare il loop su tool_use invece di end_turn
```python
# SBAGLIATO
if response.stop_reason == "tool_use":
    return response.content[0].text  # ERRORE: Claude non ha finito!

# GIUSTO
if response.stop_reason == "end_turn":
    return response.content[0].text
```

### Anti-pattern 2: Non includere tutto il content dell'assistente
```python
# SBAGLIATO — filtra solo i tool_use
messages.append({"role": "assistant", "content": [b for b in response.content if b.type == "tool_use"]})

# GIUSTO — tutto il content
messages.append({"role": "assistant", "content": response.content})
```

### Anti-pattern 3: ID tool_result non corrispondente
```python
# SBAGLIATO
{"type": "tool_result", "tool_use_id": "hardcoded_id", "content": result}

# GIUSTO
{"type": "tool_result", "tool_use_id": block.id, "content": result}
```

### Anti-pattern 4: Parsing linguaggio naturale invece di tool_use
```python
# SBAGLIATO
if "cerca" in response.content[0].text.lower():
    do_search()

# GIUSTO
if response.stop_reason == "tool_use" and block.name == "search":
    do_search(block.input)
```

### Anti-pattern 5: Passare tutto il contesto del coordinatore ai subagenti
```python
# SBAGLIATO — subagente riceve contesto completo del coordinatore
subagent_messages = coordinator_messages + [{"role": "user", "content": subtask}]

# GIUSTO — subagente riceve solo il necessario
subagent_messages = [{"role": "user", "content": f"TASK: {subtask}\nCONTEXT: {minimal_context}"}]
```

### Anti-pattern 6: "Task" mancante in allowedTools
```python
# SBAGLIATO — il Task tool non può essere usato
allowed_tools = ["web_search", "code_execution"]  # manca "Task"

# GIUSTO
allowed_tools = ["Task", "web_search", "code_execution"]
```

### Anti-pattern 7: Enforcement critico basato solo su prompt
```python
# SBAGLIATO per policy critiche
system = "Non processare rimborsi > $500"  # bypassabile

# GIUSTO
@hook("PreToolUse")
def enforce_limit(tool_name, tool_input):
    if tool_name == "refund" and tool_input["amount"] > 500:
        return {"block_reason": "Limite superato"}
```

### Anti-pattern 8: Chiedere "rispondi in JSON" invece di tool fittizio
```python
# SBAGLIATO — output non garantito
messages = [{"role": "user", "content": "Analizza e rispondi in JSON: {...}"}]

# GIUSTO — output garantito e validato
response = client.messages.create(
    tools=[analysis_tool],
    tool_choice={"type": "tool", "name": "submit_analysis"},
    messages=[...]
)
```

### Anti-pattern 9: Mettere tutto in "required" nello schema
```python
# SBAGLIATO — Claude inventa dati mancanti
"required": ["name", "price", "category", "brand", "sku", "weight"]

# GIUSTO — solo i campi fondamentali
"required": ["name", "price", "category"]
```

### Anti-pattern 10: Progressive summarization per sessioni critiche senza preservare fatti
```python
# SBAGLIATO — i fatti critici possono essere persi nel riassunto
summary = summarize(all_messages)

# GIUSTO — preserva fatti critici separatamente
critical_facts_block = extract_critical_facts(messages)
summary = summarize(non_critical_messages)
```

### Anti-pattern 11: Escalare su sentimento negativo senza considerare la complessità
```python
# SBAGLIATO
if sentiment_score < 3:
    escalate()  # cliente arrabbiato ma problema semplice → non escalare

# GIUSTO
if sentiment_score < 3 AND complexity_score > 7:
    escalate()
elif sentiment_score < 3:
    handle_with_empathy()  # problema semplice → risolvi a livello 1
```

### Anti-pattern 12: Usare Message Batches API per task real-time
```python
# SBAGLIATO per chatbot
batch_id = client.beta.messages.batches.create(requests=[...])
# L'utente aspetta la risposta → attende potenzialmente ore!

# GIUSTO per chatbot
response = client.messages.create(...)  # sincrono
```

### Anti-pattern 13: Hook lenti con chiamate DB su ogni tool_use
```python
# SBAGLIATO — ogni tool call fa una query DB
@hook("PreToolUse")
def check_permission(tool_name, tool_input):
    return db.query("SELECT permissions FROM users WHERE id=?", user_id)

# GIUSTO — cache delle permission
PERMISSION_CACHE = {}  # caricato all'inizio della sessione

@hook("PreToolUse")
def check_permission(tool_name, tool_input):
    return PERMISSION_CACHE.get(tool_name, True)  # O(1) lookup
```

### Anti-pattern 14: Troppi tool per agente (> 4-5)
```python
# SBAGLIATO — Claude si confonde
tools = [get_name, get_email, get_phone, get_address, get_orders, get_returns, ...]  # 15+

# GIUSTO — tool coesi
tools = [get_customer_profile, get_order_history, manage_ticket]  # 3
```

### Anti-pattern 15: Self-review nello stesso contesto
```python
# SBAGLIATO
messages = [...generated_code..., {"role": "user", "content": "Ora rivedi il codice"}]

# GIUSTO — contesto fresco
review_response = client.messages.create(
    messages=[{"role": "user", "content": f"Rivedi questo codice: {code}"}]  # no history
)
```

### Anti-pattern 16: Non usare --no-resume in CI/CD
```bash
# SBAGLIATO — potrebbe riprendere sessioni precedenti
claude -p "Analizza il codice"

# GIUSTO — sessione pulita e isolata
claude -p --no-resume "Analizza il codice"
```

### Anti-pattern 17: Informazioni critiche al centro del contesto (lost in the middle)
```python
# SBAGLIATO — dati critici a metà del documento lungo
content = intro_5000_tokens + CRITICAL_CLAUSE + filler_10000_tokens

# GIUSTO — dati critici all'inizio o alla fine
content = CRITICAL_CLAUSE + full_document  # o
content = full_document + CRITICAL_CLAUSE
```

### Anti-pattern 18: Non strutturare gli errori (errori generici)
```python
# SBAGLIATO
raise Exception("Error occurred")

# GIUSTO
raise AgentError(
    error_type="timeout", recoverable=True,
    recovery_hint="Riprova con timeout più lungo"
)
```

---

## 3. Flash Card — Concetti Critici

```
Q: Qual è l'unico stop_reason che indica "risposta completata"?
A: end_turn

Q: In MCP, quale file è per configurazione locale al progetto?
A: .mcp.json

Q: Quale tool_choice forza un tool specifico?
A: {"type": "tool", "name": "nome_tool"}

Q: Risparmio percentuale della Message Batches API?
A: 50%

Q: Finestra massima della Message Batches API?
A: 24 ore

Q: Quale campo segnala a Claude che un tool_result è un errore?
A: is_error: true

Q: Come si include un file esterno in CLAUDE.md?
A: @import .claude/rules/nome-file.md

Q: Quale context: value crea una sessione isolata per una skill?
A: context: fork

Q: Quanti tool per agente è il best practice?
A: 4-5 massimo

Q: Cosa fa /compact in Claude Code?
A: Comprime il contesto mantenendo i punti essenziali

Q: Quale fenomeno causa la perdita di attenzione su dati centrali in un contesto lungo?
A: lost in the middle

Q: Quale flag di Claude Code disabilita il resume di sessioni precedenti?
A: --no-resume

Q: Per usare il Task tool, cosa deve essere in allowedTools?
A: "Task" deve essere esplicitamente incluso

Q: In multi-pass review, quale pass va prima?
A: Analisi locale per file (poi cross-file integration)

Q: L'enforcement tramite prompt è affidabile per policy finanziarie critiche?
A: No — usa sempre hook programmatici per policy critiche
```

---

## 4. Simulazione Exam — 20 Domande Avanzate

QUIZ_START
Q: Un agente esegue un task di 8 step. Dopo lo step 5, Claude risponde con stop_reason="max_tokens". Qual è l'azione corretta?
A) Terminare il task e restituire i risultati parziali
B) Ripartire da zero con un prompt più breve
C) Gestire il troncamento: aumentare max_tokens, riassumere il contesto accumulato, e riprendere dallo step 6
D) Ignorare e continuare il loop normalmente
ANSWER: C
EXPLANATION: max_tokens indica troncamento — Claude non ha finito ma ha esaurito i token. Devi: aumentare max_tokens per le chiamate successive, potenzialmente comprimere il contesto accumulato, e riprendere la conversazione per completare i passi rimanenti.

Q: Stai progettando un sistema di audit finanziario. Quale approccio garantisce che NESSUNA transazione > $10.000 venga processata senza log?
A) Istruzione nel system prompt: "logga sempre le transazioni > $10.000"
B) PostToolUse hook su "process_transaction" che scrive su audit log e blocca se il logging fallisce
C) Una validazione Pydantic nel modello della transazione
D) Un flag nel tool_use della transazione
ANSWER: B
EXPLANATION: Il system prompt può essere "dimenticato" in sessioni lunghe. Solo un hook programmatico garantisce che ogni transazione > $10K venga loggata, indipendentemente dal contesto. Se il logging fallisce, il hook può bloccare la transazione stessa.

Q: Un team ha un CLAUDE.md nella root del progetto e un secondo CLAUDE.md in src/api/. Quale affermazione è corretta?
A) Il CLAUDE.md in src/api/ sovrascrive quello nella root
B) Solo quello nella root viene caricato
C) Entrambi vengono caricati e le regole si sommano — quelle in src/api/ aggiungono alle regole della root
D) C'è un conflitto e Claude usa solo il più recente
ANSWER: C
EXPLANATION: La gerarchia CLAUDE.md è additiva, non sostitutiva. Le regole si sommano dal più generale al più specifico. Il CLAUDE.md in src/api/ aggiunge regole specifiche per quella directory, non sostituisce quelle globali.

Q: In quale scenario è SBAGLIATO usare "context: fork" in una skill?
A) Quando la skill crea nuovi file
B) Quando la skill deve vedere e usare il contesto della conversazione principale (es. ha bisogno di sapere cosa è stato discusso)
C) Quando la skill esegue comandi bash
D) Quando la skill è lunga e multi-step
ANSWER: B
EXPLANATION: context:fork crea un contesto ISOLATO — la skill non vede la conversazione principale. Se la skill ha bisogno di dati dalla conversazione corrente, usa context:main (default). fork è per task indipendenti o sperimentali.

Q: Un sistema multi-agent ha 5 subagenti. Uno fallisce con errore non-recoverable. Cosa deve fare il coordinatore?
A) Ritentare il subagente fino al successo
B) Ignorare il subagente fallito e completare con 4 risultati
C) Gestire il graceful degradation: determinare se può completare con i 4 risultati, e se non può, escalare con contesto strutturato dell'errore
D) Terminare immediatamente tutto il task
ANSWER: C
EXPLANATION: Il coordinatore deve valutare: il task può completare senza quel subagente? Se i risultati degli altri 4 sono sufficienti → graceful degradation con nota del fallimento. Se il subagente era critico → escalazione al livello superiore con l'errore strutturato.

Q: Quale è il modo corretto per garantire output JSON strutturato da Claude con un schema specifico?
A) Istruzione nel prompt: "rispondi SOLO in JSON con questa struttura"
B) --output-format json senza schema
C) Tool fittizio con JSON Schema + tool_choice specifico
D) Regex post-processing sull'output di Claude
ANSWER: C
EXPLANATION: Solo il tool fittizio con tool_choice specifico garantisce output conforme allo schema. Il prompt produce output variabile. --output-format senza schema produce JSON ma non garantisce la struttura. Il regex è fragile.

Q: In un sistema di stratified sampling per human review, un item ha confidence_score=0.95 e non è flagged. Deve essere revisionato?
A) Sempre — ogni item va revisionato
B) Mai — alta confidenza significa nessuna review necessaria
C) Campionamento casuale al 5% — anche item ad alta confidenza vengono campionati per monitorare la qualità del sistema nel tempo
D) Solo se il costo dell'item supera una soglia
ANSWER: C
EXPLANATION: Il sampling casuale (5%) degli item normali è essenziale anche quando la confidenza è alta. Serve per monitorare la qualità del sistema nel tempo, rilevare derive graduali, e costruire un dataset di valutazione reale.

Q: Devi processare 50.000 documenti legali per estrarre clausole. Ogni documento richiede ~2 secondi di processing. Quale strategia è ottimale?
A) Sincrona con asyncio per parallelizzare
B) Message Batches API per il 50% di risparmio + processing overnight
C) Suddividere in gruppi da 100 e processare sequenzialmente
D) Un singolo agente con loop per tutti i 50.000 documenti
ANSWER: B
EXPLANATION: 50.000 documenti × 2s = ~28 ore sequenziali. Il Batch API processa in parallelo con il 50% di sconto. Se il risultato non è urgente (legal processing tipicamente non lo è), batch notturno è la strategia ottimale per costo e scalabilità.

Q: Qual è il rischio di avere "required": ["field_a", "field_b", "field_c"] in uno schema dove field_c è raramente presente nel testo sorgente?
A) La validazione Pydantic fallisce silenziosamente
B) Claude inventa un valore plausibile per field_c quando non è nel testo — "hallucinating" dati
C) L'API restituisce un errore 400
D) Claude omette field_c automaticamente
ANSWER: B
EXPLANATION: Se un campo è "required" ma il dato non è nel testo, Claude tende a inventare un valore plausibile per soddisfare il requisito dello schema. Questo è particolarmente pericoloso per dati come numeri, date, e ID — sembrano reali ma sono inventati.

Q: Un agente in una sessione di 3 ore ha accumulato 150 messaggi. Il context monitor segnala 87% di utilizzo. Quale è l'azione meno appropriata?
A) Usare /compact per comprimere il contesto
B) Delegare i task rimanenti a un subagente con contesto fresco
C) Continuare normalmente — 87% non è ancora 100%
D) Usare il file scratchpad per esternalizzare i dati di stato
ANSWER: C
EXPLANATION: All'87% di utilizzo, ogni nuova iterazione rischia di superare il limite. Continuare senza intervento porta inevitabilmente al fallimento. Le azioni corrette includono compressione, delegazione a subagente fresco, o esternalizzazione su scratchpad.

Q: Quale configurazione MCP è corretta per un server che deve essere disponibile SOLO in un progetto specifico?
A) Aggiunto in ~/.claude/settings.json (configurazione globale)
B) Aggiunto in .mcp.json nella root del progetto
C) Configurato nel system prompt del progetto
D) Installato come tool globale con npm install -g
ANSWER: B
EXPLANATION: .mcp.json nella root del progetto configura server MCP specifici per quel progetto. I server in ~/.claude/settings.json sono disponibili globalmente in tutti i progetti. Per scope progetto-specifico, usa .mcp.json.

Q: Un hook PreToolUse impiega 800ms per ogni tool call a causa di una query DB. Il loop agentico fa 40 tool calls. Qual è l'impatto?
A) Nessuno — gli hook sono asincroni
B) 800ms × 40 = 32 secondi di overhead aggiunto al task
C) Il sistema scala automaticamente
D) Solo l'ultimo hook conta per la latenza
ANSWER: B
EXPLANATION: Gli hook PreToolUse sono sincroni per default — il tool non parte finché il hook non completa. 800ms × 40 tool calls = 32 secondi di overhead puro solo dagli hook. Questo è un killer di performance che richiede ottimizzazione (cache, query ottimizzate, hook async).

Q: In un output di sintesi, Claude afferma che "il fatturato di Acme Corp nel 2024 è stato di €50M (fonte: report annuale 2024)". Poi afferma "si prevede che Acme Corp crescerà del 30% nel 2025". Quale distinzione dovresti fare?
A) Nessuna — entrambe sono affermazioni valide di Claude
B) La prima è un fatto verificabile da fonte primaria; la seconda è un'inferenza/previsione che va marcata come "contested" o "uncertain"
C) Entrambe vanno marcate come well-established
D) Entrambe vanno marcate come contested perché il futuro è incerto
ANSWER: B
EXPLANATION: La prima affermazione ha una fonte primaria verificabile (report annuale). La seconda è una previsione — può essere basata su trend ma non è un fatto stabilito. I sistemi di provenance devono distinguere tra fatti verificabili e inferenze/previsioni.

Q: Qual è l'obiettivo principale dell'utilizzo di modelli diversi per ruoli diversi in un sistema multi-agent?
A) Conformarsi ai requisiti dell'API Anthropic
B) Ottimizzare il rapporto qualità/costo: modelli più potenti per task che richiedono ragionamento complesso, modelli leggeri per task meccanici
C) Ridurre la latenza a qualsiasi costo
D) Evitare la quota rate limit dell'API
ANSWER: B
EXPLANATION: Il matching modello-task ottimizza l'investimento: Opus per analisi complessa, Sonnet per task medi, Haiku per task meccanici (classificazione, estrazione semplice). Usare Opus per tutto è costoso e lento senza necessità; usare Haiku per tutto produce qualità inferiore.

Q: Hai una sessione con case_facts importanti (ID cliente, valori contrattuali) e una lunga conversazione di supporto. Quando usi /compact, cosa succede ai case_facts?
A) Vengono compressi con il resto della conversazione
B) Vengono persi — devi reinserirli manualmente
C) Se sono nel system prompt (non nella conversazione), rimangono invariati — solo la conversazione viene compressa
D) /compact non funziona con case_facts
ANSWER: C
EXPLANATION: /compact comprime la CONVERSAZIONE (messaggi user/assistant). Il system prompt rimane invariato. Ecco perché il pattern "case facts nel system prompt" è robusto: i dati critici sopravvivono alla compressione del contesto.

Q: Un webhook riceve ordini di acquisto ed è connesso a un agente Claude. L'agente ha tool per place_order, check_inventory, e send_confirmation. Quale guardrail è più critico?
A) Rate limiting sulle chiamate API
B) Un PreToolUse hook su place_order che verifica autorizzazione e ammontare prima di eseguire ordini
C) Logging di ogni messaggio
D) Timeout sulle chiamate esterne
ANSWER: B
EXPLANATION: place_order ha effetti reali e potenzialmente costosi. Un PreToolUse hook che verifica autorizzazione (il webhook è legittimo?) e limiti (importo entro soglie approvate) è il guardrail più critico — impedisce ordini non autorizzati o di importi anomali prima dell'esecuzione.

Q: In quale scenario il prompt chaining è preferibile alla decomposizione adattiva?
A) Quando il task è completamente nuovo e non si sa come strutturarlo
B) Per pipeline con struttura fissa e ben definita (es. ETL: extract → transform → load) dove la sequenza non varia
C) Quando il numero di step non è prevedibile
D) Quando i task sono molto complessi
ANSWER: B
EXPLANATION: Il prompt chaining è ottimale per pipeline con struttura invariante. ETL, generazione di report con template fisso, review pipelines standard — tutti hanno passi predefiniti. La decomposizione adattiva è per task aperti dove la struttura emerge dall'analisi dell'input.

Q: Un sistema di supporto ha un agente che risponde a email. Ogni email potrebbe richiedere: lookup cliente, lookup ordine, processo rimborso, invio email. Quante istanze del tool process_refund dovrebbero esistere nell'agente?
A) Una istanza per ogni cliente nel sistema
B) Zero — i rimborsi non devono mai essere automatizzati
C) Una sola istanza con parametri che specificano cliente e importo
D) Una per ogni tier cliente (standard, premium, enterprise)
ANSWER: C
EXPLANATION: Un tool è una funzione riusabile — non ha senso avere istanze multiple dello stesso tool. Un singolo process_refund con parametri (customer_id, amount) gestisce tutti i casi. La specializzazione per tier avviene nei parametri e nel PreToolUse hook, non in tool separati.

Q: Qual è il rischio concreto di non usare --no-resume in un job CI/CD che gira ogni ora?
A) Nessuno — --no-resume è opzionale
B) Il job potrebbe riprendere il contesto di un'esecuzione precedente, contaminando l'analisi con dati vecchi o portando a comportamenti inconsistenti
C) Il job fallisce automaticamente senza --no-resume
D) Il job usa più memoria
ANSWER: B
EXPLANATION: Senza --no-resume, Claude potrebbe riprendere una sessione precedente con il suo contesto. Un job CI che analizza il PR corrente potrebbe "ricordare" commenti del PR precedente. Le sessioni CI devono essere sempre isolate e fresche.

Q: Quale combinazione di caratteristiche identifica univocamente un sistema "production-ready" per un agentic loop?
A) Usa always Opus 4.7, ha logging, e risponde velocemente
B) Ha: guardrail iterativo (max_iterations), gestione strutturata di tutti gli stop_reason, error handling con errori typed, hooks per policy critiche, e contesto management per sessioni lunghe
C) Ha solo retry automatico su ogni errore
D) Usa esclusivamente tool built-in di Claude Code
ANSWER: B
EXPLANATION: Un sistema production-ready non si definisce dal modello usato o dalla velocità, ma dalla robustezza: limiti alle iterazioni (evita loop infiniti), gestione di tutti gli stop_reason (inclusi edge case), errori strutturati (permette recovery intelligente), hooks (policy enforcement), e context management (sessioni lunghe senza degradazione).
QUIZ_END

---

## 5. Checklist Pre-Esame

Prima di fare il terzo practice exam con timing completo:

- [ ] Rivisto tutti gli 18 anti-pattern
- [ ] Flash card memorizzate
- [ ] Esercizi pratici 1-4 completati e funzionanti
- [ ] Identificato i 2 domini più deboli → ripassati
- [ ] Tempo per 50 domande: ~75 minuti → ~90 secondi per domanda

---

## 6. Riferimenti Finali

[Claude Certified Architect Exam Guide](https://claudecertifications.com/claude-certified-architect/exam-guide)
[Anthropic Documentation Hub](https://docs.anthropic.com)
[Agent SDK Python](https://github.com/anthropics/anthropic-sdk-python)
[MCP Official Docs](https://modelcontextprotocol.io)
[Claude Code Docs](https://docs.anthropic.com/en/docs/claude-code)
[Anthropic Academy](https://skilljar.com/anthropic)

In bocca al lupo per l'esame!
