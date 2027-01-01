"""Run on the Mac instead of lokal.py for the Wokwi simulator."""
import getpass,re,httpx,uvicorn
from fastapi import FastAPI,Request,Response
from starlette.middleware.trustedhost import TrustedHostMiddleware
app=FastAPI(openapi_url=None,docs_url=None,redoc_url=None)
app.add_middleware(TrustedHostMiddleware,allowed_hosts=["localhost","127.0.0.1","host.wokwi.internal"])

@app.get("/panel")
@app.get("/session")
@app.post("/sensor")
async def relay(request:Request):
    headers={"Content-Type":"application/json","X-Session":request.headers.get("x-session","")}
    async with httpx.AsyncClient(timeout=10,auth=auth) as client:
        r=await client.request(request.method,origin+request.url.path,content=await request.body(),headers=headers)
    return Response(r.content,status_code=r.status_code,media_type="text/plain")

if __name__=="__main__":
    origin=input("URL MOSGUARD HTTPS: ").strip().rstrip("/")
    if not re.fullmatch("https://[a-z0-9-]+[.](?:onrender[.]com|vercel[.]app)",origin): raise SystemExit("URL tidak valid")
    auth=("admin",getpass.getpass("MG_PASSWORD: "))
    httpx.get(origin+"/panel",auth=auth,timeout=120).raise_for_status()
    uvicorn.run(app,host="127.0.0.1",port=8766)
