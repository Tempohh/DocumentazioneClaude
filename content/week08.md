# Settimana 8 — Validation, Batch & Multi-Pass Review

## Obiettivi della Settimana

Costruire loop di validazione robusti con retry specifici, capire le limitazioni del self-review, implementare strategie di revisione multi-pass che coprono sia analisi locale che integrazione cross-file, e scegliere tra processing sincrono e batch.

[Validation Patterns](https://docs.anthropic.com/en/docs/agents/validation)
[Multi-Pass Review Techniques](https://docs.anthropic.com/en/docs/prompt-engineering)

---

## 1. Loop Validazione-Retry con Errori Specifici

Il pattern naive di "riprova se fallisce" non funziona in produzione. Claude ha bisogno di sapere **cosa** è andato storto per correggere, non solo che qualcosa è andato storto.

```python
import anthropic
from pydantic import BaseModel, ValidationError
from typing import Optional
import json

client = anthropic.Anthropic()

class ProductData(BaseModel):
    name: str
    price: float
    category: str
    in_stock: bool
    sku: Optional[str] = None

EXTRACTION_TOOL = {
    "name": "submit_product",
    "description": "Sottometti i dati estratti del prodotto",
    "input_schema": ProductData.model_json_schema()
}

def extract_with_validation(text: str, max_retries: int = 3) -> ProductData:
    """
    Estrae dati con loop validazione-retry.
    Su ogni errore, passa a Claude il messaggio specifico.
    """
    messages = [{"role": "user", "content": f"Estrai i dati del prodotto: {text}"}]
    
    for attempt in range(max_retries):
        response = client.messages.create(
            model="claude-sonnet-4-6",
            tools=[EXTRACTION_TOOL],
            tool_choice={"type": "tool", "name": "submit_product"},
            messages=messages
        )
        
        # Ottieni i dati estratti
        tool_block = next(b for b in response.content if b.type == "tool_use")
        raw_data = tool_block.input
        
        try:
            # Validazione Pydantic — solleva ValidationError con dettagli specifici
            product = ProductData(**raw_data)
            return product  # successo!
        
        except ValidationError as e:
            if attempt == max_retries - 1:
                raise  # esaurito i retry
            
            # Messaggio di errore SPECIFICO — non generico
            error_details = []
            for error in e.errors():
                field = ".".join(str(x) for x in error["loc"])
                error_details.append(f"Campo '{field}': {error['msg']} (valore ricevuto: {raw_data.get(field)})")
            
            error_message = (
                f"Validazione fallita (tentativo {attempt + 1}/{max_retries}):\n"
                + "\n".join(f"  - {d}" for d in error_details)
                + "\n\nCorreggi questi campi e riprova."
            )
            
            # Aggiungi contesto dell'errore — Claude capisce cosa correggere
            messages.append({"role": "assistant", "content": response.content})
            messages.append({
                "role": "user",
                "content": [{
                    "type": "tool_result",
                    "tool_use_id": tool_block.id,
                    "content": error_message,
                    "is_error": True  # segnala a Claude che è un errore
                }]
            })
    
    raise RuntimeError(f"Estrazione fallita dopo {max_retries} tentativi")
```

---

## 2. Tracciare i Pattern di Dismissal

Il campo `detected_pattern` è un pattern avanzato per identificare quando Claude continua a fare lo stesso errore in modo sistematico, permettendo di adattare la strategia.

```python
from collections import Counter
from dataclasses import dataclass, field

@dataclass
class ValidationSession:
    """Traccia pattern di errore across multiple tentative."""
    error_history: list[dict] = field(default_factory=list)
    pattern_counts: Counter = field(default_factory=Counter)
    
    def record_error(self, error_type: str, detail: str):
        self.error_history.append({"type": error_type, "detail": detail})
        self.pattern_counts[error_type] += 1
    
    def get_systematic_patterns(self, threshold: int = 2) -> list[str]:
        """Restituisce pattern che si ripetono >= threshold volte."""
        return [p for p, count in self.pattern_counts.items() if count >= threshold]

def smart_extraction_loop(text: str) -> dict:
    """
    Loop che adatta la strategia in base ai pattern di errore rilevati.
    """
    session = ValidationSession()
    messages = [{"role": "user", "content": text}]
    
    for attempt in range(5):
        response = client.messages.create(
            model="claude-sonnet-4-6",
            tools=[EXTRACTION_TOOL],
            messages=messages
        )
        
        tool_block = next((b for b in response.content if b.type == "tool_use"), None)
        if not tool_block:
            break
        
        data = tool_block.input
        
        # Identifica il pattern di errore specifico
        detected_pattern = None
        
        if data.get("price") and not isinstance(data["price"], (int, float)):
            detected_pattern = "price_as_string"
            session.record_error("price_format", f"price ricevuto: {data['price']}")
        
        elif data.get("category") not in ["electronics", "clothing", "food", "other"]:
            detected_pattern = "invalid_category"
            session.record_error("category_invalid", f"category: {data['category']}")
        
        if detected_pattern is None:
            return data  # successo
        
        # Controlla se c'è un pattern sistematico
        systematic = session.get_systematic_patterns(threshold=2)
        
        if "price_format" in systematic:
            # Adatta il prompt: sii più esplicito sul formato numerico
            correction_msg = (
                f"ERRORE RIPETUTO [{detected_pattern}]: Il prezzo deve essere un numero float "
                f"(es: 19.99), non una stringa (es: '19.99€'). "
                f"Hai fatto questo errore {session.pattern_counts['price_format']} volte. "
                f"Rimuovi simboli di valuta e converti in float."
            )
        else:
            correction_msg = f"Errore: {detected_pattern}. Correggi e riprova."
        
        messages.append({"role": "assistant", "content": response.content})
        messages.append({
            "role": "user",
            "content": [{"type": "tool_result", "tool_use_id": tool_block.id,
                         "content": correction_msg, "is_error": True}]
        })
    
    raise RuntimeError("Impossibile estrarre dati validi")
```

---

## 3. Limitazioni del Self-Review

Il **self-review** è quando chiedi allo stesso agente (con lo stesso contesto) di rivedere qualcosa che ha appena fatto. Ha limitazioni intrinseche che devi conoscere.

```python
# PROBLEMA: Claude conserva il contesto del ragionamento precedente
# Quando rivede, è influenzato da come HA PENSATO durante la generazione

# SBAGLIATO: self-review nello stesso contesto
messages = [
    {"role": "user", "content": "Scrivi una funzione per validare email"},
    {"role": "assistant", "content": response_with_code},
    {"role": "user", "content": "Ora rivedi il codice che hai scritto"}
    # Claude "sa" come ha pensato — è biased verso la sua soluzione
]

# Limitazioni specifiche del self-review:
SELF_REVIEW_LIMITATIONS = [
    "Claude tende a non trovare errori logici nel proprio ragionamento",
    "Non vede assunzioni implicite che ha fatto durante la generazione",
    "Non questionerà scelte architetturali già prese",
    "Bias di conferma: cerca prove che il codice sia corretto",
]

# MEGLIO: review con contesto fresco
def independent_review(code: str, requirements: str) -> dict:
    """Review indipendente — nessun contesto di come il codice è stato generato."""
    response = client.messages.create(
        model="claude-sonnet-4-6",
        system="Sei un code reviewer esperto. Analizza criticamente il codice fornito.",
        messages=[{
            "role": "user",
            "content": f"""
Rivedi questo codice rispetto ai requisiti:

REQUISITI:
{requirements}

CODICE DA RIVEDERE:
{code}

Cerca: bug logici, edge cases non gestiti, violazioni di sicurezza,
problemi di performance, mancanza di validazione input.
"""
        }]
    )
    return parse_review(response.content[0].text)
```

---

## 4. Revisione Multi-Pass

La **revisione multi-pass** è la soluzione al limite del self-review: invece di una singola review onnicomprensiva, si effettuano più passaggi con focus diversi.

### Pass 1: Analisi Locale per File

```python
def local_file_analysis(file_path: str, code: str) -> dict:
    """
    Analisi focalizzata su un singolo file.
    Non considera dipendenze esterne — solo il codice del file.
    """
    response = client.messages.create(
        model="claude-sonnet-4-6",
        system="Sei un code reviewer. Analizza SOLO il file fornito, senza considerare altri file.",
        messages=[{
            "role": "user",
            "content": f"""
Analisi locale di {file_path}:

1. Correttezza sintattica e logica
2. Edge cases non gestiti
3. Error handling incompleto
4. Problemi di sicurezza nel file
5. Complessità eccessiva (funzioni > 50 righe, nesting > 3 livelli)

CODICE:
```python
{code}
```
"""
        }]
    )
    return {"file": file_path, "issues": parse_issues(response.content[0].text)}
```

### Pass 2: Analisi Cross-File (Integrazione)

```python
def cross_file_analysis(file_analyses: list[dict], architecture_doc: str) -> dict:
    """
    Analisi delle interazioni tra file.
    Usa i risultati dell'analisi locale come input.
    """
    local_summaries = "\n".join([
        f"File: {a['file']}\nProblemi: {a['issues']}"
        for a in file_analyses
    ])
    
    response = client.messages.create(
        model="claude-opus-4-7",  # modello più potente per analisi complessa
        system="Sei un architetto software. Analizza le interazioni tra componenti.",
        messages=[{
            "role": "user",
            "content": f"""
Analisi di integrazione (basata sulle analisi locali già effettuate):

ARCHITETTURA ATTESA:
{architecture_doc}

RISULTATI ANALISI LOCALI:
{local_summaries}

Identifica:
1. Inconsistenze nelle interfacce tra componenti
2. Dipendenze circolari o problematiche
3. Violazioni dell'architettura prevista
4. Problemi di sicurezza che emergono solo nell'integrazione
5. Bottleneck di performance cross-component
"""
        }]
    )
    return {"integration_issues": parse_issues(response.content[0].text)}
```

### Orchestrazione del Multi-Pass

```python
async def full_multi_pass_review(files: dict[str, str], architecture: str) -> dict:
    """
    Orchestra i due pass di review in modo efficiente.
    Pass 1 (locale) in parallelo, Pass 2 (integrazione) sequenziale dopo.
    """
    import asyncio
    
    # Pass 1: analisi locale in parallelo per tutti i file
    local_tasks = [
        asyncio.to_thread(local_file_analysis, path, code)
        for path, code in files.items()
    ]
    local_results = await asyncio.gather(*local_tasks)
    
    # Pass 2: analisi integrazione (sequenziale, dipende dai risultati del pass 1)
    integration_result = cross_file_analysis(local_results, architecture)
    
    return {
        "local_analyses": local_results,
        "integration_analysis": integration_result,
        "total_issues": sum(len(r.get("issues", [])) for r in local_results) +
                       len(integration_result.get("integration_issues", []))
    }
```

---

## 5. Strategia Batch vs Sincrono — Decisione Framework

```python
def choose_processing_strategy(task: dict) -> str:
    """
    Framework decisionale per scegliere tra sincrono e batch.
    """
    
    # Fattori critici
    is_user_waiting = task.get("user_waiting", False)
    volume = task.get("request_count", 1)
    latency_sensitive = task.get("latency_sla_seconds") is not None
    cost_optimization = task.get("optimize_cost", False)
    
    # Regole di decisione
    if is_user_waiting or latency_sensitive:
        return "synchronous"  # l'utente non può aspettare ore
    
    if volume >= 100 and cost_optimization:
        return "batch"  # risparmio 50% vale l'attesa
    
    if volume < 10:
        return "synchronous"  # overhead del batch non vale
    
    # Default per alto volume senza SLA
    if volume >= 50:
        return "batch"
    
    return "synchronous"

# Test del framework
scenarios = [
    {"user_waiting": True, "request_count": 500},           # → synchronous
    {"user_waiting": False, "request_count": 10000, "optimize_cost": True},  # → batch
    {"latency_sla_seconds": 2, "request_count": 200},       # → synchronous
    {"user_waiting": False, "request_count": 5},            # → synchronous
]
```

---

## 6. Esempio Completo: Pipeline di Qualità del Codice

```python
class CodeQualityPipeline:
    """
    Pipeline completo con validation, multi-pass review, e batch processing.
    """
    
    def __init__(self, files: dict[str, str]):
        self.files = files
        self.client = anthropic.Anthropic()
    
    def validate_syntax(self, code: str) -> dict:
        """Validazione sintattica con retry."""
        try:
            compile(code, "<string>", "exec")
            return {"valid": True}
        except SyntaxError as e:
            return {"valid": False, "error": f"Line {e.lineno}: {e.msg}"}
    
    def run(self) -> dict:
        results = {}
        
        # Step 1: Validazione sintattica (non serve Claude)
        for path, code in self.files.items():
            syntax = self.validate_syntax(code)
            if not syntax["valid"]:
                results[path] = {"syntax_error": syntax["error"]}
                continue
        
        # Step 2: Review locale in batch (> 10 file → batch API)
        valid_files = {p: c for p, c in self.files.items() if p not in results}
        
        if len(valid_files) > 10:
            # Usa batch API per il volume
            batch_results = self._batch_local_review(valid_files)
        else:
            batch_results = {
                p: local_file_analysis(p, c) for p, c in valid_files.items()
            }
        
        # Step 3: Review integrazione (sempre sincrona — necessita tutti i risultati)
        integration = cross_file_analysis(list(batch_results.values()), "...")
        
        return {
            "local_reviews": batch_results,
            "integration_review": integration
        }
```

---

## 7. Riferimenti Web

[Retry Strategies](https://docs.anthropic.com/en/docs/errors)
[Message Batches API](https://docs.anthropic.com/en/api/creating-message-batches)
[Code Review Patterns](https://docs.anthropic.com/en/docs/agents/patterns)
[Validation Best Practices](https://docs.anthropic.com/en/docs/prompt-engineering#validation)

---

## QUIZ — Verifica le tue Conoscenze

QUIZ_START
Q: Perché un loop di retry deve passare un messaggio di errore SPECIFICO invece di generico?
A) Per ridurre il numero di token usati
B) Perché Claude non processa messaggi generici
C) Claude ha bisogno di sapere esattamente cosa correggere — "riprova" non dà informazioni su cosa era sbagliato
D) I messaggi specifici aumentano la velocità dell'API
ANSWER: C
EXPLANATION: "Riprova" è inutile. "Il campo 'price' deve essere float ma hai restituito '€19.99' (stringa)" dà a Claude l'informazione specifica per correggere. La qualità del retry dipende direttamente dalla qualità del messaggio di errore.

Q: Cosa traccia il campo "detected_pattern" in un sistema di validazione avanzato?
A) Il pattern regex usato per la validazione
B) Il tipo sistematico di errore che Claude commette ripetutamente, permettendo di adattare la strategia di correzione
C) Il pattern di chiamate API nel loop
D) Il template di prompt usato per quella chiamata
ANSWER: B
EXPLANATION: detected_pattern identifica quando Claude fa lo stesso tipo di errore più volte (es. sempre price_as_string). Con questo dato, puoi adattare il messaggio di correzione per essere più esplicito sulla causa sistematica, non solo sull'istanza singola.

