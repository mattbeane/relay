"""Fake CLIs exercise process adapters; these never contact providers."""
from pathlib import Path
import sys

FLAGS = "--tools --setting-sources --strict-mcp-config --mcp-config --disable-slash-commands --no-session-persistence --permission-mode --output-format --max-budget-usd --ignore-user-config --ephemeral --sandbox --json --disable --settings --input-format --print-timeout"


def fake_cli(root, name, response="RELAY_READY", mode="ok"):
    path = Path(root) / name
    script = '''import json,sys,time,os
name=NAME
mode=MODE
flags=FLAGS
if '--help' in sys.argv:
 print(flags);sys.exit(0)
if '--version' in sys.argv:
 print('fixture 1.0');sys.exit(0)
if 'features' in sys.argv:
 print('shell_tool stable true\\nunified_exec stable true\\napps stable true\\nhooks stable true');sys.exit(0)
if mode=='fail':
 print('account unavailable',file=sys.stderr);sys.exit(1)
if mode=='timeout': time.sleep(5)
if mode=='overflow': print('x'*10000);sys.exit(0)
body=sys.stdin.read()
assert 'RELAY_CHILD' in os.environ
assert 'SECRET_TEST_ENV' not in os.environ
assert RESPONSE not in sys.argv
if name=='agy':
 assert json.loads(body)['event']=='user'
 print(json.dumps({'event':'result','result':{'status':'SUCCESS','response':RESPONSE,'usage':{}}}))
elif name=='codex':
 print(json.dumps({'type':'item.completed','item':{'type':'agent_message','text':RESPONSE}}))
 print(json.dumps({'type':'turn.completed','usage':{}}))
else:
 print(json.dumps({'subtype':'success','result':RESPONSE,'modelUsage':{},'total_cost_usd':0}))
'''
    script = script.replace("NAME", repr(name)).replace("MODE", repr(mode)).replace("FLAGS", repr(FLAGS)).replace("RESPONSE", repr(response))
    path.write_text("#!" + sys.executable + "\n" + script)
    path.chmod(0o700)
    return path
