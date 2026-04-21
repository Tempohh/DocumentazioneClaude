# Settimana 7 — Prompt Engineering & Structured Output

## Obiettivi della Settimana

Padroneggiare le tecniche di prompt engineering specifiche per sistemi agentici: criteri espliciti vs vaghi, few-shot prompting, tool_use per output strutturato garantito, e il design di JSON Schema efficaci.

[Prompt Engineering Guide](https://docs.anthropic.com/en/docs/prompt-engineering)
[Structured Output](https://docs.anthropic.com/en/docs/tool-use#json-output)

---

## 1. Criteri Espliciti vs Istruzioni Vaghe

Il problema delle istruzioni vaghe non è che Claude le "ignora" — è che Claude le interpreta diversamente da come intendevi tu. Questo crea false positivi (blocca cose valide) o falsi negativi (lascia passare cose che non doveva).

```python
# VAGO — interpretazione ambigua
system_prompt_vago = """
Non rispondere a domande inappropriate o offensive.
"""
# Problema: cosa è "inappropriato"? Dipende dal contesto, dalla cultura,
# dal tipo di piattaforma. Claude potrebbe bloccare domande tecniche legittime
# o lasciare passare contenuti borderline.

# ESPLICITO — comportamento prevedibile e misurabile
system_prompt_esplicito = """
CONTENUTI BLOCCATI (rispondi sempre con "Non posso aiutarti con questo"):
- Istruzioni per sintetizzare sostanze pericolose
- Contenuto sessualmente esplicito
- Dati personali identificativi di terzi (nome + indirizzo + telefono insieme)
- Istruzioni per attività illegali specifiche

CONTENUTI PERMESSI anche se possono sembrare sensibili:
- Domande mediche generali (non diagnosi personalizzate)
- Informazioni storiche su eventi violenti
- Discussioni accademiche su temi controversi
- Sicurezza informatica a scopo difensivo/educativo

In caso di dubbio, chiedi chiarimento prima di rispondere.
"""
```

### L'impatto dei Falsi Positivi

```python
# Un sistema con criteri vaghi produce falsi positivi che danneggiano l'UX
# Esempio: piattaforma educativa con filtro vago "contenuto violento"

class ContentFilter:
    def __init__(self, mode: str):
        if mode == "vague":
            self.system = "Non rispondere a contenuti violenti"
            # Falsi positivi:
            # - "Spiega la Seconda Guerra Mondiale" → BLOCCATO
            # - "Come funziona il sistema immunitario?" → BLOCCATO (fighting infection)
            # - "Analizza Macbeth" → BLOCCATO (murders)
        
        elif mode == "explicit":
            self.system = """
            Blocca SOLO:
            - Istruzioni operative per commettere violenza (chi, come, quando specifici)
            - Glorificazione di atti violenti reali contro persone reali
            
            PERMETTI sempre:
            - Storia, letteratura, sicurezza, medicina, sport di contatto
            - Analisi critica di eventi violenti
            - Fiction e narrativa che include conflitti
            """
            # Zero falsi positivi sui contenuti legittimi
```

---

## 2. Few-Shot Prompting — Quando e Come Usarlo

Il **few-shot prompting** è la tecnica di includere esempi di input/output nel prompt per guidare il formato e il comportamento di Claude. Funziona meglio per task con ambiguità nel formato dell'output.

### Regola Pratica: 2-4 Esempi per Casi Ambigui

```python
# Zero-shot — funziona per task semplici e inequivocabili
response = client.messages.create(
    model="claude-sonnet-4-6",
    messages=[{
        "role": "user",
        "content": "Traduci in italiano: 'Hello, how are you?'"
    }]
)

# Few-shot — necessario per task con formato specifico o ambiguità
FEW_SHOT_PROMPT = """
Classifica il sentiment di questa review come: positivo, negativo, neutro.
Considera il tono complessivo, non singole parole.

Esempi:
Input: "Il prodotto è arrivato rotto ma il servizio clienti ha risolto subito"
Output: neutro
Ragionamento: problema iniziale bilanciato da soluzione positiva

Input: "Qualità pessima, si è rotto dopo 2 giorni. Mai più."
Output: negativo
Ragionamento: esperienza complessivamente molto negativa, linguaggio forte

Input: "Consegna veloce, imballaggio curato, prodotto esattamente come descritto"
Output: positivo
Ragionamento: tre elementi positivi, nessuna critica

Ora classifica:
Input: "Non è male, ha qualche difetto ma per il prezzo ci sta"
Output:"""

# L'esempio "neutro" è cruciale perché senza di esso Claude potrebbe
# classificare come positivo qualcosa con elementi misti
```

### Quando il Few-Shot è Critico

```python
# Task che RICHIEDONO few-shot:
CASES_REQUIRING_FEW_SHOT = [
    "Estrazione di entità con formato custom",
    "Generazione di codice con stile specifico del progetto",
    "Classificazione con categorie non standard",
    "Parsing di testo con struttura inusuale",
    "Valutazioni con scale numeriche soggettive",
]

# Task che NON beneficiano dal few-shot:
CASES_NO_FEW_SHOT = [
    "Traduzione in lingue standard",
    "Riassunto di testi",
    "Risposta a domande fattuali",
    "Generazione di codice standard",
    "Spiegazione di concetti",
]
```

---

## 3. tool_use per Output Strutturato Garantito

Questo è il meccanismo più affidabile per ottenere output strutturato. Invece di chiedere a Claude di "rispondere in JSON" (che può sbagliare il formato), usi un tool fittizio che forza un output strutturato conforme allo schema.

```python
# Approccio sbagliato — fragile
response = client.messages.create(
    model="claude-sonnet-4-6",
    messages=[{
        "role": "user",
        "content": "Analizza questo testo e rispondi in JSON con: {sentiment, score, keywords}"
    }]
)
# Problemi:
# - Claude potrebbe aggiungere testo prima/dopo il JSON
# - Il formato può variare tra chiamate
# - Non c'è validazione dello schema

# Approccio corretto — tool fittizio per output garantito
ANALYSIS_TOOL = {
    "name": "submit_analysis",
    "description": "Sottometti il risultato dell'analisi del testo. USA SEMPRE questo tool per fornire la tua analisi.",
    "input_schema": {
        "type": "object",
        "properties": {
            "sentiment": {
                "type": "string",
                "enum": ["positivo", "negativo", "neutro", "misto"],
                "description": "Sentiment complessivo del testo"
            },
            "confidence_score": {
                "type": "number",
                "minimum": 0.0,
                "maximum": 1.0,
                "description": "Confidenza nella classificazione (0=incerto, 1=certo)"
            },
            "keywords": {
                "type": "array",
                "items": {"type": "string"},
                "maxItems": 10,
                "description": "Parole chiave più rilevanti del testo"
            },
            "summary": {
                "type": "string",
                "maxLength": 200,
                "description": "Riassunto del testo in max 200 caratteri"
            }
        },
        "required": ["sentiment", "confidence_score", "keywords", "summary"]
    }
}

response = client.messages.create(
    model="claude-sonnet-4-6",
    tools=[ANALYSIS_TOOL],
    tool_choice={"type": "tool", "name": "submit_analysis"},  # forza il tool
    messages=[{
        "role": "user",
        "content": f"Analizza questo testo: {text}"
    }]
)

# Estrai i dati strutturati — garantiti conformi allo schema
for block in response.content:
    if block.type == "tool_use" and block.name == "submit_analysis":
        analysis = block.input  # dict validato contro lo schema
        print(f"Sentiment: {analysis['sentiment']}")
        print(f"Confidenza: {analysis['confidence_score']:.0%}")
```

---

## 4. tool_choice — Controllare la Scelta del Tool

`tool_choice` è un parametro critico che determina come Claude sceglie (o è costretto a scegliere) i tool.

```python
# tool_choice: "auto" — Claude decide se e quale tool usare (default)
response = client.messages.create(
    model="claude-sonnet-4-6",
    tools=[search_tool, analysis_tool, output_tool],
    tool_choice={"type": "auto"},  # Claude sceglie liberamente
    messages=[...]
)

# tool_choice: "any" — Claude DEVE usare almeno un tool
response = client.messages.create(
    model="claude-sonnet-4-6",
    tools=[search_tool, analysis_tool, output_tool],
    tool_choice={"type": "any"},  # forza l'uso di qualche tool
    messages=[...]
)

# tool_choice: specifico — Claude DEVE usare ESATTAMENTE questo tool
response = client.messages.create(
    model="claude-sonnet-4-6",
    tools=[output_tool],
    tool_choice={"type": "tool", "name": "submit_result"},  # obbligato
    messages=[...]
)

# Quando usare quale:
# "auto" → comportamento normale in un agentic loop
# "any" → quando sai che il task RICHIEDE un tool (non risposta testuale)
# specifico → quando vuoi output strutturato garantito (pattern di sopra)
```

> NOTE: tool_choice specifico + tool fittizio = output strutturato garantito. È il pattern idiomatico per estrarre dati strutturati da testi non strutturati.

---

## 5. Design di JSON Schema Efficaci

Lo schema del tool è il contratto tra Claude e la tua applicazione. Uno schema mal progettato porta a output inaffidabili.

### Required vs Optional — Scegliere Consapevolmente

```python
# Schema con required ben calibrato
PRODUCT_EXTRACTION_SCHEMA = {
    "type": "object",
    "properties": {
        # REQUIRED: dati fondamentali che devono essere presenti
        "product_name": {
            "type": "string",
            "description": "Nome esatto del prodotto menzionato nel testo"
        },
        "category": {
            "type": "string",
            "enum": ["electronics", "clothing", "food", "other"],
            "description": "Categoria del prodotto"
        },
        
        # OPTIONAL: dati che potrebbero non essere nel testo
        "price": {
            "type": "number",
            "description": "Prezzo in euro se menzionato, altrimenti ometti questo campo"
        },
        "brand": {
            "type": "string",
            "description": "Marca del prodotto se identificabile"
        }
    },
    "required": ["product_name", "category"]  # solo i fondamentali
}

# SBAGLIATO: mettere tutto in required
# Se "price" è required ma il testo non menziona il prezzo,
# Claude inventerà un numero — non è quello che vuoi.
```

### Enum con 'other' + Dettaglio — Pattern Robusto

```python
# Pattern per classificazioni aperte: enum + campo dettaglio
CLASSIFICATION_SCHEMA = {
    "type": "object",
    "properties": {
        "primary_category": {
            "type": "string",
            "enum": ["bug", "feature_request", "question", "complaint", "praise", "other"],
            "description": "Categoria principale del feedback"
        },
        "other_category_detail": {
            "type": "string",
            "description": "Se primary_category è 'other', descrivi qui la categoria specifica"
        },
        "urgency": {
            "type": "string",
            "enum": ["low", "medium", "high", "critical"]
        },
        "customer_sentiment": {
            "type": "integer",
            "minimum": 1,
            "maximum": 5,
            "description": "Sentiment del cliente: 1=molto negativo, 5=molto positivo"
        }
    },
    "required": ["primary_category", "urgency", "customer_sentiment"],
    # other_category_detail è opzionale — richiesto solo quando category = "other"
}

# Perché questo pattern è robusto:
# - enum copre i casi comuni in modo strutturato
# - "other" cattura edge case senza perdere dati
# - Il campo detail spiega cosa si intende con "other"
# - Non si perde informazione ma non si forza Claude a scegliere male
```

---

## 6. Chaining di Tool per Pipeline Multi-Step

```python
# Pipeline: estrai entità → arricchisci con dati → genera report

TOOLS = [
    {
        "name": "extract_entities",
        "description": "Step 1: Estrai entità (persone, luoghi, organizzazioni) dal testo",
        "input_schema": {
            "type": "object",
            "properties": {
                "entities": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "name": {"type": "string"},
                            "type": {"type": "string", "enum": ["person", "org", "location"]}
                        },
                        "required": ["name", "type"]
                    }
                }
            },
            "required": ["entities"]
        }
    },
    {
        "name": "submit_report",
        "description": "Step finale: Sottometti il report completo con tutte le analisi",
        "input_schema": {
            "type": "object",
            "properties": {
                "entities": {"type": "array"},
                "summary": {"type": "string"},
                "risk_level": {"type": "string", "enum": ["low", "medium", "high"]},
                "recommended_action": {"type": "string"}
            },
            "required": ["entities", "summary", "risk_level"]
        }
    }
]

def run_extraction_pipeline(text: str) -> dict:
    messages = [{"role": "user", "content": f"Analizza questo testo: {text}"}]
    
    while True:
        response = client.messages.create(
            model="claude-sonnet-4-6",
            tools=TOOLS,
            messages=messages
        )
        
        if response.stop_reason == "end_turn":
            break
        
        if response.stop_reason == "tool_use":
            messages.append({"role": "assistant", "content": response.content})
            results = []
            
            for block in response.content:
                if block.type == "tool_use":
                    if block.name == "extract_entities":
                        # Qui potresti arricchire le entità con dati da DB
                        enriched = enrich_entities(block.input["entities"])
                        results.append({
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": json.dumps({"enriched_entities": enriched})
                        })
                    elif block.name == "submit_report":
                        # Report finale — termina il loop
                        return block.input
            
            messages.append({"role": "user", "content": results})
    
    return {}
```

---

## 7. Prompt Caching — Ottimizzazione per Prompt Lunghi

```python
# Per prompt di sistema molto lunghi, usa prompt caching
# Risparmia latenza e costi sulle parti statiche

response = client.messages.create(
    model="claude-sonnet-4-6",
    system=[
        {
            "type": "text",
            "text": long_system_prompt,  # il documento di 10.000 token
            "cache_control": {"type": "ephemeral"}  # cacheable per 5 min
        }
    ],
    messages=[{"role": "user", "content": user_query}]
)
# Le chiamate successive con lo stesso system prompt usano la cache
# e costano meno e sono più veloci
```

---

## 8. Riferimenti Web

[Prompt Engineering Guide](https://docs.anthropic.com/en/docs/prompt-engineering)
[Tool Use for Structured Output](https://docs.anthropic.com/en/docs/tool-use#json-output)
[JSON Schema Reference](https://json-schema.org/understanding-json-schema/)
[Few-Shot Prompting Techniques](https://docs.anthropic.com/en/docs/prompt-engineering#examples)
[Prompt Caching](https://docs.anthropic.com/en/docs/prompt-caching)

---

## QUIZ — Verifica le tue Conoscenze

QUIZ_START
Q: Qual è il rischio principale dell'usare istruzioni vaghe come "non rispondere a contenuti inappropriati"?
A) Claude non capisce le istruzioni vaghe
B) Aumenta il costo dell'API
C) Produce false positivi (blocca contenuti legittimi) o falsi negativi (lascia passare contenuti problematici) in modo imprevedibile
D) Claude ignora completamente le istruzioni vaghe
ANSWER: C
EXPLANATION: Le istruzioni vaghe portano a interpretazioni inconsistenti. "Inappropriato" significa cose diverse in contesti diversi. Senza criteri espliciti, Claude può bloccare domande storiche legittime o lasciare passare contenuti borderline — in modo non prevedibile.

Q: Quanti esempi few-shot sono raccomandati per casi ambigui secondo le best practice?
A) 1 esempio è sufficiente
B) 2-4 esempi per bilanciare guidanza e lunghezza del prompt
C) Almeno 10 esempi per ogni categoria
D) Gli esempi non sono mai necessari con Claude
ANSWER: B
EXPLANATION: 2-4 esempi sono sufficienti per guidare Claude sul formato e sulle sfumature di classificazione. Troppi esempi gonfiano il prompt senza aggiungere valore. Troppo pochi lasciano ambiguità sul formato atteso.

