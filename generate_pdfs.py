"""
Generatore PDF per la certificazione Claude Certified Architect Foundations.
Legge i file markdown da content/ e produce PDF in pdf/.
Uso: py generate_pdfs.py [--week N]
"""

import argparse
import os
import re
from pathlib import Path
from fpdf import FPDF
from fpdf.enums import XPos, YPos

# Mappa Unicode → ASCII per caratteri non supportati da Helvetica built-in
UNICODE_MAP = {
    "—": "--",    # em dash —
    "–": "-",     # en dash –
    "’": "'",     # right single quote '
    "‘": "'",     # left single quote '
    "“": '"',     # left double quote "
    "”": '"',     # right double quote "
    "•": "-",     # bullet •
    "●": "-",     # filled circle ●
    "◦": "o",     # white bullet ◦
    "→": "->",    # right arrow →
    "←": "<-",    # left arrow ←
    "✓": "OK",    # check mark ✓
    "✔": "OK",    # heavy check ✔
    "⚠": "(!)",   # warning ⚠
    "×": "x",     # multiplication ×
    "÷": "/",     # division ÷
    "≈": "~=",    # approx ≈
    "≠": "!=",    # not equal ≠
    "≤": "<=",    # less or equal ≤
    "≥": ">=",    # greater or equal ≥
    "°": " gradi", # degree °
    "±": "+/-",   # plus-minus ±
    "α": "alpha",
    "β": "beta",
    "λ": "lambda",
    "σ": "sigma",
    "∞": "inf",   # infinity ∞
    "…": "...",   # ellipsis …
    "«": "<<",    # left guillemet «
    "»": ">>",    # right guillemet »
    "−": "-",     # minus sign −
    " ": " ",     # non-breaking space
}

def safe(text: str) -> str:
    """Sostituisce box-drawing e altri caratteri speciali con equivalenti ASCII."""
    if not text:
        return ""
    # Box-drawing characters usati in directory tree e diagrammi
    BOX = {
        "─": "-",  # ─
        "│": "|",  # │
        "┌": "+",  # ┌
        "┐": "+",  # ┐
        "└": "+",  # └
        "┘": "+",  # ┘
        "├": "+",  # ├
        "┤": "+",  # ┤
        "┬": "+",  # ┬
        "┴": "+",  # ┴
        "┼": "+",  # ┼
        "═": "=",  # ═
        "║": "|",  # ║
        "╦": "+",  # ╦
        "╩": "+",  # ╩
        "╠": "+",  # ╠
        "╣": "+",  # ╣
        "╬": "+",  # ╬
        "█": "#",  # █
        "▶": ">",  # ▶
        "►": ">",  # ►
        "✓": "OK", # ✓
        "✔": "OK", # ✔
        "⚠": "(!)",# ⚠
        "→": "->", # →
        "←": "<-", # ←
        "•": "-",  # •
        "◦": "o",  # ◦
        "—": "--", # —
        "–": "-",  # –
        "’": "'",  # '
        "‘": "'",  # '
        "“": '"',  # "
        "”": '"',  # "
        "…": "...",# …
        "°": " deg",# °
        "±": "+/-",# ±
        "×": "x",  # ×
        "≠": "!=", # ≠
        "≈": "~=", # ≈
        "≤": "<=", # ≤
        "≥": ">=", # ≥
        "∞": "inf",# ∞
        "«": "<<", # «
        "»": ">>", # »
        "−": "-",  # −
        " ": " ",  # NBSP
        "␣": "_",  # ␣
    }
    for char, replacement in BOX.items():
        text = text.replace(char, replacement)
    return text

BASE_DIR = Path(__file__).parent
CONTENT_DIR = BASE_DIR / "content"
PDF_DIR = BASE_DIR / "pdf"
PDF_DIR.mkdir(exist_ok=True)

