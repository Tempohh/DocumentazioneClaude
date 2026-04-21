# Settimana 11 — Integration & Hands-On Exercises

## Obiettivi della Settimana

Mettere in pratica tutto ciò che hai imparato nelle settimane 1-10 attraverso 4 esercizi pratici completi. Questa settimana non introduce nuovi concetti — integra quelli esistenti in sistemi end-to-end funzionanti. Il primo practice exam da 50 domande chiude la settimana.

[Agent SDK Examples](https://github.com/anthropics/anthropic-sdk-python/tree/main/examples)
[Claude Code Cookbook](https://docs.anthropic.com/en/docs/cookbook)

---

## Esercizio 1: Multi-Tool Agent con Escalation Logic

Costruisci un agente di customer support che gestisce richieste di rimborso con logica di escalation automatica.

```python
import anthropic
import json
from dataclasses import dataclass
from enum import Enum

client = anthropic.Anthropic()

# ─── Strutture Dati ───────────────────────────────────────────────────────────

class TicketStatus(Enum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    ESCALATED = "escalated"
    RESOLVED = "resolved"

@dataclass
class SupportTicket:
    id: str
    customer_id: str
    issue: str
    amount: float
    tier: str
    status: TicketStatus = TicketStatus.OPEN

# ─── Definizione Tool ────────────────────────────────────────────────────────

SUPPORT_TOOLS = [
    {
        "name": "get_customer_info",
        "description": "Recupera informazioni del cliente: piano, storico ordini, tier. Usa per iniziare ogni richiesta.",
        "input_schema": {
            "type": "object",
            "properties": {
                "customer_id": {"type": "string", "description": "ID cliente (formato: CUST-XXXXX)"}
            },
            "required": ["customer_id"]
        }
    },
    {
        "name": "process_refund",
        "description": "Processa un rimborso. LIMITE: $500 per clienti standard, $2000 per premium. Superiori richiedono escalation.",
        "input_schema": {
            "type": "object",
            "properties": {
                "customer_id": {"type": "string"},
                "amount": {"type": "number", "description": "Importo in USD"},
                "reason": {"type": "string", "description": "Motivo del rimborso"}
            },
            "required": ["customer_id", "amount", "reason"]
        }
    },
    {
        "name": "escalate_ticket",
        "description": "Escala il ticket a un supervisor. USA quando: importo > limite, policy gap, problema irrisolvibile a livello 1.",
        "input_schema": {
            "type": "object",
            "properties": {
                "ticket_id": {"type": "string"},
                "reason": {"type": "string", "description": "Motivo dell'escalation"},
                "urgency": {"type": "string", "enum": ["low", "medium", "high", "immediate"]}
            },
            "required": ["ticket_id", "reason", "urgency"]
        }
    },
    {
        "name": "submit_resolution",
        "description": "Chiudi il ticket con la risoluzione. USA come ultimo step dopo aver gestito la richiesta.",
        "input_schema": {
            "type": "object",
            "properties": {
                "ticket_id": {"type": "string"},
                "resolution": {"type": "string", "description": "Descrizione della risoluzione"},
                "customer_message": {"type": "string", "description": "Messaggio per il cliente"}
            },
            "required": ["ticket_id", "resolution", "customer_message"]
        }
    }
]

# ─── Simulazione Database ────────────────────────────────────────────────────

CUSTOMER_DB = {
    "CUST-001": {"name": "Mario Rossi", "tier": "standard", "orders": 5},
    "CUST-002": {"name": "Laura Bianchi", "tier": "premium", "orders": 47},
    "CUST-003": {"name": "Tech Corp SRL", "tier": "enterprise", "orders": 230}
}

ESCALATION_LIMITS = {"standard": 500, "premium": 2000, "enterprise": float("inf")}

def execute_tool(tool_name: str, tool_input: dict, ticket: SupportTicket) -> str:
    if tool_name == "get_customer_info":
        customer = CUSTOMER_DB.get(tool_input["customer_id"], {})
        if not customer:
            return json.dumps({"error": "Cliente non trovato"})
        return json.dumps(customer)
    
    elif tool_name == "process_refund":
        customer = CUSTOMER_DB.get(tool_input["customer_id"], {})
        tier = customer.get("tier", "standard")
        limit = ESCALATION_LIMITS[tier]
        amount = tool_input["amount"]
        
        if amount > limit:
            return json.dumps({
                "status": "blocked",
                "reason": f"Importo ${amount} supera il limite ${limit} per tier {tier}",
                "requires_escalation": True
            })
        
        # Processa il rimborso
        return json.dumps({"status": "success", "refund_id": f"REF-{hash(str(tool_input))%10000:04d}", "amount": amount})
    
    elif tool_name == "escalate_ticket":
        ticket.status = TicketStatus.ESCALATED
        return json.dumps({"status": "escalated", "queue": "supervisor_review", 
                           "eta": "2-4 ore lavorative"})
    
    elif tool_name == "submit_resolution":
        ticket.status = TicketStatus.RESOLVED
        return json.dumps({"status": "resolved", "ticket_id": tool_input["ticket_id"]})
    
    return json.dumps({"error": f"Tool {tool_name} non implementato"})

# ─── Agente Principale ───────────────────────────────────────────────────────

SYSTEM_PROMPT = """Sei un agente di customer support esperto.

WORKFLOW:
1. Recupera info cliente con get_customer_info
2. Analizza la richiesta
3. Se rimborso → controlla limite → processa o escala
4. Chiudi sempre con submit_resolution

REGOLE:
- Standard: max $500 rimborso automatico
- Premium: max $2000
- Enterprise: illimitato
- Rimborso bloccato → SEMPRE usa escalate_ticket con urgency appropriata
"""

def run_support_agent(ticket: SupportTicket) -> str:
    messages = [{
        "role": "user",
        "content": f"Ticket #{ticket.id}: Cliente {ticket.customer_id} richiede rimborso di ${ticket.amount} per: {ticket.issue}"
    }]
    
    for _ in range(10):  # guardrail iterazioni
        response = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=2048,
            system=SYSTEM_PROMPT,
            tools=SUPPORT_TOOLS,
            messages=messages
        )
        
        if response.stop_reason == "end_turn":
            return response.content[0].text if response.content else "Completato"
        
        if response.stop_reason == "tool_use":
            messages.append({"role": "assistant", "content": response.content})
            results = []
            for block in response.content:
                if block.type == "tool_use":
                    result = execute_tool(block.name, block.input, ticket)
                    results.append({"type": "tool_result", "tool_use_id": block.id, "content": result})
            messages.append({"role": "user", "content": results})
    
    return "Errore: limite iterazioni raggiunto"

# Test
if __name__ == "__main__":
    # Test 1: rimborso normale
    ticket1 = SupportTicket("T-001", "CUST-001", "prodotto difettoso", 150.0, "standard")
    print("Test 1 (standard, $150):", run_support_agent(ticket1))
    print("Status:", ticket1.status)
    
    # Test 2: rimborso che richiede escalation
    ticket2 = SupportTicket("T-002", "CUST-001", "servizio non erogato", 750.0, "standard")
    print("\nTest 2 (standard, $750 → escalation):", run_support_agent(ticket2))
    print("Status:", ticket2.status)
```

---

## Esercizio 2: Claude Code Team Workflow Configuration

Setup completo di CLAUDE.md per un team di 3 sviluppatori con ruoli diversi.

```markdown
# CLAUDE.md — Team Configuration

## Progetto: E-Commerce API v2
Stack: FastAPI 0.110, PostgreSQL 16, Redis 7, Docker

@import .claude/rules/python-style.md
@import .claude/rules/api-conventions.md
@import .claude/rules/security.md
@import .claude/rules/git-workflow.md

## Comandi Rapidi del Team
- Test: `pytest tests/ -x --tb=short`
- Format: `black . && isort .`
- Lint: `ruff check .`
- Type check: `mypy src/`
- Run dev: `uvicorn src.main:app --reload`
```

```markdown
<!-- .claude/rules/api-conventions.md -->
---
globs: ["src/api/**/*.py", "tests/test_api_*.py"]
---

## Convenzioni API

- Tutti gli endpoint sono versioned: /api/v1/, /api/v2/
- Response sempre con envelope: {"data": ..., "meta": {"page": ..., "total": ...}}
- Errori: {"error": {"code": "RESOURCE_NOT_FOUND", "message": "...", "details": {}}}
- HTTP status codes: 200 OK, 201 Created, 400 Bad Request, 401 Unauth, 403 Forbidden, 404 Not Found, 422 Validation, 500 Internal
- Rate limiting: 100 req/min per IP, 1000 req/min per API key autenticata
```

```markdown
<!-- .claude/skills/generate-endpoint.md -->
---
description: Genera un endpoint FastAPI completo con test e schema Pydantic
context: fork
allowed-tools: [Read, Write, Bash]
argument-hint: "nome_risorsa (es: product, order, user)"
---

Genera endpoint CRUD completo per: $ARGUMENTS

1. Leggi la struttura esistente in src/api/
2. Crea src/api/$ARGUMENTS.py con:
   - Pydantic schemas (Create, Update, Response)
   - CRUD endpoints (GET /, GET /{id}, POST /, PUT /{id}, DELETE /{id})
   - Dipendenze auth e database
3. Crea tests/test_api_$ARGUMENTS.py con test per ogni endpoint
4. Aggiorna src/api/__init__.py per includere il nuovo router
5. Verifica con: pytest tests/test_api_$ARGUMENTS.py -v
```

---

## Esercizio 3: Structured Data Extraction Pipeline

```python
import anthropic
from pydantic import BaseModel, field_validator
from typing import Optional
import json

client = anthropic.Anthropic()

class InvoiceData(BaseModel):
    invoice_number: str
    date: str  # ISO format: YYYY-MM-DD
    vendor_name: str
    vendor_vat: Optional[str] = None  # Partita IVA
    total_amount: float
    vat_amount: float
    net_amount: float
    items: list[dict]
    
    @field_validator("total_amount", "vat_amount", "net_amount")
    @classmethod
    def validate_amounts(cls, v):
        if v < 0:
            raise ValueError("Gli importi non possono essere negativi")
        return round(v, 2)
    
    @field_validator("date")
    @classmethod
    def validate_date(cls, v):
        from datetime import datetime
        try:
            datetime.strptime(v, "%Y-%m-%d")
        except ValueError:
            raise ValueError("Data deve essere in formato YYYY-MM-DD")
        return v

EXTRACTION_TOOL = {
    "name": "submit_invoice",
    "description": "Sottometti i dati estratti dalla fattura. USA SEMPRE questo tool.",
    "input_schema": InvoiceData.model_json_schema()
}

def extract_invoice(invoice_text: str, max_retries: int = 3) -> InvoiceData:
    messages = [{
        "role": "user",
        "content": f"Estrai tutti i dati da questa fattura:\n\n{invoice_text}"
    }]
    
    for attempt in range(max_retries):
        response = client.messages.create(
            model="claude-sonnet-4-6",
            tools=[EXTRACTION_TOOL],
            tool_choice={"type": "tool", "name": "submit_invoice"},
            messages=messages
        )
        
        tool_block = next(b for b in response.content if b.type == "tool_use")
        
        try:
            invoice = InvoiceData(**tool_block.input)
            
            # Validazione cross-field: net + vat deve essere ≈ total
            if abs(invoice.net_amount + invoice.vat_amount - invoice.total_amount) > 0.02:
                raise ValueError(
                    f"Inconsistenza importi: {invoice.net_amount} + {invoice.vat_amount} "
                    f"≠ {invoice.total_amount}"
                )
            
            return invoice
        
        except Exception as e:
            if attempt < max_retries - 1:
                messages.append({"role": "assistant", "content": response.content})
                messages.append({
                    "role": "user",
                    "content": [{"type": "tool_result", "tool_use_id": tool_block.id,
                                 "content": f"ERRORE: {str(e)}. Correggi e riprova.", "is_error": True}]
                })
    
    raise RuntimeError("Impossibile estrarre dati validi dalla fattura")

# Test con fattura di esempio
SAMPLE_INVOICE = """
FATTURA N. 2025/0042
Data: 15/01/2025

FORNITORE: Tech Solutions SRL
P.IVA: IT12345678901

ARTICOLI:
- Licenza Software Pro: €400,00
- Supporto annuale: €100,00

Imponibile: €500,00
IVA 22%: €110,00
TOTALE: €610,00
"""

invoice = extract_invoice(SAMPLE_INVOICE)
print(f"Estratto: {invoice.vendor_name} — €{invoice.total_amount}")
```

---

## Esercizio 4: Multi-Agent Research Pipeline

```python
import asyncio
import anthropic

client = anthropic.Anthropic()

RESEARCHER_SYSTEM = "Sei un ricercatore esperto. Trova informazioni accurate e cita le fonti."
ANALYST_SYSTEM = "Sei un analista. Identifica pattern, trend e insights dai dati."
WRITER_SYSTEM = "Sei un copywriter. Scrivi report chiari, strutturati e professionali."

def run_agent(system: str, task: str, model: str = "claude-sonnet-4-6") -> str:
    response = client.messages.create(
        model=model,
        max_tokens=2048,
        system=system,
        messages=[{"role": "user", "content": task}]
    )
    return response.content[0].text

async def research_pipeline(topic: str) -> str:
    """
    Pipeline multi-agent per ricerca e analisi.
    Fase 1: Ricerca parallela su 3 aspetti
    Fase 2: Analisi integrata (sequenziale, dipende dalla fase 1)
    Fase 3: Report finale
    """
    
    print(f"Avvio pipeline per: {topic}")
    
    # FASE 1: Ricerca parallela (3 subagenti simultanei)
    research_tasks = [
        asyncio.to_thread(run_agent, RESEARCHER_SYSTEM,
            f"Ricerca le basi tecnologiche di: {topic}. Elenca fatti chiave con fonti."),
        asyncio.to_thread(run_agent, RESEARCHER_SYSTEM,
            f"Ricerca le applicazioni pratiche di: {topic}. Esempi reali del 2024-2025."),
        asyncio.to_thread(run_agent, RESEARCHER_SYSTEM,
            f"Ricerca i trend futuri e sfide di: {topic}. Prospettive per i prossimi 2 anni.")
    ]
    
    print("Fase 1: Ricerca parallela in corso...")
    tech_research, apps_research, trends_research = await asyncio.gather(*research_tasks)
    print("Fase 1 completata.")
    
    # FASE 2: Analisi (sequenziale — dipende dalla fase 1)
    combined_research = f"""
RICERCA TECNOLOGICA:
{tech_research}

APPLICAZIONI PRATICHE:
{apps_research}

TREND E SFIDE:
{trends_research}
"""
    
    print("Fase 2: Analisi integrata...")
    analysis = await asyncio.to_thread(
        run_agent, ANALYST_SYSTEM,
        f"Analizza questa ricerca su '{topic}' e identifica:\n"
        f"1. I 3 insight più importanti\n"
        f"2. Opportunità principali\n"
        f"3. Rischi e sfide\n\n{combined_research}",
        "claude-opus-4-7"  # modello più potente per l'analisi
    )
    
    # FASE 3: Report finale
    print("Fase 3: Generazione report...")
    report = await asyncio.to_thread(
        run_agent, WRITER_SYSTEM,
        f"Scrivi un report professionale su '{topic}' basandoti su:\n\n"
        f"RICERCA: {combined_research}\n\n"
        f"ANALISI: {analysis}\n\n"
        f"Struttura: Executive Summary, Contesto, Findings, Raccomandazioni."
    )
    
    return report

# Esegui
if __name__ == "__main__":
    topic = "Sistemi Multi-Agent con Claude AI nel 2025"
    final_report = asyncio.run(research_pipeline(topic))
    
    with open("research_report.md", "w") as f:
        f.write(final_report)
    
    print(f"\nReport salvato in research_report.md ({len(final_report)} chars)")
```

---

## Preparazione al Practice Exam

Prima di fare il Practice Exam 1 (50 domande), assicurati di:

- Rivedere gli anti-pattern di tutte le settimane 1-10
- Avere chiara la distinzione: enforcement prompt vs programmatico
- Sapere quando usare: sincrono vs batch, plan mode vs diretta, fork_session vs sessione normale
- Capire i 5 domini e il loro peso relativo

[Practice Exam 1 — 50 domande](https://claudecertifications.com/claude-certified-architect/practice-exam)

---

## QUIZ — Verifica le tue Conoscenze (Integrazione)

QUIZ_START
Q: In un sistema di customer support con logica di escalation, un cliente premium richiede un rimborso di $1500. Qual è l'azione corretta?
A) Escalare immediatamente — $1500 è sempre troppo
B) Processare automaticamente — il limite premium è $2000
C) Chiedere approvazione manuale prima di processare
D) Rifiutare il rimborso
ANSWER: B
EXPLANATION: Il limite per clienti premium è $2000. Un rimborso di $1500 è sotto il limite — viene processato automaticamente senza escalation. Escalare sarebbe un errore che rallenta inutilmente il processo per il cliente.

