from fastapi import FastAPI, Body
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import Any, Dict, List
from io import BytesIO
import requests
from requests.auth import HTTPBasicAuth
import json
import time
from reportlab.lib.units import cm

from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

FONT_NAME = "TimesNewRoman"
FONT_BOLD = "TimesNewRoman-Bold"

pdfmetrics.registerFont(TTFont(FONT_NAME, "fonts/times.ttf"))
pdfmetrics.registerFont(TTFont(FONT_BOLD, "fonts/timesbd.ttf"))
HEADER_HEIGHT = 1.8 * cm      # высота шапки
FOOTER_HEIGHT = 1.2 * cm      # область под номер страницы

def draw_page_frame(pdf, page_num: int):
    """
    Рисует на странице:
    - цветной верхний колонтитул с надписью
    - номер страницы по центру снизу
    """
    width, height = A4

    # ---- Верхний колонтитул (фон + текст) ----
    # Цвет как у ForteBank (примерно тёмно-розовый)
    pdf.setFillColorRGB(0.64, 0.09, 0.32)  # можно подобрать другой
    pdf.rect(0, height - HEADER_HEIGHT, width, HEADER_HEIGHT, stroke=0, fill=1)

    # Белый текст в шапке
    pdf.setFillColorRGB(1, 1, 1)
    pdf.setFont(FONT_NAME, 12)
    pdf.drawCentredString(
        width / 2,
        height - HEADER_HEIGHT / 2,  # по вертикали примерно по центру полосы
        "ForteBank · AI-Regulatory Analyst",
    )

    # ---- Нижний колонтитул (номер страницы по центру) ----
    pdf.setFillColorRGB(0, 0, 0)
    pdf.setFont(FONT_NAME, 10)
    pdf.drawCentredString(
        width / 2,
        FOOTER_HEIGHT / 2,          # чуть выше нижнего края
        str(page_num),
    )

from prompt_playground import analyze_project


# ---------- FastAPI app ----------

