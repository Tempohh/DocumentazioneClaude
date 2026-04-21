# Settimana 10 — Advanced Context & Provenance

## Obiettivi della Settimana

Gestire la degradazione del contesto in sessioni estese, usare file scratchpad e /compact, implementare human review con stratified sampling, e garantire la provenienza dell'informazione con claim-source mappings.

[Advanced Context Techniques](https://docs.anthropic.com/en/docs/agents/context)
[Information Provenance](https://docs.anthropic.com/en/docs/agents/reliability)

---

## 1. Degradazione del Contesto in Sessioni Estese

Il contesto non si "rompe" improvvisamente — si degrada gradualmente. Capire i segnali di degradazione ti permette di intervenire prima che il problema diventi serio.

```python
class ContextHealthMonitor:
    """Monitora la salute del contesto in sessioni long-running."""
    
    def __init__(self, max_tokens: int = 100000):
        self.max_tokens = max_tokens
        self.message_count = 0
        self.tool_error_count = 0
        self.contradiction_markers = []
    
    def analyze_health(self, messages: list) -> dict:
        """Valuta la salute del contesto attuale."""
        token_count = estimate_tokens(messages)
        usage_pct = token_count / self.max_tokens
        
        health = {
            "token_usage": usage_pct,
            "message_count": len(messages),
            "status": "healthy",
            "recommendations": []
        }
        
        if usage_pct > 0.7:
            health["status"] = "warning"
            health["recommendations"].append("Considera /compact o summarization")
        
        if usage_pct > 0.85:
            health["status"] = "critical"
            health["recommendations"].append("Compressione urgente necessaria")
        
        if len(messages) > 100:
            health["recommendations"].append(
                "Sessione molto lunga — considera delegazione a subagente con contesto fresco"
            )
        
        return health
    
    def detect_contradiction(self, new_message: str, context: list) -> bool:
        """
        Rileva contraddizioni che indicano contesto degradato.
        Segnale di allerta: Claude dice qualcosa che contraddice accordi precedenti.
        """
        # In un'implementazione reale: semantic similarity check
        # Qui semplificato con keyword matching
        recent_facts = extract_facts_from_context(context[-20:])
        return any(contradicts(new_message, fact) for fact in recent_facts)
```

---

## 2. File Scratchpad — Persistenza Fuori dal Contesto

Il pattern del **file scratchpad** usa il filesystem come "memoria esterna" per dati che non devono occupare spazio nella finestra di contesto ma che devono essere recuperabili.

```python
import json
from pathlib import Path
from datetime import datetime

class AgentScratchpad:
    """
    Scratchpad su file per stati e dati intermedi dell'agente.
    Il contesto di Claude può sempre leggere da qui invece di
    tenere tutto in memoria.
    """
    
    def __init__(self, session_id: str):
        self.path = Path(f".claude/scratchpad/{session_id}.json")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.data = self._load()
    
    def _load(self) -> dict:
        if self.path.exists():
            return json.loads(self.path.read_text())
        return {"decisions": [], "facts": {}, "progress": {}, "artifacts": []}
    
    def _save(self):
        self.path.write_text(json.dumps(self.data, indent=2, default=str))
    
    def record_decision(self, decision: str, rationale: str, reversible: bool = True):
        """Registra una decisione presa dall'agente."""
        self.data["decisions"].append({
            "timestamp": datetime.utcnow().isoformat(),
            "decision": decision,
            "rationale": rationale,
            "reversible": reversible
        })
        self._save()
    
    def set_fact(self, key: str, value, source: str = ""):
        """Registra un fatto stabilito durante la sessione."""
        self.data["facts"][key] = {
            "value": value,
            "source": source,
            "timestamp": datetime.utcnow().isoformat()
        }
        self._save()
    
    def update_progress(self, task_id: str, status: str, result=None):
        """Traccia il progresso su task multi-step."""
        self.data["progress"][task_id] = {
            "status": status,  # "pending", "in_progress", "done", "failed"
            "result": result,
            "updated_at": datetime.utcnow().isoformat()
        }
        self._save()
    
    def get_summary_for_context(self) -> str:
        """Restituisce un riassunto compatto per il contesto."""
        facts = self.data["facts"]
        progress = self.data["progress"]
        recent_decisions = self.data["decisions"][-5:]  # solo le ultime 5
        
        return f"""
STATO SESSIONE (da scratchpad):
Fatti stabiliti: {list(facts.keys())}
Task completati: {[k for k,v in progress.items() if v['status']=='done']}
Task in corso: {[k for k,v in progress.items() if v['status']=='in_progress']}
Ultime decisioni: {[d['decision'] for d in recent_decisions]}
"""
```

---

## 3. Il Comando /compact

`/compact` è il comando di Claude Code per comprimere il contesto mantenendo i punti essenziali. È diverso dalla summarization manuale perché è integrato nel sistema.

```bash
# Uso di /compact durante una sessione
claude> Abbiamo analizzato 15 file del codebase...
[... 80 messaggi dopo ...]

# Il contesto è pieno, usi /compact
claude> /compact

# Claude genera un riassunto della sessione e riprende da lì
# Internamente: PreCompact hook → compressione → PostCompact hook

# Puoi controllare cosa viene preservato con il PreCompact hook
```

```json
// settings.json — hook pre/post compact
{
  "hooks": {
    "PreCompact": [
      {
        "matcher": "manual",
        "hooks": [{
          "type": "command",
          "command": "echo 'PRIORITÀ DA PRESERVARE: decisioni architetturali, nomi variabili concordati, vincoli di business'",
          "statusMessage": "Preparando compressione contesto..."
        }]
      }
    ],
    "PostCompact": [
      {
        "matcher": "manual",
        "hooks": [{
          "type": "command",
          "command": "py scripts/save_compact_summary.py",
          "statusMessage": "Salvando riassunto post-compact..."
        }]
      }
    ]
  }
}
```

---

## 4. Crash Recovery con Manifest

Per task critici e long-running, il **crash recovery manifest** permette di riprendere da dove ci si è fermati dopo un crash o interruzione.

```python
import json
from pathlib import Path
from enum import Enum

class TaskStatus(Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"

class CrashRecoveryManifest:
    """
    Manifest persistente per task long-running.
    Permette di riprendere dopo crash o interruzioni.
    """
    
    def __init__(self, manifest_path: str):
        self.path = Path(manifest_path)
        self.manifest = self._load_or_create()
    
    def _load_or_create(self) -> dict:
        if self.path.exists():
            data = json.loads(self.path.read_text())
            print(f"RECOVERY: Riprendendo da manifest ({len([t for t in data['tasks'] if t['status'] == 'completed'])} task completati)")
            return data
        
        return {
            "session_id": generate_session_id(),
            "created_at": datetime.utcnow().isoformat(),
            "tasks": [],
            "global_context": {}
        }
    
    def add_task(self, task_id: str, task_description: str, dependencies: list = None):
        task = {
            "id": task_id,
            "description": task_description,
            "status": TaskStatus.PENDING.value,
            "dependencies": dependencies or [],
            "result": None,
            "error": None
        }
        self.manifest["tasks"].append(task)
        self._save()
    
    def complete_task(self, task_id: str, result):
        task = self._get_task(task_id)
        task["status"] = TaskStatus.COMPLETED.value
        task["result"] = result
        task["completed_at"] = datetime.utcnow().isoformat()
        self._save()
    
    def get_pending_tasks(self) -> list:
        """Restituisce i task ancora da completare (per il recovery)."""
        completed = {t["id"] for t in self.manifest["tasks"] if t["status"] == "completed"}
        
        return [
            t for t in self.manifest["tasks"]
            if t["status"] in ["pending", "in_progress"]
            and all(dep in completed for dep in t["dependencies"])
        ]
    
    def _save(self):
        self.path.write_text(json.dumps(self.manifest, indent=2, default=str))
    
    def _get_task(self, task_id: str) -> dict:
        return next(t for t in self.manifest["tasks"] if t["id"] == task_id)

# Uso: task di migrazione database long-running
def migrate_database():
    manifest = CrashRecoveryManifest("migration_manifest.json")
    
    # Se primo avvio, aggiungi tutti i task
    if not manifest.manifest["tasks"]:
        manifest.add_task("backup_db", "Backup completo del database")
        manifest.add_task("migrate_users", "Migra tabella users", deps=["backup_db"])
        manifest.add_task("migrate_orders", "Migra tabella orders", deps=["backup_db"])
        manifest.add_task("verify", "Verifica integrità dati", deps=["migrate_users", "migrate_orders"])
    
    # Esegui solo i task pending (i completed vengono saltati in recovery)
    for task in manifest.get_pending_tasks():
        print(f"Eseguendo: {task['description']}")
        try:
            result = execute_task(task["id"])
            manifest.complete_task(task["id"], result)
        except Exception as e:
            manifest.fail_task(task["id"], str(e))
            raise
```

---

## 5. Human Review con Stratified Sampling

Il **human review** non può coprire tutto l'output di un sistema agentico. La **stratified sampling** ottimizza quali output vengono revisionati da persone.

```python
import random
from typing import Callable

class StratifiedSampler:
    """
    Strategia di sampling per human review che massimizza l'efficacia
    della revisione con risorse limitate.
    """
    
    def __init__(self, review_budget_per_day: int = 100):
        self.budget = review_budget_per_day
        self.reviewed_today = 0
    
    def should_review(self, item: dict) -> tuple[bool, str]:
        """
        Decide se un item va in revisione umana.
        Restituisce (should_review, reason).
        """
        
        # 1. SEMPRE revisionare: bassa confidenza
        confidence = item.get("confidence_score", 1.0)
        if confidence < 0.7:
            return True, f"Bassa confidenza ({confidence:.0%})"
        
        # 2. SEMPRE revisionare: flag di sicurezza
        if item.get("safety_flag"):
            return True, f"Flag di sicurezza: {item['safety_flag']}"
        
        # 3. SEMPRE revisionare: primo giorno di un nuovo tipo di task
        if item.get("task_type_new"):
            return True, "Nuovo tipo di task — campionamento obbligatorio"
        
        # 4. CAMPIONAMENTO CASUALE: 5% degli item normali
        if self.reviewed_today < self.budget:
            if random.random() < 0.05:  # 5% sampling rate
                self.reviewed_today += 1
                return True, "Campionamento casuale (5%)"
        
        # 5. CAMPIONAMENTO ALTO IMPATTO: sempre per transazioni > €1000
        if item.get("transaction_amount", 0) > 1000:
            return True, f"Alto impatto: €{item['transaction_amount']}"
        
        return False, ""
    
    def build_review_queue(self, items: list[dict]) -> tuple[list, list]:
        """
        Divide gli item in: da revisionare e approvati automaticamente.
        """
        for_review = []
        auto_approved = []
        
        for item in items:
            should, reason = self.should_review(item)
            if should:
                item["review_reason"] = reason
                for_review.append(item)
            else:
                item["auto_approved"] = True
                auto_approved.append(item)
        
        print(f"Review queue: {len(for_review)} da revisionare, {len(auto_approved)} auto-approvati")
        return for_review, auto_approved
```

---

## 6. Information Provenance — Claim-Source Mappings

La **provenienza dell'informazione** è la capacità di tracciare quale dato viene da quale fonte. Fondamentale per sistemi che producono output che altri useranno per decisioni importanti.

```python
from dataclasses import dataclass, field

@dataclass
class Claim:
    """Una singola affermazione con la sua provenienza."""
    text: str
    source_id: str
    source_type: str       # "document", "web", "database", "model_inference"
    confidence: float      # 0-1
    temporal_context: str  # quando è stato vero
    verification_status: str = "unverified"  # "unverified", "verified", "contested"

class ProvenanceTracker:
    """Traccia la provenienza di ogni claim nell'output."""
    
    def __init__(self):
        self.sources: dict[str, dict] = {}
        self.claims: list[Claim] = []
    
    def register_source(self, source_id: str, source_info: dict):
        """Registra una fonte con i suoi metadati."""
        self.sources[source_id] = {
            **source_info,
            "registered_at": datetime.utcnow().isoformat()
        }
    
    def add_claim(self, claim: Claim):
        """Aggiunge un claim con la sua fonte."""
        if claim.source_id not in self.sources:
            raise ValueError(f"Fonte '{claim.source_id}' non registrata")
        self.claims.append(claim)
    
    def generate_cited_output(self, text: str) -> str:
        """
        Genera output con citazioni inline.
        """
        cited = text
        for i, claim in enumerate(self.claims, 1):
            source = self.sources[claim.source_id]
            # Aggiungi citazione numerata
            citation = f"[{i}]"
            if claim.verification_status == "contested":
                citation = f"[{i}*]"  # asterisco per claim contestati
            
            cited = cited.replace(claim.text, f"{claim.text}{citation}")
        
        # Aggiungi bibliografia
        bibliography = "\n\nFonti:\n"
        for i, claim in enumerate(self.claims, 1):
            source = self.sources[claim.source_id]
            bibliography += f"[{i}] {source.get('title', claim.source_id)} "
            bibliography += f"({claim.temporal_context}) — "
            bibliography += f"Confidenza: {claim.confidence:.0%}\n"
        
        return cited + bibliography
    
    def identify_contested_claims(self) -> list[Claim]:
        """Identifica claim che potrebbero essere contestati o obsoleti."""
        contested = []
        
        for claim in self.claims:
            # Claim da model inference hanno confidenza intrinsecamente più bassa
            if claim.source_type == "model_inference" and claim.confidence < 0.8:
                claim.verification_status = "contested"
                contested.append(claim)
            
            # Claim temporalmente vincolati che potrebbero essere obsoleti
            if "2023" in claim.temporal_context or "2024" in claim.temporal_context:
                claim.verification_status = "potentially_outdated"
                contested.append(claim)
        
        return contested
```

---

## 7. Output di Sintesi — Well-Established vs Contested

```python
def generate_synthesis_report(tracker: ProvenanceTracker, topic: str) -> str:
    """
    Genera un report di sintesi con distinzione esplicita tra
    fatti consolidati e claim contestati/incerti.
    """
    
    well_established = [c for c in tracker.claims if c.confidence >= 0.9 
                        and c.verification_status == "unverified"]
    contested = tracker.identify_contested_claims()
    
    report = f"""
# Report di Sintesi: {topic}

## Fatti Consolidati
(Alta confidenza, fonti primarie verificabili)

"""
    for claim in well_established:
        source = tracker.sources[claim.source_id]
        report += f"- {claim.text} [Fonte: {source['title']}]\n"
    
    report += """
## Informazioni Contestate o Incerte
(Richiede verifica indipendente prima dell'uso)

"""
    for claim in contested:
        source = tracker.sources.get(claim.source_id, {})
        report += f"- {claim.text}\n"
        report += f"  ⚠ {claim.verification_status}: {source.get('caveat', 'Verifica necessaria')}\n"
    
    report += """
## Note Metodologiche

Questo report distingue esplicitamente tra:
1. Fatti consolidati (alta confidenza, fonti primarie)
2. Claim contestati (fonti secondarie, dati potenzialmente obsoleti)
3. Inferenze del modello (ragionamento, non dati diretti)

Non usare i claim contestati per decisioni critiche senza verifica indipendente.
"""
    
    return report
```

---

## 8. Riferimenti Web

[Context Window Sizes](https://docs.anthropic.com/en/docs/models-overview)
[Information Reliability](https://docs.anthropic.com/en/docs/agents/reliability)
[Human-in-the-Loop Patterns](https://docs.anthropic.com/en/docs/agents/human-in-loop)
[Prompt Caching for Long Context](https://docs.anthropic.com/en/docs/prompt-caching)

---

## QUIZ — Verifica le tue Conoscenze

QUIZ_START
Q: Quali sono i segnali principali di degradazione del contesto in una sessione long-running?
A) Latenza aumentata e costi più alti
B) Utilizzo del token oltre l'80%, numero alto di messaggi, contraddizioni con accordi precedenti
C) Claude inizia a rispondere in inglese invece che in italiano
D) I tool smettono di funzionare
ANSWER: B
EXPLANATION: I segnali di degradazione includono: utilizzo token vicino al limite (>80%), sessioni con centinaia di messaggi, e soprattutto contraddizioni con decisioni o fatti stabiliti precedentemente. Questi indicano che il contesto va gestito prima di procedere.

Q: Qual è il vantaggio del file scratchpad rispetto a tenere tutto nel contesto?
A) È più veloce da scrivere
B) Permette di persistere stati e fatti fuori dalla finestra di contesto, riducendone l'utilizzo e rendendo i dati recuperabili anche dopo il riavvio
C) Il filesystem è più affidabile della memoria del modello
D) Riduce il costo dell'API
ANSWER: B
EXPLANATION: Lo scratchpad su file permette di separare dati di stato (decisioni, progressi, fatti) dalla conversazione. Il contesto può recuperare questi dati con una Read quando serve, invece di tenerli sempre presenti e consumare spazio prezioso.