Q: Quale è la limitazione principale del self-review (stesso agente, stesso contesto)?
A) È troppo costoso in termini di token
B) Claude non può leggere codice che ha scritto
C) Claude conserva il contesto del ragionamento con cui ha generato il codice, rendendolo biased verso la propria soluzione e incapace di vedere errori nel proprio ragionamento
D) Il self-review è identico alla review indipendente — non ci sono differenze
ANSWER: C
EXPLANATION: Il problema del self-review non è capacità tecnica — è bias cognitivo. Claude "sa" come ha pensato durante la generazione. Questo rende difficile vedere errori logici, assunzioni implicite, o scegliere approcci alternativi. Una review con contesto fresco è significativamente più efficace.

Q: In una revisione multi-pass, quale è il corretto ordine dei passaggi?
A) Analisi cross-file → analisi locale per file
B) Analisi locale per file → analisi cross-file (integrazione)
C) L'ordine non importa — possono procedere in parallelo
D) Analisi integrazione prima, poi analisi locale per i file con problemi
ANSWER: B
EXPLANATION: L'analisi locale deve precedere quella cross-file perché l'analisi di integrazione usa i risultati delle analisi locali come input. Non ha senso fare l'integrazione prima di sapere cosa c'è in ogni file.

Q: Quale scenario giustifica l'analisi locale dei file in parallelo?
A) Quando i file hanno dipendenze tra loro
B) Quando i file sono indipendenti nel Pass 1 — ogni file può essere analizzato senza conoscere gli altri
C) Solo quando si usa il batch API
D) Solo per file più piccoli di 100 righe
ANSWER: B
EXPLANATION: Nel Pass 1 (analisi locale), ogni file è analizzato isolatamente senza considerare dipendenze. Essendo task indipendenti, possono essere eseguiti in parallelo, riducendo il tempo totale da N * T(un file) a ~T(file più lento).

