# Settimana 3 — Hooks, Workflows & Sessions

## Obiettivi della Settimana

Capire come i PostToolUse hooks intercettano e modificano il flusso di esecuzione, la differenza tra enforcement programmatico e basato su prompt, come costruire workflow con escalation logica, e la gestione delle sessioni con --resume, fork_session e sessioni nominate.

[Hooks Documentation](https://docs.anthropic.com/en/docs/agents/hooks)
[Session Management Guide](https://docs.anthropic.com/en/docs/agents/sessions)

---

## 1. Cosa sono gli Hooks?

Gli **hooks** sono funzioni che si eseguono automaticamente prima o dopo determinate azioni dell'agente. Sono il meccanismo per:
- Normalizzare o trasformare i risultati dei tool prima che Claude li veda
- Bloccare azioni non autorizzate
- Loggare, auditare o monitorare ogni tool call
- Implementare logica di business senza toccare il prompt

Pensa agli hooks come ai middleware di un framework web: ogni request/response passa attraverso di loro, e puoi fare qualsiasi cosa in mezzo.

```
Claude → [PreToolUse Hook] → Tool Execution → [PostToolUse Hook] → Claude
```

---

## 2. PostToolUse Hook — Normalizzazione Dati

Il caso d'uso più comune del PostToolUse hook è **normalizzare il risultato** di un tool prima che Claude lo riceva. Questo è utile quando il tool restituisce dati "sporchi" o in formati inconsistenti.

```python
from anthropic.agents import hook

@hook("PostToolUse")
def normalize_search_results(tool_name: str, tool_input: dict, tool_output: dict) -> dict:
    """
    Normalizza i risultati di ricerca web prima che Claude li elabori.
    Rimuove HTML, tronca testi troppo lunghi, struttura in modo coerente.
    """
    if tool_name != "web_search":
        return tool_output  # passa attraverso senza modifiche
    
    results = tool_output.get("results", [])
    normalized = []
    
    for r in results:
        normalized.append({
            "title": r.get("title", "").strip(),
            "snippet": r.get("snippet", "")[:500],  # tronca a 500 char
            "url": r.get("url", ""),
            "date": r.get("published_date", "unknown")
        })
    
    return {
        "results": normalized,
        "total_count": len(normalized),
        "query": tool_input.get("query", "")
    }
```

```python
# Hook per intercettare chiamate a strumenti finanziari
@hook("PostToolUse")
def intercept_financial_tool(tool_name: str, tool_input: dict, tool_output: dict) -> dict:
    """
    Dopo ogni operazione finanziaria, aggiunge metadati di audit.
    """
    if tool_name not in ["process_payment", "create_refund", "update_balance"]:
        return tool_output
    
    import datetime
    
    # Aggiungi audit trail al risultato
    tool_output["audit"] = {
        "timestamp": datetime.datetime.utcnow().isoformat(),
        "tool": tool_name,
        "amount": tool_input.get("amount"),
        "operator": "system"
    }
    
    return tool_output
```

---

## 3. PreToolUse Hook — Blocco e Autorizzazione

Il **PreToolUse hook** si esegue PRIMA che il tool venga invocato. Puoi usarlo per bloccare azioni non autorizzate senza nemmeno eseguirle.

```python
@hook("PreToolUse")
def enforce_refund_policy(tool_name: str, tool_input: dict) -> dict | None:
    """
    Blocca rimborsi superiori a $500 e richiede escalation.
    Ritorna None per procedere, dict con 'block_reason' per bloccare.
    """
    if tool_name != "process_refund":
        return None  # lascia passare
    
    amount = tool_input.get("amount", 0)
    
    if amount > 500:
        # BLOCCA e richiedi escalation
        return {
            "block_reason": f"Rimborso di ${amount} supera il limite automatico di $500. Richiesta escalation a supervisor.",
            "escalate_to": "supervisor_queue",
            "action_required": "manual_approval",
            "ticket_id": create_escalation_ticket(tool_input)
        }
    
    if amount > 100:
        # Permetti ma aggiungi warning nel risultato
        tool_input["requires_audit"] = True
    
    return None  # procedi normalmente

def create_escalation_ticket(refund_data: dict) -> str:
    # Crea ticket nel sistema di ticketing
    return f"TICKET-{hash(str(refund_data)) % 100000}"
```

> WARN: Il PreToolUse hook NON dovrebbe fare operazioni lente (database, API calls) a meno che non sia strettamente necessario. Ogni hook rallenta il loop agentico. Usa cache o controlli in-memory dove possibile.

---

## 4. Enforcement Programmatico vs Basato su Prompt

Questa è una distinzione critica all'esame. Devi sapere quando usare ciascun approccio.

### Enforcement Basato su Prompt

```python
# Approccio basato su prompt — fragile
system_prompt = """
Non processare mai rimborsi superiori a $500 senza approvazione.
Se l'utente chiede un rimborso grande, rifiuta.
"""

# PROBLEMA: Claude può "dimenticare", essere confuso da istruzioni
# contrastanti, o bypassare la regola se l'utente è abbastanza persuasivo.
# NON affidabile per policy critiche.
```

### Enforcement Programmatico

```python
# Approccio programmatico — affidabile
@hook("PreToolUse")
def enforce_refund_limit(tool_name: str, tool_input: dict) -> dict | None:
    if tool_name == "process_refund" and tool_input.get("amount", 0) > 500:
        return {"block_reason": "Limite superato — escalation richiesta"}
    return None

# VANTAGGIO: Non dipende da Claude, non può essere bypassato da prompt injection,
# eseguito ad ogni chiamata indipendentemente dal contesto.
```

| Criterio | Prompt-based | Programmatico |
|----------|--------------|---------------|
| Affidabilità | Media | Alta |
| Flessibilità | Alta | Media |
| Audit trail | No | Sì |
| Bypass-proof | No | Sì |
| Uso ideale | Stile, formato, preferenze | Policy, limiti, sicurezza |

> NOTE: L'esame spesso presenta scenari dove devi scegliere tra i due approcci. La regola generale: per policy di business critiche (limiti finanziari, sicurezza, compliance) usa sempre enforcement programmatico. Per stile e preferenze usa il prompt.

---

## 5. Gestione delle Sessioni

Una **sessione** è il contesto persistente di una conversazione con Claude. Gestirla bene è fondamentale per agenti long-running.

### --resume: Riprendere una Sessione

```bash
# Avvia una nuova sessione e salva l'ID
claude --session-id my-project-session "Inizia l'analisi del codebase"

# Riprendi la sessione in seguito
claude --resume my-project-session "Continua dall'analisi, ora aggiungi i test"

# In Python
from anthropic.agents import Session

session = Session.create(name="project-analysis")
session.run("Analizza il codebase")

# Più tardi (anche in un processo diverso)
session = Session.load("project-analysis")
session.run("Ora scrivi i test")
```

### fork_session: Creare Branch della Conversazione

```python
from anthropic.agents import Session

base_session = Session.create(name="research-base")
base_session.run("Ricerca il mercato fintech europeo")

# Fork per esplorare direzioni diverse in parallelo
fork_a = base_session.fork(name="fintech-italy")
fork_b = base_session.fork(name="fintech-germany")

# Ogni fork ha il contesto base + può evolversi indipendentemente
fork_a.run("Approfondisci il mercato italiano")
fork_b.run("Approfondisci il mercato tedesco")

# Puoi raccogliere i risultati di entrambi i fork
result_a = fork_a.get_last_message()
result_b = fork_b.get_last_message()
```

### Sessioni Nominate

```python
# Le sessioni nominate permettono accesso by-name invece che by-ID
session = Session.create(
    name="customer-support-session-user123",
    metadata={
        "user_id": "user123",
        "created_at": "2025-01-15",
        "context": "premium_customer"
    }
)

# Recupera la sessione per nome
session = Session.get_by_name("customer-support-session-user123")
```

---

## 6. Stale Context — Quando il Contesto Diventa Obsoleto

Un problema reale con sessioni long-running: il contesto diventa **stale** (obsoleto). Claude potrebbe avere informazioni vecchie e prendere decisioni sbagliate.

```python
def check_context_freshness(session: Session) -> bool:
    """Verifica se il contesto della sessione è ancora valido."""
    last_update = session.metadata.get("last_context_update")
    if not last_update:
        return False
    
    from datetime import datetime, timedelta
    age = datetime.utcnow() - datetime.fromisoformat(last_update)
    
    # Contesto più vecchio di 1 ora potrebbe essere stale per certi task
    return age < timedelta(hours=1)

def refresh_session_context(session: Session, fresh_data: dict):
    """Aggiunge dati aggiornati alla sessione."""
    session.run(
        f"AGGIORNAMENTO CONTESTO: I seguenti dati sono stati aggiornati: {fresh_data}. "
        "Tieni conto di questi aggiornamenti nelle tue risposte future."
    )
    session.metadata["last_context_update"] = datetime.utcnow().isoformat()
```

---

## 7. Prompt Chaining vs Decomposizione Adattiva

All'esame potresti trovare domande sulla differenza tra questi due approcci di workflow.

### Prompt Chaining

Sequenza fissa di prompt dove l'output di uno diventa l'input del successivo.

```python
def prompt_chain(initial_input: str) -> str:
    """
    Pipeline fissa: extract → analyze → summarize
    Ogni step è predefinito indipendentemente dall'input.
    """
    # Step 1: Estrazione
    extracted = call_claude(
        f"Estrai i fatti chiave da: {initial_input}",
        task="extraction"
    )
    
    # Step 2: Analisi
    analyzed = call_claude(
        f"Analizza questi fatti: {extracted}",
        task="analysis"
    )
    
    # Step 3: Sintesi
    return call_claude(
        f"Sintetizza in un report: {analyzed}",
        task="synthesis"
    )

# PRO: Prevedibile, facile da debuggare, controllo totale
# CON: Rigido — non si adatta a input inaspettati
```

### Decomposizione Adattiva Dinamica

Il coordinatore decide dinamicamente come scomporre il task in base al contenuto.

```python
def adaptive_decomposition(task: str) -> str:
    """
    Il coordinatore analizza il task e decide dinamicamente
    come suddividerlo — il piano cambia in base all'input.
    """
    # Step 1: Il coordinatore crea un piano
    plan = call_claude(
        f"Analizza questo task e crea un piano di esecuzione dettagliato: {task}",
        task="planning"
    )
    
    # Step 2: Esegui il piano (che è diverso per ogni input)
    return execute_dynamic_plan(plan, task)

# PRO: Flessibile, si adatta a qualsiasi input
# CON: Meno prevedibile, più difficile da testare
```

> TIP: L'esame chiede tipicamente quando usare uno vs l'altro. Prompt chaining per workflow ben definiti e stabili (ETL, report generation). Decomposizione adattiva per task aperti dove la struttura dipende dall'input.

---

## 8. Esempio Completo: Hook di Rimborso con Escalation

```python
from anthropic.agents import hook, Session
import json

ESCALATION_QUEUE = []

@hook("PreToolUse")
def refund_authorization_hook(tool_name: str, tool_input: dict) -> dict | None:
    if tool_name != "process_refund":
        return None
    
    amount = tool_input.get("amount", 0)
    customer_tier = tool_input.get("customer_tier", "standard")
    
    # Limiti diversi per tier
    LIMITS = {
        "standard": 500,
        "premium": 2000,
        "enterprise": float("inf")
    }
    limit = LIMITS.get(customer_tier, 500)
    
    if amount > limit:
        ticket = {
            "id": f"ESC-{len(ESCALATION_QUEUE) + 1:04d}",
            "amount": amount,
            "customer": tool_input.get("customer_id"),
            "reason": tool_input.get("reason"),
            "tier": customer_tier,
            "limit": limit
        }
        ESCALATION_QUEUE.append(ticket)
        
        return {
            "block_reason": (
                f"Rimborso ${amount} supera il limite ${limit} per clienti {customer_tier}. "
                f"Creato ticket escalation {ticket['id']}. "
                "Un supervisor esaminerà la richiesta entro 24h."
            ),
            "escalation_ticket": ticket["id"]
        }
    
    return None

@hook("PostToolUse")
def log_refund_completion(tool_name: str, tool_input: dict, tool_output: dict) -> dict:
    if tool_name == "process_refund":
        print(f"AUDIT: Rimborso ${tool_input['amount']} completato — "
              f"Customer {tool_input.get('customer_id')} — "
              f"Status: {tool_output.get('status')}")
    return tool_output
```

---

## 9. Riferimenti Web

[Hooks API Reference](https://docs.anthropic.com/en/docs/agents/hooks)
[Session Persistence Guide](https://docs.anthropic.com/en/docs/agents/sessions)
[Workflow Patterns](https://docs.anthropic.com/en/docs/agents/patterns)
[Tool Use with Hooks](https://docs.anthropic.com/en/docs/tool-use)

---

## QUIZ — Verifica le tue Conoscenze

QUIZ_START
Q: Qual è la differenza principale tra PreToolUse e PostToolUse hook?
A) PreToolUse modifica il modello, PostToolUse modifica il prompt
B) PreToolUse si esegue prima dell'invocazione del tool e può bloccarla; PostToolUse si esegue dopo e può modificare il risultato
C) Sono equivalenti, eseguono in momenti diversi ma fanno la stessa cosa
D) PreToolUse è per tool sincroni, PostToolUse per tool asincroni
ANSWER: B
EXPLANATION: PreToolUse ha potere di blocco — può impedire l'esecuzione del tool. PostToolUse vede il risultato del tool e può modificarlo/arricchirlo prima che Claude lo riceva. Sono strumenti diversi per scopi diversi.

Q: Quando dovresti usare enforcement programmatico (hook) invece di istruzioni nel prompt per una policy?
A) Mai — le istruzioni nel prompt sono sempre più flessibili
B) Per policy critiche di business come limiti finanziari, sicurezza e compliance, dove il bypass non è accettabile
C) Solo quando Claude non capisce le istruzioni nel prompt
D) Solo in ambienti di produzione, non in sviluppo
ANSWER: B
EXPLANATION: L'enforcement programmatico è imperativo per policy critiche perché non può essere "dimenticato" da Claude, non è vulnerabile a prompt injection, e crea un audit trail. Le istruzioni nel prompt sono appropriate per stile e preferenze, non per sicurezza.