Q: In quale scenario è appropriato usare /compact in Claude Code?
A) All'inizio di ogni sessione
B) Quando il contesto si avvicina al limite e vuoi continuare la sessione preservando i punti essenziali
C) Per cancellare la cronologia della sessione
D) Per passare a un modello diverso
ANSWER: B
EXPLANATION: /compact è il comando per comprimere il contesto quando si avvicina al limite della finestra. Claude genera un riassunto della sessione e riparte da quello, permettendo di continuare sessioni lunghe senza perderle o ripartire da zero.

Q: Cosa fa il crash recovery manifest in un sistema agentico?
A) Ripristina il sistema operativo dopo un crash
B) Persiste su file il progresso di task long-running, permettendo di ripartire dai task non completati dopo un'interruzione
C) Registra tutti gli errori per il debugging
D) Crea backup automatici del codice
ANSWER: B
EXPLANATION: Il manifest tiene traccia dello stato di ogni task (pending, in_progress, completed, failed). Se il sistema crasha, alla ripresa carica il manifest, identifica i task non completati, e li riprende — saltando quelli già completati.

Q: La stratified sampling per human review serve a:
A) Distribuire il carico di lavoro uniformemente tra i reviewer
B) Ottimizzare quali output ricevono revisione umana (massimizzando la copertura dei casi rischiosi con budget limitato)
C) Dividere i dati in training e test set
D) Campionare statisticamente l'output per misurare la qualità media
ANSWER: B
EXPLANATION: Con budget limitato per la revisione umana, non puoi rivedere tutto. La stratified sampling assicura che i casi ad alto rischio (bassa confidenza, flag di sicurezza, alto impatto) vengano sempre revisionati, mentre i casi normali vengono campionati casualmente a bassa frequenza.

