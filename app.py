import os, urllib.request, json, difflib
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
OLIGA = {"Niemcy - Bundesliga": "bl1", "Niemcy - 2. Bundesliga": "bl2", "Hiszpania - LaLiga": "laliga1", "Włochy - Serie A": "seriea", "Anglia - Premier League": "pl"}
CSV_FILE = "baza_pelna_5lat.csv"

def map_team(api_name, teams):
    if not teams: return ""
    if api_name in teams: return api_name
    c = api_name.replace("FC ", "").replace("1. ", "").replace("CF ", "").replace("SC ", "").replace("SV ", "").strip()
    m = difflib.get_close_matches(c, teams, n=1, cutoff=0.45)
    if m: return m[0]
    words = [w.lower() for w in c.split() if len(w) > 3]
    for t in teams:
        if any(w in t.lower() for w in words): return t
    return teams[0]

@st.cache_data(ttl=1800)
def get_fixtures(code):
    for u in [f"https://api.openligadb.de/getmatchdata/{code}/2026", f"https://api.openligadb.de/getmatchdata/{code}"]:
        try:
            req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
            data = json.loads(urllib.request.urlopen(req, timeout=8).read().decode("utf-8"))
            if not isinstance(data, list) or not data: continue
            open_m = [x for x in data if not x.get("matchIsFinished", False)]
            items = open_m[:15] if open_m else data[-10:]
            res = []
            for x in items:
                t1, t2 = x.get("team1", {}).get("teamName", ""), x.get("team2", {}).get("teamName", "")
                dt = x.get("matchDateTime", "").replace("T", " ")[:16]
                st_s = "KONIEC" if x.get("matchIsFinished", False) else "MECZ"
                if t1 and t2: res.append({"lbl": f"[{dt}] {t1} vs {t2} ({st_s})", "h": t1, "a": t2, "dt": dt})
            if res: return res
        except Exception:
            continue
    return []

def build_csv(cb=None):
    frames, tot, step = [], len(LEAGUES) * len(SEASONS), 0
    cols = ["Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG", "Referee", "HF", "AF", "HY", "AY", "HR", "AR", "B365H", "B365D", "B365A", "PSH", "PSD", "PSA"]
    for code, lname in LEAGUES.items():
        for s in SEASONS:
            step += 1
            if cb: cb(step / tot, f"{lname} ({s})")
            try:
                df = pd.read_csv(f"https://www.football-data.co.uk/mmz4281/{s}/{code}.csv", encoding="latin1")
                df = df[[c for c in cols if c in df.columns]].copy()
                if "Referee" not in df.columns: df["Referee"] = "Brak w CSV"
                df["League"], df["Season"] = lname, s
                frames.append(df)
            except Exception:
                continue
    if not frames: return pd.DataFrame()
    full = pd.concat(frames, ignore_index=True)
    full["Referee"] = full.get("Referee", pd.Series("Brak w CSV", index=full.index)).fillna("Brak w CSV")
    for c in ["FTHG", "FTAG", "HF", "AF", "HY", "AY", "HR", "AR"]:
        full[c] = pd.to_numeric(full[c], errors="coerce") if c in full.columns else np.nan
    full["Total_Fouls"], full["Total_YC"], full["Total_RC"] = full["HF"] + full["AF"], full["HY"] + full["AY"], full["HR"] + full["AR"]
    full["PD"] = pd.to_datetime(full["Date"], dayfirst=True, errors="coerce")
    full = full.sort_values("PD", ascending=False).drop(columns=["PD"])
    full.to_csv(CSV_FILE, index=False, encoding="utf-8-sig")
    return full

