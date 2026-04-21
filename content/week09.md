# Settimana 9 — Context Management

## Obiettivi della Settimana

Capire i rischi della progressive summarization e del "lost in the middle", gestire il contesto in sessioni lunghe con blocchi strutturati, implementare escalation basata su logica (non solo sentimento), e gestire la propagazione degli errori in sistemi complessi.

[Context Management](https://docs.anthropic.com/en/docs/agents/context-management)
[Long Context Best Practices](https://docs.anthropic.com/en/docs/long-context)

---

## 1. Il Problema "Lost in the Middle"

Claude, come tutti i transformer, ha una tendenza nota: le informazioni al **centro** di un lungo contesto ricevono meno "attenzione" rispetto a quelle all'inizio (system prompt) e alla fine (ultimi messaggi). Questo si chiama "lost in the middle" ed è documentato empiricamente.

```python
# Esempio: Claude legge un documento lungo ma "dimentica" dettagli del mezzo

# STRUTTURA PROBLEMATICA — i dati critici sono nel mezzo
messages = [{
    "role": "user",
    "content": """
Analizza questo contratto di 50 pagine e identifica clausole problematiche.

[Sezione 1 - Introduzione - 5000 token]
[Sezione 2 - Termini di servizio - 10000 token]
[CLAUSOLA CRITICA: limitazione di responsabilità a $100]  ← CENTRO: rischio di essere "persa"
[Sezione 4 - Pagamenti - 10000 token]
[Sezione 5 - Rinnovo automatico annuale senza preavviso]  ← FINE: probabilmente notata

Identifica problemi per il cliente.
"""
}]

# STRUTTURA MIGLIORE — porta le cose critiche alla fine o all'inizio
IMPROVED_PROMPT = """
Leggi questo contratto. DOPO averlo letto, risponderai a domande specifiche.

{contratto_completo}

Ora identifica:
1. Clausole che limitano la responsabilità del fornitore
2. Clausole di rinnovo automatico
3. Penali nascoste

[Le domande sono ALLA FINE — Claude le processa con massima attenzione]
"""
```

---

## 2. Progressive Summarization — Rischi Reali

La **progressive summarization** è la tecnica di riassumere il contesto quando diventa troppo lungo. Sembra ovvia, ma nasconde insidie.

```python
# Il problema della progressive summarization
class ContextManager:
    
    def summarize_old_context(self, messages: list, keep_last_n: int = 20) -> list:
        """
        ATTENZIONE: questa operazione è lossy — perdi informazioni.
        Non è mai completamente sicura.
        """
        if len(messages) <= keep_last_n:
            return messages
        
        old_messages = messages[:-keep_last_n]
        recent_messages = messages[-keep_last_n:]
        
        # Crea un riassunto dei messaggi vecchi
        summary_response = client.messages.create(
            model="claude-haiku-4-5",  # modello leggero per riassunti
            messages=[{
                "role": "user",
                "content": f"""
Riassumi questa conversazione mantenendo:
- Decisioni prese
- Fatti stabiliti (nomi, numeri, accordi)
- Azioni ancora in sospeso
- Contesto critico per i messaggi futuri

NON omettere mai: numeri specifici, nomi propri, deadlines, vincoli tecnici.

Conversazione:
{format_messages(old_messages)}
"""
            }]
        )
        
        summary_text = summary_response.content[0].text
        
        # RISCHI da documentare:
        RISKS = [
            "Dettagli numerici potrebbero essere approssimati",
            "Ragionamenti intermedi potrebbero essere persi",
            "Citazioni specifiche potrebbero essere parafrasate",
            "Decisioni condizionali potrebbero essere semplificate"
        ]
        
        # Costruisci messaggi con il summary come primo elemento
        return [
            {
                "role": "user",
                "content": f"[CONTESTO PRECEDENTE RIASSUNTO]\n{summary_text}\n[FINE RIASSUNTO]"
            },
            {
                "role": "assistant",
                "content": "Ho letto il riassunto del contesto precedente."
            }
        ] + recent_messages
```

> WARN: La progressive summarization è un'operazione irreversibile. Una volta che hai riassunto, i dettagli persi non tornano. Per sessioni critiche (decisioni legali, configurazioni complesse), considera di mantenere il full context anche se costoso, o di esplicitare i "fatti critici" in un blocco separato.

---

## 3. Blocchi "Case Facts" — Preservare Dati Critici

Il pattern **case facts** separa i fatti immutabili dalla conversazione comprimibile. I fatti non vengono mai riassunti — rimangono sempre presenti nel sistema.

```python
class StructuredContextManager:
    """
    Gestisce il contesto con separazione tra fatti immutabili e conversazione.
    """
    
    def __init__(self):
        self.case_facts: dict = {}  # mai compresso
        self.conversation: list = []  # può essere compresso
    
    def add_fact(self, key: str, value, critical: bool = False):
        """
        Aggiunge un fatto al blocco immutabile.
        I fatti critici vengono sempre inclusi nel prompt.
        """
        self.case_facts[key] = {
            "value": value,
            "critical": critical,
            "added_at": len(self.conversation)
        }
    
    def build_system_prompt(self) -> str:
        """
        Costruisce il system prompt con i fatti critici sempre presenti.
        """
        critical_facts = {k: v["value"] for k, v in self.case_facts.items() 
                         if v["critical"]}
        
        return f"""
Sei un assistente per la gestione del caso cliente.

FATTI IMMUTABILI (non cambiano mai, usa sempre questi):
{format_facts(critical_facts)}

Mantieni sempre questi dati accurati nelle tue risposte.
"""
    
    def get_messages(self) -> list:
        """Restituisce messaggi con context management applicato."""
        total_tokens = estimate_tokens(self.conversation)
        
        if total_tokens > 50000:  # soglia prima della compressione
            self.conversation = self._compress_conversation()
        
        return self.conversation

# Uso in uno scenario reale: supporto clienti
def customer_support_session():
    ctx = StructuredContextManager()
    
    # Aggiungi fatti critici subito
    ctx.add_fact("customer_id", "CUST-12345", critical=True)
    ctx.add_fact("plan", "Enterprise Premium", critical=True)
    ctx.add_fact("contract_end", "2025-12-31", critical=True)
    ctx.add_fact("open_tickets", ["TICK-001", "TICK-002"], critical=True)
    ctx.add_fact("billing_dispute", {"amount": 450.00, "date": "2025-01-10"}, critical=True)
    
    # La conversazione può espandersi quanto serve
    # I fatti critici sono sempre presenti nel system prompt
```

---

## 4. Trimming dell'Output Verbose

Alcuni tool restituiscono output enormi. Prima che arrivi al contesto di Claude, va trimmed.

```python
def trim_tool_output(tool_name: str, output: str, max_chars: int = 5000) -> str:
    """
    Riduce l'output del tool prima di aggiungerlo al contesto.
    Diversi tool richiedono strategie diverse.
    """
    
    if len(output) <= max_chars:
        return output
    
    if tool_name == "bash_command":
        # Per output di comandi: tieni inizio (header) e fine (risultato/errore)
        lines = output.split("\n")
        first_lines = "\n".join(lines[:30])
        last_lines = "\n".join(lines[-30:])
        middle_count = len(lines) - 60
        
        return (
            f"{first_lines}\n"
            f"\n[... {middle_count} righe omesse ...]\n\n"
            f"{last_lines}"
        )
    
    elif tool_name == "web_search":
        # Per ricerche web: tieni i primi N risultati
        results = output.split("\n\n")  # risultati separati da doppia newline
        trimmed = "\n\n".join(results[:5])  # massimo 5 risultati
        omitted = len(results) - 5
        return f"{trimmed}\n\n[{omitted} risultati aggiuntivi omessi]"
    
    elif tool_name == "read_file":
        # Per file: tieni inizio + fine, con indicatore del mezzo
        half = max_chars // 2
        return f"{output[:half]}\n\n[... contenuto centrale omesso ...]\n\n{output[-half:]}"
    
    else:
        # Default: tronca con indicatore
        return output[:max_chars] + f"\n\n[OUTPUT TRONCATO: originale {len(output)} chars]"
```

---

## 5. Pattern di Escalation — Basato su Logica, Non Solo Sentimento

Uno dei concetti più sottili all'esame: la logica di escalation non deve basarsi solo sul "sentimento negativo" del cliente. Il sentimento è un segnale, ma non l'unico.

```python
from dataclasses import dataclass
from enum import Enum

class EscalationTrigger(Enum):
    POLICY_GAP = "policy_gap"          # la policy non copre il caso
    REPEATED_CONTACT = "repeated"      # il cliente ha già contattato N volte
    HIGH_VALUE = "high_value"          # cliente/transazione ad alto valore
    DEADLINE = "deadline"              # c'è una scadenza imminente
    SENTIMENT_EXTREME = "sentiment"    # sentimento molto negativo
    COMPLEXITY = "complexity"          # problema troppo complesso per tier 1

@dataclass
class EscalationDecision:
    should_escalate: bool
    trigger: EscalationTrigger
    reason: str
    urgency: str  # "low", "medium", "high", "immediate"

def evaluate_escalation(case: dict) -> EscalationDecision:
    """
    Logica di escalation multi-fattore.
    IMPORTANTE: sentimento ≠ complessità — sono due dimensioni separate.
    """
    
    # 1. Policy gap — caso non coperto dalle policy attuali
    if case.get("policy_code") == "UNDEFINED" or case.get("policy_gap"):
        return EscalationDecision(
            should_escalate=True,
            trigger=EscalationTrigger.POLICY_GAP,
            reason="Il caso non è coperto dalle policy standard",
            urgency="medium"
        )
    
    # 2. Cliente ad alto valore con problema non risolto
    if case.get("customer_tier") == "enterprise" and case.get("resolution_attempts", 0) >= 2:
        return EscalationDecision(
            should_escalate=True,
            trigger=EscalationTrigger.HIGH_VALUE,
            reason="Cliente Enterprise con problema non risolto dopo 2 tentativi",
            urgency="high"
        )
    
    # 3. Complessità tecnica (indipendente dal sentimento)
    if case.get("technical_complexity_score", 0) > 7:
        return EscalationDecision(
            should_escalate=True,
            trigger=EscalationTrigger.COMPLEXITY,
            reason="Complessità tecnica oltre la capacità del tier 1",
            urgency="medium"
        )
    
    # 4. Sentimento negativo (necessario ma NON sufficiente da solo)
    sentiment = case.get("sentiment_score", 5)
    if sentiment <= 2:
        # Sentimento molto negativo MA problema semplice → gestisci, non escalare
        if case.get("technical_complexity_score", 0) <= 3:
            return EscalationDecision(
                should_escalate=False,
                trigger=EscalationTrigger.SENTIMENT_EXTREME,
                reason="Sentimento negativo ma problema gestibile — calma il cliente",
                urgency="low"
            )
        else:
            return EscalationDecision(
                should_escalate=True,
                trigger=EscalationTrigger.SENTIMENT_EXTREME,
                reason="Sentimento molto negativo E problema complesso",
                urgency="high"
            )
    
    return EscalationDecision(
        should_escalate=False,
        trigger=None,
        reason="Nessun trigger di escalation",
        urgency="none"
    )
```

> NOTE: L'esame testa spesso questa distinzione. Un cliente arrabbiato con un problema semplice NON va sempre escalato — spesso va gestito con empatia a livello 1. Un cliente calmo con un problema impossibile da risolvere a livello 1 VA escalato anche se non è aggressivo.

---

## 6. Error Propagation — Contesto Strutturato vs Errori Generici

Come gli errori si propagano nel sistema dipende da come li strutturi. Errori generici causano cascate di fallimenti; errori strutturati permettono recovery intelligente.

```python
# SBAGLIATO — errori generici causano cascate
def bad_error_handling():
    try:
        result = call_external_api()
        return process(result)
    except Exception as e:
        raise Exception("Something went wrong")  # perde tutto il contesto!

# GIUSTO — errori strutturati permettono recovery
from dataclasses import dataclass

@dataclass
class AgentError:
    error_type: str        # categoria
    message: str           # messaggio human-readable
    context: dict          # contesto specifico dell'errore
    recoverable: bool      # si può recuperare?
    recovery_hint: str     # come recuperare
    original_exception: Exception = None

def structured_error_handling():
    try:
        result = call_external_api()
    except TimeoutError:
        raise AgentError(
            error_type="external_timeout",
            message="API esterna non ha risposto in tempo",
            context={"service": "payment-api", "timeout_ms": 5000},
            recoverable=True,
            recovery_hint="Riprova con un timeout più lungo o usa il servizio di backup"
        )
    except AuthError as e:
        raise AgentError(
            error_type="auth_failure",
            message="Credenziali non valide per il servizio",
            context={"service": "payment-api", "error_code": e.code},
            recoverable=False,
            recovery_hint="Richiedi nuove credenziali all'amministratore"
        )

# Il coordinatore usa le informazioni strutturate per decisioni intelligenti
def coordinator_error_handler(error: AgentError):
    if error.recoverable:
        # Prova recovery locale prima di escalare
        return attempt_local_recovery(error)
    else:
        # Errore non recuperabile → escalation immediata
        return escalate_to_supervisor(error)
```

---

## 7. Local Recovery Prima dell'Escalation

```python
def attempt_local_recovery(error: AgentError, max_attempts: int = 3) -> dict:
    """
    Tenta il recovery locale prima di escalare.
    Pattern: prova varianti → fallback → escalation.
    """
    
    if error.error_type == "external_timeout":
        for attempt in range(max_attempts):
            try:
                # Prova con timeout progressivamente più lungo
                timeout = 5000 * (attempt + 1)
                return call_external_api(timeout=timeout)
            except TimeoutError:
                continue
        
        # Tutti i retry esauriti — prova servizio di backup
        try:
            return call_backup_service()
        except Exception:
            # Backup fallisce → escalazione inevitabile
            return {
                "escalate": True,
                "reason": "Tutti i recovery locali falliti",
                "error": error
            }
    
    elif error.error_type == "data_format":
        # Prova normalizzazione automatica dei dati
        normalized = auto_normalize(error.context.get("raw_data"))
        if normalized:
            return {"recovered": True, "data": normalized}
    
    return {"escalate": True, "reason": "Nessun recovery locale disponibile"}
```

---

## 8. Riferimenti Web

[Long Context Best Practices](https://docs.anthropic.com/en/docs/long-context)
[Context Windows](https://docs.anthropic.com/en/docs/models-overview#model-comparison)
[Agentic Error Handling](https://docs.anthropic.com/en/docs/agents/error-handling)
[Position Bias Research](https://arxiv.org/abs/2307.03172)

---

## QUIZ — Verifica le tue Conoscenze

QUIZ_START
Q: Cos'è il fenomeno "lost in the middle" nei modelli linguistici?
A) Claude dimentica l'inizio della conversazione nelle sessioni lunghe
B) Le informazioni posizionate al centro di un lungo contesto ricevono meno attenzione rispetto a quelle all'inizio e alla fine
C) Claude perde il filo logico dopo molte iterazioni
D) Il contesto viene troncato a partire dal mezzo
ANSWER: B
EXPLANATION: Il fenomeno "lost in the middle" è documentato empiricamente: i transformer prestano più attenzione alle posizioni iniziali (primacy) e finali (recency) del contesto. Informazioni critiche al centro di un documento lungo rischiano di essere trascurate.

Q: Qual è il rischio principale della progressive summarization?
A) Aumenta il costo delle chiamate API
B) È lenta da eseguire
C) È un'operazione lossy — dettagli specifici (numeri, citazioni, ragionamenti intermedi) vengono persi irreversibilmente nel riassunto
D) Non funziona con Claude
ANSWER: C
EXPLANATION: Una volta riassunto il contesto, i dettagli persi non tornano. Il riassunto può approssimare numeri, parafrasare citazioni, o perdere decisioni condizionali. Per sessioni critiche, questo può portare a errori nelle decisioni future.

