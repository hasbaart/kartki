import os
import urllib.request
import json
import difflib
import streamlit as st
import pandas as pd
import numpy as np

st.set_page_config(page_title="Cards & Fouls Analyzer", page_icon="🟨", layout="wide")

SEASONS = ["2223", "2324", "2425", "2526", "2627"]
LEAGUES_FD = {
    "D1": "Niemcy - Bundesliga",
    "D2": "Niemcy - 2. Bundesliga",
    "SP1": "Hiszpania - LaLiga",
    "I1": "Włochy - Serie A",
    "E0": "Anglia - Premier League",
    "E1": "Anglia - Championship",
    "I2": "Włochy - Serie B",
    "N1": "Holandia - Eredivisie",
    "B1": "Belgia - First Division A",
    "G1": "Grecja - Super League 1",
    "F1": "Francja - Ligue 1",
    "T1": "Turcja - Süper Lig",
    "P1": "Portugalia - Liga Portugal",
}

OPENLIGA_MAP = {
    "Niemcy - Bundesliga": "bl1",
    "Niemcy - 2. Bundesliga": "bl2",
    "Hiszpania - LaLiga": "laliga1",
    "Włochy - Serie A": "seriea",
    "Anglia - Premier League": "pl",
}

CSV_CACHE_FILE = "baza_pelna_5lat.csv"


def dopasuj_nazwe_druzyny(nazwa_api, dostepne_druzyny):
    if not dostepne_druzyny:
        return ""
    if nazwa_api in dostepne_druzyny:
        return nazwa_api
    oczyszczona = nazwa_api.replace("FC ", "").replace("1. ", "").replace("CF ", "").replace("SC ", "").replace("SV ", "").strip()
    trafienia = difflib.get_close_matches(oczyszczona, dostepne_druzyny, n=1, cutoff=0.45)
    if trafienia:
        return trafienia[0]
    slowa = [w.lower() for w in oczyszczona.split() if len(w) > 3]
    for d in dostepne_druzyny:
        if any(s in d.lower() for s in slowa):
            return d
    return dostepne_druzyny[0]


@st.cache_data(ttl=1800)
def pobierz_kolejke_openligadb(shortcut):
    url = f"https://api.openligadb.de/getmatchdata/{shortcut}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        mecze = []
        for m in data:
            t1 = m.get("team1", {}).get("teamName", "")
            t2 = m.get("team2", {}).get("teamName", "")
            dt = m.get("matchDateTime", "").replace("T", " ")[:16]
            status = "ZAKOŃCZONY" if m.get("matchIsFinished", False) else "NADCHODZĄCY"
            if t1 and t2:
                mecze.append({"label": f"[{dt}] {t1} vs {t2} ({status})", "home_raw": t1, "away_raw": t2, "dt": dt})
        return mecze
    except Exception:
        return []


def pobierz_baze_csv(progress_callback=None):
    frames = []
    total = len(LEAGUES_FD) * len(SEASONS)
    step = 0
    cols_check = ["Date", "Time", "HomeTeam", "AwayTeam", "FTHG", "FTAG", "Referee", "HF", "AF", "HY", "AY", "HR", "AR", "B365H", "B365D", "B365A", "PSH", "PSD", "PSA"]
    for code, league_name in LEAGUES_FD.items():
        for season in SEASONS:
            step += 1
            if progress_callback:
                progress_callback(step / total, f"Pobieranie: {league_name} ({season})")
            url = f"https://www.football-data.co.uk/mmz4281/{season}/{code}.csv"
            try:
                df = pd.read_csv(url, encoding="latin1")
                wanted = [c for c in cols_check if c in df.columns]
                df = df[wanted].copy()
                if "Referee" not in df.columns:
                    df["Referee"] = "Brak w CSV"
                df["League"] = league_name
                df["Season"] = season
                frames.append(df)
            except Exception:
                continue
    if not frames:
        return pd.DataFrame()
    full_df = pd.concat(frames, ignore_index=True)
    if "Referee" not in full_df.columns:
        full_df["Referee"] = "Brak w CSV"
    full_df["Referee"] = full_df["Referee"].fillna("Brak w CSV")
    for col in ["FTHG", "FTAG", "HF", "AF", "HY", "AY", "HR", "AR"]:
        if col in full_df.columns:
            full_df[col] = pd.to_numeric(full_df[col], errors="coerce")
        else:
            full_df[col] = np.nan
    full_df["Total_Fouls"] = full_df["HF"] + full_df["AF"]
    full_df["Total_YC"] = full_df["HY"] + full_df["AY"]
    full_df["Total_RC"] = full_df["HR"] + full_df["AR"]
    full_df["Match_FC_Ratio"] = np.where(full_df["Total_YC"] > 0, (full_df["Total_Fouls"] / full_df["Total_YC"]).round(2), np.nan)
    full_df["ParsedDate"] = pd.to_datetime(full_df["Date"], dayfirst=True, errors="coerce")
    full_df = full_df.sort_values(by="ParsedDate", ascending=False).drop(columns=["ParsedDate"])
    full_df.to_csv(CSV_CACHE_FILE, index=False, encoding="utf-8-sig")
    return full_df


