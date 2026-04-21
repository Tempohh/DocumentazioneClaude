# Settimana 1 — Agentic Loops & Core API

## Obiettivi della Settimana

Capire come funziona il loop agentico di Claude, il ciclo di vita di una chiamata API con tool use, e costruire un agente minimale che gestisce correttamente il flusso stop_reason → tool_use → end_turn. Senza questa base, tutto il resto del corso si costruisce su fondamenta traballanti.

[Documentazione ufficiale Agentic Loop](https://docs.anthropic.com/en/docs/agents)
[Agent SDK GitHub](https://github.com/anthropics/anthropic-sdk-python)

---

## 1. Cos'è un Agentic Loop?

Un **loop agentico** è il pattern fondamentale con cui Claude esegue task complessi: non risponde in un singolo turno, ma continua a chiamare strumenti (tool) e processare risultati finché il task non è completato o raggiunge un limite.

Immagina di chiedere a Claude di "fare una ricerca sul web e riassumere i risultati": Claude non risponde subito con un testo. Prima chiama un tool di ricerca, ottiene i risultati, li elabora, magari chiama un altro tool per approfondire, e solo alla fine produce la risposta finale.

```python
# Struttura base di un agentic loop
import anthropic

client = anthropic.Anthropic()

def agentic_loop(system: str, user_message: str, tools: list) -> str:
    messages = [{"role": "user", "content": user_message}]
    
    while True:
        response = client.messages.create(
            model="claude-opus-4-7",
            max_tokens=4096,
            system=system,
            tools=tools,
            messages=messages
        )
        
        # PUNTO CRITICO: controlla perché Claude si è fermato
        if response.stop_reason == "end_turn":
            # Claude ha finito — restituisci il testo finale
            return response.content[0].text
        
        elif response.stop_reason == "tool_use":
            # Claude vuole usare uno strumento — eseguilo e continua il loop
            messages.append({"role": "assistant", "content": response.content})
            tool_results = execute_tools(response.content)
            messages.append({"role": "user", "content": tool_results})
        
        else:
            # max_tokens, stop_sequence, ecc. — gestisci l'edge case
            raise RuntimeError(f"Stop reason inatteso: {response.stop_reason}")
```

> NOTE: Il loop si ferma quando Claude dice "ho finito" (end_turn), NON quando tu decidi che è finito. Questo è l'errore più comune: terminare il loop al primo tool call.

---

## 2. Il Campo stop_reason — Capirlo davvero

`stop_reason` è il segnale più importante che Claude ti manda. Ecco i valori possibili e cosa significano concretamente:

| stop_reason | Significato | Azione corretta |
|-------------|-------------|-----------------|
| `end_turn` | Claude ha terminato, la risposta è completa | Restituisci il testo al client |
| `tool_use` | Claude vuole eseguire uno o più tool | Esegui i tool, aggiungi i risultati, continua il loop |
| `max_tokens` | Ha raggiunto il limite di token | Gestisci il troncamento o aumenta max_tokens |
| `stop_sequence` | Ha incontrato una stop sequence configurata | Gestisci come end_turn o logica custom |

```python
# Esempio di gestione robusta di stop_reason
def handle_response(response):
    match response.stop_reason:
        case "end_turn":
            # Cerca il blocco di testo nella risposta
            for block in response.content:
                if block.type == "text":
                    return {"status": "done", "text": block.text}
        
        case "tool_use":
            # Estrai tutti i tool call dalla risposta
            tool_calls = [b for b in response.content if b.type == "tool_use"]
            return {"status": "needs_tools", "calls": tool_calls}
        
        case "max_tokens":
            # Troncamento: il contesto è troppo lungo
            return {"status": "truncated", "partial": response.content}
        
        case _:
            raise ValueError(f"stop_reason non gestito: {response.stop_reason}")
```

---

## 3. Struttura del Blocco tool_use

Quando `stop_reason == "tool_use"`, `response.content` è una lista che può contenere sia blocchi di testo (il "pensiero" di Claude prima di usare un tool) che blocchi `tool_use`. Non ignorare mai i blocchi di testo — fanno parte del contesto.

```python
# Esempio di response.content con tool_use
response.content = [
    TextBlock(type="text", text="Devo cercare informazioni sul prodotto X."),
    ToolUseBlock(
        type="tool_use",
        id="tool_abc123",        # ID univoco per questa chiamata
        name="web_search",       # nome del tool da eseguire
        input={"query": "prodotto X prezzo 2025"}  # args del tool
    )
]

# Esecuzione corretta: mantieni TUTTO il content nel context
messages.append({
    "role": "assistant",
    "content": response.content  # NON solo il testo, TUTTO il content!
})

# Aggiungi il risultato del tool
messages.append({
    "role": "user",
    "content": [
        {
            "type": "tool_result",
            "tool_use_id": "tool_abc123",  # DEVE matchare l'ID del tool_use
            "content": "Prodotto X costa 49.99€ su Amazon"
        }
    ]
})
```

> WARN: Se dimentichi di includere il blocco TextBlock prima del tool_use nel messaggio dell'assistente, l'API ti restituirà un errore. Claude tiene il contesto del "ragionamento" — non puoi buttarlo via.

---

## 4. Costruire un Agente Minimale Funzionante

Messo insieme tutto, un agente minimale completo che funziona davvero:

```python
import anthropic
import json

client = anthropic.Anthropic()

# Definizione strumenti
TOOLS = [
    {
        "name": "get_weather",
        "description": "Restituisce le condizioni meteo per una città",
        "input_schema": {
            "type": "object",
            "properties": {
                "city": {"type": "string", "description": "Nome della città"}
            },
            "required": ["city"]
        }
    }
]

def execute_tool(tool_name: str, tool_input: dict) -> str:
    """Esegue il tool reale e restituisce il risultato come stringa."""
    if tool_name == "get_weather":
        city = tool_input["city"]
        # In produzione: chiama un'API meteo reale
        return json.dumps({"city": city, "temp": 22, "condition": "soleggiato"})
    raise ValueError(f"Tool sconosciuto: {tool_name}")

def run_agent(user_request: str) -> str:
    messages = [{"role": "user", "content": user_request}]
    max_iterations = 10  # guardrail di sicurezza
    
    for iteration in range(max_iterations):
        print(f"[Iterazione {iteration + 1}]")
        
        response = client.messages.create(
            model="claude-opus-4-7",
            max_tokens=2048,
            tools=TOOLS,
            messages=messages
        )
        
        print(f"  stop_reason: {response.stop_reason}")
        
        if response.stop_reason == "end_turn":
            # Estrai testo finale
            return next(b.text for b in response.content if b.type == "text")
        
        if response.stop_reason == "tool_use":
            # Aggiungi risposta assistente (con reasoning + tool_use blocks)
            messages.append({"role": "assistant", "content": response.content})
            
            # Esegui tutti i tool richiesti
            tool_results = []
            for block in response.content:
                if block.type == "tool_use":
                    print(f"  Eseguendo: {block.name}({block.input})")
                    result = execute_tool(block.name, block.input)
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": result
                    })
            
            # Aggiungi risultati al contesto
            messages.append({"role": "user", "content": tool_results})
    
    raise RuntimeError(f"Agente bloccato dopo {max_iterations} iterazioni")

# Test
if __name__ == "__main__":
    result = run_agent("Com'è il tempo a Milano oggi?")
    print(f"\nRisposta finale: {result}")
```

---

## 5. Anti-Pattern — Cosa NON Fare

Questi sono i distractori più comuni all'esame. Impara a riconoscerli.

### Anti-pattern 1: Parsing del linguaggio naturale invece di tool_use

```python
# SBAGLIATO — fragile, rompe con variazioni di testo
response_text = response.content[0].text
if "cerca su google" in response_text.lower():
    do_search()

# GIUSTO — usa tool_use per azioni strutturate
if response.stop_reason == "tool_use":
    for block in response.content:
        if block.type == "tool_use" and block.name == "web_search":
            do_search(block.input)
```

### Anti-pattern 2: Limite iterativo arbitrario troppo basso

```python
# SBAGLIATO — task complessi richiedono molte iterazioni
for i in range(3):  # perché 3? Arbitrario e rischioso
    ...

# GIUSTO — limite alto + condizione di uscita basata su stato
MAX_ITER = 50
for iteration in range(MAX_ITER):
    if task_is_complete(state):
        break
    ...
```

### Anti-pattern 3: Non includere tutto il content dell'assistente

```python
# SBAGLIATO — perdi il reasoning di Claude
messages.append({
    "role": "assistant",
    "content": [b for b in response.content if b.type == "tool_use"]  # ERRORE
})

# GIUSTO — includi TUTTO il content
messages.append({"role": "assistant", "content": response.content})
```

### Anti-pattern 4: ID tool_use non corrispondente

```python
# SBAGLIATO — ID hardcodato o inventato
tool_results.append({
    "type": "tool_result",
    "tool_use_id": "hardcoded_id",  # CRASH: non corrisponde
    "content": result
})

# GIUSTO — usa sempre block.id dal blocco tool_use originale
tool_results.append({
    "type": "tool_result",
    "tool_use_id": block.id,  # prendi dall'originale!
    "content": result
})
```

---

## 6. Tool Use Parallelo

Claude può richiedere più tool in parallelo nella stessa risposta. Devi gestirli tutti.

```python
# response.content può avere MULTIPLI ToolUseBlock
# Esempio: Claude cerca contemporaneamente meteo + news
for block in response.content:
    if block.type == "tool_use":
        # Esegui in parallelo con threading/asyncio per performance
        result = execute_tool(block.name, block.input)
        tool_results.append({
            "type": "tool_result",
            "tool_use_id": block.id,
            "content": result
        })
# Aggiungi TUTTI i risultati in un unico messaggio user
messages.append({"role": "user", "content": tool_results})
```

> TIP: Con asyncio puoi eseguire i tool in parallelo e dimezzare la latenza. L'esame spesso chiede quale approccio è più efficiente per task con tool calls indipendenti.

---

## 7. Riferimenti Web

[Messages API Reference](https://docs.anthropic.com/en/api/messages)
[Tool Use Guide completa](https://docs.anthropic.com/en/docs/tool-use)
[Agent SDK Python — esempi](https://github.com/anthropics/anthropic-sdk-python/tree/main/examples)
[Claude Models Overview](https://docs.anthropic.com/en/docs/models-overview)

---

## QUIZ — Verifica le tue Conoscenze

QUIZ_START
Q: Quando stop_reason è "tool_use", qual è l'azione corretta?
A) Terminare il loop e restituire il testo parziale
B) Eseguire i tool richiesti, aggiungere i risultati al contesto e continuare il loop
C) Ignorare il tool_use e richiamare l'API con gli stessi messaggi
D) Aumentare max_tokens e ripetere la chiamata
ANSWER: B
EXPLANATION: stop_reason == "tool_use" significa che Claude ha bisogno dei risultati dei tool per continuare. Devi eseguire i tool, aggiungere i risultati come tool_result nel contesto, e richiamare l'API per far continuare Claude.

Q: Perché è sbagliato fare il parsing del testo di Claude per capire quale tool eseguire?
A) Perché il testo è cifrato
B) Perché è troppo lento
C) Perché il testo varia con il phrasing e non è strutturato — usa invece lo stop_reason tool_use con i blocchi tool_use
D) Perché Claude non genera testo quando usa tool
ANSWER: C
EXPLANATION: Il linguaggio naturale di Claude può variare ("cerco su google", "utilizzerò il motore di ricerca", ecc.). I blocchi tool_use sono strutturati e affidabili — è esattamente per questo che esistono.