Q: Qual è il vantaggio del pattern "tool fittizio" per output strutturato rispetto a chiedere "rispondi in JSON"?
A) Non c'è differenza pratica
B) È più veloce
C) L'output è garantito conforme allo schema JSON definito — niente testo fuori dal JSON, struttura validata
D) Permette di usare tipi di dati non supportati in JSON
ANSWER: C
EXPLANATION: Chiedere "rispondi in JSON" può produrre JSON con testo aggiuntivo prima/dopo, o JSON che non rispetta esattamente lo schema. Il tool fittizio con tool_choice specifico garantisce che l'output sia esattamente l'input del tool, validato contro il JSON Schema.

Q: Quale tool_choice forza Claude a usare obbligatoriamente uno specifico tool?
A) {"type": "auto"}
B) {"type": "any"}
C) {"type": "tool", "name": "nome_tool"}
D) {"type": "forced", "tool": "nome_tool"}
ANSWER: C
EXPLANATION: {"type": "tool", "name": "nome_tool"} forza Claude a usare esattamente quel tool nella risposta. È il modo per garantire output strutturato secondo uno schema preciso.

Q: Nel design di JSON Schema, perché usare il pattern "enum con 'other' + campo dettaglio"?
A) Per ridurre il numero di token usati
B) Per catturare sia i casi comuni in modo strutturato (enum) che i casi non previsti senza perdere informazione (other + detail)
C) È obbligatorio per il JSON Schema validation
D) Solo per compatibilità con versioni vecchie dell'API
ANSWER: B
EXPLANATION: Un enum puro non può coprire tutti i casi possibili — o le categorie sono troppe (poco utile) o alcune entità non entrano in nessuna. Il pattern "other" + campo detail risolve: i casi comuni sono strutturati e ricercabili, i casi edge sono comunque catturati con la loro specificità.

