import os
import urllib.request
import json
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

TEAM_ALIASES = {
    "FC Bayern München": "Bayern Munich",
    "Borussia Dortmund": "Dortmund",
    "RB Leipzig": "RB Leipzig",
    "Bayer 04 Leverkusen": "Leverkusen",
    "Eintracht Frankfurt": "Ein Frankfurt",
    "VfB Stuttgart": "Stuttgart",
    "VfL Wolfsburg": "Wolfsburg",
    "Borussia Mönchengladbach": "M'gladbach",
    "SC Freiburg": "Freiburg",
    "TSG Hoffenheim": "Hoffenheim",
    "1. FC Union Berlin": "Union Berlin",
    "SV Werder Bremen": "Werder Bremen",
    "1. FSV Mainz 05": "Mainz",
    "FC Augsburg": "Augsburg",
    "VfL Bochum 1848": "Bochum",
    "1. FC Heidenheim 1846": "Heidenheim",
    "FC St. Pauli": "St Pauli",
    "Holstein Kiel": "Holstein Kiel",
    "1. FC Köln": "FC Koln",
    "Hamburger SV": "Hamburg",
    "Hertha BSC": "Hertha",
    "FC Schalke 04": "Schalke 04",
    "Fortuna Düsseldorf": "Fortuna Dusseldorf",
    "Hannover 96": "Hannover",
    "1. FC Nürnberg": "Nurnberg",
    "Karlsruher SC": "Karlsruhe",
    "1. FC Kaiserslautern": "Kaiserslautern",
    "SC Paderborn 07": "Paderborn",
    "SV Elversberg": "Elversberg",
    "SpVgg Greuther Fürth": "Greuther Furth",
    "1. FC Magdeburg": "Magdeburg",
    "Eintracht Braunschweig": "Braunschweig",
    "SV Darmstadt 98": "Darmstadt",
    "SSV Ulm 1846 Fußball": "Ulm",
    "SSV Jahn Regensburg": "Regensburg",
    "Preußen Münster": "Preussen Munster",
    "Real Madrid": "Real Madrid",
    "FC Barcelona": "Barcelona",
    "Atlético Madrid": "Ath Madrid",
    "Athletic Bilbao": "Ath Bilbao",
    "Real Sociedad": "Sociedad",
    "Real Betis": "Betis",
    "Villarreal CF": "Villarreal",
    "Valencia CF": "Valencia",
    "Sevilla FC": "Sevilla",
    "Girona FC": "Girona",
    "CA Osasuna": "Osasuna",
    "RC Celta": "Celta",
    "RCD Mallorca": "Mallorca",
    "Rayo Vallecano": "Vallecano",
    "Getafe CF": "Getafe",
    "Deportivo Alavés": "Alaves",
    "UD Las Palmas": "Las Palmas",
    "CD Leganés": "Leganes",
    "RCD Espanyol": "Espanol",
    "Real Valladolid": "Valladolid",
    "Inter": "Inter",
    "AC Milan": "Milan",
    "Juventus": "Juventus",
    "SSC Napoli": "Napoli",
    "Atalanta": "Atalanta",
    "AS Roma": "Roma",
    "SS Lazio": "Lazio",
    "ACF Fiorentina": "Fiorentina",
    "Bologna FC 1909": "Bologna",
    "Torino FC": "Torino",
    "Udinese Calcio": "Udinese",
    "Genoa CFC": "Genoa",
    "Cagliari Calcio": "Cagliari",
    "Hellas Verona": "Verona",
    "US Lecce": "Lecce",
    "Empoli FC": "Empoli",
    "Parma Calcio 1913": "Parma",
    "Como 1907": "Como",
    "Venezia FC": "Venezia",
    "AC Monza": "Monza",
    "Manchester City": "Man City",
    "Manchester United": "Man United",
    "Liverpool FC": "Liverpool",
    "Arsenal FC": "Arsenal",
    "Chelsea FC": "Chelsea",
    "Tottenham Hotspur": "Tottenham",
    "Newcastle United": "Newcastle",
    "Aston Villa": "Aston Villa",
    "West Ham United": "West Ham",
    "Brighton & Hove Albion": "Brighton",
    "Wolverhampton Wanderers": "Wolves",
    "Nottingham Forest": "Nott'm Forest",
    "Crystal Palace": "Crystal Palace",
    "Brentford FC": "Brentford",
    "Fulham FC": "Fulham",
    "AFC Bournemouth": "Bournemouth",
    "Everton FC": "Everton",
    "Leicester City": "Leicester",
    "Ipswich Town": "Ipswich",
    "Southampton FC": "Southampton",
}

