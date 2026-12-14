import os, urllib.request, json, difflib
import streamlit as st
import pandas as pd
import numpy as np

st.set_page_config(page_title="Cards & Fouls Analyzer", page_icon="🟨", layout="wide")

SEASONS = ["2223", "2324", "2425", "2526", "2627"]
LEAGUES_FD = {
    "D1": "Niemcy - Bundesliga", "D2": "Niemcy - 2. Bundesliga", "SP1": "Hiszpania - LaLiga",
    "I1": "Włochy - Serie A", "E0": "Anglia - Premier League", "E1": "Anglia - Championship",
    "I2": "Włochy - Serie B", "N1": "Holandia - Eredivisie", "B1": "Belgia - First Division A",
    "G1": "Grecja - Super League 1", "F1": "Francja - Ligue 1", "T1": "Turcja - Süper Lig",
    "P1": "Portugalia - Liga Portugal",
}
OPENLIGA_MAP = {
    "Niemcy - Bundesliga": "bl1", "Niemcy - 2. Bundesliga": "bl2",
    "Hiszpania - LaLiga": "laliga1", "Włochy - Serie A": "seriea", "Anglia - Premier League": "pl",
}
CSV_CACHE_FILE = "baza_pelna_5lat.csv"

def dopasuj_nazwe(nazwa_api, dostepne):
    if not dostepne:
        return ""
    if nazwa_api in dostepne:
        return nazwa_api
    clean = nazwa_api.replace("FC ", "").replace("1. ", "").replace("CF ", "").replace("SC ", "").replace("SV ", "").strip()
    m = difflib.get_close_matches(clean, dostepne, n=1, cutoff=0.45)
    if m:
        return m[0]
    slowa = [w.lower() for w in clean.split() if len(w) > 3]
    for d in dostepne:
        if any(s in d.lower() for s in slowa):
            return d
    return dostepne[0]

@st.cache_data(ttl=1800)
def pobierz_kolejke(shortcut):
    for url in [f"https://api.openligadb.de/getmatchdata/{shortcut}/2026", f"https://api.openligadb.de/getmatchdata/{shortcut}"]:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=8) as r:
                data = json.loads(r.read().decode("utf-8"))
            if not isinstance(data, list) or not data:
                continue
            nadchodzace = [m for m in data if not m.get("matchIsFinished", False)]
            lista = nadchodzace[:15] if nadchodzace else data[-10:]
            out = []
            for m in lista:
                t1 = m.get("team1", {}).get("teamName", "")
                t2 = m.get("team2", {}).get("teamName", "")
                dt = m.get("matchDateTime", "").replace("T", " ")[:16]
                st_txt = "ZAKOŃCZONY" if m.get("matchIsFinished", False) else "NADCHODZĄCY"
                if t1 and t2:
                    out.append({"label": f"[{dt}] {t1} vs {t2} ({st_txt})", "h": t1, "a": t2, "dt": dt})
            if out:
                return out
        except Exception:
            continue
    return []

def pobierz_baze_csv(cb=None):
    frames, total, step = [], len(LEAGUES_FD) * len(SEASONS), 0
    cols = ["Date", "Time", "HomeTeam", "AwayTeam", "FTHG", "FTAG", "Referee", "HF", "AF", "HY", "AY", "HR", "AR", "B365H", "B365D", "B365A", "PSH", "PSD", "PSA"]
    for code, lname in LEAGUES_FD.items():
        for s in SEASONS:
            step += 1
            if cb:
                cb(step / total, f"Pobieranie: {lname} ({s})")
            try:
                df = pd.read_csv(f"https://www.football-data.co.uk/mmz4281/{s}/{code}.csv", encoding="latin1")
                df = df[[c for c in cols if c in df.columns]].copy()
                if "Referee" not in df.columns:
                    df["Referee"] = "Brak w CSV"
                df["League"], df["Season"] = lname, s
                frames.append(df)
            except Exception:
                continue
    if not frames:
        return pd.DataFrame()
    full = pd.concat(frames, ignore_index=True)
    full["Referee"] = full.get("Referee", pd.Series("Brak w CSV", index=full.index)).fillna("Brak w CSV")
    for c in ["FTHG", "FTAG", "HF", "AF", "HY", "AY", "HR", "AR"]:
        full[c] = pd.to_numeric(full[c], errors="coerce") if c in full.columns else np.nan
    full["Total_Fouls"] = full["HF"] + full["AF"]
    full["Total_YC"] = full["HY"] + full["AY"]
    full["Total_RC"] = full["HR"] + full["AR"]
    full["ParsedDate"] = pd.to_datetime(full["Date"], dayfirst=True, errors="coerce")
    full = full.sort_values(by="ParsedDate", ascending=False).drop(columns=["ParsedDate"])
    full.to_csv(CSV_CACHE_FILE, index=False, encoding="utf-8-sig")
    return full

