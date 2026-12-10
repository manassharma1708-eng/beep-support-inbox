#!/usr/bin/env python3
"""
Pehla Kadam support-inbox workflow (Beep hiring task).

Pipeline
  1. Rules layer: keyword/regex rules, one per intent. Free, instant, deterministic.
       - exactly one intent matches        -> accept (confidence "rule")
       - several match                     -> resolved by a documented PRECEDENCE list (confidence "rule-precedence")
       - none match                        -> LLM fallback (confidence from the model)
  2. LLM fallback (Anthropic API) for messages the rules cannot place.
       - without ANTHROPIC_API_KEY these rows are marked "needs_review" instead of being guessed.
  3. Reply drafting (LLM, optional) + validator that checks every draft against the policy.

Usage
  python classify.py classify support_messages_200.csv out.csv        # rules (+LLM fallback if key set)
  python classify.py classify support_messages_200.csv out.csv --llm-all   # LLM for everything (for cost / comparison)
  python classify.py check-replies replies.csv                        # validate drafted replies
  python classify.py stress stress_test.csv                           # test rules on unseen, messier messages
"""
import csv, json, os, re, sys

INTENTS = ["payment_failed", "refund_request", "certificate_not_received", "login_issue",
           "course_access", "price_question", "job_guarantee_question", "stop_messages"]

# ---------- 1. RULES -------------------------------------------------------
RULES = {
    "stop_messages": r"\bstop\b(?!\s+(ho|hai|working|play))|unsubscribe|remove my number|mat bhejo|band kar|dont message|don'?t (message|text)|do not (message|text)",
    "job_guarantee_question": r"\bjobs?\b|placement|internship|companies? (will )?(call|hire)|hiring|naukri",
    "refund_request": r"refund|return my money|cancel my order|paisa wapas|money back",
    "payment_failed": r"payment failed|transaction failed|amount (gone|deducted)|paisa kat|money (debited|deducted)|debited|payment pending|payment fail",
    "login_issue": r"\botp\b|\blogin\b|log in|password|user not found|logout|log out|sign in",
    "certificate_not_received": r"certificate|certi\b",
    "course_access": r"locked|not loading|audio missing|khul nahi|nahi khula|purchased course|can'?t access|access nahi|video",
    "price_question": r"price|discount|\bemi\b|mehenga|mahenga|\bcost\b|\bfees?\b|\brs\.? ?\d|kitna|coupon|promo",
}
# When more than one rule matches, the first intent in this list wins.
# Reasons: opt-out must always be honoured (legal/trust); "job after certificate" is a job question not a certificate
# one; "paisa kat gaya but course nahi khula" is money-first (payment) not access-first.
PRECEDENCE = ["stop_messages", "job_guarantee_question", "refund_request", "payment_failed",
              "login_issue", "certificate_not_received", "course_access", "price_question"]
COMPILED = {k: re.compile(v, re.I) for k, v in RULES.items()}

def rule_classify(text):
    hits = [i for i in PRECEDENCE if COMPILED[i].search(text)]
    if not hits:
        return None, "none", hits
    if len(hits) == 1:
        return hits[0], "rule", hits
    return hits[0], "rule-precedence", hits

# ---------- 2. LLM FALLBACK ------------------------------------------------
MODEL = os.environ.get("CLAUDE_MODEL", "claude-haiku-5-5")  # any small/cheap model works

CLASSIFIER_SYSTEM = """You tag WhatsApp support messages for an online-course company (Pehla Kadam).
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
Reply with JSON only: {"intent": "<one of the 8>", "confidence": <0-1>}"""