Q: In una pipeline multi-agent, la Fase 2 (analisi) dipende dai risultati della Fase 1 (ricerca). Come si struttura l'esecuzione?
A) Fase 1 e Fase 2 in parallelo per massimizzare la performance
B) Fase 1 sequenziale, poi Fase 2 sequenziale
C) Fase 1 in parallelo (i ricercatori sono indipendenti tra loro), poi Fase 2 sequenziale dopo che tutti i risultati della Fase 1 sono pronti
D) Usa sempre asyncio.gather per entrambe le fasi
ANSWER: C
EXPLANATION: I task della Fase 1 (tech, apps, trends) sono indipendenti tra loro → parallelo. La Fase 2 dipende da TUTTI i risultati della Fase 1 → sequenziale dopo il gather. Questa struttura minimizza la latenza totale.

Q: In una data extraction pipeline con Pydantic, perché validare che net_amount + vat_amount ≈ total_amount?
A) È richiesto dalla normativa fiscale italiana
B) È una validazione cross-field che rileva errori di estrazione che i singoli field validator non possono rilevare
C) Per arrotondare automaticamente gli importi
D) Non è necessario — Pydantic valida automaticamente la coerenza
ANSWER: B
EXPLANATION: I validator sui singoli campi validano ogni campo indipendentemente. La coerenza matematica tra campi correlati richiede una validazione cross-field separata. Senza questa, potresti estrarre net=500, vat=100, total=700 — tutti validi singolarmente ma incoerenti insieme.