WEEKS = [
    (1,  "Week01_Agentic_Loops_Core_API.pdf"),
    (2,  "Week02_Multi_Agent_Orchestration.pdf"),
    (3,  "Week03_Hooks_Workflows_Sessions.pdf"),
    (4,  "Week04_Tool_Design_MCP.pdf"),
    (5,  "Week05_Claude_Code_Configuration.pdf"),
    (6,  "Week06_Plan_Mode_CICD.pdf"),
    (7,  "Week07_Prompt_Engineering_Structured_Output.pdf"),
    (8,  "Week08_Validation_Batch_Multi_Pass.pdf"),
    (9,  "Week09_Context_Management.pdf"),
    (10, "Week10_Advanced_Context_Provenance.pdf"),
    (11, "Week11_Integration_Hands_On.pdf"),
    (12, "Week12_Final_Exam_Prep.pdf"),
]

# ─── Colori tema ────────────────────────────────────────────────────────────
C_BG        = (15, 23, 42)
C_ACCENT    = (99, 179, 237)
C_CODE_BG   = (30, 41, 59)
C_CODE_FG   = (226, 232, 240)
C_BODY      = (30, 41, 59)
C_H1        = (15, 23, 42)
C_H2        = (30, 64, 175)
C_H3        = (59, 130, 246)
C_QUIZ_BG   = (239, 246, 255)
C_QUIZ_ANS  = (220, 252, 231)
C_WARN_BG   = (255, 251, 235)
C_LINK      = (37, 99, 235)
C_WHITE     = (255, 255, 255)
C_LIGHT     = (248, 250, 252)
C_BORDER    = (203, 213, 225)
C_GRAY      = (100, 116, 139)


FONTS_DIR = Path("C:/Windows/Fonts")