def wczytaj_baze():
    if os.path.exists(CSV_CACHE_FILE):
        df = pd.read_csv(CSV_CACHE_FILE)
        df["Referee"] = df.get("Referee", pd.Series("Brak w CSV", index=df.index)).fillna("Brak w CSV")
        return df
    return pd.DataFrame()

def profil_sedziego(df_liga, sedzia):
    if sedzia == "Brak w CSV":
        return {}
    sub = df_liga[df_liga["Referee"] == sedzia].dropna(subset=["Total_YC"])
    if sub.empty:
        return {}
    sr_yc, sr_f = sub["Total_YC"].mean(), sub["Total_Fouls"].mean()
    return {
        "mecze": len(sub), "sr_yc": round(sr_yc, 2), "sr_yc_gosp": round(sub["HY"].mean(), 2),
        "sr_yc_gosc": round(sub["AY"].mean(), 2), "sr_fauli": round(sr_f, 1) if pd.notna(sr_f) else 0.0,
        "fc_ratio": round(sr_f / sr_yc, 2) if (pd.notna(sr_f) and sr_yc > 0) else 0.0,
        "over_3_5": round((sub["Total_YC"] > 3.5).mean() * 100, 1),
        "over_4_5": round((sub["Total_YC"] > 4.5).mean() * 100, 1),
        "ostatnie_5_yc": sub["Total_YC"].head(5).astype(int).tolist(),
    }

def profil_druzyny(df_liga, druzyna, n=10):
    m = df_liga[(df_liga["HomeTeam"] == druzyna) | (df_liga["AwayTeam"] == druzyna)].head(n)
    if m.empty:
        return {}
    yc_w, yc_r, f_w, f_r = [], [], [], []
    for _, r in m.iterrows():
        if r["HomeTeam"] == druzyna:
            yc_w.append(r["HY"]); yc_r.append(r["AY"]); f_w.append(r["HF"]); f_r.append(r["AF"])
        else:
            yc_w.append(r["AY"]); yc_r.append(r["HY"]); f_w.append(r["AF"]); f_r.append(r["HF"])
    sy, syo, sf, sfo = pd.Series(yc_w).dropna(), pd.Series(yc_r).dropna(), pd.Series(f_w).dropna(), pd.Series(f_r).dropna()
    sry, srf = (sy.mean() if not sy.empty else 0.0), (sf.mean() if not sf.empty else 0.0)
    return {
        "probka": len(m), "sr_yc_wlasne": round(sry, 2),
        "sr_yc_mecz": round((sy + syo).mean(), 2) if not sy.empty else 0.0,
        "sr_faule_popelnione": round(srf, 1),
        "sr_faule_wymuszone": round(sfo.mean(), 1) if not sfo.empty else 0.0,
        "fc_druzyny": round(srf / sry, 2) if sry > 0 else 0.0,
        "tabela": m[["Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG", "HF", "AF", "HY", "AY", "Total_YC", "Referee"]],
    }

