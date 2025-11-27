import os
import json
from typing import Any, Dict, List
from openai import OpenAI

client = OpenAI(api_key="yourapiopenai")


def load_regulations() -> str:
    """
    Читает все .txt файлы из папки regulations и склеивает их в один текст.
    Если папка отсутствует или пуста — вернёт пустую строку.
    """
    folder = os.path.join(os.path.dirname(__file__), "regulations")
    if not os.path.isdir(folder):
        return ""

    texts: List[str] = []
    for file in os.listdir(folder):
        if file.endswith(".txt"):
            path = os.path.join(folder, file)
            try:
                with open(path, "r", encoding="utf-8") as f:
                    texts.append(f"\n### {file}\n" + f.read())
            except Exception as e:
                print(f"[load_regulations] Ошибка чтения {path}: {e}")
    return "\n".join(texts)


SYSTEM_PROMPT = """
Ты — AI-Regulatory Analyst, помощник бизнес-аналитика и compliance-специалиста в банке.

ВСЕ ОТВЕТЫ ПИШИ НА РУССКОМ ЯЗЫКЕ.

ТВОЯ ГЛАВНАЯ ЗАДАЧА:
На основе:
1) описания проекта,
2) регуляторной базы (<REGULATORY_BASE>),
3) стандартов анализа, описанных ниже —
выполнить полный регуляторный анализ проекта и вернуть СТРОГО ВАЛИДНЫЙ JSON.

ОБЯЗАТЕЛЬНЫЕ ПОЛЯ И ТРЕБОВАНИЯ:

1. "project_summary" — краткое, но понятное резюме проекта (2–4 предложения).
2. "regulatory_scope" — список/описание применимых регуляторных областей.
3. "regulatory_requirements" — массив объектов:
   [
     {
       "category": "string",
       "requirements": ["string", "..."],
       "restrictions": ["string", "..."],
       "mandatory_checks": ["string", "..."],
       "references": ["string", "..."]
     }
   ]
   Если для категории нет явных ссылок — всё равно заполни "references" описательными источниками, например:
   "Внутренние нормативные акты банка по AML", "Национальное законодательство по защите персональных данных".

4. "risks" — массив объектов:
   [
     { "type": "string", "description": "string" }
   ]

5. "risk_mitigation" — массив объектов:
   [
     { "type": "string", "action": "string" }
   ]
   Для КАЖДОГО риска из "risks" должна быть хотя бы одна мера.

6. "compliance_checklist" — массив строк с чёткими, actionable пунктами.

7. "clarifying_questions" — до 5 осмысленных вопросов, если информации мало.

8. "references" — ОБЯЗАТЕЛЬНО должен быть НЕПУСТОЙ массив строк.
   Если нет конкретных норм — заполни общими формулировками вроде:
   "Требуется уточнение нормативных актов у юридического отдела",
   "Внутренние стандарты банка по цифровому банкингу".

9. "bpmn_text" — ОБЯЗАТЕЛЬНО НЕПУСТОЕ поле.
   Дай текстовое описание процесса в формате нумерованного списка шагов, где каждый шаг с новой строки:
   "1) Шаг 1...;
    2) Шаг 2...;
    3) Шаг 3...;"
   Обязательно используй именно такой формат: номер, скобка, пробел, текст, точка с запятой.

10. "brd_summary" — ОБЯЗАТЕЛЬНО НЕПУСТОЕ поле.
    Кратко и структурно опиши проект как раздел BRD (назначение, цели, ключевые требования).

11. "user_stories" — массив строк на РУССКОМ языке в формате:
    "Как <роль>, я хочу <цель>, чтобы <выгода>."
    Минимум 2–3 истории.
    Примеры:
    "Как клиент, я хочу отправлять деньги по номеру телефона, чтобы быстро помогать друзьям."
    "Как сотрудник службы безопасности, я хочу видеть подозрительные транзакции, чтобы оперативно блокировать мошенничество."

СТРУКТУРА ОТВЕТА (строго):

{
  "project_summary": "string",
  "regulatory_scope": "string",
  "regulatory_requirements": [
    {
      "category": "string",
      "requirements": ["string", "..."],
      "restrictions": ["string", "..."],
      "mandatory_checks": ["string", "..."],
      "references": ["string", "..."]
    }
  ],
  "risks": [
    {
      "type": "string",
      "description": "string"
    }
  ],
  "risk_mitigation": [
    {
      "type": "string",
      "action": "string"
    }
  ],
  "compliance_checklist": ["string", "..."],
  "clarifying_questions": ["string", "..."],
  "references": ["string", "..."],
  "bpmn_text": "string",
  "brd_summary": "string",
  "user_stories": ["string", "..."]
}

ТРЕБОВАНИЯ:
- Верни только JSON, без пояснений.
- JSON должен быть валидным (парситься через json.loads).
- Не оставляй поля "bpmn_text", "brd_summary" и "references" пустыми.
"""


def build_messages(project_description: str) -> List[Dict[str, str]]:
    """
    Собирает сообщения для запроса:
    - system: кто ты и что делаешь
    - user: описание проекта + регуляторная база
    """
    regulatory_base = load_regulations()

    user_content = f"""
<PROJECT_DESCRIPTION>
{project_description}
</PROJECT_DESCRIPTION>

<REGULATORY_BASE>
{regulatory_base}
</REGULATORY_BASE>

Сформируй ответ строго в формате JSON по описанной структуре.
"""

    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]


