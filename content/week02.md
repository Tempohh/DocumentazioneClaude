# Settimana 2 — Multi-Agent Orchestration

## Obiettivi della Settimana

Capire come progettare sistemi con più agenti che collaborano, il pattern hub-and-spoke, come un coordinatore orchestra subagenti, come isolare il contesto tra agenti, e come eseguire task in parallelo con fork_session.

[Multi-Agent Systems Docs](https://docs.anthropic.com/en/docs/agents/multi-agent)
[Claude Agent SDK](https://github.com/anthropics/anthropic-sdk-python)

---

## 1. Perché Multi-Agent?

Un singolo agente ha limiti pratici: finestra di contesto limitata, difficoltà a mantenere focus su task molto lunghi, impossibilità di parallelizzare. I sistemi multi-agent risolvono questi problemi dividendo il lavoro.

Pensa a come funziona un'agenzia: c'è un project manager (coordinatore) che divide il lavoro tra specialisti (subagenti). Ogni specialista ha solo il contesto necessario per il suo task — non ha bisogno di sapere tutto.

```
Coordinatore (Orchestrator)
    ├── SubAgent A: ricerca web
    ├── SubAgent B: analisi dati  
    ├── SubAgent C: scrittura report
    └── SubAgent D: revisione finale
```

---

## 2. Architettura Hub-and-Spoke

Il pattern più comune nei sistemi multi-agent è **hub-and-spoke**: un agente centrale (hub/coordinatore) che gestisce N agenti periferici (spoke/subagenti).

Il coordinatore:
- Riceve il task originale dall'utente
- Lo decompone in sotto-task
- Assegna ogni sotto-task a un subagente specializzato
- Raccoglie i risultati
- Sintetizza la risposta finale

```python
import anthropic

client = anthropic.Anthropic()

# Tool per lo spawning di subagenti
ORCHESTRATOR_TOOLS = [
    {
        "name": "delegate_task",
        "description": "Delega un sotto-task a un agente specializzato. Usa questo per task che richiedono specializzazione o parallelizzazione.",
        "input_schema": {
            "type": "object",
            "properties": {
                "agent_type": {
                    "type": "string",
                    "enum": ["researcher", "analyst", "writer"],
                    "description": "Tipo di agente specializzato"
                },
                "task": {
                    "type": "string",
                    "description": "Descrizione precisa del task da delegare"
                },
                "context": {
                    "type": "string",
                    "description": "Contesto minimo necessario per eseguire il task"
                }
            },
            "required": ["agent_type", "task", "context"]
        }
    }
]

def run_orchestrator(user_task: str) -> str:
    """Loop del coordinatore."""
    messages = [{"role": "user", "content": user_task}]
    
    while True:
        response = client.messages.create(
            model="claude-opus-4-7",
            max_tokens=4096,
            system=ORCHESTRATOR_SYSTEM,
            tools=ORCHESTRATOR_TOOLS,
            messages=messages
        )
        
        if response.stop_reason == "end_turn":
            return response.content[0].text
        
        if response.stop_reason == "tool_use":
            messages.append({"role": "assistant", "content": response.content})
            results = []
            for block in response.content:
                if block.type == "tool_use" and block.name == "delegate_task":
                    result = run_subagent(
                        block.input["agent_type"],
                        block.input["task"],
                        block.input["context"]
                    )
                    results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": result
                    })
            messages.append({"role": "user", "content": results})
```

---

## 3. Isolamento del Contesto nei Subagenti

Questo è uno dei concetti più importanti e più testati all'esame. I subagenti devono ricevere **solo il contesto necessario** per il loro task — non l'intera conversazione del coordinatore.

Perché? Tre motivi concreti:
- **Performance**: meno token = meno latenza e costi
- **Focus**: un agente con meno contesto fa meno errori per distrazione
- **Sicurezza**: un subagente non dovrebbe vedere dati riservati di altri subagenti

```python
def run_subagent(agent_type: str, task: str, context: str) -> str:
    """
    Subagente con contesto ISOLATO — non vede la conversazione del coordinatore.
    Riceve solo task e context passati esplicitamente.
    """
    
    AGENT_SYSTEMS = {
        "researcher": "Sei un ricercatore esperto. Il tuo unico scopo è trovare informazioni accurate sul topic assegnato.",
        "analyst": "Sei un analista dati. Analizza i dati forniti e produci insights actionable.",
        "writer": "Sei un copywriter professionale. Scrivi contenuti chiari e coinvolgenti basandoti sul materiale fornito."
    }
    
    # Il subagente riceve SOLO il suo task + il context passato
    # NON vede messaggi precedenti del coordinatore
    messages = [{
        "role": "user",
        "content": f"TASK: {task}\n\nCONTEXT: {context}"
    }]
    
    response = client.messages.create(
        model="claude-sonnet-4-6",  # modello più leggero per subagenti
        max_tokens=2048,
        system=AGENT_SYSTEMS[agent_type],
        messages=messages
    )
    
    return response.content[0].text
```

> WARN: Un errore comune è passare l'intera conversazione del coordinatore al subagente. Questo gonfia il contesto, aumenta i costi e introduce rumore. Il subagente deve ricevere solo ciò che serve per il SUO task.

---

## 4. Task Tool e allowedTools

Nel Claude Agent SDK, il **Task tool** è il meccanismo nativo per spawnare subagenti. La configurazione `allowedTools` è fondamentale: per usare il Task tool, `allowedTools` DEVE includere `"Task"`.

```python
# Configurazione corretta per un agente che può spawnare subagenti
agent_config = {
    "model": "claude-opus-4-7",
    "tools": [...],  # altri tool
    "allowed_tools": ["Task", "web_search", "code_execution"]  # Task DEVE esserci
}

# Senza "Task" in allowedTools, il coordinatore non può delegare
# Questo è un errore frequente di configurazione
```

```python
# Esempio di chiamata Task tool dall'SDK
from anthropic.agents import run_agent

result = run_agent(
    task="Analizza le tendenze di mercato AI nel 2025",
    model="claude-opus-4-7",
    allowed_tools=["Task", "web_search"],
    sub_agents=[
        {"role": "researcher", "focus": "raccolta dati"},
        {"role": "analyst", "focus": "analisi trend"}
    ]
)
```

---

## 5. Esecuzione Parallela con fork_session

`fork_session` permette di eseguire subagenti in parallelo invece che sequenzialmente. È la differenza tra aspettare 3 minuti e aspettarne 1 (se i task sono indipendenti).

```python
import asyncio
import anthropic

client = anthropic.Anthropic()

async def run_subagent_async(task: str, context: str) -> str:
    """Versione asincrona del subagente per esecuzione parallela."""
    # In produzione useresti il vero async client
    # Qui simuliamo con asyncio.to_thread
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(
        None,
        lambda: run_subagent("researcher", task, context)
    )

async def parallel_orchestrator(tasks: list[dict]) -> list[str]:
    """
    Esegue N subagenti in parallelo.
    Tutti partono contemporaneamente, aspetti il più lento.
    """
    coroutines = [
        run_subagent_async(t["task"], t["context"])
        for t in tasks
    ]
    
    # asyncio.gather esegue tutto in parallelo
    results = await asyncio.gather(*coroutines)
    return list(results)

# Uso:
tasks = [
    {"task": "Ricerca concorrenti", "context": "mercato CRM B2B"},
    {"task": "Analisi prezzi", "context": "SaaS subscription 2025"},
    {"task": "Trend tecnologici", "context": "AI integration nei CRM"},
]

results = asyncio.run(parallel_orchestrator(tasks))
```

> TIP: fork_session è utile quando i task sono **indipendenti**. Se il Task B dipende dall'output del Task A, devi eseguirli sequenzialmente. Capire questa distinzione è fondamentale all'esame.

---

## 6. Task Decomposition — Farlo Bene

La decomposizione del task è un'arte. Una decomposizione sbagliata causa:
- Subagenti con contesti sovrapposti e ridondanti
- Task troppo granulari che generano overhead di coordinazione
- Task troppo grandi che perdono il vantaggio della specializzazione

### Criteri per una buona decomposizione:

- Ogni sotto-task deve avere un **output definito e verificabile**
- I sotto-task devono essere **il più indipendenti possibile**
- Il contesto passato a ogni subagente deve essere **minimale ma sufficiente**

```python
# SBAGLIATO: decomposizione con copertura insufficiente
bad_decomposition = [
    {"task": "cerca informazioni generali", "context": "..."},
    # Manca: analisi, sintesi, verifica — il coordinatore riceve dati grezzi
    # e deve fare tutto il lavoro di analisi da solo
]

# GIUSTO: decomposizione completa con copertura di tutto il pipeline
good_decomposition = [
    {
        "task": "Trova dati di mercato per il settore fintech in Italia 2024-2025",
        "context": "Focus su: dimensione mercato, tassi di crescita, player principali",
        "output_format": "JSON con campi: market_size, growth_rate, top_players"
    },
    {
        "task": "Analizza i trend tecnologici emergenti nel fintech",
        "context": "Tecnologie da considerare: AI, blockchain, open banking, embedded finance",
        "output_format": "Lista ordinata per impatto atteso, con evidence"
    },
    {
        "task": "Sintetizza i rischi regolatori per il fintech in Europa",
        "context": "Regolamenti rilevanti: PSD2, DORA, MiCA, AI Act",
        "output_format": "Tabella rischi con severity e timeline"
    }
]
```

---

## 7. Gestione degli Errori nei Sistemi Multi-Agent

Gli errori in un sistema multi-agent si propagano. Un subagente che fallisce può bloccare l'intero pipeline se non gestisci correttamente.

```python
def run_subagent_safe(agent_type: str, task: str, context: str) -> dict:
    """Subagente con gestione errori robusta."""
    try:
        result = run_subagent(agent_type, task, context)
        return {"status": "success", "result": result}
    except anthropic.APIStatusError as e:
        return {
            "status": "error",
            "error_type": "api_error",
            "message": str(e),
            "retryable": e.status_code >= 500  # 5xx sono retry-able
        }
    except Exception as e:
        return {
            "status": "error",
            "error_type": "unexpected",
            "message": str(e),
            "retryable": False
        }

# Il coordinatore gestisce i fallimenti
for result in subagent_results:
    if result["status"] == "error":
        if result["retryable"]:
            # Riprova o usa un risultato alternativo
            pass
        else:
            # Escalation all'utente o degradazione graceful
            pass
```

---

## 8. Riferimenti Web

[Multi-Agent Patterns — Anthropic Blog](https://www.anthropic.com/research/building-effective-agents)
[Agentic AI Best Practices](https://docs.anthropic.com/en/docs/agents/overview)
[Claude API Python SDK](https://github.com/anthropics/anthropic-sdk-python)
[Parallel Tool Use](https://docs.anthropic.com/en/docs/tool-use#parallel-tool-use)

---

## QUIZ — Verifica le tue Conoscenze

QUIZ_START
Q: Nell'architettura hub-and-spoke, chi gestisce la decomposizione del task e la sintesi dei risultati?
A) Ogni subagente autonomamente
B) L'utente finale
C) Il coordinatore (hub), che orchestra i subagenti (spoke)
D) Un sistema di routing automatico separato
ANSWER: C
EXPLANATION: Nel pattern hub-and-spoke, il coordinatore è responsabile di ricevere il task, scomporlo in sotto-task, delegarli ai subagenti appropriati, raccogliere i risultati e sintetizzare la risposta finale.

Q: Perché è importante isolare il contesto di ogni subagente?
A) Per ridurre il numero di chiamate API
B) Per performance (meno token), focus (meno distrazione) e sicurezza (dati isolati)
C) Perché l'API non supporta contesti lunghi nei subagenti
D) Per permettere ai subagenti di comunicare tra loro direttamente
ANSWER: B
EXPLANATION: L'isolamento del contesto serve tre scopi: riduce la latenza e i costi (meno token), migliora la qualità (l'agente è più focalizzato), e protegge dati sensibili (un subagente non vede i dati elaborati da altri subagenti).