Q: Quando il batch processing è preferibile all'API sincrona?
A) Sempre — è più economico
B) Quando l'utente aspetta una risposta in tempo reale
C) Per task latency-tolerant con alto volume dove il 50% di risparmio giustifica la latenza
D) Solo per file di testo, non per codice
ANSWER: C
EXPLANATION: Il batch API ha il 50% di sconto ma può richiedere ore. È appropriato solo quando: non c'è un utente che aspetta, il volume è alto abbastanza da giustificare il setup, e la latenza di ore è accettabile (analisi notturne, ETL, processing offline).

Q: Cosa significa "is_error: True" nel tool_result di un loop di validazione?
A) Che il tool ha causato un errore di sistema
B) Segnala esplicitamente a Claude che il risultato è un errore di validazione, aiutandolo a capire che deve correggere l'output
C) Che la chiamata API è fallita
D) Che il risultato deve essere ignorato
ANSWER: B
EXPLANATION: is_error:true nel tool_result è un segnale semantico per Claude: "questo non è il risultato atteso, è un errore". Questo aiuta Claude a capire che non deve elaborare il risultato come dati validi ma come feedback di correzione.

Q: Quante "pass" ha una revisione multi-pass tipica e qual è il focus di ciascuna?
A) Una pass unica onnicomprensiva
B) Tre pass: sintassi, logica, stile
C) Due pass: analisi locale (per file, senza contesto esterno) e analisi di integrazione (interazioni tra componenti)
D) Il numero di pass dipende dalla dimensione del codebase
ANSWER: C
EXPLANATION: La struttura classica è: Pass 1 = analisi locale di ogni file indipendentemente (si può parallelizzare). Pass 2 = analisi di integrazione che usa i risultati del Pass 1 per identificare problemi che emergono solo nelle interazioni tra componenti.

