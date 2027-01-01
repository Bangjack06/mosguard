"""Uji lokal MOSGUARD Step 7 dengan sampel sintetis. Python 3.10+."""
import json
import time
from http.client import HTTPConnection

def call(path, row=None, session=None):
    conn = HTTPConnection("127.0.0.1", 8766, timeout=5)
    try:
        if row is None:
            conn.request("GET", path)
        else:
            conn.request("POST", path, json.dumps(row),
                         {"Content-Type": "application/json", "X-Session": session})
        r = conn.getresponse()
        body = r.read().decode()
        if r.status != 200:
            raise RuntimeError(f"HTTP {r.status} di {path}")
        return body
    finally:
        conn.close()

def run(sleep=time.sleep):
    session = call("/session")
    print("Sesi", session[-4:], "• 135 detik • Ctrl+C untuk berhenti",flush=True)
    queue = []
    for i in range(1,16):
        if i>1:
            sleep(5 if i==12 else 10)
        # Satu sampel mewakili sepuluh detik waktu virtual.
        wet = 3 <= i <= 10
        rain = max(0, 1-abs(i-7)/5)
        row = dict(sim=True,id=i,ms=10000*i,temp_c=round(32-5*rain,1),
                   rh_pct=round(58+30*rain,1),light_raw=round(850+2100*rain),
                   wet=wet,lost=0)
        queue.append(row)
        if 12<=i<=14:
            print("Jeda pengiriman • antre",len(queue),flush=True)
            continue
        for sample in queue:
            if call("/sensor",sample,session)!="saved":
                raise RuntimeError("Konfirmasi penyimpanan gagal")
            latest=json.loads(call("/panel"))["rows"][0]
            n=sample["id"]
            if latest["session"]!=session or latest["id"]!=n:
                raise RuntimeError("Ada pengirim lain. Stop Wokwi dan ulangi.")
            duration=(n-3)*10 if sample["wet"] else 0
            level=0 if not sample["wet"] else 1+int(duration>=30)+int(duration>=60)
            print(f"#{n}  {latest['label']} • {latest['duration']} detik",flush=True)
            if (latest["level"],latest["duration"])!=(level,duration):
                raise RuntimeError(f"Status atau durasi tidak sesuai pada #{n}")
        queue.clear()
    print("LULUS • 15 sampel, alarm, reset dan pengiriman ulang sesuai.")
    print("Selesai. Jalankan kembali Wokwi agar data terus diperbarui.")

if __name__=="__main__":
    try:
        run()
    except KeyboardInterrupt:
        print("Uji dihentikan.")
    except (OSError,RuntimeError,ValueError,KeyError,IndexError) as exc:
        raise SystemExit(f"Uji berhenti. Cek server Step 7 dan port 8766. {exc}")
