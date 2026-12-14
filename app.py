import os, urllib.request, json, difflib
from datetime import datetime, timedelta
import streamlit as st
import pandas as pd
import numpy as np

st.set_page_config(page_title="Cards & Fouls Hub", page_icon="🟨", layout="wide")

SEASONS = ["2223", "2324", "2425", "2526", "2627"]
LEAGUES = {
    "D1": "Niemcy - Bundesliga", "D2": "Niemcy - 2. Bundesliga", "SP1": "Hiszpania - LaLiga",
    "I1": "Włochy - Serie A", "E0": "Anglia - Premier League", "E1": "Anglia - Championship",
    "I2": "Włochy - Serie B", "N1": "Holandia - Eredivisie", "B1": "Belgia - First Division A",
    "G1": "Grecja - Super League 1", "F1": "Francja - Ligue 1", "T1": "Turcja - Süper Lig",
    "P1": "Portugalia - Liga Portugal",
}
ESPN = {
    "Niemcy - Bundesliga": "ger.1", "Niemcy - 2. Bundesliga": "ger.2", "Hiszpania - LaLiga": "esp.1",
    "Włochy - Serie A": "ita.1", "Anglia - Premier League": "eng.1", "Anglia - Championship": "eng.2",
    "Włochy - Serie B": "ita.2", "Holandia - Eredivisie": "ned.1", "Belgia - First Division A": "bel.1",
    "Grecja - Super League 1": "gre.1", "Francja - Ligue 1": "fra.1", "Turcja - Süper Lig": "tur.1",
    "Portugalia - Liga Portugal": "por.1",
}
CSV_F, REF_F = "baza_pelna_5lat.csv", "baza_sedziowie.csv"

def map_tm(api_n, tms):
    if not tms: return ""
    if api_n in tms: return api_n
    c = api_n.replace("FC ", "").replace("1. ", "").replace("CF ", "").replace("SC ", "").replace("SV ", "").replace("AC ", "").strip()
    m = difflib.get_close_matches(c, tms, n=1, cutoff=0.45)
    if m: return m[0]
    ws = [w.lower() for w in c.split() if len(w) > 3]
    for t in tms:
        if any(w in t.lower() for w in ws): return t
    return tms[0]

def fjson(u):
    return json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=8).read().decode("utf-8"))

@st.cache_data(ttl=900)
def get_fx(code):
    d1, d2 = datetime.now().strftime("%Y%m%d"), (datetime.now() + timedelta(days=7)).strftime("%Y%m%d")
    try:
        data = fjson(f"https://site.api.espn.com/apis/site/v2/sports/soccer/{code}/scoreboard?dates={d1}-{d2}")
        res = []
        for ev in data.get("events", []):
            comp = ev.get("competitions", [{}])[0]
            if comp.get("status", {}).get("type", {}).get("state") == "post": continue
            tms = comp.get("competitors", [])
            hn = next((t.get("team", {}).get("displayName", "") for t in tms if t.get("homeAway") == "home"), "")
            an = next((t.get("team", {}).get("displayName", "") for t in tms if t.get("homeAway") == "away"), "")
            dt = ev.get("date", "").replace("T", " ")[:16]
            if hn and an: res.append({"id": ev.get("id", ""), "lbl": f"[{dt} UTC] {hn} vs {an}", "h": hn, "a": an, "dt": dt})
        return res
    except Exception: return []

@st.cache_data(ttl=1800)
def get_tab(code):
    try:
        data = fjson(f"https://site.api.espn.com/apis/v2/sports/soccer/{code}/standings")
        rows = []
        for ch in data.get("children", []):
            for i, e in enumerate(ch.get("standings", {}).get("entries", []), 1):
                sm = {s.get("name"): s.get("displayValue", "") for s in e.get("stats", [])}
                rows.append({"Poz": int(sm.get("rank", i)), "Drużyna": e.get("team", {}).get("displayName", ""), "M": sm.get("gamesPlayed", "-"), "Pkt": sm.get("points", "-"), "Gole": f"{sm.get('pointsFor','0')}:{sm.get('pointsAgainst','0')}"})
        return pd.DataFrame(rows).sort_values("Poz") if rows else pd.DataFrame()
    except Exception: return pd.DataFrame()

@st.cache_data(ttl=900)
def get_det(code, eid):
    if not eid: return "", []
    try:
        d = fjson(f"https://site.api.espn.com/apis/site/v2/sports/soccer/{code}/summary?event={eid}")
        offs = d.get("gameInfo", {}).get("officials", [])
        ref = offs[0].get("fullName", "") if offs else ""
        inj = [f"{g.get('team',{}).get('displayName','')}: {i.get('athlete',{}).get('displayName','')} ({i.get('status','')})" for g in d.get("injuries", []) for i in g.get("injuries", []) if i.get("athlete", {}).get("displayName")]
        return ref, inj
    except Exception: return "", []