def wczytaj_baze():
    if os.path.exists(CSV_CACHE_FILE):
        df = pd.read_csv(CSV_CACHE_FILE)
        if "Referee" not in df.columns:
            df["Referee"] = "Brak w CSV"
        df["Referee"] = df["Referee"].fillna("Brak w CSV")
        return df
    return pd.DataFrame()


def profil_sedziego(df_liga, sedzia):
    if sedzia == "Brak w CSV":
        return {}
    sub = df_liga[df_liga["Referee"] == sedzia].dropna(subset=["Total_YC"])
    if sub.empty:
        return {}
    sr_yc = sub["Total_YC"].mean()
    sr_f = sub["Total_Fouls"].mean()
    return {
        "mecze": len(sub),
        "sr_yc": round(sr_yc, 2),
        "sr_yc_gosp": round(sub["HY"].mean(), 2),
        "sr_yc_gosc": round(sub["AY"].mean(), 2),
        "sr_rc": round(sub["Total_RC"].mean(), 2),
        "sr_fauli": round(sr_f, 1) if pd.notna(sr_f) else 0.0,
        "fc_ratio": round(sr_f / sr_yc, 2) if (pd.notna(sr_f) and sr_yc > 0) else 0.0,
        "over_3_5": round((sub["Total_YC"] > 3.5).mean() * 100, 1),
        "over_4_5": round((sub["Total_YC"] > 4.5).mean() * 100, 1),
        "ostatnie_5_yc": sub["Total_YC"].head(5).astype(int).tolist(),
    }


def profil_druzyny(df_liga, druzyna, ile_ostatnich=10):
    mecze = df_liga[(df_liga["HomeTeam"] == druzyna) | (df_liga["AwayTeam"] == druzyna)].head(ile_ostatnich)
    if mecze.empty:
        return {}
    yc_wlasne, yc_rywala, f_wlasne, f_rywala = [], [], [], []
    for _, row in mecze.iterrows():
        if row["HomeTeam"] == druzyna:
            yc_wlasne.append(row["HY"])
            yc_rywala.append(row["AY"])
            f_wlasne.append(row["HF"])
            f_rywala.append(row["AF"])
        else:
            yc_wlasne.append(row["AY"])
            yc_rywala.append(row["HY"])
            f_wlasne.append(row["AF"])
            f_rywala.append(row["HF"])
    s_yc = pd.Series(yc_wlasne).dropna()
    s_yc_opp = pd.Series(yc_rywala).dropna()
    s_f = pd.Series(f_wlasne).dropna()
    s_f_opp = pd.Series(f_rywala).dropna()
    sr_yc = s_yc.mean() if not s_yc.empty else 0.0
    sr_f = s_f.mean() if not s_f.empty else 0.0
    cols_tab = ["Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG", "HF", "AF", "HY", "AY", "Total_YC", "Referee"]
    return {
        "probka": len(mecze),
        "sr_yc_wlasne": round(sr_yc, 2),
        "sr_yc_rywala": round(s_yc_opp.mean(), 2) if not s_yc_opp.empty else 0.0,
        "sr_yc_mecz": round((s_yc + s_yc_opp).mean(), 2) if not s_yc.empty else 0.0,
        "sr_faule_popelnione": round(sr_f, 1),
        "sr_faule_wymuszone": round(s_f_opp.mean(), 1) if not s_f_opp.empty else 0.0,
        "fc_druzyny": round(sr_f / sr_yc, 2) if sr_yc > 0 else 0.0,
        "tabela_ostatnie": mecze[cols_tab],
    }