app = FastAPI(
    title="AI-Regulatory Analyst API",
    description="Сервис, который по описанию банковского проекта делает регуляторный и бизнес-анализ.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ProjectRequest(BaseModel):
    description: str


@app.get("/")
async def root():
    return {"message": "AI-Regulatory Analyst API is running"}


# ---------- /analyze ----------

@app.post("/analyze")
async def analyze(req: ProjectRequest):
    """
    1) вызывает analyze_project
    2) создаёт страницу в Confluence
    3) возвращает JSON на фронт
    """
    result = analyze_project(req.description)
    create_confluence_page(result)
    return result


# ---------- ВСПОМОГАТЕЛЬНО: разбор регуляторных блоков ----------

def build_reg_sections(reg_blocks: Any):
    """
    Принимает analysis_result['regulatory_requirements'] (список dict'ов)
    и возвращает 3 HTML-строки:
    - регуляторные требования
    - ограничения
    - обязательные проверки
    """
    if not isinstance(reg_blocks, list) or not reg_blocks:
        return ("<li>Нет данных</li>", "<li>Нет данных</li>", "<li>Нет данных</li>")

    req_html = ""
    restr_html = ""
    checks_html = ""

    for block in reg_blocks:
        if not isinstance(block, dict):
            continue

        area = block.get("area") or block.get("category") or "Без названия"

        # Требования
        reqs = block.get("requirements", [])
        if isinstance(reqs, list) and reqs:
            req_html += f"<li><strong>{area}</strong>:<ul>"
            for r in reqs:
                req_html += f"<li>{r}</li>"
            req_html += "</ul></li>"

        # Ограничения
        res = block.get("restrictions", [])
        if isinstance(res, list) and res:
            restr_html += f"<li><strong>{area}</strong>:<ul>"
            for r in res:
                restr_html += f"<li>{r}</li>"
            restr_html += "</ul></li>"

        # Обязательные проверки
        checks = block.get("mandatory_checks", [])
        if isinstance(checks, list) and checks:
            checks_html += f"<li><strong>{area}</strong>:<ul>"
            for r in checks:
                checks_html += f"<li>{r}</li>"
            checks_html += "</ul></li>"

    if not req_html:
        req_html = "<li>Нет данных</li>"
    if not restr_html:
        restr_html = "<li>Нет данных</li>"
    if not checks_html:
        checks_html = "<li>Нет данных</li>"

    return req_html, restr_html, checks_html


# ---------- Confluence ----------

def create_confluence_page(analysis_result: Dict[str, Any]) -> None:
    """
    Создаёт страницу в Confluence на основе результата анализа.
    """
    confluence_url = "https://regulationanalyst.atlassian.net/wiki"
    api_token = "yourapiatlassian"
    email = "youremailstlassian"

    headers = {"Content-Type": "application/json"}
    auth = HTTPBasicAuth(email, api_token)

    print("Полученные данные для страницы:")
    print(json.dumps(analysis_result, indent=2, ensure_ascii=False))

    page_title = f"Результаты анализа проекта — {int(time.time())}"

    # --- Рег блоки ---
    reg_blocks = analysis_result.get("regulatory_requirements", [])
    req_html, restr_html, checks_html = build_reg_sections(reg_blocks)

    # --- Список источников ---
    all_refs: List[str] = []
    if isinstance(reg_blocks, list):
        for block in reg_blocks:
            if isinstance(block, dict):
                refs = block.get("references", [])
                if isinstance(refs, list):
                    all_refs.extend(refs)

    if not all_refs:
        all_refs = analysis_result.get("references", []) or []

    all_refs = sorted(set(all_refs))
    if all_refs:
        refs_html = "".join(f"<li>{r}</li>" for r in all_refs)
    else:
        refs_html = "<li>Нет данных</li>"

    def list_to_html(items):
        if not isinstance(items, list) or not items:
            return "<li>Нет данных</li>"
        html = ""
        for it in items:
            if isinstance(it, str):
                html += f"<li>{it}</li>"
            elif isinstance(it, dict):
                text = (
                    it.get("description")
                    or it.get("action")
                    or it.get("risk")
                    or it.get("title")
                    or ""
                )
                if text:
                    html += f"<li>{text}</li>"
        return html or "<li>Нет данных</li>"

    checklist_html = list_to_html(analysis_result.get("compliance_checklist", []))
    risks_html = list_to_html(analysis_result.get("risks", []))
    mitigation_html = list_to_html(analysis_result.get("risk_mitigation", []))
    clar_html = list_to_html(analysis_result.get("clarifying_questions", []))

    # --- User stories ---
    stories = analysis_result.get("user_stories", [])
    if isinstance(stories, list) and stories:
        stories_html = "".join(f"<li>{s}</li>" for s in stories)
    else:
        stories_html = "<li>Нет данных</li>"

    # --- HTML-контент ---
    content = f"""
    <h2>Краткое резюме проекта</h2>
    <p>{analysis_result.get('project_summary', 'Нет данных')}</p>
    
    <h2>Регуляторный охват</h2>
    <p>{analysis_result.get('regulatory_scope', 'Нет данных')}</p>

    <h2>Регуляторные требования</h2>
    <ul>
        {req_html}
    </ul>

    <h2>Ограничения</h2>
    <ul>
        {restr_html}
    </ul>

    <h2>Обязательные проверки</h2>
    <ul>
        {checks_html}
    </ul>

    <h2>Чек-лист соответствия</h2>
    <ul>
        {checklist_html}
    </ul>

    <h2>Риски</h2>
    <ul>
        {risks_html}
    </ul>

    <h2>Меры по снижению рисков</h2>
    <ul>
        {mitigation_html}
    </ul>

    <h2>Уточняющие вопросы</h2>
    <ul>
        {clar_html}
    </ul>

    <h2>Итоговое BRD-резюме</h2>
    <p>{analysis_result.get('brd_summary', 'Нет данных')}</p>

    <h2>BPMN — текстовое описание процесса</h2>
    <p>{analysis_result.get('bpmn_text', 'Нет данных')}</p>

    <h2>Пользовательские истории</h2>
    <ul>
        {stories_html}
    </ul>

    <h2>Источники</h2>
    <ul>
        {refs_html}
    </ul>
    """

    data = {
        "type": "page",
        "title": page_title,
        "ancestors": [{"id": 229576}],
        "space": {"key": "~712020652f7338e90740e3b692c555fe4d97d1"},
        "body": {
            "storage": {
                "value": content,
                "representation": "storage",
            }
        },
    }

    print("Отправляем запрос на создание страницы в Confluence с данными:")
    print(json.dumps(data, indent=2, ensure_ascii=False))

    try:
        response = requests.post(
            f"{confluence_url}/rest/api/content",
            headers=headers,
            auth=auth,
            data=json.dumps(data),
        )
        print("Статус ответа Confluence:", response.status_code)

        if response.status_code in (200, 201):
            print("Страница успешно создана в Confluence!")
            page_data = response.json()
            webui = page_data["_links"].get("webui", "")
            base = page_data["_links"].get("base", confluence_url)
            full_url = base + webui
            print("Ссылка на созданную страницу:", full_url)
        else:
            print(f"Ошибка при создании страницы: {response.status_code}")
            print(response.text)
    except Exception as e:
        print(f"[create_confluence_page] Ошибка запроса к Confluence: {e}")


# ---------- ВСПОМОГАТЕЛЬНО: перенос текста для PDF ----------

from typing import Dict, Any, List
from io import BytesIO
from fastapi import Body
from fastapi.responses import StreamingResponse
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics


def _wrap_text(text: str, font_name: str, font_size: int, max_width: float) -> List[str]:
    """
    Перенос текста по ширине строки с учётом выбранного шрифта.
    """
    lines: List[str] = []
    if not text:
        return [""]

    for paragraph in text.split("\n"):
        paragraph = paragraph.strip()
        if not paragraph:
            lines.append("")
            continue

        words = paragraph.split()
        current_line = words[0]
        for w in words[1:]:
            test_line = current_line + " " + w
            if pdfmetrics.stringWidth(test_line, font_name, font_size) <= max_width:
                current_line = test_line
            else:
                lines.append(current_line)
                current_line = w
        lines.append(current_line)

    return lines


def _build_pdf_buffer(analysis: Dict[str, Any]) -> BytesIO:
    """
    Строит PDF с нужным оформлением:
    - А4, поля 2 см
    - Times New Roman 14 pt, межстрочный 1.5
    - отступ первой строки 1 см
    - верхний колонтитул с цветной полосой и текстом
    - номер страницы по центру нижнего колонтитула
    """
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)

    width, height = A4

    # Поля 2 см
    left_margin = right_margin = top_margin = bottom_margin = 2 * cm
    # Высота цветной шапки
    header_height = 1.8 * cm

    # Шрифты и интервалы
    FONT_SIZE = 14
    leading = FONT_SIZE * 1.5      # полуторный интервал
    first_line_indent = 1 * cm     # отступ первой строки
    bullet_indent = 0.7 * cm       # отступ текста после маркера
    max_width = width - left_margin - right_margin

    def draw_header_footer():
        # Верхний колонтитул — цветная полоса и белый текст
        pdf.setFillColorRGB(0.64, 0.08, 0.32)  # цвет ForteBank, примерно
        pdf.rect(0, height - header_height, width, header_height, fill=1, stroke=0)

        pdf.setFillColorRGB(1, 1, 1)
        pdf.setFont(FONT_BOLD, 11)
        pdf.drawString(
            left_margin,
            height - header_height + 0.5 * cm,
            "ForteBank · AI-Regulatory Analyst",
        )

        # Нижний колонтитул — номер страницы по центру
        pdf.setFillColorRGB(0, 0, 0)
        pdf.setFont(FONT_NAME, 10)
        page_num = pdf.getPageNumber()
        pdf.drawCentredString(width / 2, bottom_margin / 2, str(page_num))

    # Текущая позиция по вертикали (внутри текстового блока)
    y = height - header_height - top_margin

    def ensure_space():
        """
        Проверяет, хватает ли места на странице.
        Если нет — делает новую страницу, перерисовывает шапку и футер.
        """
        nonlocal y
        if y < bottom_margin + 2 * leading:
            pdf.showPage()
            draw_header_footer()
            y = height - header_height - top_margin

    def write_paragraph(
        text: str,
        bold: bool = False,
        bullet: bool = False,
        extra_space_before: float = 0.0,
        indent_first_line: bool = True,
    ):
        """
        Пишет абзац с нужным форматированием.
        - bold: жирный текст (для заголовков)
        - bullet: маркированный пункт
        - extra_space_before: дополнительный отступ сверху (перед абзацем)
        - indent_first_line: делать ли отступ первой строки 1 см
        """
        nonlocal y
        if not text:
            return

        # Отступ перед абзацем
        y -= extra_space_before

        font = FONT_BOLD if bold else FONT_NAME
        effective_width = max_width - (bullet_indent if bullet else 0)

        lines = _wrap_text(text, font, FONT_SIZE, effective_width)

        for idx, line in enumerate(lines):
            ensure_space()
            pdf.setFont(font, FONT_SIZE)
            x = left_margin

            if bullet:
                # Рисуем маркер
                pdf.drawString(left_margin, y, "•")
                x = left_margin + bullet_indent
            elif indent_first_line and idx == 0:
                x += first_line_indent

            pdf.drawString(x, y, line)
            y -= leading

    # Первая страница — сразу рисуем шапку и номер страницы
    draw_header_footer()

    # ---------- Секции документа ----------

    # 1. Краткое резюме проекта
    write_paragraph("1. Краткое резюме проекта", bold=True, indent_first_line=False)
    write_paragraph(
        analysis.get("project_summary", "Нет данных"),
        extra_space_before=leading / 2,
    )

    # 2. Регуляторный охват
    write_paragraph(
        "2. Регуляторный охват",
        bold=True,
        indent_first_line=False,
        extra_space_before=leading,
    )
    write_paragraph(analysis.get("regulatory_scope", "Нет данных"))

    # 3. Регуляторные требования
    write_paragraph(
        "3. Регуляторные требования",
        bold=True,
        indent_first_line=False,
        extra_space_before=leading,
    )
    regs = analysis.get("regulatory_requirements", [])
    if isinstance(regs, list) and regs:
        for block in regs:
            if isinstance(block, dict):
                title = block.get("category") or block.get("area")
                if title:
                    write_paragraph(f"{title}:", bold=True, extra_space_before=leading / 2)
                reqs = block.get("requirements", [])
                if isinstance(reqs, list):
                    for r in reqs:
                        write_paragraph(str(r), bullet=True)
    else:
        write_paragraph("Нет данных")

    # 4. Риски
    write_paragraph(
        "4. Риски",
        bold=True,
        indent_first_line=False,
        extra_space_before=leading,
    )
    risks = analysis.get("risks", [])
    if isinstance(risks, list) and risks:
        for r in risks:
            if isinstance(r, str):
                write_paragraph(r, bullet=True)
            elif isinstance(r, dict):
                txt = r.get("description") or r.get("risk") or ""
                if txt:
                    write_paragraph(txt, bullet=True)
    else:
        write_paragraph("Нет данных")

    # 5. Меры по снижению рисков
    write_paragraph(
        "5. Меры по снижению рисков",
        bold=True,
        indent_first_line=False,
        extra_space_before=leading,
    )
    mitig = analysis.get("risk_mitigation", [])
    if isinstance(mitig, list) and mitig:
        for m in mitig:
            if isinstance(m, str):
                write_paragraph(m, bullet=True)
            elif isinstance(m, dict):
                txt = m.get("action") or m.get("description") or ""
                if txt:
                    write_paragraph(txt, bullet=True)
    else:
        write_paragraph("Нет данных")

    # 6. Чек-лист соответствия
    write_paragraph(
        "6. Чек-лист соответствия",
        bold=True,
        indent_first_line=False,
        extra_space_before=leading,
    )
    checklist = analysis.get("compliance_checklist", [])
    if isinstance(checklist, list) and checklist:
        for item in checklist:
            write_paragraph(str(item), bullet=True)
    else:
        write_paragraph("Нет данных")

    # 7. Уточняющие вопросы
    write_paragraph(
        "7. Уточняющие вопросы",
        bold=True,
        indent_first_line=False,
        extra_space_before=leading,
    )
    clar = analysis.get("clarifying_questions", [])
    if isinstance(clar, list) and clar:
        for q in clar:
            write_paragraph(str(q), bullet=True)
    else:
        write_paragraph("Нет данных")

    # 8. Итоговое BRD-резюме
    write_paragraph(
        "8. Итоговое BRD-резюме",
        bold=True,
        indent_first_line=False,
        extra_space_before=leading,
    )
    write_paragraph(analysis.get("brd_summary", "Нет данных"))

    # 9. BPMN — текстовое описание процесса
    write_paragraph(
        "9. BPMN — текстовое описание процесса",
        bold=True,
        indent_first_line=False,
        extra_space_before=leading,
    )
    bpmn = analysis.get("bpmn_text", "")
    if bpmn:
        for line in bpmn.splitlines():
            write_paragraph(line)
    else:
        write_paragraph("Нет данных")

    # 10. Пользовательские истории
    write_paragraph(
        "10. Пользовательские истории",
        bold=True,
        indent_first_line=False,
        extra_space_before=leading,
    )
    stories = analysis.get("user_stories", [])
    if isinstance(stories, list) and stories:
        for idx, s in enumerate(stories, start=1):
            if isinstance(s, str):
                write_paragraph(f"{idx}. {s}")
            elif isinstance(s, dict):
                txt = s.get("title") or s.get("description") or s.get("story") or ""
                if txt:
                    write_paragraph(f"{idx}. {txt}")
    else:
        write_paragraph("Нет данных")

    # Финал
    pdf.save()
    buffer.seek(0)
    return buffer


@app.post("/export_pdf")
async def export_pdf(analysis: Dict[str, Any] = Body(...)):
    """
    Принимает JSON с результатами анализа (тот же, что приходит на фронт),
    возвращает готовый PDF-файл.
    """
    buffer = _build_pdf_buffer(analysis)

    return StreamingResponse(
        buffer,
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=AI_Regulatory_Analyst.pdf"},
    )
