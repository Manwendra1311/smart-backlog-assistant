# Smart Backlog Assistant

Turns meeting notes, specs and emails into prioritized user stories, and compares them with the backlog you already have.

For each document (PDF, TXT, MD or pasted text) you get:

- a summary and a list of key requirements, each with the exact words it came from
- user stories with acceptance criteria, category, priority and the reason for that priority
- overlap with your existing backlog (JSON): new, extends or duplicate
- open questions, out-of-scope items and problems in the existing backlog
- Markdown and JSON export

## Run it

You need Python 3.11 or newer.

```
python run.py
```

On some systems the command is `python3 run.py`. The first run installs dependencies into `.venv`, then opens <http://localhost:8000>. If port 8000 is taken, it uses the next free one and prints the address.

**To use AI**, open the `.env` file that the first run creates, add one key, and reload the page.

| Provider | Setting | Where to get a key | Cost |
| --- | --- | --- | --- |
| Google Gemini | `GEMINI_API_KEY` | <https://aistudio.google.com/apikey> | Free tier with rate limits. Google may use free-tier content to improve its products, so don't send confidential documents. |
| Anthropic Claude | `ANTHROPIC_API_KEY` | <https://platform.claude.com> | Prepaid credits |

**Without a key**, choose *Offline demo*. It uses keyword rules, not AI, so that anyone can try the app. Its stories are rough by design.

Quickest demo: click **Sprint planning notes**, then **Create stories**.

<details>
<summary>Manual setup</summary>

```
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # Windows: copy .env.example .env
uvicorn app.main:app --host 127.0.0.1 --port 8000
```
</details>

## Host it online

`render.yaml` sets the app up on [Render](https://render.com)'s free plan, so it can be opened from a computer without Python.

1. Create a GitHub repository and upload the contents of this folder, with `render.yaml` at the top level. Don't upload `.env` or `.venv`.
2. In Render, choose **New > Blueprint** and connect the repository.
3. When asked, enter an `APP_PASSWORD` of your choice and a `GEMINI_API_KEY` or `ANTHROPIC_API_KEY`. Leave the other blank. With neither, use the offline demo.
4. Open the `onrender.com` address. Enter any username and your password.

A hosted copy refuses to open until a password is set, because visitors would otherwise be able to spend your API credit. The free plan sleeps after 15 minutes without visits and takes about a minute to wake, so open the link shortly before a demo.

## Test it

Activate the environment first (`source .venv/bin/activate`, or `.venv\Scripts\activate` on Windows).

```
python -m pytest                       # free, no key needed
python scripts/evaluate.py --offline   # scores the keyword baseline
python scripts/evaluate.py             # scores Gemini, uses your key
python scripts/evaluate.py --claude    # scores Claude, uses your key
```

## How it works

```mermaid
flowchart LR
    D[Document<br/>PDF, TXT, MD] --> P[Read and validate]
    B[Backlog JSON] --> P
    P --> E{{AI step 1<br/>Extract requirements}}
    E --> Q[Code: verify quotes]
    Q --> S{{AI step 2<br/>Write stories,<br/>compare with backlog}}
    S --> C[Code: check the plan]
    C -- errors, once --> S
    C --> R[Results and export]
```

The AI does the reading and writing. Code does everything that has a right answer: assigning IDs, confirming that quotes exist, confirming that every requirement is covered, and confirming that referenced backlog items are real.

| Path | What it holds |
| --- | --- |
| `run.py` | One-command launcher |
| `render.yaml` | Online hosting setup |
| `app/main.py` | Web server and progress stream |
| `app/pipeline.py` | The sequence of steps, including the repair attempt |
| `app/prompts.py` | All prompts |
| `app/ai_engine.py` | What both AI providers share |
| `app/gemini_engine.py`, `app/claude_engine.py` | API calls and error handling for each provider |
| `app/offline_engine.py` | Keyword baseline (no AI) |
| `app/checks.py` | Quality checks |
| `app/documents.py` | PDF, text and JSON reading |
| `app/models.py` | Data shapes, also used as the AI's output schema |
| `app/static/` | Web page |
| `samples/` | Three sample documents and a backlog |

More detail: [Design and prompts](docs/DESIGN.md) · [Testing and reflection](docs/TESTING.md)

## Backlog format

```json
[{"id": "FER-101", "title": "Export order list as CSV", "description": "...", "status": "To do", "priority": "low"}]
```

Only `id` and `title` are required. `key` and `summary` also work, and the list can sit under `items`, `issues` or `backlog`.

## Privacy

With `run.py`, the server listens only on your computer. A hosted copy runs on Render, so uploads pass through its servers. With Gemini or Claude selected, the document's text and the backlog are sent to Google or Anthropic. With the offline demo, nothing leaves your computer. The app doesn't save uploads.