CSV_CACHE_FILE = "baza_pelna_5lat.csv"


def dopasuj_nazwe_druzyny(nazwa_api, dostepne_druzyny):
    if nazwa_api in TEAM_ALIASES and TEAM_ALIASES[nazwa_api] in dostepne_druzyny:
        return TEAM_ALIASES[nazwa_api]
    if nazwa_api in dostepne_druzyny:
        return nazwa_api
    slowa = [w.lower() for w in nazwa_api.replace(".", "").split() if len(w) > 3 and w.lower() not in ["calcio", "united", "city", "sport"]]
    for d in dostepne_druzyny:
        d_low = d.lower()
        if any(s in d_low for s in slowa):
            return d
    return dostepne_druzyny[0] if dostepne_druzyny else ""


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
            finished = m.get("matchIsFinished", False)
            status = "ZAKOŃCZONY" if finished else "NADCHODZĄCY"
            if t1 and t2:
                mecze.append({"label": f"[{dt}] {t1} vs {t2} ({status})", "home_raw": t1, "away_raw": t2})
        return mecze
    except Exception:
        return []


def pobierz_baze_csv(progress_callback=None):
    frames = []
    total = len(LEAGUES_FD) * len(SEASONS)
    step = 0
    cols_check = [
        "Date", "Time", "HomeTeam", "AwayTeam", "FTHG", "FTAG",
        "Referee", "HF", "AF", "HY", "AY", "HR", "AR",
        "B365H", "B365D", "B365A", "PSH", "PSD", "PSA"
    ]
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
    full_df["Match_FC_Ratio"] = np.where(
        full_df["Total_YC"] > 0,
        (full_df["Total_Fouls"] / full_df["Total_YC"]).round(2),
        np.nan,
    )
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

if wybrana_liga in OPENLIGA_MAP:
    mecze_kolejki = pobierz_kolejke_openligadb(OPENLIGA_MAP[wybrana_liga])
    if mecze_kolejki:
        wybrany_mecz_label = st.selectbox("📅 Mecz z aktualnej kolejki (OpenLigaDB)", [m["label"] for m in mecze_kolejki])
        wybrany_obj = next(m for m in mecze_kolejki if m["label"] == wybrany_mecz_label)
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
    st.info(f"Mecz: **{gosp} vs {gosc}** | Sędzia: brak nazwisk arbitrów w pliku CSV dla tej ligi (sprawdź sędziego na SofaScore/Flashscore).")
else:
    fc_val = p_ref.get("fc_ratio", 0)
    if fc_val > 0 and fc_val < 5.0:
        st.success(f"Mecz: **{gosp} vs {gosc}** | Sędzia: **{sedzia}** (RYGORYSTYCZNY, F/C: {fc_val})")
    elif fc_val <= 6.8:
        st.warning(f"Mecz: **{gosp} vs {gosc}** | Sędzia: **{sedzia}** (ŚREDNI, F/C: {fc_val})")
    else:
        st.error(f"Mecz: **{gosp} vs {gosc}** | Sędzia: **{sedzia}** (POBŁAŻLIWY, F/C: {fc_val})")

tab_ref, tab_teams, tab_h2h, tab_csv = st.tabs(["👨‍⚖️ Sędzia (S3)", "👟 Drużyny & Faule (S4)", "⚔️ Head-to-Head (S2)", "📥 Eksport CSV"])