Q: Il pattern "case facts" serve a:
A) Memorizzare i fatti per riportarli all'utente alla fine
B) Separare i dati immutabili e critici (mai compressi) dalla conversazione comprimibile
C) Creare un database di fatti per consultazioni future
D) Formattare i dati in modo strutturato per l'API
ANSWER: B
EXPLANATION: I "case facts" sono un blocco separato nel system prompt con dati che non devono mai essere persi (customer ID, valori contrattuali, scadenze). Non vengono mai inclusi nel contesto compresso — rimangono sempre presenti.

Q: Un cliente ha un sentimento molto negativo ma un problema semplice. Qual è l'azione corretta?
A) Scalare immediatamente — il sentimento negativo è sempre un trigger di escalation
B) Ignorare il sentimento e risolvere il problema normalmente
C) Gestire empaticamente a livello 1 senza escalare — sentimento negativo da solo non giustifica l'escalation se il problema è gestibile
D) Chiudere il ticket senza risposta per evitare escalation
ANSWER: C
EXPLANATION: Sentimento ≠ complessità. Un cliente arrabbiato con un problema semplice richiede empatia e soluzione rapida a livello 1. L'escalation è appropriata quando il problema SUPERA la capacità di risoluzione del tier corrente, non solo perché il cliente è scontento.