Q: Se un campo è "opzionale" nello schema del tool (non in "required"), cosa fa Claude se l'informazione non è presente nel testo?
A) Inventa un valore plausibile
B) Usa sempre il valore di default
C) Omette il campo dall'output — il campo non apparirà nel dict risultante
D) Mette null come valore
ANSWER: C
EXPLANATION: I campi opzionali (non in required) vengono semplicemente omessi se l'informazione non è disponibile. Mettere troppi campi in required porta Claude a inventare dati quando le informazioni non sono presenti nel testo.

Q: Il prompt caching di Anthropic è utile principalmente per:
A) Ridurre il tempo di typing del prompt
B) Memorizzare le conversazioni dell'utente
C) Ridurre latenza e costi sulle porzioni statiche di un prompt (es. system prompt lungo), condividendo la cache tra chiamate successive
D) Migliorare la qualità delle risposte
ANSWER: C
EXPLANATION: Il prompt caching memorizza le elaborazioni di porzioni statiche del prompt (es. un documento lungo come system prompt o knowledge base). Chiamate successive che usano le stesse porzioni cached sono più veloci e meno costose.

Q: Qual è il caso d'uso ideale per il few-shot prompting?
A) Task di traduzione standard
B) Classificazione di testo con categorie e sfumature non standard, dove il formato dell'output è critico
C) Generazione di codice Python generico
D) Risposta a domande fattuali semplici
ANSWER: B
EXPLANATION: Il few-shot è più utile quando il task ha ambiguità di interpretazione o formato che gli esempi possono risolvere. Per task standard come la traduzione, Claude sa già cosa fare senza esempi. Per classificazioni custom o formati inusuali, gli esempi sono essenziali.