def wybierz_model(api_key):
    try:
        req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models?key={api_key}")
        with urllib.request.urlopen(req, timeout=15) as r:
            dane = json.loads(r.read().decode("utf-8"))
        kand = [m["name"].replace("models/", "") for m in dane.get("models", []) if "generateContent" in m.get("supportedGenerationMethods", []) and "flash" in m.get("name", "").lower() and "tts" not in m.get("name", "").lower() and "image" not in m.get("name", "").lower()]
        if kand:
            kand.sort(reverse=True)
            return kand[0]
    except Exception:
        pass
    return "gemini-3-flash-preview"

def uruchom_ai(api_key, pakiet):
    sys_txt = (
        "Jesteś Elitarnym Analitykiem Rynku Sportowego i Senior Data Scientistem. Wykonaj dwuetapową analizę: "
        "1) PROMPT A (Data Gathering): uporządkuj surowe fakty w sekcjach S1-S9 i podaj tabelę jakości danych (brak danych = BRAK DANYCH, waga 0). "
        "2) PROMPT B (Analiza i Werdykt): stosuj 4 Prawa Psychologiczne (Brzytwa Hitchensa, Brzytwa Ockhama, Loss Aversion: fractional Kelly 25% max 3% bankrolla, Bandwagon Effect / Owczy Pęd). "
        "Priorytet: mecze tych drużyn z tym sędzią (100%), H2H (80%), średnia sędziego (max 10%), średnia ligowa (max 5%). "
        "Bazowe wagi: M1 Sędzia 30%, M2 Taktyka & F/C 20%, M3 Motywacja/Tabela/Cleaning 20%, M4 H2H 15%, M5 Smart Money 15%. "
        "Jeśli sekcja = BRAK DANYCH, wyzeruj wagę i przeskaluj resztę do 100% w tabeli przed modułami. "
        "BET tylko gdy: EV > +5%, pewność WYSOKA/ŚREDNIA w min. 3/5 modułach, M5 != ALARM, max 2 moduły z BRAK DANYCH (inaczej NO BET). "
        "Zakończ pełną KARTĄ WERDYKTU (MECZ, TYP, KURS, SZANSA %, IMPLIED %, EV %, STAWKA fractional Kelly 25%, PRZYKŁAD 1000 PLN, REKOMENDACJA, PEWNOŚĆ, ARGUMENTY ZA, RYZYKA, PUŁAPKA OWCZEGO PĘDU)."
    )
    model = wybierz_model(api_key)
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    payload = {"systemInstruction": {"parts": [{"text": sys_txt}]}, "contents": [{"parts": [{"text": pakiet}]}], "generationConfig": {"temperature": 0.2, "maxOutputTokens": 4096}}
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=45) as r:
        res = json.loads(r.read().decode("utf-8"))
    return f"*Model: `{model}`*\n\n" + res["candidates"][0]["content"]["parts"][0]["text"]

c_logo, c_btn = st.columns([3, 1])
with c_logo:
    st.title("🟨 Tactical Cards & Fouls Hub")
with c_btn:
    if st.button("🔄 Aktualizuj CSV (5 lat)", use_container_width=True):
        bar, st_txt = st.progress(0), st.empty()
        pobierz_baze_csv(cb=lambda p, t: (bar.progress(p), st_txt.caption(t)))
        bar.empty(); st_txt.empty(); st.rerun()

df = wczytaj_baze()
if df.empty:
    st.info("Brak lokalnej bazy CSV. Kliknij **„🔄 Aktualizuj CSV (5 lat)”** powyżej.")
    st.stop()

st.subheader("1. Wybierz rozgrywki i zestawienie meczu")
wybrana_liga = st.selectbox("Liga", sorted(df["League"].dropna().unique()))
df_liga = df[df["League"] == wybrana_liga].copy()
druzyny = sorted(df_liga["HomeTeam"].dropna().unique())
sedziowie = sorted(df_liga["Referee"].dropna().unique())
idx_g = 0
idx_a = min(1, len(druzyny) - 1)
dt_meczu = "Brak z API"

