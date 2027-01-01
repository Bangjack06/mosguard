import atexit, io, re, secrets, subprocess, threading, time
from pathlib import Path
from fastapi import FastAPI, Request, Response, HTTPException
import uvicorn, qrcode, qrcode.image.svg

phone = FastAPI(docs_url=None, openapi_url=None, redoc_url=None)
token = secrets.token_urlsafe(32)
link = ""
message = "Menunggu tunnel…"
latest = {}
lock = threading.Lock()
headers = {"Cache-Control":"no-store","X-Content-Type-Options":"nosniff"}

@phone.get("/")
def page():
    return Response(Path(__file__).with_name("hp.html").read_text(), media_type="text/html",
                    headers={**headers,"Referrer-Policy":"no-referrer","Permissions-Policy":"microphone=()"})


async def receive(request, source):
    if request.headers.get("content-type") != "image/jpeg":
        raise HTTPException(415)
    buf = bytearray()
    async for chunk in request.stream():
        if len(buf)+len(chunk)>900000:
            raise HTTPException(413)
        buf.extend(chunk)
    if not (buf.startswith(b'\xff\xd8\xff') and buf.endswith(b'\xff\xd9')):
        raise HTTPException(400)
    with lock:
        latest[source]=(time.monotonic(),bytes(buf))
    return Response(status_code=204)


@phone.post("/frame")
async def push(request: Request):
    if not secrets.compare_digest(request.headers.get("authorization","").encode(),("Bearer "+token).encode()):
        raise HTTPException(403)
    return await receive(request,"hp")


def install(app):
    @app.post("/webcam")
    async def webcam(request: Request):
        return await receive(request,"mac")

    @app.get("/pair")
    def pair():
        if not link:
            return Response(message,headers=headers,media_type="text/plain",status_code=503)
        out=io.BytesIO()
        qrcode.make(link,image_factory=qrcode.image.svg.SvgPathImage).save(out)
        return Response(out.getvalue(),headers=headers,media_type="image/svg+xml")

    @app.get("/camera")
    def camera():
        with lock:
            for source in ("hp","mac"):
                if source in latest:
                    stamp,data=latest[source]
                    if time.monotonic()-stamp<12:
                        return Response(data,media_type="image/jpeg",headers={**headers,"X-Source":source,"X-Frame":source+str(stamp)})
                    del latest[source]
        return Response(status_code=204,headers=headers)


def tunnel():
    global link,message
    try:
        server=uvicorn.Server(uvicorn.Config(phone,host="127.0.0.1",port=8767,access_log=False))
        thread=threading.Thread(target=server.run,daemon=True)
        thread.start()
        for _ in range(100):
            if server.started: break
            time.sleep(.05)
        if not server.started:
            message="Cek port 8767."
            return
        proc=subprocess.Popen(["cloudflared","tunnel","--url","http://127.0.0.1:8767"],
                             stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
        atexit.register(proc.terminate)
        for line in proc.stdout:
            match=re.search(r'https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com',line)
            if match and not link:
                link=match.group()+'/#'+token
                print("QR siap. Buka dashboard Mac.",flush=True)
        link=""
        message="Tunnel berhenti. Cek internet dan jalankan ulang server."
    except OSError:
        message="Cek instalasi cloudflared."