def wybierz_dostepny_model(api_key):
    try:
        url_models = f"https://generativelanguage.googleapis.com/v1beta/models?key={api_key}"
        req = urllib.request.Request(url_models, method="GET")
        with urllib.request.urlopen(req, timeout=15) as resp:
            dane = json.loads(resp.read().decode("utf-8"))
        kandydaci = []
        for m in dane.get("models", []):
            nazwa = m.get("name", "").replace("models/", "")
            metody = m.get("supportedGenerationMethods", [])
            if "generateContent" in metody and "flash" in nazwa.lower() and "tts" not in nazwa.lower() and "image" not in nazwa.lower():
                kandydaci.append(nazwa)
        if kandydaci:
            kandydaci.sort(reverse=True)
            return kandydaci[0]
    except Exception:
        pass
    return "gemini-3-flash-preview"


def uruchom_analize_gemini(api_key, pakiet_danych_tekst):
    instrukcja_systemowa = (
        "Jesteś Elitarnym Analitykiem Inwestycyjnym Rynku Sportowego i Senior Data Scientistem. "
        "Wykonaj dwuetapową procedurę: najpierw PROMPT A (ZBIERANIE DANYCH — uporządkuj surowe fakty i liczby w sekcjach S1-S9 oraz wygeneruj tabelę jakości danych; jeśli dla sekcji brak danych, wpisz BRAK DANYCH i przypisz wagę 0), "
        "następnie PROMPT B (ANALIZA I WERDYKT). "
        "Stosuj 4 Prawa Psychologiczne (Brzytwa Hitchensa: narracje bez dowodów = waga 0; Brzytwa Ockhama: surowe YC i F/C > złożone narracje; Loss Aversion: fractional Kelly 25%, max 3% bankrolla; Bandwagon Effect: sprawdź owczy pęd). "
        "Priorytet danych: 1. mecze tych drużyn z tym sędzią (100%), 2. H2H tych drużyn (80%), 3. ogólna średnia sędziego (max 10%), 4. średnia ligowa (max 5%). "
        "Bazowe wagi modułów: M1 Sędzia & Ref-Streak 30%, M2 Taktyka & F/C Ratio 20%, M3 Motywacja/Tabela/Cleaning 20%, M4 H2H & Derby 15%, M5 Smart Money & Integrity 15%. "
        "Jeśli jakakolwiek sekcja ma BRAK DANYCH, wyzeruj jej wagę i przeskaluj pozostałe moduły proporcjonalnie do 100%, pokazując tabelę skorygowanych wag PRZED oceną modułów. "
        "Próg decyzyjny BET tylko jeśli: EV > +5%, pewność WYSOKA lub ŚREDNIA w min. 3 z 5 modułów, M5 != ALARM, max 2 moduły z BRAK DANYCH. W przeciwnym razie NO BET. "
        "Zakończ pełną KARTĄ WERDYKTU (MECZ, TYP, KURS, SZANSA NA TYP %, IMPLIED PROBABILITY %, EV %, STAWKA fractional Kelly 25%, PRZYKŁAD 1000 PLN, REKOMENDACJA, PEWNOŚĆ OGÓLNA, GŁÓWNE ARGUMENTY ZA, GŁÓWNE RYZYKA, PUŁAPKA OWCZEGO PĘDU)."
    )
    model_name = wybierz_dostepny_model(api_key)
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
    payload = {
        "systemInstruction": {"parts": [{"text": instrukcja_systemowa}]},
        "contents": [{"parts": [{"text": pakiet_danych_tekst}]}],
        "generationConfig": {"temperature": 0.2, "maxOutputTokens": 4096},
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=45) as resp:
        res = json.loads(resp.read().decode("utf-8"))
    return f"*Model: `{model_name}`*\n\n" + res["candidates"][0]["content"]["parts"][0]["text"]