Q: Perché il trimming dell'output dei tool è importante per il context management?
A) L'API ha un limite di dimensione per i tool_result
B) Output molto grandi consumano spazio nel contesto che potrebbe essere usato per messaggi più recenti e pertinenti
C) I tool non possono restituire output più grandi di 1000 caratteri
D) Claude non legge output oltre una certa dimensione
ANSWER: B
EXPLANATION: La finestra di contesto è finita. Un output di bash da 50.000 token per un log di errori lascia molto meno spazio per i messaggi utente successivi e la conversazione. Il trimming intelligente mantiene le parti rilevanti (inizio+fine per log) e scarta il rumore.

Q: Qual è la differenza tra un errore "recoverable" e "non-recoverable" in un sistema agentico?
A) Recoverable significa che il codice è corretto, non-recoverable che c'è un bug
B) Recoverable: l'errore è transitorio e può essere risolto con retry o fallback. Non-recoverable: richiede intervento umano o risorse non disponibili
C) Recoverable è per errori API, non-recoverable per errori di rete
D) Non c'è differenza pratica
ANSWER: B
EXPLANATION: Recoverable (timeout, rate limit) → prova alternative locali prima di escalare. Non-recoverable (credenziali invalide, risorsa non esistente) → escalation immediata senza sprecare retry inutili. La distinzione ottimizza il flusso di error handling.

