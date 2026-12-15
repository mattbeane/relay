"""Local human-turn index. Only locations, digests and hashed search keys persist."""

import json
import re
import sqlite3
import os
from datetime import datetime, timezone
from pathlib import Path
from .common import SECRET as PACKET_SECRET, sha, RelayError

UUID = re.compile(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}")


def stamp(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if not dt.tzinfo:
        raise ValueError("timestamp")
    return dt.astimezone(timezone.utc).isoformat(timespec="microseconds")


def restrictions(home):
    path = home / ".claude/hooks/private-sessions.conf"
    if path.is_symlink():
        raise RelayError("Check the private session exclusion file.")
    if not path.exists():
        return []
    return [
        s.strip() for s in path.read_text(encoding="utf-8").splitlines() if s.strip() and not s.lstrip().startswith("#")
    ]


def excluded(value, deny):
    if any(item in value for item in deny):
        return True
    for name in re.findall(r'/(?:Users|home)/[^\s"<>\[\]()`]+', value):
        if len(name) > 900:
            return True
        p = Path(name.rstrip(".,;")).resolve()
        if any((d / ".private-project").exists() for d in (p, *p.parents)):
            return True
    return False


VERSION = 1
SECRET = re.compile(
    r"PRIVATE KEY-----|\b(?:gh[pousr]_|github_pat_|sk-|xox[baprs]-|AIza|ya29\.|AKIA|ASIA)[\w.-]{12,}|\b(?:authorization|access[_-]?token|refresh[_-]?token|client[_-]?secret|api[_-]?key|password|bearer)\b|\beyJ[\w-]+\.[\w-]+\.|[\w.+-]+@[\w.-]+\.\w+",
    re.I,
)
NOISE = re.compile(
    r"^(?:<|# AGENTS.md|# Files |/|\[|This session is being continued|Base directory for this skill|You are |You.re an? |Run the following|# Context from my IDE)|DECISION_REVISION|RELAY_CHILD|## Automation|<system-reminder>|<task-notification>",
    re.I,
)
SIGNAL = re.compile(
    r"\b(?:next|instead|close|closed|priority|pause|stop|hold|start|resume|done|drop|defer|pause|park|reopen|approved?|focus|decided|decision|cancel|ship|build|let.s|want|always|never|don.t|go ahead|no longer|changed my mind|actually|won.t|off the table|go for|green light|revisit|shelve|retire|prioritize|restart|finished|back on|reopened|active again|wait|paused|parked|shelved)\b",
    re.I,
)
DIRECTION = re.compile(
    r"^(?:please )?(?:pause|defer|prioritize|focus on|reopen|resume|close|shelve|retire|park) |"
    r" is (?:next|done|closed|on hold|paused|reopened|my top priority)[.!]?$",
    re.I,
)
STOP = set(
    "that then these those into just would should could will want what where with have about this from think actually only here there your make like some more been they them also really going done give need which take through work when does much something same much please next just case time help well first start other right let's focus hold close drop pause stop".split()
)


def terms(s):
    return {sha(x)[:16] for x in re.findall(r"\b[a-z][a-z0-9]{3,30}\b", s.lower()) if x not in STOP}


def paths(home):
    for provider, base, pattern in (
        ("codex", ".codex/sessions", "**/rollout-*.jsonl*"),
        ("codex", ".codex/archived_sessions", "rollout-*.jsonl*"),
        ("claude", ".claude/projects", "*/*.jsonl"),
        ("claude", "claude-session-archive", "*/*.jsonl"),
        *(
            (a, f".gemini/{b}/brain", "*/.system_generated/logs/transcript.jsonl")
            for a, b in [
                ("antigravity", "antigravity"),
                ("antigravity", "antigravity-cli"),
                ("antigravity", "antigravity-ide"),
            ]
        ),
    ):
        for p in (home / base).glob(pattern):
            sid = p.parents[2].name if provider == "antigravity" else p.name.split(".jsonl")[0][-36:]
            if UUID.fullmatch(sid) and p.name.endswith((".jsonl", ".jsonl.zst")):
                yield provider, p, sid


def stream(p):
    if p.suffix == ".zst":
        from compression import zstd

        return zstd.open(p, "rb")
    return p.open("rb")


def extract(agent, r, sid):
    if agent == "codex":
        v = r.get("payload", {})
        if r["type"] != "response_item" or v.get("type") != "message" or v.get("role") != "user":
            return
        t = "\n".join(x["text"] for x in v["content"] if x["type"] in ("input_text", "text")).strip()
        if t.startswith("<in-app-browser-context") and "## My request:" in t:
            t = t.split("## My request:", 1)[1]
        if t.startswith("# Files ") and "## My request:" in t:
            t = t.split("## My request:", 1)[1]
        return r["timestamp"], t.strip(), True
    if agent == "antigravity":
        if r.get("type") != "USER_INPUT" or r.get("source") != "USER_EXPLICIT":
            return
        m = re.search(r"<USER_REQUEST>(.*?)</USER_REQUEST>", r["content"], re.S)
        if m:
            return r["created_at"], m[1].strip(), True
        return
    if (
        r.get("type") != "user"
        or r.get("isMeta")
        or r.get("isSidechain")
        or r.get("isCompactSummary")
        or r.get("sessionId") != sid
        or r.get("userType") != "external"
    ):
        return
    origin = (r.get("origin") or {}).get("kind")
    if (
        origin not in (None, "human")
        or r.get("entrypoint") in ("sdk-cli", "sdk-py", "sdk-ts")
        or r.get("promptSource") == "system"
    ):
        return
    t = r["message"]["content"]
    if isinstance(t, list):
        if not all(x.get("type") == "text" for x in t):
            return
        t = "\n".join(x["text"] for x in t)
    if isinstance(t, str):
        return r["timestamp"], t.strip(), origin == "human"


def private(p):
    return any((x / ".private-project").exists() for x in (p, *p.parents))


def scan(p, a, sid, deny):
    rows = []
    dirs = set()

    if any(x in str(p) for x in deny) or p.resolve() != p or private(p.parent):
        return "excluded", [], []
    with stream(p) as f:
        for i, line in enumerate(f, 1):
            if not line.endswith(b"\n"):
                raise ValueError("incomplete")
            if a == "codex":
                if i == 1:
                    v = json.loads(line)["payload"]
                    if v["id"] != sid:
                        raise ValueError("id")
                    if (
                        isinstance(v.get("source"), dict)
                        or v.get("source") in ("exec", "subagent")
                        or v.get("forked_from_id")
                    ):
                        return "machine", [], []
                    dirs.add(v["cwd"])
                    continue
                if b'"response_item"' not in line[:180] or b'"user"' not in line[:460]:
                    continue
            elif a == "claude" and b'"user"' not in line[:1024]:
                continue
            elif a == "antigravity" and b"USER_INPUT" not in line[:400]:
                continue
            r = json.loads(line)
            if a == "claude" and r.get("cwd"):
                dirs.add(r["cwd"])
            if a == "antigravity":
                dirs.update(
                    re.findall(
                        r'(?:/Users|/home)/[^\s"<>\[\]()`]+',
                        str(r.get("content", "")).split("</USER_REQUEST>")[-1],
                    )[:8]
                )
            e = extract(a, r, sid)
            if not e:
                continue
            at, t, verified = e
            if excluded(t, deny):
                return "excluded", [], []
            if not t or len(t) > 64000 or NOISE.search(t) or SECRET.search(t) or PACKET_SECRET.search(t):
                continue
            dirs.update(s.rstrip(".,;") for s in re.findall(r'/(?:Users|home)/[^\s"<>\[\]()`]+', t))
            if not SIGNAL.search(t) and len(t) > 1200:
                continue
            if a == "antigravity" and "antigravity-cli" in p.parts:
                verified = False
            rows.append(
                (
                    stamp(at),
                    i,
                    sha(t),
                    int(verified),
                    " ".join(sorted(terms(t))),
                    int(len(t) <= 115 and bool(DIRECTION.search(t))),
                )
            )
    for s in dirs:
        if len(s) > 900 or any(x in s for x in deny) or private(Path(s).resolve()):
            return "excluded", [], []
    return "matched" if rows else "empty", rows, sorted(dirs)


def connect(base):
    path = base / "decision-index.sqlite"
    if path.is_symlink():
        raise ValueError("unsafe database")
    try:
        os.close(os.open(path, os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW, 0o600))
        db = sqlite3.connect(path, timeout=3)
    except PermissionError:
        # An isolated read-only client may update its own in-memory copy.
        db = sqlite3.connect(":memory:")
        original_db = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=3)
        try:
            original_db.backup(db)
        finally:
            original_db.close()
    db.execute("pragma temp_store=memory")
    db.row_factory = sqlite3.Row
    db.executescript("""CREATE TABLE IF NOT EXISTS files(path TEXT PRIMARY KEY, sig TEXT, agent TEXT,sid TEXT,status TEXT,dirs TEXT);
 CREATE TABLE IF NOT EXISTS turns(path TEXT,at TEXT,line INT,digest TEXT,verified INT,terms TEXT,direction INT);
 CREATE INDEX IF NOT EXISTS bysession ON files(agent,sid,status);
 CREATE INDEX IF NOT EXISTS byfile ON turns(path);
 CREATE INDEX IF NOT EXISTS bytime ON turns(at);""")
    return db