if wybrana_liga in OPENLIGA_MAP:
    mecze_k = pobierz_kolejke(OPENLIGA_MAP[wybrana_liga])
    if mecze_k:
        wyb_lbl = st.selectbox("📅 Mecz z kolejki (OpenLigaDB)", [m["label"] for m in mecze_k])
        wyb_obj = next(m for m in mecze_k if m["label"] == wyb_lbl)
        dt_meczu = wyb_obj["dt"]
        dh = dopasuj_nazwe(wyb_obj["h"], druzyny)
        da = dopasuj_nazwe(wyb_obj["a"], druzyny)
        if dh in druzyny:
            idx_g = druzyny.index(dh)
        if da in druzyny:
            idx_a = druzyny.index(da)

c1, c2, c3 = st.columns(3)
with c1:
    gosp = st.selectbox("Gospodarze", druzyny, index=idx_g)
with c2:
    gosc = st.selectbox("Goście", druzyny, index=idx_a)
with c3:
    sedzia = st.selectbox("Sędzia spotkania", sedziowie)

p_ref = profil_sedziego(df_liga, sedzia)
p_gosp = profil_druzyny(df_liga, gosp, 10)
p_gosc = profil_druzyny(df_liga, gosc, 10)

if not p_ref:
    st.info(f"Mecz: **{gosp} vs {gosc}** | Sędzia: brak w CSV (wpisz ręcznie w zakładce Analiza AI).")
else:
    fc = p_ref.get("fc_ratio", 0)
    if 0 < fc < 5.0:
        st.success(f"Mecz: **{gosp} vs {gosc}** | Sędzia: **{sedzia}** (RYGORYSTYCZNY, F/C: {fc})")
    elif fc <= 6.8:
        st.warning(f"Mecz: **{gosp} vs {gosc}** | Sędzia: **{sedzia}** (ŚREDNI, F/C: {fc})")
    else:
        st.error(f"Mecz: **{gosp} vs {gosc}** | Sędzia: **{sedzia}** (POBŁAŻLIWY, F/C: {fc})")

tab_ai, tab_ref, tab_teams, tab_h2h, tab_csv = st.tabs(["🧠 Analiza AI (A+B)", "👨‍⚖️ Sędzia (S3)", "👟 Drużyny & Faule (S4)", "⚔️ Head-to-Head (S2)", "📥 Eksport CSV"])
h2h = df_liga[((df_liga["HomeTeam"] == gosp) & (df_liga["AwayTeam"] == gosc)) | ((df_liga["HomeTeam"] == gosc) & (df_liga["AwayTeam"] == gosp))].copy()