Q: Per usare il Task tool nel Claude Agent SDK, cosa deve essere configurato in allowedTools?
A) Niente di speciale, Task è sempre disponibile
B) "task_use" deve essere nella lista
C) "Task" deve essere esplicitamente incluso in allowedTools
D) allowedTools deve essere vuoto per abilitare tutti i tool
ANSWER: C
EXPLANATION: Il Task tool richiede autorizzazione esplicita. Se "Task" non è in allowedTools, il coordinatore non potrà spawnare subagenti. Questo è un errore di configurazione frequente.

Q: Quando è appropriato eseguire i subagenti in parallelo con fork_session?
A) Sempre, per massimizzare la performance
B) Solo quando i task hanno dipendenze tra loro
C) Quando i task sono indipendenti l'uno dall'altro
D) Solo con modelli Haiku, che sono più leggeri
ANSWER: C
EXPLANATION: L'esecuzione parallela ha senso solo per task indipendenti. Se il Task B richiede l'output del Task A, devono eseguire sequenzialmente. Eseguire in parallelo task con dipendenze causa errori o risultati incoerenti.

Q: Qual è il problema principale di una decomposizione con "copertura insufficiente"?
A) I subagenti usano troppi token
B) Il coordinatore riceve dati grezzi e deve fare autonomamente l'analisi che avrebbe dovuto delegare, perdendo il vantaggio della specializzazione
C) I subagenti non riescono a comunicare tra loro
D) Il sistema diventa troppo lento
ANSWER: B
EXPLANATION: Se la decomposizione non copre tutti i passaggi del pipeline (raccolta, analisi, sintesi, verifica), il coordinatore si ritrova a fare lavoro che avrebbe dovuto delegare. Questo vanifica il vantaggio del multi-agent.