col_logo, col_btn = st.columns([3, 1])
with col_logo:
    st.title("🟨 Tactical Cards & Fouls Hub")
with col_btn:
    if st.button("🔄 Aktualizuj CSV (5 lat)", use_container_width=True):
        bar = st.progress(0)
        status_txt = st.empty()
        def update_ui(pct, text):
            bar.progress(pct)
            status_txt.caption(text)
        pobierz_baze_csv(progress_callback=update_ui)
        bar.empty()
        status_txt.empty()
        st.rerun()

df = wczytaj_baze()

if df.empty:
    st.info("Brak lokalnej bazy CSV. Kliknij przycisk **„🔄 Aktualizuj CSV (5 lat)”** powyżej, aby pobrać dane z ostatnich 5 sezonów.")
    st.stop()

st.subheader("1. Wybierz rozgrywki i zestawienie meczu")
wybrana_liga = st.selectbox("Liga", sorted(df["League"].dropna().unique()))
df_liga = df[df["League"] == wybrana_liga].copy()

druzyny = sorted(df_liga["HomeTeam"].dropna().unique())
sedziowie = sorted(df_liga["Referee"].dropna().unique())

idx_gosp = 0
idx_gosc = min(1, len(druzyny) - 1)
data_meczu_str = "Brak z API"

if wybrana_liga in OPENLIGA_MAP:
    mecze_kolejki = pobierz_kolejke_openligadb(OPENLIGA_MAP[wybrana_liga])
    if mecze_kolejki:
        wybrany_mecz_label = st.selectbox("📅 Mecz z aktualnej kolejki (OpenLigaDB)", [m["label"] for m in mecze_kolejki])
        wybrany_obj = next(m for m in mecze_kolejki if m["label"] == wybrany_mecz_label)
        data_meczu_str = wybrany_obj.get("dt", "")
        dop_h = dopasuj_nazwe_druzyny(wybrany_obj["home_raw"], druzyny)
        dop_a = dopasuj_nazwe_druzyny(wybrany_obj["away_raw"], druzyny)
        if dop_h in druzyny:
            idx_gosp = druzyny.index(dop_h)
        if dop_a in druzyny:
            idx_gosc = druzyny.index(dop_a)

c1, c2, c3 = st.columns(3)
with c1:
    gosp = st.selectbox("Gospodarze", druzyny, index=idx_gosp)
with c2:
    gosc = st.selectbox("Goście", druzyny, index=idx_gosc)
with c3:
    sedzia = st.selectbox("Sędzia spotkania", sedziowie)

p_ref = profil_sedziego(df_liga, sedzia)
p_gosp = profil_druzyny(df_liga, gosp, ile_ostatnich=10)
p_gosc = profil_druzyny(df_liga, gosc, ile_ostatnich=10)

if not p_ref:
    st.info(f"Mecz: **{gosp} vs {gosc}** | Sędzia: brak nazwisk arbitrów w pliku CSV dla tej ligi (możesz wpisać ręcznie w zakładce Analiza AI).")
else:
    fc_val = p_ref.get("fc_ratio", 0)
    if fc_val > 0 and fc_val < 5.0:
        st.success(f"Mecz: **{gosp} vs {gosc}** | Sędzia: **{sedzia}** (RYGORYSTYCZNY, F/C: {fc_val})")
    elif fc_val <= 6.8:
        st.warning(f"Mecz: **{gosp} vs {gosc}** | Sędzia: **{sedzia}** (ŚREDNI, F/C: {fc_val})")
    else:
        st.error(f"Mecz: **{gosp} vs {gosc}** | Sędzia: **{sedzia}** (POBŁAŻLIWY, F/C: {fc_val})")

tab_ai, tab_ref, tab_teams, tab_h2h, tab_csv = st.tabs([
    "🧠 Analiza AI (A+B)",
    "👨‍⚖️ Sędzia (S3)",
    "👟 Drużyny & Faule (S4)",
    "⚔️ Head-to-Head (S2)",
    "📥 Eksport CSV",
])

h2h = df_liga[((df_liga["HomeTeam"] == gosp) & (df_liga["AwayTeam"] == gosc)) | ((df_liga["HomeTeam"] == gosc) & (df_liga["AwayTeam"] == gosp))].copy()

with tab
