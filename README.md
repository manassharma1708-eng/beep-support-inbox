# Support-inbox automation (Beep hiring task: Gen AI Tools & Automation)

Tags 200 WhatsApp support messages (English + Hinglish) into the 8 intents in `data/reply_policy.txt`,
drafts policy-compliant replies, and estimates cost per 1,000 messages.
Pehla Kadam is a fictional company; all data is made up for the task.

## How it works
1. **Rules layer** (free, deterministic): one regex per intent. One match = accept. Several matches = a written precedence list decides
   (opt-out > jobs > refund > payment > login > certificate > course access > price). Ambiguous rows are flagged.
2. **LLM fallback** (Claude, JSON + confidence): only for messages no rule matches. Low confidence = `NEEDS_REVIEW`. Without an API key, such rows are marked `needs_review` instead of guessed.
3. **Reply validator**: checks each draft is under 60 words, has no emojis, makes no job or instant-refund promise, contains the required policy facts, and matches the customer's language.

## Run it
```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY=...        # optional (LLM fallback). Never commit keys.

python classify.py classify data/support_messages_200.csv out.csv            # rules (+LLM fallback if key set)
python classify.py classify data/support_messages_200.csv out.csv --llm-all # LLM for every message (prints token usage)
python classify.py check-replies outputs/replies.csv                        # validate the 10 drafts
python classify.py stress tests/stress_test.csv                             # rules vs 27 unseen messy messages
python cost_calc.py                                                         # cost per 1,000 messages
```

## Outputs
- `outputs/beep_submission_sheet.xlsx` / `.csv`: `message_id, intent, draft_reply` (+ an Audit tab with method and ambiguity flags)
- `outputs/replies.csv`: the 10 drafted replies
- `docs/submission_answers.md`: cost working, what broke, limits, prompts

## Honest limits
- The LLM fallback is written but was **not run end to end** when the 200 labels were produced (no API key); the labels come from the rules layer.
- The 200 messages are about 40 phrasings repeated, so the rules fit this data. On 27 messier messages: 14 correct, 1 wrong, 12 unmatched (would go to the LLM).
- 11 messages are genuinely ambiguous (payment_failed vs course_access; job_guarantee_question vs certificate_not_received) and are flagged.
- No ground-truth labels, so no accuracy figure is claimed.
- Cost uses estimated token counts and placeholder prices in `cost_calc.py`; update before relying on it.