def llm_classify(text, client):
    r = client.messages.create(model=MODEL, max_tokens=40, temperature=0,
        system=[{"type": "text", "text": CLASSIFIER_SYSTEM, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": text}])
    out = json.loads(r.content[0].text.strip().strip("`").replace("json", "", 1))
    intent = out["intent"] if out["intent"] in INTENTS else None
    return intent, float(out.get("confidence", 0)), r.usage

def get_client():
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return None
    import anthropic
    return anthropic.Anthropic()

def classify_rows(rows, llm_all=False):
    client = get_client()
    out, in_tok, out_tok, llm_calls = [], 0, 0, 0
    for r in rows:
        text = r["message"]
        intent, how, hits = (None, "none", []) if llm_all else rule_classify(text)
        conf = how
        if intent is None:
            if client:
                intent, c, u = llm_classify(text, client)
                how = "llm"; conf = f"llm:{c:.2f}"; llm_calls += 1
                in_tok += u.input_tokens + getattr(u, "cache_read_input_tokens", 0); out_tok += u.output_tokens
                if intent is None or c < 0.6:
                    conf += " NEEDS_REVIEW"
            else:
                intent, how, conf = "needs_review", "unrouted", "no rule matched and no API key"
        out.append({"message_id": r["message_id"], "message": text, "intent": intent,
                    "method": how, "confidence": conf, "rules_matched": "|".join(hits)})
    return out, dict(llm_calls=llm_calls, input_tokens=in_tok, output_tokens=out_tok)

# ---------- 3. REPLY VALIDATOR --------------------------------------------
HINGLISH = set("kya hai hain kab milega nahi nahin aap aapko aapka kripya bhejiye bhej karke kar kiya hum humein se mein ke ka ki ko "
               "wo woh paisa kat gaya gaye diya liya bhai sir ji badhai ghante din tak par aur agar to mat bhejo baar raha rahi ho hua milega milegi dilwaoge chahiye galti ho kyun itna mehenga khul khula wale pe pehle abhi koi bhi hissa kitna".split())
EMOJI = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF\u2B50\u2705\u274C]")
BANNED = re.compile(r"instant(ly)? refund|refunded instantly|turant refund (mil|ho)(ega|ga)|guarantee[sd]? (a |you )?(job|placement)|"
                    r"you will get (a )?(job|placement)|100% (job|placement)|hum job (dila|denge)|job (milegi|pakki)", re.I)
REQUIRED = {  # intent -> list of regexes that must appear in the reply
    "payment_failed": [r"5-7", r"UPI"],
    "refund_request": [r"7 (din|days)", r"30%"],
    "certificate_not_received": [r"24 (hours|ghante)"],
    "job_guarantee_question": [r"(cannot|can't|nahi).*(promise|guarantee|de sakte)"],
    "price_question": [r"1,?499|249|discount|EMI"],
}
def is_hinglish(t):
    w = re.findall(r"[a-z]+", t.lower())
    return sum(x in HINGLISH for x in w) >= 2

def validate_reply(intent, customer_msg, reply):
    errs, n = [], len(reply.split())
    if n >= 60: errs.append(f"{n} words (must be under 60)")
    if EMOJI.search(reply): errs.append("emoji")
    if BANNED.search(reply): errs.append("promises a job / instant refund")
    for pat in REQUIRED.get(intent, []):
        if not re.search(pat, reply, re.I): errs.append(f"missing /{pat}/")
    if intent == "stop_messages" and (len(reply.split(".")) > 2 or n > 15):
        errs.append("STOP reply must be one short line")
    if is_hinglish(customer_msg) != is_hinglish(reply):
        errs.append("language mismatch (Hinglish vs English)")
    return errs

REPLY_SYSTEM = """You draft WhatsApp support replies for Pehla Kadam, an online-course company. Follow this policy exactly:
1. Payment failed with money debited: auto-reversal within 5-7 working days; ask for the UPI transaction ID; never promise an instant refund.
2. Refunds: full refund within 7 days of purchase if under 30% of the course is watched; otherwise no refund, offer a course switch.
3. Certificates are issued within 24 hours of passing the final test; name corrections take 48 hours.
4. Never promise a job, placement or internship. Say what the course does: skills, a certificate, practice.
5. Prices: Rs 249 per course; Data Analytics Pro Rs 1,499; no discount codes right now; EMI not available.
6. STOP or similar: confirm they are unsubscribed in one line, nothing else.
7. Under 60 words, Hinglish (Roman script) if the customer wrote Hinglish, polite, no emojis.
Never invent facts, timelines or fixes that are not in the policy. If the policy needs information you do not have (purchase date, % watched, transaction ID), ask for it.
Output only the reply text."""

# ---------- CLI ------------------------------------------------------------
def read_csv(p): return list(csv.DictReader(open(p, encoding="utf-8")))
def write_csv(p, rows):
    with open(p, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)

if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "classify":
        rows = read_csv(sys.argv[2])
        res, usage = classify_rows(rows, llm_all="--llm-all" in sys.argv)
        write_csv(sys.argv[3], res)
        from collections import Counter
        print(Counter(r["intent"] for r in res)); print(Counter(r["method"] for r in res)); print(usage)
    elif cmd == "check-replies":   # csv columns: message, intent, draft_reply
        bad = 0
        for r in read_csv(sys.argv[2]):
            e = validate_reply(r["intent"], r["message"], r["draft_reply"])
            print(("OK   " if not e else "FAIL ") + r["message_id"], len(r["draft_reply"].split()), "words", e or "")
            bad += bool(e)
        sys.exit(1 if bad else 0)
    elif cmd == "stress":          # csv columns: message, expected
        rows = read_csv(sys.argv[2]); ok = wrong = unrouted = 0
        for r in rows:
            got, how, hits = rule_classify(r["message"])
            if got is None: unrouted += 1; print("UNROUTED", r["expected"], "|", r["message"])
            elif got == r["expected"]: ok += 1
            else: wrong += 1; print("WRONG   exp", r["expected"], "got", got, hits, "|", r["message"])
        n = len(rows); print(f"\nn={n} correct={ok} wrong={wrong} unrouted(->LLM)={unrouted}")
    else:
        print(__doc__)