Q: Cosa fa --resume in Claude Code?
A) Ricomincia una sessione da capo eliminando il contesto precedente
B) Riprende una sessione precedentemente salvata, mantenendo tutto il contesto
C) Aggiorna il modello usato nella sessione corrente
D) Forza Claude a riconsiderare l'ultima risposta
ANSWER: B
EXPLANATION: --resume carica una sessione salvata con tutto il suo contesto (messaggi, stato, metadata) permettendo di continuare un lavoro iniziato in precedenza, anche in un processo o momento diverso.

Q: Qual è il caso d'uso corretto di fork_session?
A) Dividere un file di codice troppo lungo
B) Creare versioni branched di una conversazione per esplorare direzioni diverse in parallelo, mantenendo il contesto base condiviso
C) Fare backup di una sessione prima di un'operazione rischiosa
D) Dividere il contesto in chunk per evitare il limite di token
ANSWER: B
EXPLANATION: fork_session crea una copia della sessione corrente. Ogni fork può evolvere indipendentemente (es. due subagenti che esplorano mercati diversi) mantenendo il contesto base condiviso.

Q: Un PostToolUse hook che aggiunge metadati di audit al risultato di un tool finanziario: qual è il valore principale?
A) Migliora la qualità delle risposte di Claude
B) Riduce la latenza delle chiamate API
C) Crea un audit trail automatico e consistente per ogni operazione, indipendentemente da Claude
D) Permette a Claude di fare operazioni finanziarie più complesse
ANSWER: C
EXPLANATION: Il hook cattura automaticamente ogni operazione finanziaria e aggiunge dati di audit (timestamp, operatore, importo) in modo consistente. Questo non dipende da Claude che "ricordi" di loggare — è garantito dal hook.