def ref_stats(dfl, ref):
    if ref == "Brak w CSV": return {}
    sub = dfl[dfl["Referee"] == ref].dropna(subset=["Total_YC"])
    if sub.empty: return {}
    yc, f = sub["Total_YC"].mean(), sub["Total_Fouls"].mean()
    return {"m": len(sub), "yc": round(yc, 2), "yh": round(sub["HY"].mean(), 2), "ya": round(sub["AY"].mean(), 2), "f": round(f, 1) if pd.notna(f) else 0.0, "fc": round(f / yc, 2) if (pd.notna(f) and yc > 0) else 0.0, "o35": round((sub["Total_YC"] > 3.5).mean() * 100, 1), "o45": round((sub["Total_YC"] > 4.5).mean() * 100, 1), "last5": sub["Total_YC"].head(5).astype(int).tolist()}

def team_stats(dfl, tm, n=10):
    m = dfl[(dfl["HomeTeam"] == tm) | (dfl["AwayTeam"] == tm)].head(n)
    if m.empty: return {}
    yw, yr, fw, fr = [], [], [], []
    for _, r in m.iterrows():
        h = r["HomeTeam"] == tm
        yw.append(r["HY"] if h else r["AY"]); yr.append(r["AY"] if h else r["HY"])
        fw.append(r["HF"] if h else r["AF"]); fr.append(r["AF"] if h else r["HF"])
    sy, syo, sf, sfo = pd.Series(yw).dropna(), pd.Series(yr).dropna(), pd.Series(fw).dropna(), pd.Series(fr).dropna()
    sry, srf = (sy.mean() if not sy.empty else 0.0), (sf.mean() if not sf.empty else 0.0)
    return {"n": len(m), "yc": round(sry, 2), "ycm": round((sy + syo).mean(), 2) if not sy.empty else 0.0, "fp": round(srf, 1), "fw": round(sfo.mean(), 1) if not sfo.empty else 0.0, "fc": round(srf / sry, 2) if sry > 0 else 0.0, "tab": m[["Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG", "HF", "AF", "HY", "AY", "Total_YC", "Referee"]]}

def run_ai(key, txt):
    sys_p = "Jesteś Senior Data Scientistem i Analitykiem Value Bettingu. Wykonaj: 1) PROMPT A (Data Gathering S1-S9 + tabela jakości danych; brak = BRAK DANYCH, waga 0). 2) PROMPT B (Analiza i Werdykt): 4 Prawa (Hitchens, Ockham, Loss Aversion: fractional Kelly 25% max 3% bankrolla, Bandwagon / Owczy Pęd). Priorytet: mecze z tym sędzią 100%, H2H 80%, śr. sędziego max 10%, liga max 5%. Wagi: M1 Sędzia 30%, M2 Taktyka & F/C 20%, M3 Tabela & Cleaning 20%, M4 H2H 15%, M5 Smart Money 15% (BRAK DANYCH = 0, przeskaluj resztę do 100%). BET tylko gdy EV > +5%, pewność WYSOKA/ŚREDNIA w min. 3/5 modułach, M5 != ALARM, max 2 BRAK DANYCH (inaczej NO BET). Zakończ KARTĄ WERDYKTU (MECZ, TYP, KURS, SZANSA %, IMPLIED %, EV %, STAWKA Kelly 25%, PRZYKŁAD 1000 PLN, REKOMENDACJA, PEWNOŚĆ, ARGUMENTY ZA, RYZYKA, PUŁAPKA OWCZEGO PĘDU)."
    model = "gemini-3-flash-preview"
    try:
        d = json.loads(urllib.request.urlopen(f"https://generativelanguage.googleapis.com/v1beta/models?key={key}", timeout=10).read().decode("utf-8"))
        ks = sorted([x["name"].replace("models/", "") for x in d.get("models", []) if "generateContent" in x.get("supportedGenerationMethods", []) and "flash" in x.get("name", "").lower() and "tts" not in x.get("name", "").lower() and "image" not in x.get("name", "").lower()], reverse=True)
        if ks: model = ks[0]
    except Exception:
        pass
    req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}", data=json.dumps({"systemInstruction": {"parts": [{"text": sys_p}]}, "contents": [{"parts": [{"text": txt}]}], "generationConfig": {"temperature": 0.2, "maxOutputTokens": 4096}}).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
    res = json.loads(urllib.request.urlopen(req, timeout=45).read().decode("utf-8"))
    return f"*Model: `{model}`*\n\n" + res["candidates"][0]["content"]["parts"][0]["text"]

