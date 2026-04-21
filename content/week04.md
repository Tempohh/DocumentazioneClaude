# Settimana 4 — Tool Design & MCP

## Obiettivi della Settimana

Progettare tool che Claude usa in modo efficace, scrivere descrizioni che minimizzano gli errori, gestire gli errori in modo strutturato, configurare MCP server sia localmente che in team, e capire quali tool built-in di Claude Code sono disponibili.

[Tool Use Guide](https://docs.anthropic.com/en/docs/tool-use)
[MCP Documentation](https://modelcontextprotocol.io/docs)
[MCP GitHub](https://github.com/modelcontextprotocol)

---

## 1. Anatomy di un Tool Ben Progettato

Un tool mal descritto è peggio di nessun tool: Claude non sa quando usarlo, come usarlo, o cosa aspettarsi come risposta. Ogni campo del tool schema ha un impatto concreto sulla qualità delle chiamate.

```python
# Tool SCARSAMENTE descritto — Claude farà errori
BAD_TOOL = {
    "name": "search",
    "description": "Cerca cose",  # troppo vago
    "input_schema": {
        "type": "object",
        "properties": {
            "q": {"type": "string"}  # nome criptico, nessuna descrizione
        }
    }
}

# Tool BEN descritto — Claude lo usa correttamente
GOOD_TOOL = {
    "name": "search_products",
    "description": (
        "Cerca prodotti nel catalogo usando testo libero. "
        "Usa questo tool quando l'utente chiede informazioni su prodotti specifici, "
        "vuole confrontare articoli, o cerca qualcosa per nome/categoria. "
        "NON usare per ricerche di prezzo (usa get_price invece) o per inventario (usa check_stock)."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Testo di ricerca. Esempi: 'scarpe running Nike', 'laptop 16GB RAM', 'cuffie bluetooth under 100€'"
            },
            "category": {
                "type": "string",
                "enum": ["electronics", "clothing", "sports", "home", "all"],
                "description": "Filtra per categoria. Usa 'all' se non specificato dall'utente."
            },
            "max_results": {
                "type": "integer",
                "description": "Numero massimo di risultati (default: 10, max: 50)",
                "default": 10,
                "minimum": 1,
                "maximum": 50
            }
        },
        "required": ["query"]
    }
}
```

---

## 2. Best Practice per le Descrizioni dei Tool

Cinque regole pratiche per descrizioni che funzionano:

### Regola 1: Spiega QUANDO usarlo (e quando no)

```python
"description": (
    "Recupera il profilo completo di un cliente dal CRM. "
    "USA quando: l'utente chiede informazioni su un cliente specifico per ID/email. "
    "NON USARE per: ricerche per nome (usa search_customers), "
    "statistiche aggregate (usa get_analytics), o per verificare se un cliente esiste (usa customer_exists)."
)
```

### Regola 2: Dai esempi concreti nei parametri

```python
"properties": {
    "date_range": {
        "type": "string",
        "description": (
            "Periodo di tempo in formato ISO8601. "
            "Esempi: '2025-01-01/2025-01-31' (gennaio), "
            "'2024-Q4' (quarto trimestre 2024), "
            "'last_30_days' (ultimi 30 giorni)"
        )
    }
}
```

### Regola 3: Documenta gli edge case

```python
"description": (
    "Calcola il totale dell'ordine incluse tasse e sconti. "
    "NOTA: Se il carrello è vuoto, ritorna 0. "
    "Se l'utente non ha un profilo fiscale, usa l'aliquota standard del 22%. "
    "Per ordini internazionali (country != 'IT'), non applicare IVA."
)
```

### Regola 4: Specifica il formato dell'output

```python
"description": (
    "Genera un report PDF dell'ordine. "
    "RITORNA: URL del file PDF generato (stringa), "
    "oppure null se la generazione fallisce. "
    "Il PDF è disponibile per 24 ore dall'URL restituito."
)
```

### Regola 5: Mantieni il numero di tool gestibile

```python
# SBAGLIATO: 20 tool specifici creano confusione
tools = [get_customer_name, get_customer_email, get_customer_phone,
         get_customer_address, get_customer_orders, ...]  # troppi

# GIUSTO: tool coesi con parametri che specializzano il comportamento
tools = [
    get_customer_profile,  # tutti i dati cliente
    get_order_details,     # tutti i dati ordine
    update_customer,       # qualsiasi update cliente
    search_catalog,        # ricerca prodotti
]
# Max 4-5 tool per agente in scenari standard
```

---

## 3. Risposte di Errore Strutturate

Quando un tool fallisce, il formato della risposta di errore è cruciale. Claude deve capire se l'errore è transitorio (retry), permanente (escalation), o un errore dell'utente (feedback).

```python
def search_products(query: str, category: str = "all") -> dict:
    """Tool con gestione errori strutturata."""
    try:
        results = database.search(query, category)
        return {
            "success": True,
            "results": results,
            "count": len(results)
        }
    
    except DatabaseConnectionError as e:
        return {
            "isError": True,
            "errorCategory": "infrastructure",
            "errorCode": "DB_CONNECTION_FAILED",
            "message": "Database temporaneamente non disponibile",
            "isRetryable": True,           # Claude può riprovare
            "retryAfterSeconds": 5,
            "details": str(e)
        }
    
    except InvalidQueryError as e:
        return {
            "isError": True,
            "errorCategory": "client_error",
            "errorCode": "INVALID_QUERY",
            "message": f"Query non valida: {e.reason}",
            "isRetryable": False,          # Non ha senso riprovare
            "suggestion": "Usa solo caratteri alfanumerici nella query",
            "details": str(e)
        }
    
    except RateLimitError:
        return {
            "isError": True,
            "errorCategory": "rate_limit",
            "errorCode": "RATE_LIMIT_EXCEEDED",
            "message": "Limite di richieste superato",
            "isRetryable": True,
            "retryAfterSeconds": 60
        }
```

```python
# Come Claude usa le informazioni di errore strutturate
# (questo è il tipo di ragionamento che Claude fa internamente)

# Se isError=True e isRetryable=True → Claude aspetta e riprova
# Se isError=True e isRetryable=False → Claude informa l'utente dell'errore permanente
# Se isError=True e errorCategory="client_error" → Claude chiede all'utente di correggere l'input
```

> NOTE: I campi `isError`, `errorCategory`, e `isRetryable` non sono standard API — sono convenzioni che tu definisci nel tuo tool schema e nelle descrizioni. Documentali chiaramente nella descrizione del tool così Claude sa come interpretarli.

---

## 4. Distribuzione dei Tool — Scoped Access

Non tutti gli agenti devono avere accesso a tutti i tool. Il principio del **least privilege** si applica anche ai tool.

```python
# Configurazione errata: tutti i tool a tutti gli agenti
all_tools = [
    search_products, get_customer_data, process_payment,
    delete_account, admin_override, export_database
]

# Ogni agente riceve solo i tool strettamente necessari
CUSTOMER_SERVICE_AGENT_TOOLS = [
    search_products,    # per rispondere a domande su prodotti
    get_order_status,   # per verificare ordini
    create_ticket,      # per aprire segnalazioni
]

BILLING_AGENT_TOOLS = [
    get_invoice,        # per recuperare fatture
    process_refund,     # per rimborsi (con hook di autorizzazione)
    update_payment,     # per aggiornare metodi di pagamento
]

ADMIN_AGENT_TOOLS = [
    *CUSTOMER_SERVICE_AGENT_TOOLS,
    *BILLING_AGENT_TOOLS,
    delete_account,     # solo admin
    export_report,      # solo admin
]
```

---

## 5. MCP — Model Context Protocol

MCP è il protocollo standard per connettere Claude a sistemi esterni (database, API, file system, ecc.). È più robusto e scalabile di definire tool manualmente.

### Cos'è MCP

MCP definisce come un **MCP server** espone tool, risorse e prompt a Claude. Claude (il client) si connette al server e ottiene automaticamente la lista dei tool disponibili.

```
Claude (Client) ←→ MCP Protocol ←→ MCP Server ←→ Database/API/File System
```

### Configurazione locale — .mcp.json

```json
{
  "mcpServers": {
    "postgres": {
      "command": "npx",
      "args": ["-y", "@modelcontextprotocol/server-postgres"],
      "env": {
        "POSTGRES_CONNECTION_STRING": "postgresql://localhost:5432/mydb"
      }
    },
    "filesystem": {
      "command": "npx",
      "args": ["-y", "@modelcontextprotocol/server-filesystem", "/home/user/projects"]
    },
    "github": {
      "command": "npx",
      "args": ["-y", "@modelcontextprotocol/server-github"],
      "env": {
        "GITHUB_PERSONAL_ACCESS_TOKEN": "${GITHUB_TOKEN}"
      }
    }
  }
}
```

### Configurazione globale — ~/.claude.json (o ~/.claude/settings.json)

```json
{
  "mcpServers": {
    "shared-db": {
      "command": "python",
      "args": ["-m", "my_mcp_server"],
      "env": {
        "DB_URL": "postgresql://prod-server:5432/shared_db",
        "API_KEY": "${SHARED_DB_API_KEY}"
      }
    }
  }
}
```

> NOTE: `.mcp.json` nella directory del progetto è per tool specifici del progetto. `~/.claude.json` è per tool globali usati in tutti i progetti. Se lo stesso server è in entrambi, quello locale ha precedenza.

---

## 6. Costruire un MCP Server Personalizzato

```python
# server.py — MCP server minimale in Python
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp import types

app = Server("my-company-tools")

@app.list_tools()
async def list_tools() -> list[types.Tool]:
    """Espone la lista dei tool disponibili."""
    return [
        types.Tool(
            name="get_employee_info",
            description=(
                "Recupera informazioni su un dipendente dal sistema HR. "
                "USA per: verificare ruolo, team, manager, contatti. "
                "NON USA per: dati stipendiali (usa payroll_system)."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "employee_id": {
                        "type": "string",
                        "description": "ID dipendente (formato: EMP-XXXXX)"
                    }
                },
                "required": ["employee_id"]
            }
        )
    ]

@app.call_tool()
async def call_tool(name: str, arguments: dict) -> list[types.TextContent]:
    """Esegue il tool richiesto."""
    if name == "get_employee_info":
        emp_id = arguments["employee_id"]
        # Query al database HR
        employee = hr_database.get_employee(emp_id)
        
        if not employee:
            return [types.TextContent(
                type="text",
                text=f"Dipendente {emp_id} non trovato nel sistema HR"
            )]
        
        return [types.TextContent(
            type="text",
            text=f"Nome: {employee.name}\nRuolo: {employee.role}\nTeam: {employee.team}"
        )]

async def main():
    async with stdio_server() as (read_stream, write_stream):
        await app.run(read_stream, write_stream, app.create_initialization_options())

if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
```

```json
// .mcp.json — collega il server personalizzato
{
  "mcpServers": {
    "hr-tools": {
      "command": "python",
      "args": ["server.py"]
    }
  }
}
```

---

## 7. Tool Built-in di Claude Code

Claude Code ha tool built-in che non devi configurare — sono sempre disponibili nell'ambiente di sviluppo.

| Tool | Scopo | Esempio d'uso |
|------|-------|---------------|
| `Read` | Legge file | `Read("src/main.py")` |
| `Write` | Scrive/crea file | `Write("output.txt", content)` |
| `Edit` | Modifica parti di file | `Edit(file, old_text, new_text)` |
| `Bash` | Esegue comandi shell | `Bash("pytest tests/")` |
| `Grep` | Cerca pattern in file | `Grep("pattern", "src/")` |
| `Glob` | Lista file per pattern | `Glob("src/**/*.py")` |
| `WebFetch` | Recupera URL | `WebFetch("https://...")` |

```python
# Esempio: agente che usa tool built-in per analizzare un codebase
def analyze_codebase():
    # 1. Trova tutti i file Python
    py_files = Glob("src/**/*.py")
    
    # 2. Cerca pattern specifici
    todo_items = Grep("# TODO", "src/")
    
    # 3. Leggi un file specifico
    main_content = Read("src/main.py")
    
    # 4. Esegui test
    test_result = Bash("pytest tests/ -v")
    
    # 5. Scrivi il report
    Write("analysis_report.md", generate_report(py_files, todo_items, test_result))
```

---

## 8. Riferimenti Web

[Tool Use — Input Schema](https://docs.anthropic.com/en/docs/tool-use#defining-tools)
[MCP Official Docs](https://modelcontextprotocol.io)
[MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk)
[Claude Code Built-in Tools](https://docs.anthropic.com/en/docs/claude-code/tools)
[MCP Server Examples](https://github.com/modelcontextprotocol/servers)

---

## QUIZ — Verifica le tue Conoscenze

QUIZ_START
Q: Qual è il problema principale di avere 20+ tool specifici per un agente?
A) L'API non supporta più di 10 tool per chiamata
B) Claude si confonde sulla scelta del tool corretto e la latenza aumenta per il processing dello schema
C) I tool non possono comunicare tra loro
D) Il costo per chiamata aumenta esponenzialmente
ANSWER: B
EXPLANATION: Troppi tool granulari creano confusione: Claude deve scegliere tra opzioni molto simili e spesso sceglie quello sbagliato. Il best practice è 4-5 tool coesi per agente, con parametri che specializzano il comportamento.

Q: Nel formato di risposta errore strutturato, cosa indica "isRetryable: true"?
A) Che il tool può essere chiamato di nuovo con gli stessi parametri
B) Che l'errore è transitorio e ha senso riprovare la chiamata
C) Che Claude deve chiedere all'utente di riprovare
D) Che il sistema fa automaticamente 3 retry
ANSWER: B
EXPLANATION: isRetryable=true indica che l'errore è probabilmente transitorio (es. database momentaneamente offline, rate limit). Claude può ritentare dopo un delay. isRetryable=false indica un errore permanente (query invalida, risorsa non trovata) dove il retry non ha senso.

