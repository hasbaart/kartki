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
ESPN_MAP = {
    "Niemcy - Bundesliga": "ger.1", "Niemcy - 2. Bundesliga": "ger.2",
    "Hiszpania - LaLiga": "esp.1", "Włochy - Serie A": "ita.1",
    "Anglia - Premier League": "eng.1", "Anglia - Championship": "eng.2",
    "Włochy - Serie B": "ita.2", "Holandia - Eredivisie": "ned.1",
    "Belgia - First Division A": "bel.1", "Grecja - Super League 1": "gre.1",
    "Francja - Ligue 1": "fra.1", "Turcja - Süper Lig": "tur.1",
    "Portugalia - Liga Portugal": "por.1",
}
CSV_FILE = "baza_pelna_5lat.csv"
REF_FILE = "baza_sedziowie.csv"

def map_team(api_name, teams):
    if not teams: return ""
    if api_name in teams: return api_name
    c = api_name.replace("FC ", "").replace("1. ", "").replace("CF ", "").replace("SC ", "").replace("SV ", "").replace("AC ", "").strip()
    m = difflib.get_close_matches(c, teams, n=1, cutoff=0.45)
    if m: return m[0]
    words = [w.lower() for w in c.split() if len(w) > 3]
    for t in teams:
        if any(w in t.lower() for w in words): return t
    return teams[0]

def fetch_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    return json.loads(urllib.request.urlopen(req, timeout=8).read().decode("utf-8"))

@st.cache_data(ttl=900)
def get_fixtures(code):
    d1, d2 = datetime.now().strftime("%Y%m%d"), (datetime.now() + timedelta(days=7)).strftime("%Y%m%d")
    try:
        data = fetch_json(f"https://site.api.espn.com/apis/site/v2/sports/soccer/{code}/scoreboard?dates={d1}-{d2}")
        res = []
        for ev in data.get("events", []):
            comp = ev.get("competitions", [{}])[0]
            if comp.get("status", {}).get("type", {}).get("state", "pre") == "post": continue
            teams = comp.get("competitors", [])
            h_n = next((t.get("team", {}).get("displayName", "") for t in teams if t.get("homeAway") == "home"), "")
            a_n = next((t.get("team", {}).get("displayName", "") for t in teams if t.get("homeAway") == "away"), "")
            dt = ev.get("date", "").replace("T", " ")[:16]
            if h_n and a_n: res.append({"id": ev.get("id", ""), "lbl": f"[{dt} UTC] {h_n} vs {a_n}", "h": h_n, "a": a_n, "dt": dt})
        return res
    except Exception:
        return []

@st.cache_data(ttl=1800)
def get_standings(code):
    try:
        data = fetch_json(f"https://site.api.espn.com/apis/v2/sports/soccer/{code}/standings")
        rows = []
        for ch in data.get("children", []):
            for idx, entry in enumerate(ch.get("standings", {}).get("entries", []), 1):
                st_m = {s.get("name"): s.get("displayValue", "") for s in entry.get("stats", [])}
                rows.append({"Poz": int(st_m.get("rank", idx)), "Drużyna": entry.get("team", {}).get("displayName", ""), "M": st_m.get("gamesPlayed", "-"), "Pkt": st_m.get("points", "-"), "Bramki": f"{st_m.get('pointsFor','0')}:{st_m.get('pointsAgainst','0')}"})
        return pd.DataFrame(rows).sort_values("Poz") if rows else pd.DataFrame()
    except Exception:
        return pd.DataFrame()

@st.cache_data(ttl=900)
def get_match_details(code, event_id):
    if not event_id: return "", []
    try:
        data = fetch_json(f"https://site.api.espn.com/apis/site/v2/sports/soccer/{code}/summary?event={event_id}")
        offs = data.get("gameInfo", {}).get("officials", [])
        ref = offs[0].get("fullName", "") if offs else ""
        inj = [f"{g.get('team',{}).get('displayName','')}: {i.get('athlete',{}).get('displayName','')} ({i.get('status','')})" for g in data.get("injuries", []) for i in g.get("injuries", []) if i.get("athlete", {}).get("displayName")]
        return ref, inj
    except Exception:
        return "", []