c_l, c_b = st.columns([3, 1])
with c_l: st.title("🟨 Tactical Cards & Fouls Hub")
with c_b:
    if st.button("🔄 Aktualizuj CSV", use_container_width=True):
        b, t = st.progress(0), st.empty()
        build_csv(lambda p, s: (b.progress(p), t.caption(s)))
        b.empty(); t.empty(); st.rerun()

df = pd.read_csv(CSV_FILE) if os.path.exists(CSV_FILE) else pd.DataFrame()
if df.empty:
    st.info("Kliknij **„🔄 Aktualizuj CSV”** powyżej."); st.stop()
df["Referee"] = df.get("Referee", pd.Series("Brak w CSV", index=df.index)).fillna("Brak w CSV")

liga = st.selectbox("Liga", sorted(df["League"].dropna().unique()))
dfl = df[df["League"] == liga].copy()
teams, refs = sorted(dfl["HomeTeam"].dropna().unique()), sorted(dfl["Referee"].dropna().unique())
ig, ia, dt_m = 0, min(1, len(teams) - 1), "Brak z API"

if liga in OLIGA:
    fx = get_fixtures(OLIGA[liga])
    if fx:
        w = st.selectbox("📅 Mecz z kolejki (OpenLigaDB)", [x["lbl"] for x in fx])
        obj = next(x for x in fx if x["lbl"] == w)
        dt_m = obj["dt"]
        dh, da = map_team(obj["h"], teams), map_team(obj["a"], teams)
        if dh in teams: ig = teams.index(dh)
        if da in teams: ia = teams.index(da)

c1, c2, c3 = st.columns(3)
gosp = c1.selectbox("Gospodarze", teams, index=ig)
gosc = c2.selectbox("Goście", teams, index=ia)
sedzia = c3.selectbox("Sędzia", refs)
pr, pg, pa = ref_stats(dfl, sedzia), team_stats(dfl, gosp), team_stats(dfl, gosc)
h2h = dfl[((dfl["HomeTeam"] == gosp) & (dfl["AwayTeam"] == gosc)) | ((dfl["HomeTeam"] == gosc) & (dfl["AwayTeam"] == gosp))].copy()

t_ai, t_ref, t_tm, t_h2h, t_csv = st.tabs(["🧠 Analiza AI (A+B)", "👨‍⚖️ Sędzia", "👟 Drużyny", "⚔️ H2H", "📥 CSV"])