Q: Qual è la differenza tra .mcp.json e ~/.claude.json per la configurazione MCP?
A) Non c'è differenza — sono intercambiabili
B) .mcp.json è per server MCP di progetto (locali al repo); ~/.claude.json è per server MCP globali usati in tutti i progetti
C) .mcp.json è per Windows, ~/.claude.json è per Linux/Mac
D) .mcp.json definisce i tool, ~/.claude.json definisce le credenziali
ANSWER: B
EXPLANATION: La differenza è di scope. .mcp.json nel directory del progetto definisce MCP server specifici per quel progetto. ~/.claude.json o ~/.claude/settings.json definisce server globali disponibili in tutti i progetti.

Q: Perché è importante documentare il formato di output di un tool nella sua descrizione?
A) Per far funzionare il JSON schema
B) Non è importante — Claude deduce il formato dall'output
C) Perché Claude usa questa informazione per processare il risultato correttamente e riconoscere errori vs successi
D) Solo per documentazione umana, Claude non legge la descrizione
ANSWER: C
EXPLANATION: Claude legge la descrizione per capire cosa aspettarsi. Se sai che il tool restituisce un URL o null, documentarlo aiuta Claude a gestire entrambi i casi. Se non lo documenti, Claude potrebbe interpretare null come un errore o viceversa.