Q: Quale campo DEVE corrispondere tra il blocco tool_use e il tool_result?
A) Il campo "name"
B) Il campo "type"
C) Il campo "id" del tool_use deve matchare "tool_use_id" del tool_result
D) Non c'è corrispondenza necessaria
ANSWER: C
EXPLANATION: L'API valida che tool_use_id nel tool_result corrisponda all'id del blocco tool_use originale. Se non corrispondono, ottieni un errore di validazione.

Q: Cosa succede se non includi i blocchi TextBlock dell'assistente (solo tool_use blocks) nel messaggio assistant?
A) Funziona lo stesso, i TextBlock sono opzionali
B) Claude risponde con testo vuoto
C) L'API restituisce un errore — il content dell'assistente deve essere completo
D) Il loop continua ma Claude perde il contesto
ANSWER: C
EXPLANATION: L'API richiede che il content del messaggio assistant sia completo e coerente con la risposta originale. I TextBlock prima di un tool_use fanno parte del ragionamento di Claude e devono essere inclusi.

Q: Qual è il rischio di un limite iterativo troppo basso (es. max_iterations=3)?
A) Nessun rischio, è una best practice
B) Il task viene completato più velocemente
C) Task legittimamente complessi vengono interrotti prima del completamento
D) Claude usa più token del necessario
ANSWER: C
EXPLANATION: Alcuni task richiedono molte iterazioni per essere completati correttamente (ricerca approfondita, debug iterativo, ecc.). Un limite arbitrariamente basso causa fallimenti su task validi. Il limite deve essere un guardrail di sicurezza, non una regola operativa.