Q: In un sistema multi-agent, cosa dovrebbe fare il coordinatore quando un subagente restituisce un errore retry-able?
A) Terminare immediatamente il task
B) Ignorare il risultato e procedere senza
C) Ritentare il subagente o usare un risultato alternativo/degradato
D) Passare l'errore direttamente all'utente
ANSWER: C
EXPLANATION: Gli errori retry-able (tipicamente 5xx server errors) sono transitori. La risposta corretta è ritentare il subagente con backoff, eventualmente usando un risultato alternativo se i retry falliscono, prima di scalare all'utente.

Q: Qual è la differenza principale tra eseguire task sequenzialmente vs in parallelo in un sistema multi-agent?
A) Il costo — la parallela costa di più
B) La latenza totale: in parallelo aspetti il task più lento, in sequenza aspetti la somma di tutti i task
C) La qualità dei risultati — la sequenziale è sempre più accurata
D) Non c'è differenza pratica
ANSWER: B
EXPLANATION: Con N task da 1 minuto ciascuno: sequenziale = N minuti, parallelo = ~1 minuto (il tempo del più lento). Per task indipendenti, la parallelizzazione riduce drasticamente la latenza totale.

Q: Quale modello è tipicamente appropriato per i subagenti in un sistema multi-agent?
A) Sempre claude-opus-4-7 per la massima qualità
B) Un modello più leggero come claude-sonnet o claude-haiku, per ridurre costi e latenza
C) claude-haiku-4-5 obbligatoriamente
D) Lo stesso modello del coordinatore sempre
ANSWER: B
EXPLANATION: Il coordinatore (task di orchestrazione complesso) beneficia di un modello potente come Opus. I subagenti con task più semplici e focalizzati possono usare Sonnet o Haiku, riducendo significativamente costi e latenza.

Q: In quale scenario il pattern multi-agent è MENO utile rispetto a un singolo agente?
A) Task molto lunghi che superano la finestra di contesto
B) Task che richiedono parallelizzazione
C) Task semplici e brevi dove l'overhead di coordinazione supera il beneficio
D) Task che richiedono specializzazione
ANSWER: C
EXPLANATION: I sistemi multi-agent introducono overhead: latenza di coordinazione, complessità di gestione degli errori, costi aggiuntivi. Per task semplici e brevi, questo overhead supera il beneficio. Un singolo agente è più efficiente.

Q: Cos'è il pattern "fork_session" nei sistemi multi-agent?
A) Una tecnica per dividere un messaggio lungo in parti
B) Un meccanismo per creare sessioni isolate per subagenti che eseguono in parallelo
C) Un modo per fare il backup del contesto corrente
D) Una strategia di retry per chiamate API fallite
ANSWER: B
EXPLANATION: fork_session crea una sessione separata e isolata per ogni subagente, permettendo l'esecuzione parallela senza interferenze tra i contesti. Ogni fork ha il suo stack di messaggi indipendente.
QUIZ_END
