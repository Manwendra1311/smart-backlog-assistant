# Design

## The problem

Decisions made in meetings, specs and emails reach the backlog late, incomplete or twice. Someone has to reread the source, work out what was actually agreed, write it up as stories and search the tracker for overlap. When that is rushed, teams build things nobody asked for, miss limits such as "within 10 seconds", and create duplicates.

### Use cases

1. **After a meeting.** A product owner has messy notes with small talk, reversals and rejected ideas. They need only the final decisions, as stories.
2. **From a spec.** A team lead receives a PDF. They need every requirement covered, with the numeric limits kept in the acceptance criteria.
3. **Backlog check.** Before adding work, the team needs to know what already exists, what would be extended, and which existing items duplicate each other.

## Architecture

The README has the diagram. The data flow is:

1. `documents.py` turns the upload into text, or stops with a clear message before any API cost.
2. **AI step 1** extracts requirements, each with an exact quote.
3. Code assigns IDs (R1, R2) and checks that each quote is in the document.
4. **AI step 2** receives the requirements and backlog, and writes stories.
5. Code checks the plan. If it finds errors, step 2 runs once more with those errors listed. The better version is kept, and anything unresolved is shown to the user.

### Key decisions

| Decision | Why |
| --- | --- |
| Two AI calls, not one | Extraction should be literal and planning needs judgment. Separate steps can be checked separately, and planning can't quietly invent a requirement. |
| Quotes checked by code | A model can state an invented requirement confidently. An exact quote is easy to verify. |
| Structured outputs | The API holds the answer to a schema generated from `models.py`, so there is no fragile JSON parsing. |
| One repair attempt | Specific errors are often fixable, but unlimited retries would make cost and time unpredictable. |
| No silent fallback to the offline engine | If the AI fails, the user sees why. Swapping in weaker results unannounced would mislead them. |
| Long documents are refused, not shortened | Cutting the end off would lose requirements without anyone noticing. |
| Two AI providers behind one interface | Prompts and checks are shared, so a provider is one small file. Gemini has a free tier, so reviewers can run the AI path at no cost. |
| No database or frontend framework | The app doesn't need them, and reviewers can run it with one command. |

## Prompt design

The full prompts are in `app/prompts.py`. These are the parts that matter most.

**Handle changes of mind.**
> If people change their minds, keep only the final decision.

Meeting notes often contain "Excel. Actually no, CSV." Without this rule, a summary can include both.

**Ask for evidence.**
> For source_quote, copy one contiguous run of words exactly as it appears

This lets code verify the answer. It asks for unedited words because "helpful" typo fixes would break the comparison.

**Make "nothing" an acceptable answer.**
> An empty requirements list is a correct answer when nothing concrete is asked for.

Models tend to fill the space they are given. This steers vague input toward open questions instead of invented stories.

**Reason before choosing.** The prompt and the schema both put `priority_reason` before `priority`. The model writes its evidence first, so the label follows from the evidence.

**Define the labels.** High, medium and low each have a test, for example "data loss, security, legal, revenue or a stated deadline is at stake". Without definitions, most items drift toward high.

**Show one contrast.** A weak and a strong acceptance criterion sit side by side. It is short, and it demonstrates "testable" better than a description does. One weakness: the example is about a CSV export, which also appears in the first sample, so an example from another field would make for a fairer test.

**Treat uploads as data.** Documents go inside tags, the system prompt says to ignore instructions found there, and code breaks any closing tag hidden in the text. This reduces the risk of prompt injection but doesn't remove it. The damage is limited because the model has no tools: the worst case is a bad story that a person reviews.

**Give precise feedback.** The repair prompt lists the actual failures, such as "R2 isn't covered by any story", rather than asking the model to try harder.

## How AI was used in development

This project was built with Claude, working from the project brief. Claude helped with:

- **Problem:** narrowing the brief to the three use cases above
- **Design:** the two-step pipeline, the split between AI and code, and the prompts
- **Implementation:** the code, web page, sample documents and tests
- **Checking:** running the tests, using the app in a browser and fixing what turned up, such as story numbers appearing out of order after sorting
- **Documentation:** drafting these files