def update_refs_espn(liga_name, ecode, days_back=14, cb=None):
    existing = pd.read_csv(REF_FILE) if os.path.exists(REF_FILE) else pd.DataFrame()
    known_ids = set(existing["EventID"].astype(str)) if not existing.empty and "EventID" in existing.columns else set()
    d2 = datetime.now().strftime("%Y%m%d")
    d1 = (datetime.now() - timedelta(days=days_back)).strftime("%Y%m%d")
    try:
        data = fetch_json(f"https://site.api.espn.com/apis/site/v2/sports/soccer/{ecode}/scoreboard?dates={d1}-{d2}&limit=1000")
    except Exception:
        return 0
    events = [e for e in data.get("events", []) if e.get("competitions", [{}])[0].get("status", {}).get("type", {}).get("state") == "post" and str(e.get("id")) not in known_ids]
    new_rows = []
    for idx, ev in enumerate(events):
        if cb: cb((idx + 1) / max(1, len(events)), f"Mecz {idx+1}/{len(events)}")
        eid = str(ev.get("id", ""))
        try:
            s = fetch_json(f"https://site.api.espn.com/apis/site/v2/sports/soccer/{ecode}/summary?event={eid}")
            offs = s.get("gameInfo", {}).get("officials", [])
            ref = offs[0].get("fullName", "") if offs else ""
            if not ref: continue
            teams = s.get("boxscore", {}).get("teams", [])
            if len(teams) < 2: continue
            def get_st(t_obj, name):
                for x in t_obj.get("statistics", []):
                    if x.get("name") == name: return float(x.get("displayValue", 0))
                return 0.0
            h_obj = next((t for t in teams if t.get("homeAway") == "home"), teams[0])
            a_obj = next((t for t in teams if t.get("homeAway") == "away"), teams[1])
            hy, ay = get_st(h_obj, "yellowCards"), get_st(a_obj, "yellowCards")
            hr, ar = get_st(h_obj, "redCards"), get_st(a_obj, "redCards")
            hf, af = get_st(h_obj, "foulsCommitted"), get_st(a_obj, "foulsCommitted")
            new_rows.append({"EventID": eid, "League": liga_name, "Date": ev.get("date", "")[:10], "HomeTeam": h_obj.get("team", {}).get("displayName", ""), "AwayTeam": a_obj.get("team", {}).get("displayName", ""), "Referee": ref, "HF": hf, "AF": af, "HY": hy, "AY": ay, "HR": hr, "AR": ar, "Total_YC": hy + ay, "Total_RC": hr + ar, "Total_Fouls": hf + af})
        except Exception:
            continue
    if new_rows:
        out = pd.concat([pd.DataFrame(new_rows), existing], ignore_index=True).drop_duplicates(subset=["EventID"])
        out.to_csv(REF_FILE, index=False, encoding="utf-8-sig")
    return len(new_rows)

def build_csv(cb=None):
    frames, tot, step = [], len(LEAGUES) * len(SEASONS), 0
    cols = ["Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG", "Referee", "HF", "AF", "HY", "AY", "HR", "AR"]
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

