import os, urllib.request, json, difflib
from datetime import datetime
import streamlit as st
import pandas as pd
import numpy as np

st.set_page_config(page_title="Polowanie na kartki", page_icon="🟨", layout="wide")

SEASONS = ["2223", "2324", "2425", "2526", "2627"]
FD_LEAGUES = {
    "Niemcy - Bundesliga": "D1", "Niemcy - 2. Bundesliga": "D2", "Hiszpania - LaLiga": "SP1",
    "Włochy - Serie A": "I1", "Anglia - Premier League": "E0", "Anglia - Championship": "E1",
    "Włochy - Serie B": "I2", "Holandia - Eredivisie": "N1", "Belgia - First Division A": "B1",
    "Francja - Ligue 1": "F1", "Turcja - Süper Lig": "T1", "Portugalia - Liga Portugal": "P1",
}
ID_TO_NAME = {
    106: "Polska - Ekstraklasa", 107: "Polska - 1. Liga",
    2: "UEFA - Liga Mistrzów", 3: "UEFA - Liga Europy", 848: "UEFA - Liga Konferencji",
    78: "Niemcy - Bundesliga", 79: "Niemcy - 2. Bundesliga", 80: "Niemcy - 3. Liga",
    140: "Hiszpania - LaLiga", 141: "Hiszpania - LaLiga 2",
    135: "Włochy - Serie A", 136: "Włochy - Serie B",
    39: "Anglia - Premier League", 40: "Anglia - Championship", 41: "Anglia - League One",
    61: "Francja - Ligue 1", 88: "Holandia - Eredivisie",
    144: "Belgia - First Division A", 94: "Portugalia - Liga Portugal",
    203: "Turcja - Süper Lig", 218: "Austria - Bundesliga", 207: "Szwajcaria - Super League",
    345: "Czechy - Chance Liga", 179: "Szkocja - Premiership",
    119: "Dania - Superliga", 113: "Szwecja - Allsvenskan", 103: "Norwegia - Eliteserien",
    71: "Brazylia - Serie A", 128: "Argentyna - Liga Profesional", 253: "USA - MLS",
}
NAME_TO_ID = {v: k for k, v in ID_TO_NAME.items()}
CSV_F, REF_F, API_CACHE_F, TODAY_F = "baza_pelna_5lat.csv", "baza_sedziowie.csv", "baza_apifb_stats.csv", "mecze_dzis.csv"

RYNKI_KARTKI = [
    "Cały mecz: Over 3.5 YC", "Cały mecz: Over 4.5 YC", "Cały mecz: Over 5.5 YC",
    "Cały mecz: Over 6.5 YC", "Cały mecz: Over 2.5 YC", "Cały mecz: Under 3.5 YC",
    "Cały mecz: Under 4.5 YC", "Obie drużyny: Over 0.5 YC (BTTS Kartki)",
    "Obie drużyny: Over 1.5 YC (po min. 2 kartki)", "Gospodarze: Over 1.5 YC",
    "Gospodarze: Over 2.5 YC", "Goście: Over 1.5 YC", "Goście: Over 2.5 YC",
    "Czerwona kartka w meczu: TAK", "Inny / Własny rynek",
]

def safe_read(p):
    try: return pd.read_csv(p) if os.path.exists(p) else pd.DataFrame()
    except Exception: return pd.DataFrame()

def map_tm(api_n, tms):
    if not tms: return api_n
    if api_n in tms: return api_n
    c = api_n.replace("FC ", "").replace("1. ", "").replace("CF ", "").replace("SC ", "").replace("SV ", "").replace("AC ", "").strip()
    m = difflib.get_close_matches(c, tms, n=1, cutoff=0.45)
    if m: return m[0]
    ws = [w.lower() for w in c.split() if len(w) > 3]
    for t in tms:
        if any(w in t.lower() for w in ws): return t
    return tms[0]

def fjson(u, key=""):
    h = {"User-Agent": "Mozilla/5.0"}
    if key: h["x-apisports-key"] = key.strip()
    return json.loads(urllib.request.urlopen(urllib.request.Request(u, headers=h), timeout=25).read().decode("utf-8"))

def pobierz_mecze_dnia(date_str, key, force=False):
    if not force:
        df_t = safe_read(TODAY_F)
        if not df_t.empty and str(df_t["QueryDate"].iloc[0]) == date_str: return df_t
    if not key:
        st.error("Brak klucza API_FOOTBALL_KEY w Streamlit Secrets!")
        return pd.DataFrame()
    try:
        data = fjson(f"https://v3.football.api-sports.io/fixtures?date={date_str}", key)
        if data.get("errors"):
            st.error(f"Błąd z API-Football: {data['errors']}")
            return pd.DataFrame()
        rows = []
        for it in data.get("response", []):
            fx, lg = it.get("fixture", {}), it.get("league", {})
            lid = int(lg.get("id", 0))
            lname = ID_TO_NAME.get(lid, f"{lg.get('country','')}: {lg.get('name','')}")
            hn, an = it.get("teams", {}).get("home", {}).get("name", ""), it.get("teams", {}).get("away", {}).get("name", "")
            dt = fx.get("date", "").replace("T", " ")[11:16]
            ref = (fx.get("referee") or "").split(",")[0].strip()
            if hn and an:
                rows.append({"QueryDate": date_str, "EventID": str(fx.get("id", "")), "LeagueID": lid, "League": lname, "Tracked": 1 if lid in ID_TO_NAME else 0, "Time": dt, "HomeTeam": hn, "AwayTeam": an, "Referee": ref})
        df_out = pd.DataFrame(rows).sort_values(["Tracked", "Time"], ascending=[False, True]) if rows else pd.DataFrame()
        if not df_out.empty: df_out.to_csv(TODAY_F, index=False, encoding="utf-8-sig")
        return df_out
    except Exception as e:
        st.error(f"Błąd połączenia z API-Football: {e}")
        return pd.DataFrame()