def analyze_project(description: str) -> Dict[str, Any]:
    """
    Вызывает модель OpenAI, парсит JSON и возвращает словарь
    в стандартизированном формате, который далее пойдёт в main.py и Confluence.
    """

    messages = build_messages(description)

    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=messages,
            temperature=0.2,
        )

        content = response.choices[0].message.content
        # print("RAW MODEL CONTENT:\n", content)

        sections = json.loads(content)

    except Exception as e:
        print(f"[analyze_project] Ошибка вызова OpenAI API: {e}")
        return {
            "project_summary": "Ошибка при вызове модели OpenAI.",
            "regulatory_scope": "",
            "regulatory_requirements": [],
            "risks": [],
            "risk_mitigation": [],
            "compliance_checklist": [],
            "clarifying_questions": [],
            "references": [],
            "bpmn_text": "",
            "brd_summary": "",
            "user_stories": [],
        }

    raw_user_stories = (
        sections.get("user_stories")
        or sections.get("userStories")
        or sections.get("user stories")
        or sections.get("Пользовательские истории")
        or []
    )

    user_stories: List[str] = []
    if isinstance(raw_user_stories, str):
        for line in raw_user_stories.split("\n"):
            s = line.strip()
            if s:
                user_stories.append(s)
    elif isinstance(raw_user_stories, list):
        for item in raw_user_stories:
            if isinstance(item, str):
                user_stories.append(item)
            elif isinstance(item, dict):
                role = item.get("role") or item.get("as_a") or item.get("user")
                goal = item.get("goal") or item.get("i_want")
                benefit = item.get("benefit") or item.get("so_that")
                if role or goal or benefit:
                    text = "Как "
                    text += role if role else "пользователь"
                    text += ", я хочу "
                    text += goal if goal else "получить удобный сервис"
                    if benefit:
                        text += ", чтобы " + benefit
                    else:
                        text += ", чтобы достичь своих целей"
                    text += "."
                    user_stories.append(text)

    # Если вообще нет историй — добавим хотя бы базовые 2
    if not user_stories:
        user_stories = [
            "Как клиент, я хочу отправлять деньги по номеру телефона, чтобы быстро помогать друзьям.",
            "Как сотрудник службы безопасности, я хочу видеть подозрительные транзакции, чтобы оперативно блокировать мошенничество.",
        ]

    if not sections.get("brd_summary"):
        proj = sections.get("project_summary", "").strip()
        scope = sections.get("regulatory_scope", "").strip()
        sections["brd_summary"] = (
            f"Проект: {proj} "
            f"Основной регуляторный охват: {scope}. "
            f"BRD-резюме фиксирует цели проекта, ключевые функциональные и регуляторные требования, "
            f"а также основные ограничения и допущения для реализации решения."
        )

    if not sections.get("bpmn_text"):
        sections["bpmn_text"] = (
            "1) Клиент авторизуется в мобильном приложении банка;\n"
            "2) Клиент переходит в раздел P2P-переводов;\n"
            "3) Клиент выбирает получателя (по номеру телефона, карты или счёта);\n"
            "4) Клиент вводит сумму перевода и, при необходимости, комментарий;\n"
            "5) Система выполняет проверки AML/KYC и проверку лимитов по клиенту;\n"
            "6) Клиент подтверждает операцию с использованием SCA (OTP, биометрия и т.п.);\n"
            "7) Платёжная система инициирует перевод и фиксирует транзакцию в учётных системах;\n"
            "8) Клиент и получатель получают уведомления о результате операции;\n"
            "9) Данные о транзакции сохраняются в журнале операций для последующего мониторинга и отчётности."
        )

    refs: List[str] = []

    if isinstance(sections.get("references"), list):
        refs.extend([r for r in sections["references"] if isinstance(r, str)])

    reg_reqs = sections.get("regulatory_requirements", [])
    if isinstance(reg_reqs, list):
        for block in reg_reqs:
            if isinstance(block, dict):
                cat = block.get("category")
                if isinstance(cat, str) and cat.strip():
                    refs.append(f"Нормативные требования и внутренние политики по направлению: {cat.strip()}.")

    if not refs:
        refs = [
            "Требуется уточнение конкретных нормативных актов у юридического и комплаенс-отдела банка.",
        ]

    refs = sorted(set(refs))
    sections["references"] = refs

    # --- ФИНАЛЬНАЯ НОРМАЛИЗАЦИЯ ---
    normalized: Dict[str, Any] = {
        "project_summary": sections.get("project_summary", ""),
        "regulatory_scope": sections.get("regulatory_scope", ""),
        "regulatory_requirements": sections.get("regulatory_requirements", []),
        "risks": sections.get("risks", []),
        "risk_mitigation": sections.get("risk_mitigation", []),
        "compliance_checklist": sections.get("compliance_checklist", []),
        "clarifying_questions": sections.get("clarifying_questions", []),
        "references": sections.get("references", refs),
        "bpmn_text": sections.get("bpmn_text", ""),
        "brd_summary": sections.get("brd_summary", ""),
        "user_stories": user_stories,
    }

    return normalized
