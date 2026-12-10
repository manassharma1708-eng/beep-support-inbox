#!/usr/bin/env python3
"""
Cost per 1,000 messages.  Edit the PRICES block with the CURRENT prices from your provider's pricing page
(I did not hard-code real prices because they change).  Token counts are ESTIMATES (chars/4 for English-like text,
chars/3 for Hinglish) unless you paste real usage numbers from a run (classify.py --llm-all prints them).

  python cost_calc.py   (run from the repo root)
"""
import csv
from classify import CLASSIFIER_SYSTEM, REPLY_SYSTEM

# ---- PRICES: USD per 1,000,000 tokens  (PLACEHOLDERS - replace with real, current prices) ----
IN_PRICE, OUT_PRICE = 1.00, 5.00
CACHE_READ_FACTOR = 0.10     # cached input tokens cost ~10% of normal input (check provider docs; also check min cacheable size)
BATCH_FACTOR = 0.50          # batch API discount, if used (check provider docs)
USD_TO_INR = 90.0            # update
LLM_SHARE_HYBRID = 0.45      # share of messages the rules cannot place (measured on my 27-message stress test: 12/27)

msgs = [r["message"] for r in csv.DictReader(open("data/support_messages_200.csv", encoding="utf-8"))] \
    if __import__("os").path.exists("data/support_messages_200.csv") else ["x" * 45]
avg_msg_chars = sum(map(len, msgs)) / len(msgs)

sys_tok_cls = len(CLASSIFIER_SYSTEM) / 4
msg_tok = avg_msg_chars / 3                 # Hinglish tokenises worse than English
out_tok_cls = 20                            # {"intent": "...", "confidence": 0.9}
sys_tok_rep = len(REPLY_SYSTEM) / 4
out_tok_rep = 80                            # <60 words, Hinglish ~1.6 tokens/word

def usd(i, o, in_p=IN_PRICE, out_p=OUT_PRICE):
    return (i * in_p + o * out_p) / 1e6

N = 1000
cls_in = N * (sys_tok_cls + msg_tok); cls_out = N * out_tok_cls
cls_in_cached = N * (sys_tok_cls * CACHE_READ_FACTOR + msg_tok)
rep_in = N * (sys_tok_rep + msg_tok); rep_out = N * out_tok_rep

rows = [
 ("A  LLM classifies all 1,000 (no caching)",               usd(cls_in, cls_out)),
 ("B  same, with prompt caching",                           usd(cls_in_cached, cls_out)),
 ("C  same as A, via batch API",                            usd(cls_in, cls_out) * BATCH_FACTOR),
 (f"D  HYBRID: rules first, LLM for {LLM_SHARE_HYBRID:.0%} (my submission)", usd(cls_in, cls_out) * LLM_SHARE_HYBRID),
 ("E  D + LLM drafts a reply for all 1,000 (production)",   usd(cls_in, cls_out) * LLM_SHARE_HYBRID + usd(rep_in, rep_out)),
]
print(f"avg message {avg_msg_chars:.0f} chars -> ~{msg_tok:.0f} tokens | classifier prompt ~{sys_tok_cls:.0f} tokens | reply prompt ~{sys_tok_rep:.0f} tokens")
print(f"prices used: ${IN_PRICE}/M input, ${OUT_PRICE}/M output (PLACEHOLDERS)\n")
for name, c in rows:
    print(f"{name:<62} ${c:6.3f}  = Rs {c*USD_TO_INR:6.1f} per 1,000 messages")