Q: Nel Claude Code team workflow, perché usare @import invece di un unico CLAUDE.md monolitico?
A) @import è più veloce da processare
B) Permette a persone diverse di gestire moduli diversi (security team → security.md, QA → testing.md) e aggiornamenti modulari senza toccare il file principale
C) Il file CLAUDE.md ha un limite di dimensione
D) È obbligatorio per i progetti team
ANSWER: B
EXPLANATION: La modularizzazione via @import separa le responsabilità: ogni team può aggiornare le proprie regole senza conflitti di merge. Il CLAUDE.md principale rimane stabile mentre i moduli evolvono indipendentemente.

Q: Nel Esercizio 1, il PreToolUse hook per i rimborsi controlla il limite PRIMA di eseguire il tool. Qual è il vantaggio rispetto al controllo DENTRO il tool?
A) Non c'è differenza — entrambi producono lo stesso risultato
B) Il hook blocca l'esecuzione del tool completamente, garantendo che nessun codice di pagamento venga eseguito — è enforcement a livello di sistema, non applicativo
C) Il hook è più veloce
D) Il tool non può fare controlli di questo tipo
ANSWER: B
EXPLANATION: Un controllo dentro il tool si esegue quando il tool è già stato invocato. Il hook PreToolUse interviene PRIMA dell'invocazione — nessun codice del tool viene eseguito. Per operazioni finanziarie, questa distinzione è importante per l'audit trail e la sicurezza.