Q: Qual è il principio del "least privilege" applicato ai tool degli agenti?
A) Usare il minor numero possibile di tool
B) Ogni agente riceve solo i tool strettamente necessari per il suo ruolo, non l'accesso completo a tutti i tool del sistema
C) I tool devono avere la descrizione più breve possibile
D) Usare modelli più leggeri per agenti con pochi tool
ANSWER: B
EXPLANATION: Come nella sicurezza informatica, ogni agente deve avere solo i permessi necessari. Un agente di customer service non dovrebbe avere accesso a tool di cancellazione account o export del database. Questo riduce l'impatto di errori e vulnerabilità.

Q: In un MCP server Python, cosa deve restituire la funzione decorata con @app.list_tools()?
A) Una stringa JSON con i tool
B) Una lista di oggetti types.Tool con name, description e inputSchema
C) Un dizionario Python con i nomi dei tool come chiavi
D) La lista delle funzioni Python esportate
ANSWER: B
EXPLANATION: list_tools() deve restituire una lista di types.Tool objects. Ogni tool ha: name (identificatore), description (come Claude decide quando usarlo), e inputSchema (JSON Schema che valida l'input).

Q: Qual è il vantaggio degli esempi concreti nei campi description dei parametri?
A) Aumentano la velocità di processing dell'API
B) Riducono il numero di tool necessari
C) Guidano Claude a formattare l'input correttamente, riducendo errori di chiamata
D) Sono obbligatori per il JSON Schema validation
ANSWER: C
EXPLANATION: Gli esempi mostrano a Claude il formato atteso in modo concreto. "Esempi: '2025-01-01/2025-01-31' (gennaio)" è molto più efficace di "formato ISO8601" per ridurre errori di formattazione nelle chiamate.