Q: In quale posizione del contesto è più sicuro mettere informazioni critiche?
A) Al centro del documento, equidistante da inizio e fine
B) All'inizio (per primacy) o alla fine (per recency) del contesto
C) Non importa — Claude legge tutto con uguale attenzione
D) Distribuite uniformemente per evitare saturazione
ANSWER: B
EXPLANATION: Per il fenomeno "lost in the middle", le informazioni alle posizioni iniziali e finali ricevono maggiore attenzione. Il system prompt (inizio assoluto) e gli ultimi messaggi (fine del contesto) sono le posizioni più sicure per informazioni critiche.

Q: Quando dovrebbe avvenire il "local recovery" in un sistema agentico prima dell'escalation?
A) Mai — escalare sempre immediatamente per sicurezza
B) Sempre — l'escalation non dovrebbe mai esistere
C) Quando l'errore è recoverable e ci sono strategie di recovery disponibili (retry, fallback) — prova prima localmente
D) Solo per errori di rete, mai per errori di logica
ANSWER: C
EXPLANATION: Il local recovery è il primo passo per errori recuperabili. Tenta alternative (retry con timeout diverso, servizio di backup, normalizzazione dati) prima di coinvolgere il supervisore. L'escalation ha un costo (tempo, risorse umane) che va giustificato dall'esaurimento delle opzioni locali.

