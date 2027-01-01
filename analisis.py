def evaluate(rows):
    if not rows:
        return None
    x = rows[0]
    recent = [x]
    for y in rows[1:]:
        p = recent[-1]
        if y["session"] != x["session"] or p["id"] != y["id"]+1 or not 0 < p["ms"]-y["ms"] <= 25000:
            break
        recent.append(y)
    wet = sum(r["wet"] for r in recent)
    episodes = sum(r["wet"] and not s["wet"] for r,s in zip(recent,recent[1:])) + int(recent[-1]["wet"])
    notes = []
    if x["faulty"]:
        notes.append("Cek DHT22")
    if x["light_raw"] in (0,4095):
        notes.append("ADC di batas rentang, cek cahaya")
    if x["lost"]:
        notes.append(f'{x["lost"]} sampel hilang dalam sesi')
    changes = []
    for key,name,unit in [('temp_c','Suhu','°C'),('rh_pct','RH','poin %'),('light_raw','Cahaya','ADC')]:
        start,end = recent[-1][key],x[key]
        diff = '—' if len(recent)<2 or None in (start,end) else f'{end-start:+.1f} {unit}'
        changes.append(name+' '+diff)
    rank = x["level"]
    if x["wet"] and episodes >= 2:
        rank = max(2,rank)
    title = ["Rutin","Pantau","Periksa","Segera periksa"][rank]
    action = ["Pantau perubahan saklar air.","Amati apakah kondisi basah berlanjut.",
              "Periksa wadah dan sumber air.","Periksa wadah sekarang dan tangani genangan."][rank]
    if x["wet"] and episodes>=2:
        action += " Kondisi basah berulang."
    if x["age"]>30:
        title,action="Penilaian ditahan","Cek LINK dan simulator. Menunggu sampel baru."
    return dict(title=title,action=action,quality=" · ".join(notes) or "Nilai sensor terbaru lengkap",
                trend=" · ".join(changes),history=f'{wet} dari {len(recent)} sampel basah · {episodes} periode basah')