Q: Qual è il tool built-in di Claude Code per cercare pattern regex nei file?
A) Search
B) Find
C) Grep
D) Scan
ANSWER: C
EXPLANATION: Grep è il tool built-in per cercare pattern regex nei file del progetto. È equivalente al comando grep di Unix ma integrato nel sistema di tool di Claude Code.

Q: Un tool che gestisce pagamenti dovrebbe avere quale campo nel suo error response per indicare che l'operazione deve essere approvata manualmente?
A) "requires_approval": true
B) "isError": true con "errorCategory": "authorization_required"
C) "block_reason": "approval needed"
D) Il tool non dovrebbe mai fallire — deve completare l'operazione
ANSWER: B
EXPLANATION: La convenzione consigliata usa isError=true con errorCategory che classifica il tipo di errore. "authorization_required" è una categoria logica che Claude può interpretare come "questa operazione richiede intervento umano" piuttosto che un errore tecnico da riprovare.

Q: Quando configurare lo stesso MCP server sia in .mcp.json che in ~/.claude.json, quale ha precedenza?
A) ~/.claude.json ha sempre precedenza
B) Il .mcp.json locale ha precedenza su quello globale
C) L'ultimo configurato ha precedenza
D) Si sommano e causano un conflitto
ANSWER: B
EXPLANATION: La configurazione locale (.mcp.json nel progetto) ha precedenza su quella globale (~/.claude.json). Questo permette ai progetti di sovrascrivere configurazioni globali per usare versioni specifiche o endpoint diversi.
QUIZ_END