@st.cache_data(ttl=1800)
def get_tab_apifb(lid, key):
    if not key or not lid: return pd.DataFrame()
    for sz in [2026, 2025]:
        try:
            data = fjson(f"https://v3.football.api-sports.io/standings?league={lid}&season={sz}", key)
            resp = data.get("response", [])
            if not resp: continue
            rows = []
            for grp in resp[0].get("league", {}).get("standings", []):
                for e in grp:
                    rows.append({"Poz": e.get("rank", 0), "Drużyna": e.get("team", {}).get("name", ""), "M": e.get("all", {}).get("played", 0), "Pkt": e.get("points", 0), "Gole": f"{e.get('all',{}).get('goals',{}).get('for',0)}:{e.get('all',{}).get('goals',{}).get('against',0)}"})
            if rows: return pd.DataFrame(rows)
        except Exception: continue
    return pd.DataFrame()

def fetch_apifb_league_history(lname, lid, key, seasons=(2025, 2026), max_stats_req=20, cb=None):
    if not key or not lid: return 0
    ex = safe_read(API_CACHE_F)
    done_stats = set(ex[ex["HasStats"] == 1]["EventID"].astype(str)) if (not ex.empty and "HasStats" in ex.columns) else set()
    all_fx = []
    for sz in seasons:
        try:
            d = fjson(f"https://v3.football.api-sports.io/fixtures?league={lid}&season={sz}&status=FT", key)
            for it in d.get("response", []):
                fx = it.get("fixture", {})
                eid, ref = str(fx.get("id", "")), (fx.get("referee") or "").split(",")[0].strip()
                all_fx.append({"EventID": eid, "League": lname, "Date": fx.get("date", "")[:10], "HomeTeam": it.get("teams", {}).get("home", {}).get("name", ""), "AwayTeam": it.get("teams", {}).get("away", {}).get("name", ""), "FTHG": it.get("goals", {}).get("home", 0), "FTAG": it.get("goals", {}).get("away", 0), "Referee": ref or "Brak", "HF": np.nan, "AF": np.nan, "HY": np.nan, "AY": np.nan, "HR": np.nan, "AR": np.nan, "Total_YC": np.nan, "Total_RC": np.nan, "Total_Fouls": np.nan, "HasStats": 0})
        except Exception: continue
    if not all_fx: return 0
    df_new = pd.DataFrame(all_fx).sort_values("Date", ascending=False)
    if not ex.empty:
        df_new = pd.concat([df_new, ex[ex["League"] == lname]], ignore_index=True).drop_duplicates(subset=["EventID"], keep="last")
    need = df_new[(df_new["HasStats"] == 0) & (~df_new["EventID"].astype(str).isin(done_stats))].head(max_stats_req)
    for i, (idx, row) in enumerate(need.iterrows()):
        if cb: cb((i + 1) / max(1, len(need)), f"Statystyki {i+1}/{len(need)}")
        try:
            st_d = fjson(f"https://v3.football.api-sports.io/fixtures/statistics?fixture={row['EventID']}", key).get("response", [])
            if len(st_d) >= 2:
                gst = lambda o, tp: next((float(x["value"] or 0) for x in o.get("statistics", []) if x.get("type") == tp), 0.0)
                hy, ay = gst(st_d[0], "Yellow Cards"), gst(st_d[1], "Yellow Cards")
                hr, ar = gst(st_d[0], "Red Cards"), gst(st_d[1], "Red Cards")
                hf, af = gst(st_d[0], "Fouls"), gst(st_d[1], "Fouls")
                df_new.loc[idx, ["HF", "AF", "HY", "AY", "HR", "AR", "Total_YC", "Total_RC", "Total_Fouls", "HasStats"]] = [hf, af, hy, ay, hr, ar, hy + ay, hr + ar, hf + af, 1]
        except Exception: continue
    rest = ex[ex["League"] != lname] if not ex.empty else pd.DataFrame()
    pd.concat([df_new, rest], ignore_index=True).drop_duplicates(subset=["EventID"]).to_csv(API_CACHE_F, index=False, encoding="utf-8-sig")
    return len(need)
def sync_refs_fd(lname, lid, dfl, key, seasons=(2022, 2023, 2024, 2025, 2026)):
    if not key: return 0
    ex = safe_read(REF_F)
    tms_csv = sorted(dfl["HomeTeam"].dropna().unique())
    dfl_c = dfl.copy()
    dfl_c["DT"] = pd.to_datetime(dfl_c["Date"], dayfirst=True, errors="coerce").dt.strftime("%Y-%m-%d")
    rows = []
    for sz in seasons:
        try:
            data = fjson(f"https://v3.football.api-sports.io/fixtures?league={lid}&season={sz}&status=FT", key)
            for it in data.get("response", []):
                fx = it.get("fixture", {})
                ref = (fx.get("referee") or "").split(",")[0].strip()
                if not ref: continue
                dt_iso = fx.get("date", "")[:10]
                hn, an = map_tm(it.get("teams", {}).get("home", {}).get("name", ""), tms_csv), map_tm(it.get("teams", {}).get("away", {}).get("name", ""), tms_csv)
                m_csv = dfl_c[(dfl_c["DT"] == dt_iso) & (dfl_c["HomeTeam"] == hn) & (dfl_c["AwayTeam"] == an)]
                if m_csv.empty: continue
                r0 = m_csv.iloc[0]
                rows.append({"EventID": str(fx.get("id", "")), "League": lname, "Date": dt_iso, "HomeTeam": hn, "AwayTeam": an, "Referee": ref, "HF": r0["HF"], "AF": r0["AF"], "HY": r0["HY"], "AY": r0["AY"], "HR": r0["HR"], "AR": r0["AR"], "Total_YC": r0["Total_YC"], "Total_RC": r0["Total_RC"], "Total_Fouls": r0["Total_Fouls"]})
        except Exception: continue
    if rows:
        pd.concat([pd.DataFrame(rows), ex], ignore_index=True).drop_duplicates(subset=["EventID"]).to_csv(REF_F, index=False, encoding="utf-8-sig")
    return len(rows)