with tab_ref:
    if not p_ref:
        st.warning("Darmowy plik CSV dla tej ligi nie zawiera nazwisk sędziów (Football-Data publikuje je tylko dla lig angielskich). Użyj zakładek **Drużyny & Faule** oraz **Head-to-Head**, a profil sędziego sprawdź w SofaScore.")
    else:
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Śr. Żółtych (YC)", f"{p_ref['sr_yc']}", f"Mecze: {p_ref['mecze']}")
        m2.metric("Śr. Fauli / mecz", f"{p_ref['sr_fauli']}", f"F/C: {p_ref['fc_ratio']}")
        m3.metric("Over 3.5 YC", f"{p_ref['over_3_5']}%")
        m4.metric("Over 4.5 YC", f"{p_ref['over_4_5']}%")
        st.caption(f"Rozkład kartek: Gospodarze śr. **{p_ref['sr_yc_gosp']} YC** vs Goście śr. **{p_ref['sr_yc_gosc']} YC** | Ostatnie 5 meczów (YC): **{p_ref['ostatnie_5_yc']}**")
        sub_ref = df_liga[df_liga["Referee"] == sedzia]
        m_gosp_ref = sub_ref[(sub_ref["HomeTeam"] == gosp) | (sub_ref["AwayTeam"] == gosp)]
        m_gosc_ref = sub_ref[(sub_ref["HomeTeam"] == gosc) | (sub_ref["AwayTeam"] == gosc)]
        m_h2h_ref = sub_ref[((sub_ref["HomeTeam"] == gosp) & (sub_ref["AwayTeam"] == gosc)) | ((sub_ref["HomeTeam"] == gosc) & (sub_ref["AwayTeam"] == gosp))]
        ca, cb, cc = st.columns(3)
        ca.metric(f"S3A: {gosp} z arbitrem", f"{m_gosp_ref['Total_YC'].mean():.2f} YC" if len(m_gosp_ref) else "Brak", f"Próba: {len(m_gosp_ref)}")
        cb.metric(f"S3B: {gosc} z arbitrem", f"{m_gosc_ref['Total_YC'].mean():.2f} YC" if len(m_gosc_ref) else "Brak", f"Próba: {len(m_gosc_ref)}")
        cc.metric("S3C: H2H z arbitrem", f"{m_h2h_ref['Total_YC'].mean():.2f} YC" if len(m_h2h_ref) else "Brak", f"Próba: {len(m_h2h_ref)}")
        if not m_h2h_ref.empty:
            st.dataframe(m_h2h_ref[["Date", "HomeTeam", "AwayTeam", "HF", "AF", "HY", "AY", "Total_YC", "Total_RC"]], use_container_width=True, hide_index=True)

with tab_teams:
    col_h, col_a = st.columns(2)
    with col_h:
        st.subheader(f"🏠 {gosp} (ost. {p_gosp.get('probka', 0)} m.)")
        if p_gosp:
            st.metric("Śr. YC własne / w meczu", f"{p_gosp['sr_yc_wlasne']} / {p_gosp['sr_yc_mecz']}")
            st.metric("Faule popełnione / wymuszone", f"{p_gosp['sr_faule_popelnione']} / {p_gosp['sr_faule_wymuszone']}")
            st.metric("Współczynnik F/C", f"{p_gosp['fc_druzyny']}")
            st.dataframe(p_gosp["tabela_ostatnie"], use_container_width=True, hide_index=True)
    with col_a:
        st.subheader(f"✈️ {gosc} (ost. {p_gosc.get('probka', 0)} m.)")
        if p_gosc:
            st.metric("Śr. YC własne / w meczu", f"{p_gosc['sr_yc_wlasne']} / {p_gosc['sr_yc_mecz']}")
            st.metric("Faule popełnione / wymuszone", f"{p_gosc['sr_faule_popelnione']} / {p_gosc['sr_faule_wymuszone']}")
            st.metric("Współczynnik F/C", f"{p_gosc['fc_druzyny']}")
            st.dataframe(p_gosc["tabela_ostatnie"], use_container_width=True, hide_index=True)

with tab_h2h:
    h2h = df_liga[((df_liga["HomeTeam"] == gosp) & (df_liga["AwayTeam"] == gosc)) | ((df_liga["HomeTeam"] == gosc) & (df_liga["AwayTeam"] == gosp))].copy()
    if h2h.empty:
        st.warning("Brak bezpośrednich spotkań H2H w ostatnich 5 sezonach (PRÓBKA ZBYT MAŁA).")
    else:
        h1, h2, h3, h4 = st.columns(4)
        h1.metric("Mecze H2H (5 lat)", len(h2h))
        h2.metric("Śr. YC łącznie", f"{h2h['Total_YC'].mean():.2f}")
        h3.metric("Śr. Fauli łącznie", f"{h2h['Total_Fouls'].mean():.1f}")
        h4.metric("Over 3.5 / 4.5 YC", f"{(h2h['Total_YC'] > 3.5).mean()*100:.0f}% / {(h2h['Total_YC'] > 4.5).mean()*100:.0f}%")
        st.dataframe(h2h[["Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG", "Referee", "HF", "AF", "Total_Fouls", "HY", "AY", "Total_YC", "Total_RC"]], use_container_width=True, hide_index=True)

with tab_csv:
    with open(CSV_CACHE_FILE, "rb") as f:
        st.download_button("📥 Pobierz baza_pelna_5lat.csv", data=f, file_name=CSV_CACHE_FILE, mime="text/csv")
