# Claude Certified Architect – Foundations Study Guide

## Contesto del Progetto

Questo progetto genera materiale di studio in formato PDF per la certificazione **Claude Certified Architect Foundations**.
Siamo due studenti che preparano l'esame usando questo repository come base di lavoro.

- Fonte ufficiale: https://claudecertifications.com/claude-certified-architect/study-guide
- Struttura: 12 settimane, 5 domini, ~84 ore di studio
- Output: 12 PDF (uno per settimana) in `pdf/`

## Struttura Directory

```
DocumentazioneCluade/
├── CLAUDE.md              # questo file
├── .claude/
│   └── settings.local.json
├── content/               # sorgenti markdown per ogni settimana
│   ├── week01.md
│   ├── week02.md
│   └── ...
├── assets/                # font, immagini, risorse grafiche
├── pdf/                   # output PDF generati
│   ├── Week01_Agentic_Loops.pdf
│   └── ...
└── generate_pdfs.py       # script Python per generare tutti i PDF
```

## Convenzioni di Stile

- **Lingua**: Italiano, tono informale ma tecnico
- **Esempi pratici**: ogni modulo ha almeno 2 esempi di codice reale (Python/SDK Anthropic)
- **Riferimenti web**: ogni sezione cita fonti ufficiali (docs.anthropic.com, GitHub, ecc.)
- **Quiz**: ogni PDF termina con 10+ domande a risposta multipla con spiegazioni
- **Profondità**: non fermarsi alla superficie — spiegare il perché, non solo il cosa

## Comandi Utili

```bash
# Generare tutti i PDF
py generate_pdfs.py

# Generare un singolo PDF
py generate_pdfs.py --week 1

# Installare dipendenze
py -m pip install fpdf2 markdown
```

## Domini della Certificazione

| Dominio | Peso | Argomenti |
|---------|------|-----------|
| D1: Agentic Systems | ~25% | Loop agentici, multi-agent, tool use |
| D2: Claude Code | ~20% | Config, hooks, CI/CD, CLAUDE.md |
| D3: Prompt Engineering | ~20% | Structured output, few-shot, validation |
| D4: Context & Reliability | ~20% | Context management, provenance, error handling |
| D5: Architecture | ~15% | MCP, session design, scalability |

## Note per Claude

- Usa `py` per eseguire Python (non `python` o `python3`)
- I PDF vanno in `pdf/`, i markdown sorgente in `content/`
- Stile informale: "se usi X succede Y" non "si raccomanda di utilizzare X"
- Approfondisci gli anti-pattern: sono i distractori più comuni all'esame
- Aggiungi sempre link a docs.anthropic.com per ogni concetto chiave