def build_fd_csv(cb=None):
    fr, tot, stp = [], len(FD_LEAGUES) * len(SEASONS), 0
    cols = ["Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG", "Referee", "HF", "AF", "HY", "AY", "HR", "AR"]
    for ln, c in FD_LEAGUES.items():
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
    if not ref or ref in ["Brak w CSV", "Brak"]: return {}
    src = rdf[rdf["League"] == liga] if (not rdf.empty and liga in rdf["League"].values) else dfl
    sub = src[src["Referee"].str.contains(ref.split()[-1], case=False, na=False)].dropna(subset=["Total_YC"])
    if sub.empty: return {}
    yc, f = sub["Total_YC"].mean(), sub["Total_Fouls"].mean()
    rc_sum = int(sub["Total_RC"].fillna(0).sum()) if "Total_RC" in sub.columns else 0
    lg_yc = round(src["Total_YC"].dropna().mean(), 2) if not src["Total_YC"].dropna().empty else 4.2
    lg_f = round(src["Total_Fouls"].dropna().mean(), 1) if not src["Total_Fouls"].dropna().empty else 24.0
    m_h = sub[(sub["HomeTeam"] == gosp) | (sub["AwayTeam"] == gosp)]
    m_a = sub[(sub["HomeTeam"] == gosc) | (sub["AwayTeam"] == gosc)]
    m_both = sub[((sub["HomeTeam"] == gosp) & (sub["AwayTeam"] == gosc)) | ((sub["HomeTeam"] == gosc) & (sub["AwayTeam"] == gosp))]
    cols_show = [c for c in ["Date", "HomeTeam", "AwayTeam", "HY", "AY", "Total_YC", "Total_RC", "Total_Fouls"] if c in sub.columns]
    return {
        "m": len(sub), "yc_sum": int(sub["Total_YC"].sum()), "rc_sum": rc_sum,
        "yc": round(yc, 2), "lg_yc": lg_yc, "f": round(f, 1) if pd.notna(f) else 0.0, "lg_f": lg_f,
        "fc": round(f / yc, 2) if (pd.notna(f) and yc > 0) else 0.0,
        "o35": round((sub["Total_YC"] > 3.5).mean() * 100, 1), "o45": round((sub["Total_YC"] > 4.5).mean() * 100, 1),
        "s3a": f"{m_h['Total_YC'].mean():.2f} ({len(m_h)}m)" if len(m_h) else "Brak",
        "s3b": f"{m_a['Total_YC'].mean():.2f} ({len(m_a)}m)" if len(m_a) else "Brak",
        "df_all": sub[cols_show], "df_h": m_h[cols_show], "df_a": m_a[cols_show], "df_both": m_both[cols_show]
    }

def t_stats(dfl, tm, n=5):
    m = dfl[(dfl["HomeTeam"] == tm) | (dfl["AwayTeam"] == tm)].dropna(subset=["Total_YC"]).head(n)
    if m.empty: return {}
    yw, yr, fw, fr, rw, rr = [], [], [], [], [], []
    for _, r in m.iterrows():
        h = r["HomeTeam"] == tm
        yw.append(r["HY"] if h else r["AY"]); yr.append(r["AY"] if h else r["HY"])
        fw.append(r["HF"] if h else r["AF"]); fr.append(r["AF"] if h else r["HF"])
        rw.append(r.get("HR", 0) if h else r.get("AR", 0)); rr.append(r.get("AR", 0) if h else r.get("HR", 0))
    sy, syo, sf, sfo = pd.Series(yw).dropna(), pd.Series(yr).dropna(), pd.Series(fw).dropna(), pd.Series(fr).dropna()
    srw, srr = pd.Series(rw).fillna(0), pd.Series(rr).fillna(0)
    sry, sy_opp = (sy.mean() if not sy.empty else 0.0), (syo.mean() if not syo.empty else 0.0)
    srf, srf_opp = (sf.mean() if not sf.empty else 0.0), (sfo.mean() if not sfo.empty else 0.0)
    return {
        "yc": round(sry, 2), "yc_opp": round(sy_opp, 2), "ycm": round((sy + syo).mean(), 2) if not sy.empty else 0.0,
        "o15": int(round((sy > 1.5).mean() * 100, 0)) if not sy.empty else 0,
        "fp": round(srf, 1), "fw": round(srf_opp, 1),
        "fc_own": round(srf / sry, 2) if sry > 0 else 0.0, "fc_opp": round(srf_opp / sy_opp, 2) if sy_opp > 0 else 0.0,
        "rc_own": round(srw.mean(), 2), "rc_opp": round(srr.mean(), 2),
        "tab": m[["Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG", "HF", "AF", "HY", "AY", "Total_YC"]]
    }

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

st.title("🟨 Polowanie na kartki")
apifb_key = st.secrets.get("API_FOOTBALL_KEY", "")
df_fd, df_api, rdf = safe_read(CSV_F), safe_read(API_CACHE_F), safe_read(REF_F)

if df_fd.empty:
    if st.button("🔄 Pobierz bazę bazową CSV (12 lig, 5 lat)", type="primary"):
        b, t = st.progress(0), st.empty()
        build_fd_csv(lambda p, s: (b.progress(p), t.caption(s)))
        b.empty(); t.empty(); st.rerun()
    st.stop()

if "view" not in st.session_state: st.session_state.view = "feed"
if "sel_match" not in st.session_state: st.session_state.sel_match = None