Q: Quale modello è più appropriato per l'analisi di integrazione cross-file rispetto all'analisi locale?
A) Lo stesso modello per entrambi — consistenza è importante
B) Un modello più leggero per l'integrazione (meno token)
C) Un modello più potente (es. Opus) per l'integrazione, dato che richiede ragionamento architetturale complesso
D) L'integrazione non richiede un modello — è algoritmica
ANSWER: C
EXPLANATION: L'analisi di integrazione richiede comprensione di pattern architetturali, dipendenze complesse, e ragionamento su sistema piuttosto che singolo file. È un task che beneficia di un modello più potente. L'analisi locale è più meccanica e può usare un modello più leggero.

Q: Cosa succede se un agente esaurisce tutti i retry nel loop di validazione?
A) Il sistema si resetta automaticamente
B) Claude continua a ritentare indefinitamente
C) Deve essere sollevata un'eccezione che permette al codice chiamante di gestire il fallimento (escalation, default value, logging)
D) L'output parziale dell'ultimo tentativo viene restituito
ANSWER: C
EXPLANATION: Esauriti i retry, il loop deve terminare con un'eccezione chiara. Il codice chiamante può decidere: fallire gracefully, usare un valore di default, loggare per analisi, escalare a un sistema alternativo. Non ha mai senso ritentare indefinitamente — è un loop infinito potenziale.
QUIZ_END