with tab_ai:
    st.subheader("🧠 Silnik Prompt A + B (Gemini AI)")
    ca1, ca2, ca3 = st.columns(3)
    with ca1:
        typ_rynek = st.text_input("Badany typ", value="Over 4.5 YC")
    with ca2:
        kurs_typ = st.number_input("Kurs bukmachera", min_value=1.01, max_value=50.0, value=1.95, step=0.05)
    with ca3:
        sedzia_man = st.text_input("Sędzia (jeśli brak w CSV)", value="" if sedzia == "Brak w CSV" else sedzia)
    cb1, cb2 = st.columns(2)
    with cb1:
        kursy_1x2 = st.text_input("Kursy 1 / X / 2", value="BRAK DANYCH")
        absencje = st.text_input("Absencje / Kontuzje (S7)", value="BRAK DANYCH")
    with cb2:
        cleaning = st.text_input("Tabela / Cleaning (S5-S6)", value="BRAK DANYCH")
        osint = st.text_input("Ruchy S1 / Pogoda S8 / OSINT S9", value="BRAK DANYCH")
    if st.button("🚀 Uruchom pełną analizę Prompt A + B", type="primary", use_container_width=True):
        api_key = st.secrets.get("GEMINI_API_KEY", "")
        if not api_key:
            st.error("Brak klucza GEMINI_API_KEY w Streamlit Secrets!")
        else:
            with st.spinner("Analiza Prompt A + B w toku..."):
                h2h_l = [f"{r['Date']}: {r['HomeTeam']} {r['FTHG']}:{r['FTAG']} {r['AwayTeam']} | YC: {r['HY']}+{r['AY']}={r['Total_YC']}, RC: {r['Total_RC']}, Faule: {r['HF']}+{r['AF']}, Sędzia: {r['Referee']}" for _, r in h2h.head(10).iterrows()]
                g_l = [f"{r['Date']}: {r['HomeTeam']} vs {r['AwayTeam']} ({r['FTHG']}:{r['FTAG']}) | YC: {r['HY']}-{r['AY']}, Faule: {r['HF']}-{r['AF']}" for _, r in p_gosp["tabela"].head(5).iterrows()] if p_gosp else []
                a_l = [f"{r['Date']}: {r['HomeTeam']} vs {r['AwayTeam']} ({r['FTHG']}:{r['FTAG']}) | YC: {r['HY']}-{r['AY']}, Faule: {r['HF']}-{r['AF']}" for _, r in p_gosc["tabela"].head(5).iterrows()] if p_gosc else []
                pakiet = (
                    f"MECZ: {gosp} vs {gosc} | Liga: {wybrana_liga} | Data: {dt_meczu}\n"
                    f"Sędzia: {sedzia_man if sedzia_man else 'BRAK DANYCH'} | Typ: {typ_rynek} @ {kurs_typ} | 1X2: {kursy_1x2}\n"
                    f"S2 H2H ({len(h2h)} m.):\n" + ("\n".join(h2h_l) if h2h_l else "BRAK DANYCH") + "\n"
                    f"S3 Sędzia CSV: {json.dumps(p_ref, ensure_ascii=False) if p_ref else 'BRAK DANYCH'}\n"
                    f"S4 {gosp} (10 m.): YC={p_gosp.get('sr_yc_wlasne','BRAK')}/{p_gosp.get('sr_yc_mecz','BRAK')}, Faule={p_gosp.get('sr_faule_popelnione','BRAK')}/{p_gosp.get('sr_faule_wymuszone','BRAK')}, F/C={p_gosp.get('fc_druzyny','BRAK')}\n" + "\n".join(g_l) + "\n"
                    f"S4 {gosc} (10 m.): YC={p_gosc.get('sr_yc_wlasne','BRAK')}/{p_gosc.get('sr_yc_mecz','BRAK')}, Faule={p_gosc.get('sr_faule_popelnione','BRAK')}/{p_gosc.get('sr_faule_wymuszone','BRAK')}, F/C={p_gosc.get('fc_druzyny','BRAK')}\n" + "\n".join(a_l) + "\n"
                    f"S1/S8/S9: {osint} | S5/S6: {cleaning} | S7: {absencje}"
                )
                try:
                    st.markdown(uruchom_ai(api_key, pakiet))
                except Exception as e:
                    st.error(f"Błąd Gemini API: {e}")

with tab_ref:
    if not p_ref:
        st.warning("Brak nazwisk sędziów w darmowym CSV dla tej ligi.")
    else:
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Śr. Żółtych (YC)", f"{p_ref['sr_yc']}", f"Mecze: {p_ref['mecze']}")
        m2.metric("Śr. Fauli / mecz", f"{p_ref['sr_fauli']}", f"F/C: {p_ref['fc_ratio']}")
        m3.metric("Over 3.5 YC", f"{p_ref['over_3_5']}%")
        m4.metric("Over 4.5 YC", f"{p_ref['over_4_5']}%")
        st.caption(f"Gosp. śr. **{p_ref['sr_yc_gosp']} YC** vs Goście śr. **{p_ref['sr_yc_gosc']} YC** | Ost. 5: **{p_ref['ostatnie_5_yc']}**")

with tab_teams:
    ch, ca = st.columns(2)
    with ch:
        st.subheader(f"🏠 {gosp} (ost. {p_gosp.get('probka', 0)} m.)")
        if p_gosp:
            st.metric("Śr.