if st.session_state.view == "ref" and st.session_state.sel_match is not None:
    sm = st.session_state.sel_match
    if st.button("← Wróć"):
        st.session_state.view = sm.get("back", "feed"); st.rerun()
    liga, gosp, gosc, ref = sm["liga"], sm["gosp"], sm["gosc"], sm["ref"]
    dfl = df_fd[df_fd["League"] == liga].copy() if liga in FD_LEAGUES else (df_api[df_api["League"] == liga].copy() if (not df_api.empty and liga in df_api["League"].values) else pd.DataFrame())
    pr = r_stats(dfl, rdf, liga, ref, gosp, gosc) if (ref and not dfl.empty) else {}
    st.header(f"👨‍⚖️ {ref or 'Nieznany sędzia'}")
    st.caption(f"⚽ {liga} • Przegląd (dane do 5 lat)")
    if not pr: st.warning("Brak danych historycznych dla tego sędziego w bazie CSV.")
    else:
        with st.container(border=True):
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Mecze", pr["m"]); c2.metric("🟨 Żółte", pr["yc_sum"]); c3.metric("🟥 Czerwone", pr["rc_sum"]); c4.metric("F/C Ratio", pr["fc"])
        with st.container(border=True):
            ca, cb = st.columns(2)
            ca.metric("🟨 Żółte kartki / mecz", f"{pr['yc']} / mecz", f"{round(pr['yc']-pr['lg_yc'],2):+} vs śr. ligi ({pr['lg_yc']})")
            cb.metric("🦵 Faule / mecz", f"{pr['f']} / mecz", f"{round(pr['f']-pr['lg_f'],1):+} vs śr. ligi ({pr['lg_f']})")
        if not pr["df_both"].empty:
            st.subheader(f"⚔️ Mecze {gosp} vs {gosc} z tym sędzią ({len(pr['df_both'])})")
            st.dataframe(pr["df_both"], use_container_width=True, hide_index=True)
        st.subheader(f"🏠 Mecze {gosp} z tym sędzią (do 5 lat)")
        if pr["df_h"].empty: st.caption("Brak meczów tej drużyny z tym sędzią w bazie.")
        else:
            st.caption(f"Średnia żółtych kartek w tych meczach: **{pr['s3a']}**")
            st.dataframe(pr["df_h"], use_container_width=True, hide_index=True)
        st.subheader(f"✈️ Mecze {gosc} z tym sędzią (do 5 lat)")
        if pr["df_a"].empty: st.caption("Brak meczów tej drużyny z tym sędzią w bazie.")
        else:
            st.caption(f"Średnia żółtych kartek w tych meczach: **{pr['s3b']}**")
            st.dataframe(pr["df_a"], use_container_width=True, hide_index=True)
        st.subheader("📋 Ostatnie mecze sędziego ogółem")
        st.dataframe(pr["df_all"].head(15), use_container_width=True, hide_index=True)

