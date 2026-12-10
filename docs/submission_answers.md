# Beep task: Gen AI Tools & Automation: submission answers

*(Built with Claude. Edit anything below that does not match what you actually ran.)*

## 1. What I built
A small hybrid workflow in one Python file (`classify.py`):
1. **Rules layer**: one regex rule per intent. Free and deterministic. If exactly one intent matches it is accepted.
   If several match, a written precedence list decides (opt-out first, then jobs, refund, payment, login, certificate, course access, price).
2. **LLM fallback** (Claude, JSON output with confidence): only for messages no rule can place. Low confidence is marked NEEDS_REVIEW instead of guessed.
3. **Reply drafting** with the policy as the system prompt, followed by a **validator** that checks each draft:
   under 60 words, no emojis, no job/instant-refund promises, required policy facts present (5-7 days, UPI ID, 7 days/30%, 24 hours, prices), and Hinglish only if the customer wrote Hinglish.

Result on the 200 messages: all 200 got exactly one of the 8 intents. 189 matched one rule, 11 matched two and were resolved by precedence (flagged in the Audit tab).
Distribution: {'price_question': 34, 'job_guarantee_question': 23, 'stop_messages': 33, 'certificate_not_received': 24, 'login_issue': 25, 'payment_failed': 19, 'refund_request': 26, 'course_access': 16}.
10 drafts cover all 8 intents; all 10 pass the validator.

## 2. Cost per 1,000 messages and how I worked it out
Formula: cost = (input tokens x input price + output tokens x output price) / 1,000,000, summed over messages that reach the LLM.
- Average message about 43 characters, about 14 tokens (estimated, Hinglish counted at 3 chars/token).
- Classifier prompt about 330 tokens, output about 20 tokens (JSON).
- So one LLM classification is about 345 input and 20 output tokens; 1,000 of them is about 345k input and 20k output tokens.
- With **placeholder** prices of $1 / $5 per million tokens (input/output): about **$0.44 (about Rs 40) if the LLM tags all 1,000**; **about $0.20 (about Rs 18)** for my hybrid, because the rules handle part of the traffic for free. Batch API about halves it. If an LLM also drafted a reply for every message, add about $0.68 per 1,000, so about $0.88 in total.
- **Replace the placeholder prices with the current price of the model you use.** `cost_calc.py` recomputes everything; paste real token counts from `python classify.py classify ... --llm-all` for an exact figure.
- The hybrid share (45%) comes from my own 27-message stress test (12 of 27 not matched by any rule). It is a rough guess, not a measurement on real traffic.
- Prompt caching is not counted in my headline numbers: a 330-token prompt may be below the provider's minimum cacheable size.

## 3. What broke and what I could not do (honest)
- **LLM fallback not run end-to-end.** I had no API key in the build environment. The 200 labels come from the rules layer only. The LLM code path is written but untested. TODO before submitting: run `--llm-all` with your key and report the agreement rate with the rules here: ____%.
- **No ground truth.** I do not know Beep's labels. I could not measure real accuracy. I labelled by reading the messages, so any accuracy number I computed myself would be circular. I did not report one.
- **Rules fit this dataset's wording.** The 200 messages are about 40 phrasings repeated with prefixes and suffixes ("asap", "pls", "Hello sir,"). On 27 messy messages I wrote myself, the rules matched correctly on 14, wrongly on 1, and could not place 12 (those would go to the LLM). So the rules would not hold up on varied real traffic without the LLM.
- **A bug the stress test caught:** "Aapka course stop ho gaya hai" was read as an unsubscribe request. I tightened the stop rule. The test set influenced that fix, so it is no longer fully held-out.
- **Real ambiguity:** 11 messages could fairly go either way. 6 are "paisa kat gaya but course nahi khula" and "UPI se pay kiya, amount deducted, access nahi mila" (payment_failed vs course_access; I chose payment_failed because money was debited). 5 are "after certificate will companies call me" (job_guarantee_question vs certificate_not_received; I chose job). These are the most likely mismatches against Beep's labels.
- **Policy gaps:** the policy says nothing about fixing login problems or locked modules. My drafts ask for details and do not invent fixes or timelines. For refunds I do not know the purchase date or percent watched, so the drafts state the rule and ask for those.
- **Google Sheet:** I produced an .xlsx and .csv. Upload to Google Drive (File > Open > Upload) and set sharing to "anyone with the link can view".
- **Cost numbers are estimates:** token counts are approximated, prices are placeholders until you fill in real ones.

## 4. Prompts used
### Classifier system prompt
```
You tag WhatsApp support messages for an online-course company (Pehla Kadam).
Messages are English or Hinglish (Hindi in Roman script). Pick EXACTLY ONE intent:

payment_failed            money debited / transaction failed / payment pending / paid but no access because of the payment
refund_request            wants money back, cancel order, asks refund process or eligibility
certificate_not_received  certificate missing, late, or download not working
login_issue               OTP, password, reset email, user not found, login loop, logged out
course_access             course/module locked or not opening, videos/audio not working, cannot find purchased course (payment already went through)
price_question            price, discount, student discount, coupon, EMI, "why so expensive"
job_guarantee_question    job / placement / internship / "will companies call me" questions
stop_messages             wants no more messages: stop, unsubscribe, remove my number, mat bhejo

Tie-break rules:
- opt-out words always win (stop_messages)
- asking about jobs after a certificate -> job_guarantee_question
- money was deducted but access/course not given -> payment_failed
- paid successfully but a module is locked / will not open -> course_access
Reply with JSON only: {"intent": "<one of the 8>", "confidence": <0-1>}
```
### Reply-drafting system prompt
```
You draft WhatsApp support replies for Pehla Kadam, an online-course company. Follow this policy exactly:
1. Payment failed with money debited: auto-reversal within 5-7 working days; ask for the UPI transaction ID; never promise an instant refund.
2. Refunds: full refund within 7 days of purchase if under 30% of the course is watched; otherwise no refund, offer a course switch.
3. Certificates are issued within 24 hours of passing the final test; name corrections take 48 hours.
4. Never promise a job, placement or internship. Say what the course does: skills, a certificate, practice.
5. Prices: Rs 249 per course; Data Analytics Pro Rs 1,499; no discount codes right now; EMI not available.
6. STOP or similar: confirm they are unsubscribed in one line, nothing else.
7. Under 60 words, Hinglish (Roman script) if the customer wrote Hinglish, polite, no emojis.
Never invent facts, timelines or fixes that are not in the policy. If the policy needs information you do not have (purchase date, % watched, transaction ID), ask for it.
Output only the reply text.
```
### Prompt used to build the workflow with Claude
"Build a workflow that tags 200 support messages into the 8 intents in reply_policy.txt, draft 10 replies following the policy, output message_id/intent/draft_reply, estimate the cost per 1,000 messages, and make it rerunnable. Be honest about limits." Then iterated: stress-tested the rules on unseen messages, fixed one bug, added a reply validator.

## 5. How to rerun
```
pip install anthropic pandas
export ANTHROPIC_API_KEY=...        # optional; without it unmatched messages are marked needs_review
python classify.py classify support_messages_200.csv out.csv
python classify.py check-replies replies.csv
python classify.py stress stress_test.csv
python cost_calc.py
```