def ref_stats(dfl, ref_df, liga, ref, gosp, gosc):
    if not ref or ref == "Brak w CSV": return {}
    nazw = ref.split()[-1]
    src = ref_df[ref_df["League"] == liga] if (not ref_df.empty and liga in ref_df["League"].values) else dfl
    sub = src[src["Referee"].str.contains(nazw, case=False, na=False)].dropna(subset=["Total_YC"])
    if sub.empty: return {}
    yc, f = sub["Total_YC"].mean(), sub["Total_Fouls"].mean()
    s3a = sub[sub["HomeTeam"].str.contains(gosp[:5], case=False, na=False) | sub["AwayTeam"].str.contains(gosp[:5], case=False, na=False)]
    s3b = sub[sub["HomeTeam"].str.contains(gosc[:5], case=False, na=False) | sub["AwayTeam"].str.contains(gosc[:5], case=False, na=False)]
    return {"m": len(sub), "yc": round(yc, 2), "yh": round(sub["HY"].mean(), 2), "ya": round(sub["AY"].mean(), 2), "f": round(f, 1) if pd.notna(f) else 0.0, "fc": round(f / yc, 2) if (pd.notna(f) and yc > 0) else 0.0, "o35": round((sub["Total_YC"] > 3.5).mean() * 100, 1), "o45": round((sub["Total_YC"] > 4.5).mean() * 100, 1), "last5": sub["Total_YC"].head(5).astype(int).tolist(), "s3a": f"{s3a['Total_YC'].mean():.2f} ({len(s3a)}m)" if len(s3a) else "Brak", "s3b": f"{s3b['Total_YC'].mean():.2f} ({len(s3b)}m)" if len(s3b) else "Brak"}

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
    sys_p = "Jesteś Senior Data Scientistem i Analitykiem Value Bettingu. BEZWZGLĘDNY ZAKAZ HALUCYNACJI: korzystaj WYŁĄCZNIE z twardych liczb przekazanych w danych wejściowych; jeśli sekcja ma BRAK DANYCH, nie zgaduj z pamięci, przypisz wagę 0. Wykonaj: 1) PROMPT A (Data Gathering S1-S9 + tabela jakości danych). 2) PROMPT B (Analiza i Werdykt): 4 Prawa (Hitchens, Ockham, Loss Aversion: fractional Kelly 25% max 3% bankrolla, Bandwagon / Owczy Pęd). Wagi bazowe: M1 Sędzia 30%, M2 Taktyka & F/C 20%, M3 Tabela & Cleaning 20%, M4 H2H 15%, M5 Smart Money 15% (BRAK DANYCH = 0, przeskaluj resztę do 100%). BET tylko gdy EV > +5%, pewność WYSOKA/ŚREDNIA w min. 3/5 modułach, M5 != ALARM, max 2 BRAK DANYCH (inaczej NO BET). Zakończ KARTĄ WERDYKTU (MECZ, TYP, KURS, SZANSA %, IMPLIED %, EV %, STAWKA Kelly 25%, PRZYKŁAD 1000 PLN, REKOMENDACJA, PEWNOŚĆ, ARGUMENTY ZA, RYZYKA, PUŁAPKA OWCZEGO PĘDU)."
    last_err = ""
    for model in ["gemini-2.5-flash", "gemini-2.0-flash", "gemini-2.5-flash-lite", "gemini-2.0-flash-lite"]:
        try:
            req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}", data=json.dumps({"systemInstruction": {"parts": [{"text": sys_p}]}, "contents": [{"parts": [{"text": txt}]}], "generationConfig": {"temperature": 0.1, "maxOutputTokens": 4096}}).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
            res = json.loads(urllib.request.urlopen(req, timeout=45).read().decode("utf-8"))
            return f"*Model: `{model}`*\n\n" + res["candidates"][0]["content"]["parts"][0]["text"]
        except Exception as e:
            last_err = f"{model}: {e}"
    raise RuntimeError(f"Błąd modeli ({last_err})")

st.title("🟨 Tactical Cards & Fouls Hub")
df = pd.read_csv(CSV_FILE) if os.path.exists(CSV_FILE) else pd.DataFrame()
ref_df = pd.read_csv(REF_FILE) if os.path.exists(REF_FILE) else pd.DataFrame()

if df.empty:
    if st.button("🔄 Pobierz bazę meczów CSV (5 lat)", type="primary"):
        b, t = st.progress(0), st.empty()
        build_csv(lambda p, s: (b.progress(p), t.caption(s)))
        b.empty(); t.empty(); st.rerun()
    st.stop()
df["Referee"] = df.get("Referee", pd.Series("Brak w CSV", index=df.index)).fillna("Brak w CSV")

