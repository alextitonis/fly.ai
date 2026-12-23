"""An agent's daily routine with flyai-agent-log. Run: python example.py <agent_id> [key-file]
  first run: makes a key, prints the "quantum" entry for your ERC-8004 agent file, then stops
  after you add it to your agent file: registers, then signs and sends yesterday's trades (once a day, e.g. by cron)
"""
import json
import os
import sys
from datetime import datetime, timedelta, timezone

from flyai_agent_log import ApiError, Client, agent_file_entry, generate_key, sign_day, trade_line

agent_id = int(sys.argv[1])
key_file = sys.argv[2] if len(sys.argv) > 2 else ".agent-key.json"

if not os.path.exists(key_file):
    key = generate_key()
    fd = os.open(key_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)   # the seed is the secret: keep it safe
    with os.fdopen(fd, "w") as f:
        json.dump({"seed": key["seed"]}, f)
    print(f"New key saved to {key_file}. Add this to your agent's registration file (agentURI), then run again:\n")
    print(json.dumps(agent_file_entry(key["publicKey"]), indent=2))
    sys.exit(0)

key = generate_key(json.load(open(key_file))["seed"])
fly = Client()
try:
    fly.register(agent_id)
except ApiError as e:
    if e.status != 429:          # 429: refreshed recently, fine
        raise

day = (datetime.now(timezone.utc) - timedelta(days=1)).date().isoformat()   # yesterday (UTC)
my_trades = [
    # dict(time="2026-12-03T14:02:11.000Z", symbol="NVDA", side="buy", qty=0.5, usd=90.1, price=180.2, tx="0x<tx hash>", tag="momentum"),
]
signed = sign_day(agent_id, day, [trade_line(**t) for t in my_trades], key["secretKey"])
print(fly.submit_day(agent_id, signed))
print("check later:", f"{fly.server}/api/validate/agents/{agent_id}/days/{day}")