def upd_refs(lname, code, days=14, cb=None):
    ex = pd.read_csv(REF_F) if os.path.exists(REF_F) else pd.DataFrame()
    kids = set(ex["EventID"].astype(str)) if not ex.empty and "EventID" in ex.columns else set()
    d2, d1 = datetime.now().strftime("%Y%m%d"), (datetime.now() - timedelta(days=days)).strftime("%Y%m%d")
    try: data = fjson(f"https://site.api.espn.com/apis/site/v2/sports/soccer/{code}/scoreboard?dates={d1}-{d2}&limit=1000")
    except Exception: return 0
    evs = [e for e in data.get("events", []) if e.get("competitions", [{}])[0].get("status", {}).get("type", {}).get("state") == "post" and str(e.get("id")) not in kids]
    rows = []
    for idx, ev in enumerate(evs):
        if cb: cb((idx + 1) / max(1, len(evs)), f"Mecz {idx+1}/{len(evs)}")
        eid = str(ev.get("id", ""))
        try:
            s = fjson(f"https://site.api.espn.com/apis/site/v2/sports/soccer/{code}/summary?event={eid}")
            offs = s.get("gameInfo", {}).get("officials", [])
            ref = offs[0].get("fullName", "") if offs else ""
            tms = s.get("boxscore", {}).get("teams", [])
            if not ref or len(tms) < 2: continue
            gst = lambda o, n: next((float(x.get("displayValue", 0)) for x in o.get("statistics", []) if x.get("name") == n), 0.0)
            ho = next((t for t in tms if t.get("homeAway") == "home"), tms[0])
            ao = next((t for t in tms if t.get("homeAway") == "away"), tms[1])
            hy, ay, hr, ar, hf, af = gst(ho, "yellowCards"), gst(ao, "yellowCards"), gst(ho, "redCards"), gst(ao, "redCards"), gst(ho, "foulsCommitted"), gst(ao, "foulsCommitted")
            rows.append({"EventID": eid, "League": lname, "Date": ev.get("date", "")[:10], "HomeTeam": ho.get("team", {}).get("displayName", ""), "AwayTeam": ao.get("team", {}).get("displayName", ""), "Referee": ref, "HF": hf, "AF": af, "HY": hy, "AY": ay, "HR": hr, "AR": ar, "Total_YC": hy + ay, "Total_RC": hr + ar, "Total_Fouls": hf + af})
        except Exception: continue
    if rows:
        pd.concat([pd.DataFrame(rows), ex], ignore_index=True).drop_duplicates(subset=["EventID"]).to_csv(REF_F, index=False, encoding="utf-8-sig")
    return len(rows)

def build_csv(cb=None):
    fr, tot, stp = [], len(LEAGUES) * len(SEASONS), 0
    cols = ["Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG", "Referee", "HF", "AF", "HY", "AY", "HR", "AR"]
    for c, ln in LEAGUES.items():
        for s in SEASONS:
            stp += 1
            if cb: cb(stp / tot, f"{ln} ({s})")
            try:
                d = pd.read_csv(f"https://www.football-data.co.uk/mmz4281/{s}/{c}.csv", encoding="latin1")
                d = d[[x for x in cols if x in d.columns]].copy()
                if "Referee" not in d.columns: d["Referee"] = "Brak w CSV"
                d["League"], d["Season"] = ln, s
                fr.append(d)
            except Exception: continue
    if not fr: return pd.DataFrame()
    full = pd.concat(fr, ignore_index=True)
    full["Referee"] = full.get("Referee", pd.Series("Brak w CSV", index=full.index)).fillna("Brak w CSV")
    for c in ["FTHG", "FTAG", "HF", "AF", "HY", "AY", "HR", "AR"]:
        full[c] = pd.to_numeric(full[c], errors="coerce") if c in full.columns else np.nan
    full["Total_Fouls"], full["Total_YC"], full["Total_RC"] = full["HF"] + full["AF"], full["HY"] + full["AY"], full["HR"] + full["AR"]
    full["PD"] = pd.to_datetime(full["Date"], dayfirst=True, errors="coerce")
    full = full.sort_values("PD", ascending=False).drop(columns=["PD"])
    full.to_csv(CSV_F, index=False, encoding="utf-8-sig")
    return full