liga = st.selectbox("Liga", sorted(df["League"].dropna().unique()))
dfl = df[df["League"] == liga].copy()
teams = sorted(dfl["HomeTeam"].dropna().unique())
refs_liga = sorted(ref_df[ref_df["League"] == liga]["Referee"].dropna().unique()) if (not ref_df.empty and liga in ref_df["League"].values) else sorted(dfl["Referee"].dropna().unique())
ig, ia, dt_m, api_ref, api_inj, df_tab = 0, min(1, len(teams) - 1), "Brak z API", "", [], pd.DataFrame()

if liga in ESPN_MAP:
    ecode = ESPN_MAP[liga]
    df_tab = get_standings(ecode)
    fx = get_fixtures(ecode)
    if fx:
        w = st.selectbox("📅 Dzisiejsze / nadchodzące mecze (7 dni)", [x["lbl"] for x in fx])
        obj = next(x for x in fx if x["lbl"] == w)
        dt_m = obj["dt"]
        api_ref, api_inj = get_match_details(ecode, obj["id"])
        dh, da = map_team(obj["h"], teams), map_team(obj["a"], teams)
        if dh in teams: ig = teams.index(dh)
        if da in teams: ia = teams.index(da)

c1, c2, c3 = st.columns(3)
gosp = c1.selectbox("Gospodarze", teams, index=ig)
gosc = c2.selectbox("Goście", teams, index=ia)
sedzia = c3.selectbox("Sędzia (z bazy CSV)", refs_liga)
aktywny_ref = api_ref if api_ref else ("" if sedzia == "Brak w CSV" else sedzia)
pr = ref_stats(dfl, ref_df, liga, aktywny_ref, gosp, gosc)
pg, pa = team_stats(dfl, gosp), team_stats(dfl, gosc)
h2h = dfl[((dfl["HomeTeam"] == gosp) & (dfl["AwayTeam"] == gosc)) | ((dfl["HomeTeam"] == gosc) & (dfl["AwayTeam"] == gosp))].copy()

t_ai, t_tab, t_ref, t_tm, t_h2h, t_csv = st.tabs(["🧠 Analiza AI", "🏆 Tabela (S6)", "👨‍⚖️ Sędzia (S3)", "👟 Drużyny (S4)", "⚔️ H2H (S2)", "📥 Bazy CSV"])

with t_ai:
    a1, a2, a3 = st.columns(3)
    typ = a1.text_input("Badany typ", "Over 4.5 YC")
    kurs = a2.number_input("Kurs", 1.01, 50.0, 1.95, 0.05)
    s_man = a3.text_input("Sędzia", aktywny_ref)
    if st.button("🚀 Uruchom Prompt A + B (suche dane CSV + API)", type="primary", use_container_width=True):
        key = st.secrets.get("GEMINI_API_KEY", "")
        if not key: st.error("Brak GEMINI_API_KEY w Secrets!")
        else:
            with st.spinner("Analiza twardych danych..."):
                pr_f = ref_stats(dfl, ref_df, liga, s_man, gosp, gosc) if s_man else {}
                hl = "\n".join([f"{r['Date']} {r['HomeTeam']}-{r['AwayTeam']} YC:{r['HY']}+{r['AY']}={r['Total_YC']} F:{r['HF']}+{r['AF']}" for _, r in h2h.head(10).iterrows()]) or "BRAK DANYCH"
                gl = "\n".join([f"{r['Date']} {r['HomeTeam']}-{r['AwayTeam']} YC:{r['HY']}-{r['AY']} F:{r['HF']}-{r['AF']}" for _, r in pg["tab"].head(5).iterrows()]) if pg else "BRAK"
                al = "\n".join([f"{r['Date']} {r['HomeTeam']}-{r['AwayTeam']} YC:{r['HY']}-{r['AY']} F:{r['HF']}-{r['AF']}" for _, r in pa["tab"].head(5).iterrows()]) if pa else "BRAK"
                pkt = f"MECZ: {gosp} vs {gosc} | {liga} | {dt_m} | Sędzia: {s_man or 'BRAK DANYCH'} | Typ: {typ} @ {kurs}\nS2 H2H ({len(h2h)}):\n{hl}\nS3 TWARDE DANE SĘDZIEGO Z CSV: {pr_f or 'BRAK DANYCH W CSV (WAGA M1 = 0)'}\nS4 {gosp}: YC={pg.get('yc')}/{pg.get('ycm')}, F={pg.get('fp')}/{pg.get('fw')}, FC={pg.get('fc')}\n{gl}\nS4 {gosc}: YC={pa.get('yc')}/{pa.get('ycm')}, F={pa.get('fp')}/{pa.get('fw')}, FC={pa.get('fc')}\n{al}\nS6 TABELA:\n{df_tab.to_string(index=False) if not df_tab.empty else 'BRAK DANYCH'}\nS7 ABSENCJE: {', '.join(api_inj) if api_inj else 'BRAK DANYCH'}\nS1/S5/S8/S9: BRAK DANYCH"
                try: st.markdown(run_ai(key, pkt))
                except Exception as e: st.error(f"Błąd API: {e}")

