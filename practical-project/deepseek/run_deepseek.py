"""Run one recorded round against a user-configured compatible API."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError

parser = argparse.ArgumentParser()
parser.add_argument("round", choices=["01","02"])
args = parser.parse_args()
root = Path(__file__).resolve().parent
prompt = (root / f"{args.round}_prompt.md").read_text(encoding="utf-8-sig")
key = os.environ.get("DEEPSEEK_API_KEY")
base = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1").rstrip("/")
model = os.environ.get("DEEPSEEK_MODEL", "deepseek-flash")
if not key:
    parser.error("Set DEEPSEEK_API_KEY in your environment.")
dest = root / "raw"
dest.mkdir(exist_ok=True)
output = dest / f"{args.round}_answer.md"
meta = dest / f"{args.round}_metadata.json"
if output.exists() or meta.exists():
    parser.error("This evidence round already exists. Archive both files before rerunning.")
payload = {"model":model,"messages":[{"role":"user","content":prompt}],
           "max_tokens":3500,"stream":False,"temperature":0.2,
           "thinking":{"type":"disabled"}}
req = Request(base + "/chat/completions", data=json.dumps(payload).encode("utf-8"),
              headers={"Authorization":"Bearer " + key, "Content-Type":"application/json"},
              method="POST")
try:
    with urlopen(req,timeout=80) as res:
        response = json.load(res)
except HTTPError as exc:
    print("DeepSeek request failed. HTTP status:", exc.code)
    raise SystemExit(1)
choice = response["choices"][0]
answer = choice["message"].get("content")
if not answer or choice["finish_reason"] != "stop":
    raise RuntimeError("The provider did not return a complete answer.")
record = {"captured_utc":datetime.now(timezone.utc).isoformat(),
          "requested_model":model,"returned_model":response.get("model"),
          "response_id":response.get("id"),"usage":response.get("usage"),
          "finish_reason":choice["finish_reason"]}
output.write_text(answer.rstrip()+"\n",encoding="utf-8")
meta.write_text(json.dumps(record,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print("Saved round",args.round,"returned model:",record["returned_model"])