Q: Quale strategia di trimming è più appropriata per output di comandi bash (log file lunghi)?
A) Troncare semplicemente a X caratteri dall'inizio
B) Mantenere solo il mezzo del log
C) Mantenere inizio (header con contesto) e fine (risultato/errore finale) omettendo il mezzo
D) Rimuovere tutte le righe con timestamp
ANSWER: C
EXPLANATION: Per log di bash: l'inizio contiene l'header del comando e il setup, la fine contiene il risultato finale e gli errori. Il mezzo è spesso output ripetitivo intermedio. Mantenere inizio+fine preserva il massimo di informazione rilevante nel minimo spazio.

Q: Perché gli errori generici (raise Exception("Something went wrong")) sono problematici in sistemi agentici?
A) Causano crash immediati del sistema
B) Perdono il contesto specifico dell'errore, impedendo al coordinatore di fare decisioni intelligenti su recovery o escalation
C) Non sono supportati dal Claude Agent SDK
D) Aumentano la latenza del sistema
ANSWER: B
EXPLANATION: Un errore generico dice "qualcosa è andato storto" ma non dice cosa, perché, se è recuperabile, o come risolverlo. Un errore strutturato con tipo, contesto, recoverable flag e recovery_hint permette al coordinatore di scegliere la strategia ottimale automaticamente.
QUIZ_END
