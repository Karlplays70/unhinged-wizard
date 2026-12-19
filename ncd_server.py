#!/usr/bin/env python3
import hashlib, json, os, sqlite3, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DB_DIR = os.path.expanduser("~/.ncd_server")
os.makedirs(DB_DIR, exist_ok=True)
DB_PATH = os.path.join(DB_DIR, "accounts.db")

def db():
    c = sqlite3.connect(DB_PATH)
    c.execute("CREATE TABLE IF NOT EXISTS users(user TEXT PRIMARY KEY,pw_hash TEXT,coins INT,best INT,xp INT,data TEXT,updated INT)")
    c.commit()
    return c

def h_pw(u, pw):
    return hashlib.sha256(f"ncd_salt:{u}:{pw}".encode()).hexdigest()

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _j(self, code, obj):
        raw = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)
    def do_GET(self):
        if self.path == "/ping":
            return self._j(200, {"ok": True, "server": "Tallinn-NCD-Node"})
        if self.path == "/leaderboard":
            c = db()
            rows = c.execute("SELECT user,best,coins,xp FROM users ORDER BY best DESC LIMIT 15").fetchall()
            c.close()
            return self._j(200, {"ok": True, "top": [{"user":r[0],"best":r[1],"coins":r[2],"xp":r[3]} for r in rows]})
        self._j(404, {"ok": False})
    def do_POST(self):
        ln = int(self.headers.get("Content-Length", 0))
        b = json.loads(self.rfile.read(ln) or b"{}")
        u, pw = str(b.get("user","")).strip()[:24], str(b.get("pw","1234"))
        if not u: return self._j(400, {"ok": False})
        c = db()
        row = c.execute("SELECT pw_hash,data FROM users WHERE user=?", (u,)).fetchone()
        if self.path == "/auth":
            if not row:
                pf = b.get("prof") or {"user":u,"coins":150,"best":0,"xp":0}
                c.execute("INSERT INTO users VALUES(?,?,?,?,?,?,?)", (u,h_pw(u,pw),pf.get("coins",150),pf.get("best",0),pf.get("xp",0),json.dumps(pf),int(time.time())))
                c.commit(); c.close()
                return self._j(200, {"ok": True, "created": True, "prof": pf})
            if row[0] != h_pw(u, pw):
                c.close(); return self._j(403, {"ok": False, "err": "Wrong password"})
            c.close(); return self._j(200, {"ok": True, "created": False, "prof": json.loads(row[1])})
        if self.path == "/sync":
            if not row or row[0] != h_pw(u, pw):
                c.close(); return self._j(403, {"ok": False})
            loc, srv = b.get("prof") or {}, json.loads(row[1])
            mg = dict(srv); mg.update(loc)
            for k in ("coins", "best", "xp"):
                mg[k] = max(int(srv.get(k,0)), int(loc.get(k,0)))
            c.execute("UPDATE users SET coins=?,best=?,xp=?,data=?,updated=? WHERE user=?", (mg["coins"],mg["best"],mg["xp"],json.dumps(mg),int(time.time()),u))
            c.commit(); c.close()
            return self._j(200, {"ok": True, "prof": mg})
        c.close(); self._j(404, {"ok": False})

if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8765), H).serve_forever()