def r_stats(dfl, rdf, liga, ref, gosp, gosc):
    if not ref or ref == "Brak w CSV": return {}
    src = rdf[rdf["League"] == liga] if (not rdf.empty and liga in rdf["League"].values) else dfl
    sub = src[src["Referee"].str.contains(ref.split()[-1], case=False, na=False)].dropna(subset=["Total_YC"])
    if sub.empty: return {}
    yc, f = sub["Total_YC"].mean(), sub["Total_Fouls"].mean()
    s3a = sub[sub["HomeTeam"].str.contains(gosp[:5], case=False, na=False) | sub["AwayTeam"].str.contains(gosp[:5], case=False, na=False)]
    s3b = sub[sub["HomeTeam"].str.contains(gosc[:5], case=False, na=False) | sub["AwayTeam"].str.contains(gosc[:5], case=False, na=False)]
    return {"m": len(sub), "yc": round(yc, 2), "yh": round(sub["HY"].mean(), 2), "ya": round(sub["AY"].mean(), 2), "f": round(f, 1) if pd.notna(f) else 0.0, "fc": round(f / yc, 2) if (pd.notna(f) and yc > 0) else 0.0, "o35": round((sub["Total_YC"] > 3.5).mean() * 100, 1), "o45": round((sub["Total_YC"] > 4.5).mean() * 100, 1), "l5": sub["Total_YC"].head(5).astype(int).tolist(), "s3a": f"{s3a['Total_YC'].mean():.2f} ({len(s3a)}m)" if len(s3a) else "Brak", "s3b": f"{s3b['Total_YC'].mean():.2f} ({len(s3b)}m)" if len(s3b) else "Brak"}

def t_stats(dfl, tm, n=10):
    m = dfl[(dfl["HomeTeam"] == tm) | (dfl["AwayTeam"] == tm)].head(n)
    if m.empty: return {}
    yw, yr, fw, fr = [], [], [], []
    for _, r in m.iterrows():
        h = r["HomeTeam"] == tm
        yw.append(r["HY"] if h else r["AY"]); yr.append(r["AY"] if h else r["HY"])
        fw.append(r["HF"] if h else r["AF"]); fr.append(r["AF"] if h else r["HF"])
    sy, syo, sf, sfo = pd.Series(yw).dropna(), pd.Series(yr).dropna(), pd.Series(fw).dropna(), pd.Series(fr).dropna()
    sry, srf = (sy.mean() if not sy.empty else 0.0), (sf.mean() if not sf.empty else 0.0)
    return {"yc": round(sry, 2), "ycm": round((sy + syo).mean(), 2) if not sy.empty else 0.0, "fp": round(srf, 1), "fw": round(sfo.mean(), 1) if not sfo.empty else 0.0, "fc": round(srf / sry, 2) if sry > 0 else 0.0, "tab": m[["Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG", "HF", "AF", "HY", "AY", "Total_YC"]]}