elif st.session_state.view == "match" and st.session_state.sel_match is not None:
    sm = st.session_state.sel_match
    if st.button("← Wróć do listy meczów"):
        st.session_state.view = "feed"; st.rerun()
    liga, lid, dtm, gosp, gosc = sm["liga"], sm["lid"], sm["dtm"], sm["gosp"], sm["gosc"]
    dfl = df_fd[df_fd["League"] == liga].copy() if liga in FD_LEAGUES else (df_api[df_api["League"] == liga].copy() if (not df_api.empty and liga in df_api["League"].values) else pd.DataFrame())
    aref = sm.get("ref", "")
    st.caption(f"⚽ {liga} • {dtm}")
    st.header(f"{gosp}  vs  {gosc}")
    pr_top = r_stats(dfl, rdf, liga, aref, gosp, gosc) if (aref and not dfl.empty) else {}
    with st.container(border=True):
        rs1, rs2 = st.columns([3, 1])
        rs1.markdown(f"**👨‍⚖️ Sędzia:** {aref or 'Nieznany'}" + (f" &nbsp;•&nbsp; śr. **{pr_top['yc']} YC**" if pr_top else ""))
        if aref and rs2.button("Profil sędziego →", key="ref_from_match", use_container_width=True):
            st.session_state.sel_match["back"] = "match"; st.session_state.view = "ref"; st.rerun()
    okno_n = st.radio("Zakres formy zespołów", [5, 10], format_func=lambda x: f"Ostatnie {x} meczów", horizontal=True)
    pg = t_stats(dfl, gosp, okno_n) if not dfl.empty else {}
    pa = t_stats(dfl, gosc, okno_n) if not dfl.empty else {}
    h2h = dfl[((dfl["HomeTeam"] == gosp) & (dfl["AwayTeam"] == gosc)) | ((dfl["HomeTeam"] == gosc) & (dfl["AwayTeam"] == gosp))].copy() if not dfl.empty else pd.DataFrame()
    dtab = get_tab_apifb(lid, apifb_key)
    tab_cmp, tab_h2h, tab_ai = st.tabs(["📊 Porównanie zespołów", "⚔️ H2H (S2)", "🧠 Kursy & AI"])
    with tab_cmp:
        if pg and pa:
            st.markdown(f"**Ostatnie {okno_n}: {gosp[:3].upper()} {pg['yc']} — {pa['yc']} {gosc[:3].upper()} (śr. żółtych kartek)**")
            comp_df = pd.DataFrame([
                {"Statystyka": "🟨 Żółte kartki otrzymane (śr.)", gosp: pg["yc"], gosc: pa["yc"]},
                {"Statystyka": "🟨 Żółte kartki w całym meczu (śr.)", gosp: pg["ycm"], gosc: pa["ycm"]},
                {"Statystyka": "📈 Mecze z Over 1.5 YC drużyny", gosp: f"{pg['o15']}%", gosc: f"{pa['o15']}%"},
                {"Statystyka": "🦵 Faule popełnione / zrobione (śr.)", gosp: pg["fp"], gosc: pa["fp"]},
                {"Statystyka": "🛡️ Faule sprowokowane / wymuszone (śr.)", gosp: pg["fw"], gosc: pa["fw"]},
                {"Statystyka": "⚖️ Faule zrobione na 1 własną YC (F/C)", gosp: pg["fc_own"], gosc: pa["fc_own"]},
                {"Statystyka": "🎯 Faule wymuszone na 1 YC rywala", gosp: pg["fc_opp"], gosc: pa["fc_opp"]},
                {"Statystyka": "🟥 Czerwone kartki własne / rywala (śr.)", gosp: f"{pg['rc_own']} / {pg['rc_opp']}", gosc: f"{pa['rc_own']} / {pa['rc_opp']}"},
            ])
            st.dataframe(comp_df, use_container_width=True, hide_index=True)
            with st.expander(f"📋 Ostatnie mecze: {gosp}"): st.dataframe(pg["tab"], use_container_width=True, hide_index=True)
            with st.expander(f"📋 Ostatnie mecze: {gosc}"): st.dataframe(pa["tab"], use_container_width=True, hide_index=True)
        else: st.warning("Brak danych historycznych dla tych drużyn w CSV.")
    with tab_h2h:
        if h2h.empty: st.info("Brak bezpośrednich spotkań H2H w bazie.")
        else:
            st.metric("Śr. YC w H2H", f"{h2h['Total_YC'].mean():.2f}", f"Mecze: {len(h2h)}")
            st.dataframe(h2h[["Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG", "HF", "AF", "HY", "AY", "Total_YC"]], use_container_width=True, hide_index=True)
      with tab_ai:
        cb1, cb2 = st.columns([2, 1])
        wyb_rynek = cb1.selectbox("Wybierz rynek / zdarzenie", RYNKI_KARTKI)
        typ_final = (
            st.text_input("Nazwa własnego rynku", "Over 4.5 YC")
            if wyb_rynek == "Inny / Własny rynek"
            else wyb_rynek
        )
        kurs = cb2.number_input("Kurs", 1.01, 50.0, 1.90, 0.05)
        if st.button("🚀 Policz EV i Werdykt AI", type="primary", use_container_width=True):
            key = st.secrets.get("GEMINI_API_KEY", "")
            if not key:
                st.error("Brak GEMINI_API_KEY w Secrets!")
            else:
                with st.spinner("Analiza twardych danych..."):
                    hl = "BRAK DANYCH"
                    if not h2h.empty:
                        hl = "\n".join([
                            f"{r['Date']} {r['HomeTeam']}-{r['AwayTeam']} "
                            f"YC:{r['HY']}+{r['AY']}={r['Total_YC']}"
                            for _, r in h2h.head(10).iterrows()
                        ])
                    gl = "BRAK"
                    if pg:
                        gl = "\n".join([
                            f"{r['Date']} {r['HomeTeam']}-{r['AwayTeam']} "
                            f"YC:{r['HY']}-{r['AY']} F:{r['HF']}-{r['AF']}"
                            for _, r in pg["tab"].head(5).iterrows()
                        ])
                    al = "BRAK"
                    if pa:
                        al = "\n".join([
                            f"{r['Date']} {r['HomeTeam']}-{r['AwayTeam']} "
                            f"YC:{r['HY']}-{r['AY']} F:{r['HF']}-{r['AF']}"
                            for _, r in pa["tab"].head(5).iterrows()
                        ])
                    ref_s = "BRAK DANYCH (M1=0)"
                    if pr_top:
                        ref_s = {
                            k: v for k, v in pr_top.items()
                            if not str(k).startswith("df_")
                        }
                    tab_s = dtab.to_string(index=False) if not dtab.empty else "BRAK"
                    pkt = (
                        f"MECZ: {gosp} vs {gosc} | {liga} | {dtm} | "
                        f"Sędzia: {aref or 'BRAK'} | ZDARZENIE: {typ_final} @ {kurs}\n"
                        f"S2 H2H ({len(h2h)}):\n{hl}\n"
                        f"S3 Ref CSV: {ref_s}\n"
                        f"S4 {gosp}: YC={pg.get('yc')}/{pg.get('ycm')} "
                        f"(O1.5={pg.get('o15')}%), F_pop={pg.get('fp')}, "
                        f"F_wym={pg.get('fw')}, FC_own={pg.get('fc_own')}\n{gl}\n"
                        f"S4 {gosc}: YC={pa.get('yc')}/{pa.get('ycm')} "
                        f"(O1.5={pa.get('o15')}%), F_pop={pa.get('fp')}, "
                        f"F_wym={pa.get('fw')}, FC_own={pa.get('fc_own')}\n{al}\n"
                        f"S6 TABELA:\n{tab_s}\nS1/S5/S7/S8/S9: BRAK DANYCH"
                    )
                    try:
                        st.markdown(run_ai(key, pkt))
                    except Exception as e:
                        st.error(f"Błąd API: {e}")