Q: Qual è la differenza tra un claim "well-established" e "contested" in un output di sintesi?
A) Well-established sono fatti, contested sono opinioni
B) Well-established ha alta confidenza e fonti primarie verificabili; contested include inferenze del modello, dati potenzialmente obsoleti o fonti secondarie
C) Well-established sono citati, contested no
D) È solo una distinzione stilistica senza implicazioni pratiche
ANSWER: B
EXPLANATION: La distinzione è fondamentale per l'affidabilità dell'output. I claim well-established possono essere usati per decisioni dirette. I claim contested richiedono verifica indipendente prima dell'uso in decisioni importanti — il sistema è trasparente su questa distinzione.

Q: Perché i claim da "model_inference" hanno una confidenza intrinsecamente più bassa?
A) I modelli sono meno veloci delle query a database
B) Sono ragionamenti o deduzioni del modello, non fatti direttamente osservati — possono contenere allucinazioni o ragionamenti errati
C) Il formato dell'output è meno strutturato
D) Non c'è una differenza reale di affidabilità
ANSWER: B
EXPLANATION: Un fatto da database è diretto: "il cliente ha ordinato 3 volte". Un'inferenza del modello ("il cliente probabilmente preferisce X") è ragionamento derivato che può essere errato. Questa distinzione è critica per sistemi che usano l'output per decisioni consequenziali.