class StudyGuidePDF(FPDF):
    def __init__(self, week_num: int, title: str):
        super().__init__(orientation="P", unit="mm", format="A4")
        self.week_num = week_num
        self.doc_title = title
        self.set_margins(20, 16, 20)
        self.set_auto_page_break(auto=True, margin=18)
        # Registra font TrueType Unicode da Windows
        self.add_font("Arial", "", str(FONTS_DIR / "arial.ttf"))
        self.add_font("Arial", "B", str(FONTS_DIR / "arialbd.ttf"))
        self.add_font("Arial", "I", str(FONTS_DIR / "ariali.ttf"))
        # Font monospace per code block — Consolas invece del Courier built-in
        self.add_font("Consolas", "", str(FONTS_DIR / "consola.ttf"))

    def header(self):
        self.set_fill_color(*C_BG)
        self.rect(0, 0, 210, 13, "F")
        self.set_font("Arial", "B", 7.5)
        self.set_text_color(*C_ACCENT)
        self.set_xy(10, 2.5)
        self.cell(0, 8, safe(f"Claude Certified Architect Foundations  |  Settimana {self.week_num}/12"),
                  new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_text_color(*C_BODY)

    def footer(self):
        self.set_y(-12)
        self.set_fill_color(*C_BG)
        self.rect(0, self.get_y(), 210, 15, "F")
        self.set_font("Arial", "", 7)
        self.set_text_color(*C_ACCENT)
        self.cell(0, 8, safe(f"claudecertifications.com  |  p.{self.page_no()}  |  W{self.week_num:02d}/12"), align="C")
        self.set_text_color(*C_BODY)

    def cover_page(self, subtitle: str):
        self.add_page()
        self.set_fill_color(*C_BG)
        self.rect(0, 13, 210, 75, "F")

        self.set_font("Arial", "B", 56)
        self.set_text_color(*C_ACCENT)
        self.set_xy(0, 18)
        self.cell(210, 38, f"W{self.week_num:02d}", align="C")

        self.set_font("Arial", "B", 17)
        self.set_text_color(*C_WHITE)
        self.set_xy(15, 58)
        self.multi_cell(180, 9, safe(subtitle), align="C")

        self.set_fill_color(*C_ACCENT)
        self.rect(60, 85, 90, 7, "F")
        self.set_font("Arial", "B", 7.5)
        self.set_text_color(*C_BG)
        self.set_xy(60, 85)
        self.cell(90, 7, "CLAUDE CERTIFIED ARCHITECT", align="C")

        self.set_text_color(*C_GRAY)
        self.set_font("Arial", "", 8)
        self.set_xy(20, 96)
        self.cell(0, 5, safe("Programma 12 settimane  |  Anti-pattern inclusi  |  Quiz finale  |  Esempi pratici"))
        self.ln(14)
        self.set_text_color(*C_BODY)

    def h1(self, text: str):
        self.ln(5)
        self.set_fill_color(*C_BG)
        self.set_text_color(*C_WHITE)
        self.set_font("Arial", "B", 13)
        y = self.get_y()
        self.rect(20, y, 170, 9, "F")
        self.set_xy(23, y)
        self.cell(165, 9, safe(text[:80]))
        self.ln(11)
        self.set_text_color(*C_BODY)

    def h2(self, text: str):
        self.ln(3)
        self.set_text_color(*C_H2)
        self.set_font("Arial", "B", 11.5)
        y = self.get_y()
        self.set_fill_color(*C_H2)
        self.rect(20, y, 3, 7, "F")
        self.set_x(25)
        self.cell(0, 7, safe(text[:90]), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.ln(1)
        self.set_text_color(*C_BODY)

    def h3(self, text: str):
        self.ln(2)
        self.set_text_color(*C_H3)
        self.set_font("Arial", "B", 10)
        self.cell(0, 6, safe(text[:100]), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_text_color(*C_BODY)

    def body(self, text: str):
        if not text.strip():
            return
        self.set_font("Arial", "", 9.5)
        self.set_text_color(*C_BODY)
        self.multi_cell(0, 5.5, safe(text), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    def bullet(self, text: str, level: int = 0):
        indent = 4 + level * 5
        self.set_font("Arial", "", 9.5)
        self.set_text_color(*C_BODY)
        marker = "-" if level == 0 else "o"
        self.set_x(20 + indent)
        self.cell(5, 5.5, marker)
        self.set_x(25 + indent)
        self.multi_cell(165 - indent, 5.5, safe(text), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    def table_row(self, cells: list[str], is_header: bool = False):
        col_w = 170 // len(cells)
        self.set_font("Arial", "B" if is_header else "", 8.5)
        if is_header:
            self.set_fill_color(*C_BG)
            self.set_text_color(*C_WHITE)
        else:
            self.set_fill_color(*C_LIGHT)
            self.set_text_color(*C_BODY)
        self.set_x(20)
        for cell in cells:
            self.cell(col_w, 6, safe(str(cell)[:35]), border=0, fill=True)
        self.ln()

    def code_block(self, code: str, lang: str = ""):
        self.ln(2)
        lines = code.strip().split("\n")
        lines = lines[:60]
        block_h = len(lines) * 4.8 + (6 if lang else 4)

        y0 = self.get_y()
        if y0 + block_h > 265:
            self.add_page()
            y0 = self.get_y()

        self.set_fill_color(*C_CODE_BG)
        self.rect(20, y0, 170, block_h, "F")

        if lang:
            self.set_font("Arial", "B", 6.5)
            self.set_text_color(*C_ACCENT)
            self.set_xy(22, y0 + 1)
            self.cell(0, 4, safe(lang.upper()))

        self.set_font("Consolas", "", 7.5)
        self.set_text_color(*C_CODE_FG)
        start_y = y0 + (5 if lang else 2.5)
        self.set_xy(22, start_y)
        for line in lines:
            self.set_x(22)
            line_disp = line[:110] + ("..." if len(line) > 110 else "")
            self.cell(0, 4.8, safe(line_disp), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

        self.ln(2.5)
        self.set_text_color(*C_BODY)

    def info_box(self, title: str, text: str, bg=None):
        if bg is None:
            bg = C_QUIZ_BG
        self.ln(2)
        y0 = self.get_y()
        line_count = text.count("\n") + max(1, len(text) // 85)
        h = line_count * 5.5 + 10
        if y0 + h > 265:
            self.add_page()
            y0 = self.get_y()
        self.set_fill_color(*bg)
        self.rect(20, y0, 170, h, "F")
        self.set_fill_color(*C_H2)
        self.rect(20, y0, 3, h, "F")
        self.set_font("Arial", "B", 8.5)
        self.set_text_color(*C_H2)
        self.set_xy(25, y0 + 2)
        self.cell(0, 5, safe(title))
        self.ln(6)
        self.set_font("Arial", "", 9)
        self.set_text_color(*C_BODY)
        self.set_x(25)
        self.multi_cell(163, 5.5, safe(text), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.ln(2)

    def link_ref(self, label: str, url: str):
        self.set_font("Arial", "I", 8)
        self.set_text_color(*C_LINK)
        self.set_x(20)
        self.cell(0, 5, safe(f"  {label}  ->  {url}"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_text_color(*C_BODY)

    def quiz_question(self, num: int, q: str, options: list[str], answer: str, explanation: str):
        self.ln(2)
        y0 = self.get_y()
        if y0 > 240:
            self.add_page()

        # Domanda
        self.set_fill_color(*C_QUIZ_BG)
        self.set_font("Arial", "B", 9.5)
        self.set_text_color(*C_BG)
        self.set_x(20)
        self.multi_cell(170, 6, safe(f"Q{num}. {q}"))

        # Opzioni
        self.set_font("Arial", "", 9)
        self.set_text_color(*C_BODY)
        for opt in options:
            self.set_x(25)
            self.multi_cell(165, 5.5, safe(opt))

        self.ln(1)

        # Risposta e spiegazione
        self.set_fill_color(*C_QUIZ_ANS)
        self.set_font("Arial", "B", 8.5)
        self.set_text_color(22, 101, 52)
        self.set_x(20)
        self.cell(0, 5.5, safe(f"  [OK]  Risposta: {answer}"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_font("Arial", "", 8.5)
        self.set_text_color(*C_BODY)
        self.set_x(22)
        self.multi_cell(166, 5, safe(explanation))
        self.ln(3)


def parse_quiz_blocks(text: str) -> list[dict]:
    """Estrae domande quiz dal formato QUIZ_START...QUIZ_END."""
    questions = []
    in_quiz = False
    current_q = {}

    for line in text.split("\n"):
        if line.strip() == "QUIZ_START":
            in_quiz = True
            continue
        if line.strip() == "QUIZ_END":
            if current_q:
                questions.append(current_q)
            break

        if not in_quiz:
            continue

        if line.startswith("Q: "):
            if current_q:
                questions.append(current_q)
            current_q = {"q": line[3:].strip(), "options": []}
        elif line.startswith(("A) ", "B) ", "C) ", "D) ")):
            current_q.setdefault("options", []).append(line.strip())
        elif line.startswith("ANSWER: "):
            current_q["answer"] = line[8:].strip()
        elif line.startswith("EXPLANATION: "):
            current_q["explanation"] = line[13:].strip()

    if current_q:
        questions.append(current_q)

    return questions


def render_markdown(pdf: StudyGuidePDF, text: str):
    """Renderizza il contenuto markdown nel PDF (esclude blocco QUIZ_START..QUIZ_END)."""
    lines = text.split("\n")
    i = 0
    in_quiz = False
    in_table = False
    table_buffer = []

    while i < len(lines):
        line = lines[i]

        # Skip quiz block
        if line.strip() == "QUIZ_START":
            in_quiz = True
            i += 1
            continue
        if line.strip() == "QUIZ_END":
            in_quiz = False
            i += 1
            continue
        if in_quiz:
            i += 1
            continue

        # Code block
        if line.startswith("```"):
            lang = line[3:].strip()
            code_lines = []
            i += 1
            while i < len(lines) and not lines[i].startswith("```"):
                code_lines.append(lines[i])
                i += 1
            if code_lines:
                pdf.code_block("\n".join(code_lines), lang)
            i += 1
            continue

        # Table
        if line.startswith("|") and "|" in line[1:]:
            table_buffer.append(line)
            i += 1
            continue
        else:
            if table_buffer:
                rows = [r for r in table_buffer if not re.match(r"^\|[-| :]+\|$", r)]
                for ri, row in enumerate(rows):
                    cells = [c.strip() for c in row.strip("|").split("|")]
                    pdf.table_row(cells, is_header=(ri == 0))
                pdf.ln(2)
                table_buffer = []

        # Headings
        if line.startswith("# "):
            pdf.h1(line[2:].strip())
        elif line.startswith("## "):
            pdf.h2(line[3:].strip())
        elif line.startswith("### "):
            pdf.h3(line[4:].strip())

        # Bullets
        elif line.startswith("- "):
            pdf.bullet(clean_inline(line[2:].strip()), 0)
        elif line.startswith("  - ") or line.startswith("    - "):
            text_part = line.lstrip()
            if text_part.startswith("- "):
                pdf.bullet(clean_inline(text_part[2:].strip()), 1)

        # Blockquotes
        elif line.startswith("> "):
            content = line[2:]
            bg = C_QUIZ_BG
            title = "NOTA"
            if content.upper().startswith("WARN:"):
                title = "ATTENZIONE"
                content = content[5:].strip()
                bg = C_WARN_BG
            elif content.upper().startswith("TIP:"):
                title = "TIP"
                content = content[4:].strip()
            elif content.upper().startswith("NOTE:"):
                title = "NOTA"
                content = content[5:].strip()
            i += 1
            while i < len(lines) and lines[i].startswith("> "):
                content += " " + lines[i][2:]
                i += 1
            pdf.info_box(title, content.strip(), bg)
            continue

        # Links
        elif re.match(r"^\[.+\]\(https?://.+\)$", line.strip()):
            m = re.match(r"^\[(.+)\]\((https?://.+)\)$", line.strip())
            if m:
                pdf.link_ref(m.group(1), m.group(2))

        # Horizontal rule
        elif re.match(r"^---+$", line.strip()):
            pdf.ln(2)
            y = pdf.get_y()
            pdf.set_draw_color(*C_BORDER)
            pdf.line(20, y, 190, y)
            pdf.ln(3)

        # Empty line
        elif line.strip() == "":
            pdf.ln(1)

        # Normal text
        else:
            cleaned = clean_inline(line)
            if cleaned.strip():
                pdf.body(cleaned)

        i += 1


def clean_inline(text: str) -> str:
    """Rimuove markdown inline semplice."""
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"\*(.+?)\*", r"\1", text)
    text = re.sub(r"`(.+?)`", r'"\1"', text)
    text = re.sub(r"\[(.+?)\]\(.+?\)", r"\1", text)
    return text


def build_pdf(week_num: int, filename: str):
    md_file = CONTENT_DIR / f"week{week_num:02d}.md"
    if not md_file.exists():
        print(f"  [SKIP] {md_file} non trovato")
        return

    print(f"  Generando {filename}...")
    text = md_file.read_text(encoding="utf-8")

    title_match = re.search(r"^# (.+)$", text, re.MULTILINE)
    title = title_match.group(1) if title_match else f"Settimana {week_num}"

    pdf = StudyGuidePDF(week_num, title)
    pdf.cover_page(title)
    pdf.add_page()

    # Rendering del contenuto (senza quiz)
    render_markdown(pdf, text)

    # Sezione quiz separata
    questions = parse_quiz_blocks(text)
    if questions:
        pdf.add_page()
        pdf.h1(f"QUIZ — Settimana {week_num}: Verifica le tue Conoscenze")
        pdf.set_font("Arial", "", 8.5)
        pdf.set_text_color(*C_GRAY)
        pdf.cell(0, 5, f"  {len(questions)} domande  •  Risposta e spiegazione incluse  •  Studia prima, poi verifica!")
        pdf.ln(7)
        pdf.set_text_color(*C_BODY)

        for j, q in enumerate(questions, 1):
            if pdf.get_y() > 230:
                pdf.add_page()
            pdf.quiz_question(
                j,
                q.get("q", ""),
                q.get("options", []),
                q.get("answer", "?"),
                q.get("explanation", "")
            )

    out_path = PDF_DIR / filename
    pdf.output(str(out_path))
    size_kb = out_path.stat().st_size // 1024
    print(f"  [OK] {out_path}  ({size_kb} KB)")


def main():
    parser = argparse.ArgumentParser(description="Genera PDF studio Claude Architect")
    parser.add_argument("--week", type=int, help="Genera solo la settimana specificata (1-12)")
    args = parser.parse_args()

    targets = [(n, f) for n, f in WEEKS if n == args.week] if args.week else WEEKS

    if not targets:
        print(f"Settimana {args.week} non trovata.")
        return

    print(f"\nGenerando {len(targets)} PDF in {PDF_DIR}/\n")
    ok = 0
    for week_num, filename in targets:
        try:
            build_pdf(week_num, filename)
            ok += 1
        except Exception as e:
            print(f"  [ERRORE] Week {week_num}: {e}")

    print(f"\nCompletato: {ok}/{len(targets)} PDF generati in {PDF_DIR}/")


if __name__ == "__main__":
    main()