Q: Perché il "writer" nel pipeline multi-agent usa un modello diverso (o la stessa chiamata del researcher)?
A) I writer hanno bisogno di modelli più lenti
B) Non cambia — tutti gli agenti devono usare lo stesso modello
C) Diversi agenti con diversi requisiti cognitivi possono usare modelli di diversa capacità per ottimizzare il rapporto qualità/costo
D) È un requisito dell'Agent SDK
ANSWER: C
EXPLANATION: Il researcher raccoglie fatti (task medio) → Sonnet. L'analyst integra informazioni complesse (task hard) → Opus. Il writer produce testo strutturato (task medio) → Sonnet. Ottimizzare il modello per ogni ruolo riduce i costi senza sacrificare qualità.

Q: Cosa succede se il tool "submit_invoice" fallisce la validazione cross-field (net + vat ≠ total)?
A) Il sistema accetta i dati con un warning
B) Viene sollevato un errore che diventa un tool_result con is_error:true, fornendo a Claude il messaggio specifico per correggere
C) Il pipeline si interrompe definitivamente
D) Viene usato il valore medio come total
ANSWER: B
EXPLANATION: L'errore di validazione viene catturato, formattato come messaggio specifico, e passato a Claude come tool_result con is_error:true. Claude riceve "Inconsistenza: 500 + 100 ≠ 700" e corregge l'estrazione nel tentativo successivo.