Q: Claude può richiedere più tool_use nella stessa risposta?
A) No, una risposta contiene al massimo un tool_use
B) Sì, e devi gestire tutti i tool e restituire tutti i risultati prima di continuare
C) Sì, ma puoi scegliere quale eseguire
D) Sì, ma devi eseguirli sequenzialmente uno per uno con chiamate API separate
ANSWER: B
EXPLANATION: Claude può richiedere tool multipli in parallelo nella stessa risposta (parallel tool use). Devi eseguirli tutti, raccogliere tutti i tool_result, e aggiungerli in un singolo messaggio user prima di continuare il loop.

Q: Quale stop_reason indica che Claude ha finito e la risposta è pronta?
A) "tool_use"
B) "max_tokens"
C) "end_turn"
D) "complete"
ANSWER: C
EXPLANATION: "end_turn" è il segnale che Claude ha terminato la sua risposta. "max_tokens" indica invece che è stato raggiunto il limite di token prima del completamento naturale.

Q: In un agentic loop, quando aggiungi il messaggio dell'assistente prima dei tool results, cosa devi includere?
A) Solo il testo, non i blocchi tool_use
B) Solo i blocchi tool_use, non il testo
C) L'intero response.content così com'è
D) Un riassunto dei tool che verranno eseguiti
ANSWER: C
EXPLANATION: Devi aggiungere l'intero response.content come content del messaggio assistant. Questo include sia i TextBlock (reasoning) che i ToolUseBlock. Qualsiasi filtro causa errori o perdita di contesto.

Q: Qual è lo scopo del campo "id" in un blocco tool_use?
A) Identifica il tipo di tool
B) È un identificatore univoco per abbinare il tool_use al suo tool_result corrispondente
C) È il numero di sequenza nel loop
D) Identifica la versione del modello che ha generato il blocco
ANSWER: B
EXPLANATION: L'id è il collegamento tra "Claude ha chiesto questo tool" e "questo è il risultato di quel tool". È fondamentale per il corretto funzionamento dell'API, specialmente con tool multipli in parallelo.

Q: Quale approccio è più efficiente quando Claude richiede 3 tool indipendenti nella stessa risposta?
A) Eseguirli sequenzialmente in ordine
B) Eseguirli in parallelo con asyncio/threading, poi raccogliere tutti i risultati
C) Eseguire solo il primo e ignorare gli altri
D) Richiamare l'API tre volte con un tool alla volta
ANSWER: B
EXPLANATION: Tool indipendenti possono essere eseguiti in parallelo, riducendo la latenza totale dal tempo di N tool sequenziali al tempo del tool più lento. asyncio.gather() è il pattern idiomatico in Python per questo scenario.
QUIZ_END