with t_ai:
    a1, a2, a3 = st.columns(3)
    typ = a1.text_input("Typ", "Over 4.5 YC")
    kurs = a2.number_input("Kurs", 1.01, 50.0, 1.95, 0.05)
    s_man = a3.text_input("Sędzia (ręcznie)", "" if sedzia == "Brak w CSV" else sedzia)
    b1, b2 = st.columns(2)
    k1x2 = b1.text_input("Kursy 1/X/2", "BRAK DANYCH")
    abs_t = b1.text_input("Absencje (S7)", "BRAK DANYCH")
    clean_t = b2.text_input("Tabela / Cleaning (S5-S6)", "BRAK DANYCH")
    osint_t = b2.text_input("Ruchy S1 / Pogoda S8 / OSINT S9", "BRAK DANYCH")
    if st.button("🚀 Uruchom Prompt A + B", type="primary", use_container_width=True):
        key = st.secrets.get("GEMINI_API_KEY", "")
        if not key: st.error("Brak GEMINI_API_KEY w Secrets!")
        else:
            with st.spinner("Analiza AI..."):
                hl = "\n".join([f"{r['Date']} {r['HomeTeam']}-{r['AwayTeam']} YC:{r['HY']}+{r['AY']}={r['Total_YC']} F:{r['HF']}+{r['AF']} Ref:{r['Referee']}" for _, r in h2h.head(10).iterrows()]) or "BRAK DANYCH"
                gl = "\n".join([f"{r['Date']} {r['HomeTeam']}-{r['AwayTeam']} YC:{r['HY']}-{r['AY']} F:{r['HF']}-{r['AF']}" for _, r in pg["tab"].head(5).iterrows()]) if pg else "BRAK"
                al = "\n".join([f"{r['Date']} {r['HomeTeam']}-{r['AwayTeam']} YC:{r['HY']}-{r['AY']} F:{r['HF']}-{r['AF']}" for _, r in pa["tab"].head(5).iterrows()]) if pa else "BRAK"
                pkt = f"MECZ: {gosp} vs {gosc} | {liga} | {dt_m} | Sędzia: {s_man or 'BRAK DANYCH'} | Typ: {typ} @ {kurs} | 1X2: {k1x2}\nS2 H2H ({len(h2h)}):\n{hl}\nS3 Ref CSV: {pr or 'BRAK DANYCH'}\nS4 {gosp}: YC={pg.get('yc')}/{pg.get('ycm')}, F={pg.get('fp')}/{pg.get('fw')}, FC={pg.get('fc')}\n{gl}\nS4 {gosc}: YC={pa.get('yc')}/{pa.get('ycm')}, F={pa.get('fp')}/{pa.get('fw')}, FC={pa.get('fc')}\n{al}\nS1/S8/S9: {osint_t} | S5/S6: {clean_t} | S7: {abs_t}"
                try: st.markdown(run_ai(key, pkt))
                except Exception as e: st.error(f"Błąd API: {e}")

with t_ref:
    if not pr: st.warning("Brak nazwisk sędziów w darmowym CSV dla tej ligi.")
    else:
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Śr. YC", pr["yc"], f"Mecze: {pr['m']}"); m2.metric("Śr. Fauli", pr["f"], f"F/C: {pr['fc']}")
        m3.metric("Over 3.5", f"{pr['o35']}%"); m4.metric("Over 4.5", f"{pr['o45']}%")
        st.caption(f"Gosp: {pr['yh']} YC | Goście: {pr['ya']} YC | Ost. 5: {pr['last5']}")

with t_tm:
    ch, ca = st.columns(2)
    with ch:
        st.subheader(f"🏠 {gosp}")
        if pg:
            st.metric("YC własne / mecz", f"{pg['yc']} / {pg['ycm']}")
            st.metric("Faule pop. / wym.", f"{pg['fp']} / {pg['fw']} (F/C: {pg['fc']})")
            st.dataframe(pg["tab"], use_container_width=True, hide_index=True)
    with ca:
        st.subheader(f"✈️ {gosc}")
        if pa:
            st.metric("YC własne / mecz", f"{pa['yc']} / {pa['ycm']}")
            st.metric("Faule pop. / wym.", f"{pa['fp']} / {pa['fw']} (F/C: {pa['fc']})")
            st.dataframe(pa["tab"], use_container_width=True, hide_index=True)

with t_h2h:
    if h2h.empty: st.warning("Brak spotkań H2H w bazie 5 lat.")
    else:
        st.metric("Mecze H2H / Śr. YC / Śr. Fauli", f"{len(h2h)} / {h2h['Total_YC'].mean():.2f} / {h2h['Total_Fouls'].mean():.1f}")
        st.dataframe(h2h[["Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG", "Referee", "HF", "AF", "Total_Fouls", "HY", "AY", "Total_YC", "Total_RC"]], use_container_width=True, hide_index=True)

with t_csv:
    with open(CSV_FILE, "rb") as f:
        st.download_button("📥 Pobierz CSV", f, CSV_FILE, "text/csv")