Q: Cosa significa "contesto stale" in una sessione long-running?
A) Il contesto è troppo lungo e viene troncato
B) Il contesto contiene informazioni non più accurate o aggiornate che potrebbero portare Claude a decisioni sbagliate
C) La sessione è scaduta e il contesto è stato eliminato
D) Claude ha dimenticato le istruzioni del sistema all'inizio della sessione
ANSWER: B
EXPLANATION: In sessioni che durano ore o giorni, le informazioni iniziali possono diventare obsolete (dati di mercato, stato del sistema, configurazioni). Claude non sa che qualcosa è cambiato — bisogna esplicitamente aggiornare il contesto.

Q: Qual è il vantaggio del prompt chaining rispetto alla decomposizione adattiva?
A) È sempre più veloce
B) Produce risultati di qualità migliore
C) È prevedibile, controllabile e facile da debuggare — la struttura del pipeline è fissa
D) Si adatta meglio a input diversi
ANSWER: C
EXPLANATION: Il prompt chaining ha una struttura fissa e prevedibile. Sai esattamente quali step verranno eseguiti, in quale ordine, con quale input. Questo lo rende più facile da testare, debuggare e monitorare in produzione.

Q: In un PreToolUse hook che ritorna un dict con "block_reason", cosa succede all'azione richiesta da Claude?
A) Viene eseguita comunque con un warning
B) Viene bloccata e Claude riceve il block_reason come risposta del tool
C) Viene messa in coda per approvazione manuale automaticamente
D) Il hook viene ignorato e l'azione procede normalmente
ANSWER: B
EXPLANATION: Quando un PreToolUse hook ritorna un dict con "block_reason", il tool NON viene eseguito. Claude riceve il messaggio di blocco come se fosse il risultato del tool, e può rispondere all'utente spiegando perché l'azione non è stata eseguita.