else:
    st.markdown(
        """<style>
        div[data-testid="stVerticalBlockBorderWrapper"]{padding:8px 10px!important;margin-bottom:-6px!important}
        div[data-testid="stVerticalBlockBorderWrapper"] div[data-testid="stVerticalBlock"]{gap:.35rem!important}
        div[data-testid="stHorizontalBlock"]{flex-direction:row!important;flex-wrap:nowrap!important;gap:6px!important}
        div[data-testid="stHorizontalBlock"]>div{flex:1 1 0%!important;min-width:0!important}
        button[kind="secondary"]{padding:2px 8px!important;min-height:32px!important;font-size:12px!important}
        </style>""",
        unsafe_allow_html=True,
    )
    t_feed, t_data = st.tabs(["📅 Mecze na dziś", "⚙️ Bazy CSV & Inna liga"])

    with t_feed:
        dzis_str = datetime.now().strftime("%Y-%m-%d")
        c1, c2 = st.columns([2, 1])
        tylko_33 = c1.checkbox("Główne ligi", value=True)
        force_t = c2.button("🔄 Odśwież (1 req)", use_container_width=True)
        df_today = pobierz_mecze_dnia(dzis_str, apifb_key, force=force_t)
        if df_today.empty:
            st.info("Kliknij **Odśwież (1 req)**, aby pobrać dzisiejsze mecze.")
        else:
            df_show = df_today[df_today["Tracked"] == 1] if tylko_33 else df_today
            if df_show.empty:
                df_show = df_today
            st.caption(f"Data: **{dzis_str}** • Mecze: **{len(df_show)}**")
            for idx, r in df_show.iterrows():
                lg, lid = r["League"], int(r["LeagueID"])
                if lg in FD_LEAGUES:
                    dfl = df_fd[df_fd["League"] == lg]
                elif not df_api.empty and lg in df_api["League"].values:
                    dfl = df_api[df_api["League"] == lg]
                else:
                    dfl = pd.DataFrame()
                tms_c = sorted(dfl["HomeTeam"].dropna().unique()) if not dfl.empty else []
                gh = map_tm(r["HomeTeam"], tms_c) if tms_c else r["HomeTeam"]
                ga = map_tm(r["AwayTeam"], tms_c) if tms_c else r["AwayTeam"]
                ref = str(r["Referee"]).strip() if pd.notna(r["Referee"]) else ""
                pg5 = t_stats(dfl, gh, 5) if not dfl.empty else {}
                pa5 = t_stats(dfl, ga, 5) if not dfl.empty else {}
                pr = r_stats(dfl, rdf, lg, ref, gh, ga) if (ref and not dfl.empty) else {}
                if pg5 and pa5:
                    s_yc = round(pg5["yc"] + pa5["yc"], 2)
                    pill_txt = (
                        f"🟨 Ost. 5: <b>{gh[:3].upper()} {pg5['yc']} — "
                        f"{pa5['yc']} {ga[:3].upper()}</b> (Σ {s_yc})"
                    )
                else:
                    pill_txt = "🟨 Ost. 5: brak w CSV"
                with st.container(border=True):
                    st.markdown(
                        f"<div style='font-size:11px;color:#9e9e9e;'>{r['Time']} • {lg}</div>"
                        f"<div style='font-size:15px;font-weight:700;white-space:nowrap;"
                        f"overflow:hidden;text-overflow:ellipsis;margin:2px 0;'>{gh} vs {ga}</div>"
                        f"<div style='background:#1e2126;border-radius:6px;padding:4px 8px;"
                        f"font-size:12px;color:#e0e0e0;margin:2px 0;'>{pill_txt}</div>",
                        unsafe_allow_html=True,
                    )
                    b1, b2 = st.columns(2)
                    if ref:
                        lbl = f"👨‍⚖️ {ref} ({pr['yc']} YC)" if pr else f"👨‍⚖️ {ref}"
                        if b1.button(lbl, key=f"ref_{idx}_{r['EventID']}", use_container_width=True):
                            st.session_state.sel_match = {
                                "liga": lg, "lid": lid, "dtm": f"{dzis_str} {r['Time']}",
                                "gosp": gh, "gosc": ga, "ref": ref, "back": "feed",
                            }
                            st.session_state.view = "ref"
                            st.rerun()
                    else:
                        b1.markdown(
                            "<div style='font-size:11px;color:#777;padding-top:6px;'>"
                            "👨‍⚖️ Brak sędziego</div>",
                            unsafe_allow_html=True,
                        )
                    if b2.button("📊 Statystyki & AI →", key=f"m_{idx}_{r['EventID']}", use_container_width=True):
                        st.session_state.sel_match = {
                            "liga": lg, "lid": lid, "dtm": f"{dzis_str} {r['Time']}",
                            "gosp": gh, "gosc": ga, "ref": ref,
                        }
                        st.session_state.view = "match"
                        st.rerun()

    with t_data:
        wyb_l = st.selectbox("Wybierz ligę", sorted(list(NAME_TO_ID.keys())))
        lid_m = NAME_TO_ID[wyb_l]
        if wyb_l in FD_LEAGUES:
            dfl_m = df_fd[df_fd["League"] == wyb_l].copy()
        elif not df_api.empty and wyb_l in df_api["League"].values:
            dfl_m = df_api[df_api["League"] == wyb_l].copy()
        else:
            dfl_m = pd.DataFrame()
        if wyb_l in FD_LEAGUES:
            c_u1, c_u2 = st.columns(2)
            if c_u1.button("⚡ Update sędziów (2026, 1 req)", use_container_width=True):
                n = sync_refs_fd(wyb_l, lid_m, dfl_m, apifb_key, (2026,))
                st.success(f"Zsynchronizowano {n} meczów!")
                st.rerun()
            if c_u2.button("📚 Archiwum sędziów (2022-26, 5 req)", use_container_width=True):
                n = sync_refs_fd(wyb_l, lid_m, dfl_m, apifb_key, (2022, 2023, 2024, 2025, 2026))
                st.success(f"Zapisano {n} meczów!")
                st.rerun()
        else:
            ile_req = st.slider("Ile ostatnich meczów pobrać (1 req = 1 mecz)", 5, 40, 20)
            if st.button(f"📥 Pobierz statystyki: {wyb_l}", type="primary", use_container_width=True):
                b, t = st.progress(0), st.empty()
                n = fetch_apifb_league_history(
                    wyb_l, lid_m, apifb_key, (2025, 2026), ile_req,
                    lambda p, s: (b.progress(p), t.caption(s)),
                )
                b.empty()
                t.empty()
                st.success(f"Uzupełniono {n} meczów!")
                st.rerun()
        st.divider()
        st.subheader("🔍 Otwórz dowolny mecz ręcznie")
        tms_m = sorted(dfl_m["HomeTeam"].dropna().unique()) if not dfl_m.empty else ["Brak drużyn"]
        cm1, cm2 = st.columns(2)
        gm_h = cm1.selectbox("Gospodarze", tms_m)
        gm_a = cm2.selectbox("Goście", tms_m, index=min(1, len(tms_m) - 1))
        if st.button("Otwórz ten mecz →", use_container_width=True):
            st.session_state.sel_match = {
                "liga": wyb_l, "lid": lid_m, "dtm": "Wybór ręczny",
                "gosp": gm_h, "gosc": gm_a, "ref": "",
            }
            st.session_state.view = "match"
            st.rerun()
    with tab_ai:
        cb1, cb2 = st.columns([2, 1])
        wyb_rynek = cb1.selectbox("Wybierz rynek / zdarzenie", RYNKI_KARTKI)
        typ_final = (
            st.text_input("Nazwa własnego rynku", "Over 4.5 YC")
            if wyb_rynek == "Inny / Własny rynek"
            else wyb_rynek
        )
        kurs = cb2.number_input("Kurs", 1.01, 50.0, 1.90, 0.05)
        if st.button("🚀 Policz EV i Werdykt AI", type="primary", use_container_width=True):
            key = st.secrets.get("GEMINI_API_KEY", "")
            if not key:
                st.error("Brak GEMINI_API_KEY w Secrets!")
            else:
                with st.spinner("Analiza twardych danych..."):
                    hl = "BRAK DANYCH"
                    if not h2h.empty:
                        hl = "\n".join([
                            f"{r['Date']} {r['HomeTeam']}-{r['AwayTeam']} "
                            f"YC:{r['HY']}+{r['AY']}={r['Total_YC']}"
                            for _, r in h2h.head(10).iterrows()
                        ])
                    gl = "BRAK"
                    if pg:
                        gl = "\n".join([
                            f"{r['Date']} {r['HomeTeam']}-{r['AwayTeam']} "
                            f"YC:{r['HY']}-{r['AY']} F:{r['HF']}-{r['AF']}"
                            for _, r in pg["tab"].head(5).iterrows()
                        ])
                    al = "BRAK"
                    if pa:
                        al = "\n".join([
                            f"{r['Date']} {r['HomeTeam']}-{r['AwayTeam']} "
                            f"YC:{r['HY']}-{r['AY']} F:{r['HF']}-{r['AF']}"
                            for _, r in pa["tab"].head(5).iterrows()
                        ])
                    ref_s = "BRAK DANYCH (M1=0)"
                    if pr_top:
                        ref_s = {
                            k: v for k, v in pr_top.items()
                            if not str(k).startswith("df_")
                        }
                    tab_s = dtab.to_string(index=False) if not dtab.empty else "BRAK"
                    pkt = (
                        f"MECZ: {gosp} vs {gosc} | {liga} | {dtm} | "
                        f"Sędzia: {aref or 'BRAK'} | ZDARZENIE: {typ_final} @ {kurs}\n"
                        f"S2 H2H ({len(h2h)}):\n{hl}\n"
                        f"S3 Ref CSV: {ref_s}\n"
                        f"S4 {gosp}: YC={pg.get('yc')}/{pg.get('ycm')} "
                        f"(O1.5={pg.get('o15')}%), F_pop={pg.get('fp')}, "
                        f"F_wym={pg.get('fw')}, FC_own={pg.get('fc_own')}\n{gl}\n"
                        f"S4 {gosc}: YC={pa.get('yc')}/{pa.get('ycm')} "
                        f"(O1.5={pa.get('o15')}%), F_pop={pa.get('fp')}, "
                        f"F_wym={pa.get('fw')}, FC_own={pa.get('fc_own')}\n{al}\n"
                        f"S6 TABELA:\n{tab_s}\nS1/S5/S7/S8/S9: BRAK DANYCH"
                    )
                    try:
                        st.markdown(run_ai(key, pkt))
                    except Exception as e:
                        st.error(f"Błąd API: {e}")

