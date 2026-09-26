# Demo script (3 minutes)

1. Open http://localhost:3000/return
2. Select Women's Linen Kurti / KRT-204, reason "Doesn't fit"
3. Upload data/evidence/KRT-204_match_clean.jpg → expect AUTO-APPROVED
4. Submit "Wrong item received" with data/evidence/KRT-204_mismatch.jpg → SELLER-FAULT
5. Submit "Defective" with KRT-204_match_clean.jpg → NEEDS REVIEW
6. Open /ops, expand a ticket, show scores + rule_id, optionally override with a reason