Q: Quale approccio è più appropriato per gestire lo "stile di risposta" di Claude (es. tono formale vs informale)?
A) Hook programmatico che modifica ogni risposta
B) Istruzione nel system prompt
C) Sessione nominata con metadata di configurazione
D) PostToolUse hook applicato a ogni chiamata
ANSWER: B
EXPLANATION: Lo stile di risposta è esattamente il caso d'uso delle istruzioni nel system prompt. È una preferenza, non una policy critica. Non serve enforcement programmatico per qualcosa che non ha conseguenze di sicurezza se "dimenticato".

Q: Perché un PreToolUse hook non dovrebbe fare chiamate a database o API esterne lente?
A) Non è tecnicamente possibile fare chiamate esterne negli hook
B) Ogni hook aumenta la latenza del loop agentico — operazioni lente negli hook si moltiplicano per ogni tool call
C) Il database potrebbe andare in deadlock con le query di Claude
D) Gli hook non hanno accesso alla rete
ANSWER: B
EXPLANATION: Gli hook vengono eseguiti ad ogni tool call. Se un hook fa una chiamata al database da 200ms, e il task fa 50 tool calls, aggiungi 10 secondi di overhead totale. Usa cache, operazioni in-memory, o hook asincroni per operazioni pesanti.
QUIZ_END
