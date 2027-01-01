from analisis import evaluate
"""MOSGUARD lokal. Hanya pengukuran virtual untuk uji simulator."""
import json, os, httpx
def remote_store(session=None, sample=None):
    try:
        res=httpx.post(os.environ['MG_STORE_URL']+'/rest/v1/rpc/mg_sync',
            headers={'apikey':os.environ['MG_STORE_API']},
            json={'k':os.environ['MG_STORE_KEY'],'sid':session,'sample':sample},timeout=7)
        res.raise_for_status()
        result=res.json()
    except (KeyError,httpx.HTTPError,ValueError):
        raise HTTPException(503,'Penyimpanan tidak tersedia') from None
    if result=='conflict':
        raise HTTPException(409,'ID bertentangan')
    if sample is not None:
        if result!='saved': raise HTTPException(503,'Tidak ada konfirmasi')
        return 'saved'
    for row in result['rows']:
        row['label']=LABELS[row['level']]
    result['review']=evaluate(result['rows'])
    return result

import secrets
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Literal

import uvicorn
from fastapi import FastAPI, Header, HTTPException, Response
from fastapi.responses import HTMLResponse, PlainTextResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

ROOT = Path(__file__).resolve().parent
DB = ROOT / "step11.sqlite"
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=[
    "127.0.0.1", "*.vercel.app", "*.onrender.com", "localhost", "host.wokwi.internal"
])


def init():
    with closing(sqlite3.connect(DB)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS readings (
            session TEXT, n INTEGER, payload TEXT,
            stamp TEXT DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (session,n)
        )""")


        db.execute("""CREATE TABLE IF NOT EXISTS states (
            session TEXT, n INTEGER, ms INTEGER, elapsed INTEGER, level INTEGER,
            faulty INTEGER, event TEXT, PRIMARY KEY(session,n))""")


class Reading(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False)
    sim: Literal[True]
    id: int = Field(gt=0, le=4294967295)
    ms: int = Field(ge=0, le=4294967295)
    temp_c: float | None = Field(ge=-40, le=80)
    rh_pct: float | None = Field(ge=0, le=100)
    light_raw: int = Field(ge=0, le=4095)
    wet: bool
    lost: int = Field(ge=0, le=4294967295)


@app.get("/session", response_class=PlainTextResponse)
def new_session(response: Response):
    response.headers["Cache-Control"] = "no-store"
    return secrets.token_hex(8)


@app.post("/sensor", response_class=PlainTextResponse)
def save(r: Reading, x_session: str = Header(pattern="^[a-f0-9]{16}$")):
    if os.getenv('VERCEL'):
        return remote_store(x_session,r.model_dump())
    payload = r.model_dump_json()
    with closing(sqlite3.connect(DB)) as db, db:
        c = db.execute("INSERT OR IGNORE INTO readings(session,n,payload) VALUES(?,?,?)",
                       (x_session, r.id, payload))
        if c.rowcount:
            assess(db, x_session, r)
        else:
            previous = db.execute("SELECT payload FROM readings WHERE session=? AND n=?",
                                  (x_session, r.id)).fetchone()[0]
            if previous != payload:
                raise HTTPException(409, "ID sama dengan isi berbeda")
    print(f"HTTP 200 | saved | sesi {x_session[-4:]} | ID {r.id} | {r.temp_c} C | "
          f"RH {r.rh_pct}% | ADC {r.light_raw} | {'basah' if r.wet else 'kering'}", flush=True)
    return "saved"


@app.get("/data")
def latest(response: Response):
    response.headers["Cache-Control"] = "no-store"
    if os.getenv("VERCEL"): return remote_store()["rows"][:20]
    with closing(sqlite3.connect(DB)) as db:
        rows = db.execute("SELECT payload, stamp, session FROM readings ORDER BY rowid DESC LIMIT 20")
        return [dict(json.loads(p), utc=t, session=s) for p, t, s in rows]


@app.get("/", response_class=HTMLResponse)
def home():
    return (ROOT / "dashboard.html").read_text(encoding="utf-8")


LABELS = ["Kering", "Genangan terdeteksi", "Perlu diperiksa", "Segera diperiksa"]


def assess(db, session, r):
    prev = db.execute("""SELECT n, ms, elapsed, level, faulty FROM states
                         WHERE session=? ORDER BY n DESC LIMIT 1""", (session,)).fetchone()
    if prev and r.id <= prev[0]:
        raise HTTPException(409, "ID mundur")
    broken = bool(prev and (r.id != prev[0]+1 or not 0 < r.ms-prev[1] <= 25000))
    elapsed = 0
    if r.wet and prev and not broken and prev[3]:
        elapsed = prev[2] + r.ms - prev[1]
    level = 0 if not r.wet else 1 + int(elapsed>=30000) + int(elapsed>=60000)
    faulty = r.temp_c is None or r.rh_pct is None
    events = []
    if broken or (not prev and r.id > 1):
        events.append("Sampel terputus, hitung ulang")
    if not prev or broken or level != prev[3]:
        events.append(LABELS[level])
    if faulty and (not prev or not prev[4]):
        events.append("Gangguan DHT22")
    elif not faulty and prev and prev[4]:
        events.append("DHT22 pulih")
    db.execute("INSERT INTO states(session,n,ms,elapsed,level,faulty,event) VALUES(?,?,?,?,?,?,?)",
               (session,r.id,r.ms,elapsed,level,faulty," · ".join(events)))


@app.get("/panel")
def panel(response: Response):
    if os.getenv("VERCEL"):
        response.headers["Cache-Control"]="no-store"
        return remote_store()
    response.headers["Cache-Control"] = "no-store"
    with closing(sqlite3.connect(DB)) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        rows = db.execute("""SELECT payload,stamp,session,level,elapsed,faulty,
                            strftime('%s','now')-strftime('%s',stamp) AS age
                            FROM states JOIN readings USING(session,n)
                            ORDER BY states.rowid DESC LIMIT 40""").fetchall()
        events = db.execute("""SELECT stamp,session,n,event FROM states
                        JOIN readings USING(session,n) WHERE event!=''
                        ORDER BY states.rowid DESC LIMIT 12""").fetchall()
        result = dict(rows=[dict(json.loads(x["payload"]),utc=x["stamp"],session=x["session"],
                          level=x["level"],label=LABELS[x["level"]],duration=x["elapsed"]//1000,
                          faulty=bool(x["faulty"]),age=x["age"]) for x in rows],
                    events=[dict(x) for x in events])
        result["review"] = evaluate(result["rows"])
        return result


import kamera
kamera.install(app)

if __name__ == "__main__":
    init()
    import threading, sys
    if "--hp" in sys.argv:
        threading.Thread(target=kamera.tunnel, daemon=True).start()
    else:
        kamera.message="Jalankan lokal.py --hp untuk mengaktifkan QR."
    print("MOSGUARD | Buka http://127.0.0.1:8766/ | Ctrl+C untuk berhenti", flush=True)
    uvicorn.run(app, host="127.0.0.1", port=8766, access_log=False)