else:
    st.markdown(
        """<style>
        div[data-testid="stVerticalBlockBorderWrapper"]{padding:8px 10px!important;margin-bottom:-6px!important}
        div[data-testid="stVerticalBlockBorderWrapper"] div[data-testid="stVerticalBlock"]{gap:.35rem!important}
        div[data-testid="stHorizontalBlock"]{flex-direction:row!important;flex-wrap:nowrap!important;gap:6px!important}
        div[data-testid="stHorizontalBlock"]>div{flex:1 1 0%!important;min-width:0!important}
        button[kind="secondary"]{padding:2px 8px!important;min-height:32px!important;font-size:12px!important}
        </style>""",
        unsafe_allow_html=True,
    )
    t_feed, t_data = st.tabs(["📅 Mecze na dziś", "⚙️ Bazy CSV & Inna liga"])

    with t_feed:
        dzis_str = datetime.now().strftime("%Y-%m-%d")
        c1, c2 = st.columns([2, 1])
        tylko_33 = c1.checkbox("Główne ligi", value=True)
        force_t = c2.button("🔄 Odśwież (1 req)", use_container_width=True)
        df_today = pobierz_mecze_dnia(dzis_str, apifb_key, force=force_t)
        if df_today.empty:
            st.info("Kliknij **Odśwież (1 req)**, aby pobrać dzisiejsze mecze.")
        else:
            df_show = df_today[df_today["Tracked"] == 1] if tylko_33 else df_today
            if df_show.empty:
                df_show = df_today
            st.caption(f"Data: **{dzis_str}** • Mecze: **{len(df_show)}**")
            for idx, r in df_show.iterrows():
                lg, lid = r["League"], int(r["LeagueID"])
                if lg in FD_LEAGUES:
                    dfl = df_fd[df_fd["League"] == lg]
                elif not df_api.empty and lg in df_api["League"].values:
                    dfl = df_api[df_api["League"] == lg]
                else:
                    dfl = pd.DataFrame()
                tms_c = sorted(dfl["HomeTeam"].dropna().unique()) if not dfl.empty else []
                gh = map_tm(r["HomeTeam"], tms_c) if tms_c else r["HomeTeam"]
                ga = map_tm(r["AwayTeam"], tms_c) if tms_c else r["AwayTeam"]
                ref = str(r["Referee"]).strip() if pd.notna(r["Referee"]) else ""
                pg5 = t_stats(dfl, gh, 5) if not dfl.empty else {}
                pa5 = t_stats(dfl, ga, 5) if not dfl.empty else {}
                pr = r_stats(dfl, rdf, lg, ref, gh, ga) if (ref and not dfl.empty) else {}
                if pg5 and pa5:
                    s_yc = round(pg5["yc"] + pa5["yc"], 2)
                    pill_txt = (
                        f"🟨 Ost. 5: <b>{gh[:3].upper()} {pg5['yc']} — "
                        f"{pa5['yc']} {ga[:3].upper()}</b> (Σ {s_yc})"
                    )
                else:
                    pill_txt = "🟨 Ost. 5: brak w CSV"
                with st.container(border=True):
                    st.markdown(
                        f"<div style='font-size:11px;color:#9e9e9e;'>{r['Time']} • {lg}</div>"
                        f"<div style='font-size:15px;font-weight:700;white-space:nowrap;"
                        f"overflow:hidden;text-overflow:ellipsis;margin:2px 0;'>{gh} vs {ga}</div>"
                        f"<div style='background:#1e2126;border-radius:6px;padding:4px 8px;"
                        f"font-size:12px;color:#e0e0e0;margin:2px 0;'>{pill_txt}</div>",
                        unsafe_allow_html=True,
                    )
                    b1, b2 = st.columns(2)
                    if ref:
                        lbl = f"👨‍⚖️ {ref} ({pr['yc']} YC)" if pr else f"👨‍⚖️ {ref}"
                        if b1.button(lbl, key=f"ref_{idx}_{r['EventID']}", use_container_width=True):
                            st.session_state.sel_match = {
                                "liga": lg, "lid": lid, "dtm": f"{dzis_str} {r['Time']}",
                                "gosp": gh, "gosc": ga, "ref": ref, "back": "feed",
                            }
                            st.session_state.view = "ref"
                            st.rerun()
                    else:
                        b1.markdown(
                            "<div style='font-size:11px;color:#777;padding-top:6px;'>"
                            "👨‍⚖️ Brak sędziego</div>",
                            unsafe_allow_html=True,
                        )
                    if b2.button("📊 Statystyki & AI →", key=f"m_{idx}_{r['EventID']}", use_container_width=True):
                        st.session_state.sel_match = {
                            "liga": lg, "lid": lid, "dtm": f"{dzis_str} {r['Time']}",
                            "gosp": gh, "gosc": ga, "ref": ref,
                        }
                        st.session_state.view = "match"
                        st.rerun()

    with t_data:
        wyb_l = st.selectbox("Wybierz ligę", sorted(list(NAME_TO_ID.keys())))
        lid_m = NAME_TO_ID[wyb_l]
        if wyb_l in FD_LEAGUES:
            dfl_m = df_fd[df_fd["League"] == wyb_l].copy()
        elif not df_api.empty and wyb_l in df_api["League"].values:
            dfl_m = df_api[df_api["League"] == wyb_l].copy()
        else:
            dfl_m = pd.DataFrame()
        if wyb_l in FD_LEAGUES:
            c_u1, c_u2 = st.columns(2)
            if c_u1.button("⚡ Update sędziów (2026, 1 req)", use_container_width=True):
                n = sync_refs_fd(wyb_l, lid_m, dfl_m, apifb_key, (2026,))
                st.success(f"Zsynchronizowano {n} meczów!")
                st.rerun()
            if c_u2.button("📚 Archiwum sędziów (2022-26, 5 req)", use_container_width=True):
                n = sync_refs_fd(wyb_l, lid_m, dfl_m, apifb_key, (2022, 2023, 2024, 2025, 2026))
                st.success(f"Zapisano {n} meczów!")
                st.rerun()
        else:
            ile_req = st.slider("Ile ostatnich meczów pobrać (1 req = 1 mecz)", 5, 40, 20)
            if st.button(f"📥 Pobierz statystyki: {wyb_l}", type="primary", use_container_width=True):
                b, t = st.progress(0), st.empty()
                n = fetch_apifb_league_history(
                    wyb_l, lid_m, apifb_key, (2025, 2026), ile_req,
                    lambda p, s: (b.progress(p), t.caption(s)),
                )
                b.empty()
                t.empty()
                st.success(f"Uzupełniono {n} meczów!")
                st.rerun()
        st.divider()
        st.subheader("🔍 Otwórz dowolny mecz ręcznie")
        tms_m = sorted(dfl_m["HomeTeam"].dropna().unique()) if not dfl_m.empty else ["Brak drużyn"]
        cm1, cm2 = st.columns(2)
        gm_h = cm1.selectbox("Gospodarze", tms_m)
        gm_a = cm2.selectbox("Goście", tms_m, index=min(1, len(tms_m) - 1))
        if st.button("Otwórz ten mecz →", use_container_width=True):
            st.session_state.sel_match = {
                "liga": wyb_l, "lid": lid_m, "dtm": "Wybór ręczny",
                "gosp": gm_h, "gosc": gm_a, "ref": "",
            }
            st.session_state.view = "match"
            st.rerun()
