import os, secrets, base64
from fastapi import Request, Response
import lokal, kamera
app=lokal.app
password=os.environ["MG_PASSWORD"]
if len(password)<20:
    raise RuntimeError("Set MG_PASSWORD to at least 20 characters")
auth=b"Basic "+base64.b64encode(("admin:"+password).encode())
if not os.getenv("VERCEL"):
    lokal.init()
domain=os.getenv("VERCEL_PROJECT_PRODUCTION_URL") or os.getenv("VERCEL_URL")
url="https://"+domain if domain else os.environ["RENDER_EXTERNAL_URL"].rstrip("/")
kamera.link=url+"/phone#"+kamera.token
app.add_api_route("/phone",kamera.page,methods=["GET"])
app.add_api_route("/frame",kamera.push,methods=["POST"])

@app.get("/health")
def health():
    if os.getenv("VERCEL"):
        lokal.remote_store()
        return {"ok":True,"storage":"supabase"}
    return {"ok":True}

@app.middleware("http")
async def protect(request:Request,call_next):
    path=request.url.path
    if path not in ("/health","/phone","/frame"):
        if not secrets.compare_digest(request.headers.get("authorization","").encode(),auth):
            return Response(status_code=401,headers={"WWW-Authenticate":'Basic realm="MOSGUARD"'})
        if request.method=="POST" and request.headers.get("origin",url)!=url:
            return Response(status_code=403)
    res=await call_next(request)
    res.headers["Cache-Control"]="no-store"
    res.headers["X-Frame-Options"]="DENY"
    return res