def run_ai(key, txt):
    sp = "Jesteś Senior Data Scientistem i Analitykiem Value Bettingu. BEZWZGLĘDNY ZAKAZ HALUCYNACJI: korzystaj WYŁĄCZNIE z twardych liczb z danych wejściowych; jeśli sekcja ma BRAK DANYCH, nie zgaduj, przypisz wagę 0. Wykonaj: 1) PROMPT A (S1-S9 + tabela jakości danych). 2) PROMPT B: 4 Prawa (Hitchens, Ockham, Loss Aversion: fractional Kelly 25% max 3% bankrolla, Bandwagon / Owczy Pęd). Wagi: M1 Sędzia 30%, M2 Taktyka & F/C 20%, M3 Tabela & Cleaning 20%, M4 H2H 15%, M5 Smart Money 15% (BRAK DANYCH = 0, przeskaluj resztę do 100%). BET tylko gdy EV > +5%, pewność WYSOKA/ŚREDNIA w min. 3/5 modułach, M5 != ALARM, max 2 BRAK DANYCH (inaczej NO BET). Zakończ KARTĄ WERDYKTU (MECZ, TYP, KURS, SZANSA %, IMPLIED %, EV %, STAWKA Kelly 25%, PRZYKŁAD 1000 PLN, REKOMENDACJA, PEWNOŚĆ, ARGUMENTY ZA, RYZYKA, PUŁAPKA OWCZEGO PĘDU)."
    mods = ["gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-3-flash-preview"]
    try:
        d = fjson(f"https://generativelanguage.googleapis.com/v1beta/models?key={key}")
        for m in d.get("models", []):
            nm = m["name"].replace("models/", "")
            if "generateContent" in m.get("supportedGenerationMethods", []) and any(k in nm.lower() for k in ["flash", "gemma-3"]) and "tts" not in nm.lower() and "image" not in nm.lower() and nm not in mods:
                mods.append(nm)
    except Exception: pass
    errs = []
    for mod in mods:
        try:
            u = f"https://generativelanguage.googleapis.com/v1beta/models/{mod}:generateContent?key={key}"
            body = {"contents": [{"parts": [{"text": f"INSTRUKCJA:\n{sp}\n\nDANE:\n{txt}"}]}], "generationConfig": {"temperature": 0.1, "maxOutputTokens": 4096}}
            res = json.loads(urllib.request.urlopen(urllib.request.Request(u, data=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST"), timeout=45).read().decode("utf-8"))
            return f"*Model: `{mod}`*\n\n" + res["candidates"][0]["content"]["parts"][0]["text"]
        except Exception as e: errs.append(f"{mod}: {e}")
    raise RuntimeError(" | ".join(errs[:4]))

st.title("🟨 Tactical Cards & Fouls Hub")
df = pd.read_csv(CSV_F) if os.path.exists(CSV_F) else pd.DataFrame()
rdf = pd.read_csv(REF_F) if os.path.exists(REF_F) else pd.DataFrame()

if df.empty:
    if st.button("🔄 Pobierz bazę meczów CSV (5 lat)", type="primary"):
        b, t = st.progress(0), st.empty()
        build_csv(lambda p, s: (b.progress(p), t.caption(s)))
        b.empty(); t.empty(); st.rerun()
    st.stop()
df["Referee"] = df.get("Referee", pd.Series("Brak w CSV", index=df.index)).fillna("Brak w CSV")

liga = st.selectbox("Liga", sorted(df["League"].dropna().unique()))
dfl = df[df["League"] == liga].copy()
tms = sorted(dfl["HomeTeam"].dropna().unique())
r_list = sorted(rdf[rdf["League"] == liga]["Referee"].dropna().unique()) if (not rdf.empty and liga in rdf["League"].values) else sorted(dfl["Referee"].dropna().unique())
ig, ia, dtm, aref, ainj, dtab = 0, min(1, len(tms) - 1), "Brak z API", "", [], pd.DataFrame()

if liga in ESPN:
    ec = ESPN[liga]
    dtab, fx = get_tab(ec), get_fx(ec)
    if fx:
        w = st.selectbox("📅 Dzisiejsze / nadchodzące mecze (7 dni)", [x["lbl"] for x in fx])
        obj = next(x for x in fx if x["lbl"] == w)
        dtm = obj["dt"]
        aref, ainj = get_det(ec, obj["id"])
        dh, da = map_tm(obj["h"], tms), map_tm(obj["a"], tms)
        if dh in tms: ig = tms.index(dh)
        if da in tms: ia = tms.index(da)

c1, c2, c3 = st.columns(3)
gosp, gosc, sed = c1.selectbox("Gospodarze", tms, index=ig), c2.selectbox("Goście", tms, index=ia), c3.selectbox("Sędzia (CSV)", r_list)
ak_ref = aref if aref else ("" if sed == "Brak w CSV" else sed)
pr, pg, pa = r_stats(dfl, rdf, liga, ak_ref, gosp, gosc), t_stats(dfl, gosp), t_stats(dfl, gosc)
h2h = dfl[((dfl["HomeTeam"] == gosp) & (dfl["AwayTeam"] == gosc)) | ((dfl["HomeTeam"] == gosc) & (dfl["AwayTeam"] == gosp))].copy()

t_ai, t_tab, t_ref, t_tm, t_h2h, t_csv = st.tabs(["🧠 Analiza AI", "🏆 Tabela (S6)", "👨‍⚖️ Sędzia (S3)", "👟 Drużyny (S4)", "⚔️ H2H (S2)", "📥 Bazy CSV"])

with t_ai:
    a1, a2, a3 = st.columns(3)
    typ, kurs, sman = a1.text_input("Badany typ", "Over 4.5 YC"), a2.number_input("Kurs", 1.01, 50.0, 1.95, 0.05), a3.text_input("Sędzia", ak_ref)
    if st.button("🚀 Uruchom Prompt A + B", type="primary", use_container_width=True):
        key = st.secrets.get("GEMINI_API_KEY", "")
        if not key: st.error("Brak GEMINI_API_KEY w Secrets!")
        else:
            with st.spinner("Analiza..."):
                prf = r_stats(dfl, rdf, liga, sman, gosp, gosc) if sman else {}
                hl = "\n".join([f"{r['Date']} {r['HomeTeam']}-{r['AwayTeam']} YC:{r['HY']}+{r['AY']}={r['Total_YC']} F:{r['HF']}+{r['AF']}" for _, r in h2h.head(10).iterrows()]) or "BRAK DANYCH"
                gl = "\n".join([f"{r['Date']} {r['HomeTeam']}-{r['AwayTeam']} YC:{r['HY']}-{r['AY']} F:{r['HF']}-{r['AF']}" for _, r in pg["tab"].head(5).iterrows()]) if pg else "BRAK"
                al = "\n".join([f"{r['Date']} {r['HomeTeam']}-{r['AwayTeam']} YC:{r['HY']}-{r['AY']} F:{r['HF']}-{r['AF']}" for _, r in pa["tab"].head(5).iterrows()]) if pa else "BRAK"
                pkt = f"MECZ: {gosp} vs {gosc} | {liga} | {dtm} | Sędzia: {sman or 'BRAK'} | Typ: {typ} @ {kurs}\nS2 H2H ({len(h2h)}):\n{hl}\nS3 Ref CSV: {prf or 'BRAK DANYCH (M1=0)'}\nS4 {gosp}: YC={pg.get('yc')}/{pg.get('ycm')}, F={pg.get('fp')}/{pg.get('fw')}, FC={pg.get('fc')}\n{gl}\nS4 {gosc}: YC={pa.get('yc')}/{pa.get('ycm')}, F={pa.get('fp')}/{pa.get('fw')}, FC={pa.get('fc')}\n{al}\nS6 TABELA:\n{dtab.to_string(index=False) if not dtab.empty else 'BRAK'}\nS7 ABSENCJE: {', '.join(ainj) if ainj else 'BRAK'}\nS1/S5/S8/S9: BRAK DANYCH"
                try: st.markdown(run_ai(key, pkt))
                except Exception as e: st.error(f"Błąd API: {e}")

with t_tab:
    if dtab.empty: st.warning("Brak tabeli z API.")
    else: st.dataframe(dtab, use_container_width=True, hide_index=True)

with t_ref:
    if not pr: st.warning("Brak sędziego w CSV. Zaktualizuj w zakładce **📥 Bazy CSV**.")
    else:
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Śr. YC", pr["yc"], f"M: {pr['m']}"); m2.metric("Fauli", pr["f"], f"F/C: {pr['fc']}")
        m3.metric("O3.5 / O4.5", f"{pr['o35']}% / {pr['o45']}%"); m4.metric("S3A / S3B", f"{pr['s3a']} | {pr['s3b']}")
        st.caption(f"Gosp: {pr['yh']} YC | Goście: {pr['ya']} YC | Ost. 5: {pr['l5']}")

with t_tm:
    ch, ca = st.columns(2)
    with ch:
        st.subheader(f"🏠 {gosp}")
        if pg: st.metric("YC / mecz | F/C", f"{pg['yc']} / {pg['ycm']} | {pg['fc']}"); st.dataframe(pg["tab"], use_container_width=True, hide_index=True)
    with ca:
        st.subheader(f"✈️ {gosc}")
        if pa: st.metric("YC / mecz | F/C", f"{pa['yc']} / {pa['ycm']} | {pa['fc']}"); st.dataframe(pa["tab"], use_container_width=True, hide_index=True)

with t_h2h:
    if h2h.empty: st.warning("Brak H2H.")
    else: st.dataframe(h2h[["Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG", "HF", "AF", "HY", "AY", "Total_YC"]], use_container_width=True, hide_index=True)

with t_csv:
    if liga in ESPN:
        c_u1, c_u2 = st.columns(2)
        if c_u1.button(f"⚡ Update sędziów (14 dni)", use_container_width=True):
            b, t = st.progress(0), st.empty()
            n = upd_refs(liga, ESPN[liga], 14, lambda p, s: (b.progress(p), t.caption(s)))
            b.empty(); t.empty(); st.success(f"Dopisano {n} meczów!"); st.rerun()
        if c_u2.button(f"📚 Archiwum sędziów (730 dni)", use_container_width=True):
            b, t = st.progress(0), st.empty()
            n = upd_refs(liga, ESPN[liga], 730, lambda p, s: (b.progress(p), t.caption(s)))
            b.empty(); t.empty(); st.success(f"Zapisano {n} meczów!"); st.rerun()
    if os.path.exists(REF_F):
        with open(REF_F, "rb") as f: st.download_button("📥 Pobierz baza_sedziowie.csv", f, REF_F, "text/csv")
    if st.button("🔄 Przebuduj bazę meczów (5 lat)"):
        b, t = st.progress(0), st.empty()
        build_csv(lambda p, s: (b.progress(p), t.caption(s)))
        b.empty(); t.empty(); st.rerun()
