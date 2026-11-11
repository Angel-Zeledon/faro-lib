"""Voice mode's planner: a spoken command becomes a short list of UI steps.

The contract is `Frontend/src/lib/voice/contract.ts`. The browser turns speech
into text and tries to understand it with no model at all; only what it cannot
resolve reaches `POST /voice/resolve` (`backend/api/v1/voice.py`), which asks
the one configured LLM for a plan and answers `VoiceResolveResponse`. When the
model says the utterance asks for INFORMATION (`intent: "question"`), nothing
runs on screen and the client sends it to `POST /voice/ask` (`ask.py`), which
answers out loud through the assistant core.

What this package does NOT do, on purpose:

* **It executes nothing.** It returns steps (navigate, click a ref, type into a
  ref, ...). The user's own browser runs them, with the user's own session and
  permissions, and asks for confirmation first for anything that may change
  data (`docs/assistant-actions.md`). A viewer can be planned a click on a
  button the viewer's screen shows; the API behind that button still refuses.
* **It trusts nothing the model says.** `plan.validate_plan` keeps only the
  whitelisted ops, only refs that were in the request (and not disabled), only
  screen paths that were in the request, at most `MAX_STEPS` steps, and stops at
  the first step that breaks a rule — a plan with a hole in it is not the plan
  the user asked for.
* **It writes no business state.** A resolve touches only the shared
  rate-limit window (skipped in testing mode) and the day's voice usage
  counter, which enforces the plan's daily ceiling (`quota.py`).
* **A plan never comes without the model.** A missing key, a provider without
  credit, a timeout: `voice_llm_unavailable` (503), and the frontend says only
  simple commands work. A made-up plan would be worse than none. (A spoken
  QUESTION is different: `/voice/ask` answers it from the data by rules, as
  the chat does, and says so.)

Modules:
    schema.py   request validation (field limits from the contract)
    prompt.py   the system prompt and the compact line format of the screen
    plan.py     defensive parsing + validation of the model's answer
    service.py  the call: rate limit, LLM, error mapping, usage log
    ask.py      a spoken question -> the assistant core (channel "voice")
    quota.py    the daily ceilings: voice AI calls and transcribed seconds
"""
from backend.voice.ask import ask
from backend.voice.service import resolve

__all__ = ["ask", "resolve"]