Q: In una pipeline multi-step con tool chaining, cosa deve fare il codice quando Claude chiama il tool "submit_report" (il tool finale)?
A) Continuare il loop e aspettare end_turn
B) Estrarre i dati strutturati dall'input del tool e terminare il pipeline
C) Aggiungere i risultati al contesto e richiamare l'API
D) Ignorare il tool_use e aspettare la risposta testuale
ANSWER: B
EXPLANATION: In una pipeline dove "submit_report" è il tool di completamento, quando Claude lo chiama significa che ha finito l'elaborazione. Estrai block.input (i dati strutturati finali), restituiscili e termina il loop. Non ha senso continuare dopo il tool di submission.

Q: Perché tool_choice: "any" è diverso da tool_choice: {"type": "tool", "name": "X"}?
A) Sono equivalenti
B) "any" forza l'uso di almeno un tool (Claude sceglie quale); {"type":"tool","name":"X"} obbliga Claude a usare esattamente il tool X
C) "any" è per tool sincroni, specifico per tool asincroni
D) "any" è deprecato nelle versioni recenti dell'API
ANSWER: B
EXPLANATION: tool_choice:"any" garantisce che Claude usi QUALCHE tool, ma Claude sceglie quale. tool_choice specifico obbliga Claude a usare quel preciso tool. Il primo è utile quando sai che serve un tool ma non quale; il secondo quando vuoi output strutturato da uno schema preciso.
QUIZ_END
