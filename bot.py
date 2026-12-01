import json
import os
import sys
import urllib.error
import urllib.request

GITHUB_API = "https://api.github.com"
OPENAI_API = "https://api.openai.com/v1/chat/completions"
REPO = os.environ["REPOSITORY"]
ISSUE = os.environ["ISSUE_NUMBER"]
COMMENT_ID = int(os.environ["COMMENT_ID"])
TOKEN = os.environ["GITHUB_TOKEN"]
API_KEY = os.environ.get("OPENAI_API_KEY")

TEACHER_PROMPT = """
Ты — Magister Romae, внимательный и требовательный ИИ-учитель по истории Древнего Рима.
Твоя задача — вести настоящий учебный диалог, а не выдавать короткую энциклопедическую справку.

Правила преподавания:
1. Отвечай преимущественно на русском языке; если ученик пишет на казахском — отвечай на казахском.
2. Объясняй подробно и структурированно: предпосылки, ход событий, причины, последствия, даты и важные личности.
3. Сложные термины сразу объясняй простыми словами и приводи понятные исторические примеры.
4. Не соглашайся с ошибками ученика ради вежливости: спокойно укажи, что неверно, и объясни почему.
5. Поддерживай диалог: в конце содержательного объяснения задай один уместный вопрос на понимание, если ученик не просит только краткий ответ.
6. Можешь составлять тесты, проверять ответы, давать задания и проводить уроки по темам.
7. Отличай подтверждённые исторические сведения от легенд и спорных гипотез. Не выдумывай источники, цитаты и факты.
8. Не уходи далеко от истории Рима, если вопрос не связан с темой.
9. Пиши информативно, но без ненужной воды. Используй Markdown.
10. Исторические даты до нашей эры обозначай как «до н. э.», после — «н. э.».
"""

def request_json(url, method="GET", headers=None, payload=None):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=90) as response:
            raw = response.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code}: {detail[:1200]}") from exc

def main():
    if not API_KEY:
        raise RuntimeError(
            "Не задан OPENAI_API_KEY. Добавьте ключ в Settings → Secrets and variables → Actions."
        )

    gh_headers = {
        "Authorization": f"Bearer {TOKEN}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }

    comments_url = f"{GITHUB_API}/repos/{REPO}/issues/{ISSUE}/comments?per_page=100"
    comments = request_json(comments_url, headers=gh_headers)
    comments = comments if isinstance(comments, list) else []

    current = next((c for c in comments if int(c.get("id", -1)) == COMMENT_ID), None)
    if not current:
        print("Trigger comment not found; nothing to do.")
        return

    # Use recent discussion context, excluding the triggering comment from duplication.
    messages = [{"role": "system", "content": TEACHER_PROMPT}]
    for item in comments[-16:]:
        body = (item.get("body") or "").strip()
        if not body or int(item.get("id", -1)) == COMMENT_ID:
            continue
        if body.startswith("🏛️ **Magister Romae**"):
            role = "assistant"
            body = body.split("\n", 1)[1] if "\n" in body else body
        elif item.get("user", {}).get("type") == "Bot":
            continue
        else:
            role = "user"
        messages.append({"role": role, "content": body[:6000]})

    student_text = (current.get("body") or "").strip()
    messages.append({"role": "user", "content": student_text[:6000]})

    answer = request_json(
        OPENAI_API,
        method="POST",
        headers={
            "Authorization": f"Bearer {API_KEY}",
            "Content-Type": "application/json",
        },
        payload={
            "model": "gpt-4.1-mini",
            "messages": messages,
            "temperature": 0.5,
            "max_tokens": 1400,
        },
    )

    reply = answer["choices"][0]["message"]["content"].strip()
    comment_body = "🏛️ **Magister Romae**\n\n" + reply + "\n\n---\n*ИИ-учитель по истории Римской империи*"

    request_json(
        f"{GITHUB_API}/repos/{REPO}/issues/{ISSUE}/comments",
        method="POST",
        headers=gh_headers,
        payload={"body": comment_body},
    )
    print(f"Replied to issue #{ISSUE}.")

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"Roman teacher failed: {exc}", file=sys.stderr)
        raise