Q: Il "confidence_score" in un sistema agentico rappresenta:
A) La velocità con cui Claude ha risposto
B) La valutazione del modello sull'affidabilità di un claim o output (0=incerto, 1=certo)
C) Il numero di fonti che supportano il claim
D) Il livello di dettaglio dell'output
ANSWER: B
EXPLANATION: Il confidence_score è la stima di affidabilità — quanto il modello è sicuro della propria risposta. È un segnale fondamentale per decidere se un output richiede revisione umana, se un claim va marcato come "well-established" o "contested", e se procedere con azioni consequenziali.

Q: In un crash recovery manifest, come vengono selezionati i task da eseguire al riavvio?
A) Tutti i task vengono rieseguiti dall'inizio
B) Solo l'ultimo task fallito viene ripetuto
C) I task in stato "pending" o "in_progress" le cui dipendenze sono completate vengono eseguiti; i task "completed" vengono saltati
D) L'utente sceglie manualmente quali task rieseguire
ANSWER: C
EXPLANATION: Il manifest permette di saltare il lavoro già fatto (completed) e riprendere solo da dove ci si è fermati. Le dipendenze assicurano l'ordine corretto: un task non parte finché i suoi prerequisiti non sono completed.

Q: Qual è il rischio di NON implementare claim-source mappings in un sistema che produce report?
A) I report saranno più lenti da generare
B) Non c'è rischio — è una funzionalità opzionale
C) L'output non sarà verificabile, gli utenti non potranno distinguere fatti verificati da inferenze, e le decisioni basate sui report potrebbero essere errate
D) Il sistema consumerà più memoria
ANSWER: C
EXPLANATION: Senza provenance tracking, l'output sembra uguale indipendentemente dalla qualità delle fonti. L'utente non sa cosa è verificato e cosa è un'inferenza. Per sistemi che supportano decisioni importanti (mediche, legali, finanziarie), questa ambiguità è pericolosa.
QUIZ_END