Q: Nella skill "generate-endpoint" con context:fork, perché è importante l'isolamento?
A) Per evitare che la skill modifichi file non correlati all'endpoint
B) Per velocizzare l'esecuzione
C) Non è importante — è solo una preferenza stilistica
D) È obbligatorio per le skill che usano Bash
ANSWER: A
EXPLANATION: context:fork crea un contesto isolato. La skill non vede la storia della conversazione principale e lavora in un "sandbox". Se commette errori o crea file sbagliati, non influenza la sessione principale. Particolarmente utile per operazioni di scrittura.

Q: Nel research pipeline, asyncio.gather viene usato per:
A) Sincronizzare l'accesso al database
B) Eseguire i 3 task di ricerca in parallelo e aspettare che tutti completino prima di procedere all'analisi
C) Gestire gli errori di rete
D) Limitare il numero di chiamate API concorrenti
ANSWER: B
EXPLANATION: asyncio.gather(task1, task2, task3) avvia tutti e tre i task contemporaneamente e restituisce quando tutti completano. I risultati sono nell'ordine dei task, non di completamento. Questo riduce la latenza totale da 3*T a ~T(più lento).

Q: Perché l'analisi nel multi-agent pipeline usa claude-opus-4-7 invece di claude-sonnet-4-6?
A) Solo Opus può processare input multipli
B) Il task di analisi richiede ragionamento più profondo — sintetizzare 3 ricerche e identificare insight richiede più capacità del semplice riassunto
C) È obbligatorio per task asincroni
D) Sonnet non può ricevere input lunghi
ANSWER: B
EXPLANATION: La scelta del modello deve riflettere la complessità del task. Raccogliere fatti (researcher) è relativamente meccanico → Sonnet. Sintetizzare ricerche multiple, identificare pattern e produrre insight di qualità (analyst) beneficia della maggiore capacità di Opus.
QUIZ_END