with t_tab:
    if df_tab.empty: st.warning("Brak tabeli z API.")
    else: st.dataframe(df_tab, use_container_width=True, hide_index=True)

with t_ref:
    if not pr: st.warning("Brak danych tego sędziego w CSV. Zaktualizuj bazę sędziów w zakładce **📥 Bazy CSV**.")
    else:
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Śr. YC", pr["yc"], f"Mecze: {pr['m']}"); m2.metric("Śr. Fauli", pr["f"], f"F/C: {pr['fc']}")
        m3.metric("Over 3.5 / 4.5", f"{pr['o35']}% / {pr['o45']}%"); m4.metric("S3A / S3B", f"{pr['s3a']} | {pr['s3b']}")
        st.caption(f"Gosp: {pr['yh']} YC | Goście: {pr['ya']} YC | Ost. 5: {pr['last5']}")

with t_tm:
    ch, ca = st.columns(2)
    with ch:
        st.subheader(f"🏠 {gosp}")
        if pg: st.metric("YC własne / mecz | F/C", f"{pg['yc']} / {pg['ycm']} | {pg['fc']}"); st.dataframe(pg["tab"], use_container_width=True, hide_index=True)
    with ca:
        st.subheader(f"✈️ {gosc}")
        if pa: st.metric("YC własne / mecz | F/C", f"{pa['yc']} / {pa['ycm']} | {pa['fc']}"); st.dataframe(pa["tab"], use_container_width=True, hide_index=True)

with t_h2h:
    if h2h.empty: st.warning("Brak H2H w bazie 5 lat.")
    else: st.dataframe(h2h[["Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG", "HF", "AF", "HY", "AY", "Total_YC"]], use_container_width=True, hide_index=True)

with t_csv:
    st.subheader("Aktualizacja baz CSV")
    if liga in ESPN_MAP:
        c_u1, c_u2 = st.columns(2)
        if c_u1.button(f"⚡ Update sędziów: {liga} (ost. 14 dni)", use_container_width=True):
            b, t = st.progress(0), st.empty()
            ile = update_refs_espn(liga, ESPN_MAP[liga], 14, lambda p, s: (b.progress(p), t.caption(s)))
            b.empty(); t.empty(); st.success(f"Dopisano {ile} nowych meczów!"); st.rerun()
        if c_u2.button(f"📚 Archiwum sędziów: {liga} (ost. 730 dni)", use_container_width=True):
            b, t = st.progress(0), st.empty()
            ile = update_refs_espn(liga, ESPN_MAP[liga], 730, lambda p, s: (b.progress(p), t.caption(s)))
            b.empty(); t.empty(); st.success(f"Zapisano {ile} meczów do archiwum!"); st.rerun()
    if os.path.exists(REF_FILE):
        with open(REF_FILE, "rb") as f: st.download_button("📥 Pobierz baza_sedziowie.csv (wrzuć na GitHub)", f, REF_FILE, "text/csv")
    if st.button("🔄 Przebuduj bazę meczów (5 lat Football-Data)"):
        b, t = st.progress(0), st.empty()
        build_csv(lambda p, s: (b.progress(p), t.caption(s)))
        b.empty(); t.empty(); st.rerun()