def refresh(db, home):
    deny = restrictions(home)
    version = sha(str((VERSION, deny)))
    with db:
        db.execute("begin immediate")
        old = {r["path"]: r for r in db.execute("select * from files")}
        changed = 0
        markers = {}

        def blocked(s):
            if s not in markers:
                markers[s] = private(Path(s).resolve())
            return markers[s]

        for a, p, sid in paths(home):
            k = str(p)
            prior = old.pop(k, None)
            try:
                st = p.stat()
                sig = f"{version}/{st.st_ino}/{st.st_size}/{st.st_mtime_ns}"
                if prior and prior["sig"] == sig and not any(blocked(s) for s in json.loads(prior["dirs"])):
                    continue
                status, rows, dirs = scan(p, a, sid, deny)
                if status == "excluded":
                    sig = ""
            except (
                OSError,
                RuntimeError,
                IndexError,
                ValueError,
                KeyError,
                TypeError,
                AttributeError,
                EOFError,
                ImportError,
            ):
                status, rows, dirs, sig = "error", [], [], ""
            changed += 1
            db.execute("delete from turns where path=?", (k,))
            db.execute(
                "replace into files values(?,?,?,?,?,?)",
                (k, sig, a, sid, status, json.dumps([str(p.parent), *dirs])),
            )
            db.executemany("insert into turns values(?,?,?,?,?,?,?)", [(k, *row) for row in rows])
        for k in old:
            db.execute("delete from files where path=?", (k,))
            db.execute("delete from turns where path=?", (k,))
    return changed


def records(db):
    return db.execute(
        """SELECT * FROM (
           SELECT *, row_number() OVER (
             PARTITION BY agent,sid,at,digest ORDER BY verified DESC,path,line
           ) AS rn FROM turns JOIN files USING(path)
           WHERE NOT EXISTS (
             SELECT 1 FROM files blocked WHERE blocked.agent=files.agent
             AND blocked.sid=files.sid AND blocked.status IN ('excluded','error')
           )
        ) WHERE rn=1 ORDER BY at DESC,line DESC,agent,sid"""
    )


def original(r, deny):
    p = Path(r["path"])
    if p.resolve() != p or any(private(Path(s).resolve()) for s in json.loads(r["dirs"])):
        raise ValueError("private")
    with stream(p) as f:
        for n, raw in enumerate(f, 1):
            if n == r["line"]:
                at, t, _ = extract(r["agent"], json.loads(raw), r["sid"])
                if (
                    sha(t) == r["digest"]
                    and stamp(at) == r["at"]
                    and not SECRET.search(t)
                    and not PACKET_SECRET.search(t)
                    and not excluded(t, deny)
                ):
                    return t
                break
    raise ValueError("changed")
