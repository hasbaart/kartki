import difflib
import json
import os
import urllib.request
from datetime import datetime
import numpy as np
import pandas as pd
import streamlit as st

st.set_page_config(
    page_title="Polowanie na kartki",
    page_icon="🟨",
    layout="wide",
)
SEASONS = ["2223", "2324", "2425", "2526", "2627"]
FD_LEAGUES = {
    "Niemcy - Bundesliga": "D1",
    "Niemcy - 2. Bundesliga": "D2",
    "Hiszpania - LaLiga": "SP1",
    "Włochy - Serie A": "I1",
    "Anglia - Premier League": "E0",
    "Anglia - Championship": "E1",
    "Włochy - Serie B": "I2",
    "Holandia - Eredivisie": "N1",
    "Belgia - First Division A": "B1",
    "Francja - Ligue 1": "F1",
    "Turcja - Süper Lig": "T1",
    "Portugalia - Liga Portugal": "P1",
}
ID_TO_NAME = {
    106: "Polska - Ekstraklasa",
    107: "Polska - 1. Liga",
    2: "UEFA - Liga Mistrzów",
    3: "UEFA - Liga Europy",
    848: "UEFA - Liga Konferencji",
    78: "Niemcy - Bundesliga",
    79: "Niemcy - 2. Bundesliga",
    80: "Niemcy - 3. Liga",
    140: "Hiszpania - LaLiga",
    141: "Hiszpania - LaLiga 2",
    135: "Włochy - Serie A",
    136: "Włochy - Serie B",
    39: "Anglia - Premier League",
    40: "Anglia - Championship",
    41: "Anglia - League One",
    61: "Francja - Ligue 1",
    88: "Holandia - Eredivisie",
    144: "Belgia - First Division A",
    94: "Portugalia - Liga Portugal",
    203: "Turcja - Süper Lig",
    218: "Austria - Bundesliga",
    207: "Szwajcaria - Super League",
    345: "Czechy - Chance Liga",
    179: "Szkocja - Premiership",
    119: "Dania - Superliga",
    113: "Szwecja - Allsvenskan",
    103: "Norwegia - Eliteserien",
    71: "Brazylia - Serie A",
    128: "Argentyna - Liga Profesional",
    253: "USA - MLS",
}
NAME_TO_ID = {v: k for k, v in ID_TO_NAME.items()}
CSV_F = "baza_pelna_5lat.csv"
REF_F = "baza_sedziowie.csv"
API_CACHE_F = "baza_apifb_stats.csv"
TODAY_F = "mecze_dzis.csv"

RYNKI_KARTKI = [
    "Cały mecz: Over 3.5 YC",
    "Cały mecz: Over 4.5 YC",
    "Cały mecz: Over 5.5 YC",
    "Cały mecz: Over 6.5 YC",
    "Cały mecz: Over 2.5 YC",
    "Cały mecz: Under 3.5 YC",
    "Cały mecz: Under 4.5 YC",
    "Obie drużyny: Over 0.5 YC (BTTS Kartki)",
    "Obie drużyny: Over 1.5 YC (po min. 2 kartki)",
    "Gospodarze: Over 1.5 YC",
    "Gospodarze: Over 2.5 YC",
    "Goście: Over 1.5 YC",
    "Goście: Over 2.5 YC",
    "Czerwona kartka w meczu: TAK",
    "Inny / Własny rynek",
]

def safe_read(p):
    try:
        return pd.read_csv(p) if os.path.exists(p) else pd.DataFrame()
    except Exception:
        return pd.DataFrame()


def map_tm(api_n, tms):
    if not tms:
        return api_n
    if api_n in tms:
        return api_n
    c = api_n
    for pref in ["FC ", "1. ", "CF ", "SC ", "SV ", "AC "]:
        c = c.replace(pref, "")
    c = c.strip()
    m = difflib.get_close_matches(c, tms, n=1, cutoff=0.45)
    if m:
        return m[0]
    ws = [w.lower() for w in c.split() if len(w) > 3]
    for t in tms:
        if any(w in t.lower() for w in ws):
            return t
    return tms[0]


def fjson(u, key=""):
    h = {"User-Agent": "Mozilla/5.0"}
    if key:
        h["x-apisports-key"] = key.strip()
    req = urllib.request.Request(u, headers=h)
    raw = urllib.request.urlopen(req, timeout=25).read().decode("utf-8")
    return json.loads(raw)


def pobierz_mecze_dnia(date_str, key, force=False):
    if not force:
        df_t = safe_read(TODAY_F)
        if not df_t.empty and str(df_t["QueryDate"].iloc[0]) == date_str:
            return df_t
    if not key:
        st.error("Brak klucza API_FOOTBALL_KEY w Streamlit Secrets!")
        return pd.DataFrame()
    try:
        u = f"https://v3.football.api-sports.io/fixtures?date={date_str}"
        data = fjson(u, key)
        if data.get("errors"):
            st.error(f"Błąd z API-Football: {data['errors']}")
            return pd.DataFrame()
        rows = []
        for it in data.get("response", []):
            fx = it.get("fixture", {})
            lg = it.get("league", {})
            lid = int(lg.get("id", 0))
            def_name = f"{lg.get('country', '')}: {lg.get('name', '')}"
            lname = ID_TO_NAME.get(lid, def_name)
            tms = it.get("teams", {})
            hn = tms.get("home", {}).get("name", "")
            an = tms.get("away", {}).get("name", "")
            dt = fx.get("date", "").replace("T", " ")[11:16]
            ref = (fx.get("referee") or "").split(",")[0].strip()
            if hn and an:
                rows.append({
                    "QueryDate": date_str,
                    "EventID": str(fx.get("id", "")),
                    "LeagueID": lid,
                    "League": lname,
                    "Tracked": 1 if lid in ID_TO_NAME else 0,
                    "Time": dt,
                    "HomeTeam": hn,
                    "AwayTeam": an,
                    "Referee": ref,
                })
        if not rows:
            return pd.DataFrame()
        df_out = pd.DataFrame(rows).sort_values(
            ["Tracked", "Time"], ascending=[False, True]
        )
        df_out.to_csv(TODAY_F, index=False, encoding="utf-8-sig")
        return df_out
    except Exception as e:
        st.error(f"Błąd połączenia z API-Football: {e}")
        return pd.DataFrame()


@st.cache_data(ttl=1800)
def get_tab_apifb(lid, key):
    if not key or not lid:
        return pd.DataFrame()
    for sz in [2026, 2025]:
        try:
            u = f"https://v3.football.api-sports.io/standings?league={lid}&season={sz}"
            resp = fjson(u, key).get("response", [])
            if not resp:
                continue
            rows = []
            for grp in resp[0].get("league", {}).get("standings", []):
                for e in grp:
                    g = e.get("all", {}).get("goals", {})
                    rows.append({
                        "Poz": e.get("rank", 0),
                        "Drużyna": e.get("team", {}).get("name", ""),
                        "M": e.get("all", {}).get("played", 0),
                        "Pkt": e.get("points", 0),
                        "Gole": f"{g.get('for', 0)}:{g.get('against', 0)}",
                    })
            if rows:
                return pd.DataFrame(rows)
        except Exception:
            continue
    return pd.DataFrame()


def fetch_apifb_league_history(lname, lid, key, seasons=(2025, 2026), max_req=20, cb=None):
    if not key or not lid:
        return 0
    ex = safe_read(API_CACHE_F)
    done = set()
    if not ex.empty and "HasStats" in ex.columns:
        done = set(ex[ex["HasStats"] == 1]["EventID"].astype(str))
    all_fx = []
    for sz in seasons:
        try:
            u = f"https://v3.football.api-sports.io/fixtures?league={lid}&season={sz}&status=FT"
            for it in fjson(u, key).get("response", []):
                fx = it.get("fixture", {})
                ref = (fx.get("referee") or "").split(",")[0].strip()
                all_fx.append({
                    "EventID": str(fx.get("id", "")),
                    "League": lname,
                    "Date": fx.get("date", "")[:10],
                    "HomeTeam": it.get("teams", {}).get("home", {}).get("name", ""),
                    "AwayTeam": it.get("teams", {}).get("away", {}).get("name", ""),
                    "FTHG": it.get("goals", {}).get("home", 0),
                    "FTAG": it.get("goals", {}).get("away", 0),
                    "Referee": ref or "Brak",
                    "HF": np.nan, "AF": np.nan,
                    "HY": np.nan, "AY": np.nan,
                    "HR": np.nan, "AR": np.nan,
                    "Total_YC": np.nan, "Total_RC": np.nan,
                    "Total_Fouls": np.nan, "HasStats": 0,
                })
        except Exception:
            continue
    if not all_fx:
        return 0
    df_new = pd.DataFrame(all_fx).sort_values("Date", ascending=False)
    if not ex.empty:
        df_new = pd.concat([df_new, ex[ex["League"] == lname]], ignore_index=True)
        df_new = df_new.drop_duplicates(subset=["EventID"], keep="last")
    mask = (df_new["HasStats"] == 0) & (~df_new["EventID"].astype(str).isin(done))
    need = df_new[mask].head(max_req)
    for i, (idx, row) in enumerate(need.iterrows()):
        if cb:
            cb((i + 1) / max(1, len(need)), f"Statystyki {i + 1}/{len(need)}")
        try:
            u = f"https://v3.football.api-sports.io/fixtures/statistics?fixture={row['EventID']}"
            st_d = fjson(u, key).get("response", [])
            if len(st_d) >= 2:
                def gst(o, tp):
                    for x in o.get("statistics", []):
                        if x.get("type") == tp:
                            return float(x["value"] or 0)
                    return 0.0
                hy, ay = gst(st_d[0], "Yellow Cards"), gst(st_d[1], "Yellow Cards")
                hr, ar = gst(st_d[0], "Red Cards"), gst(st_d[1], "Red Cards")
                hf, af = gst(st_d[0], "Fouls"), gst(st_d[1], "Fouls")
                cols_s = [
                    "HF", "AF", "HY", "AY", "HR", "AR",
                    "Total_YC", "Total_RC", "Total_Fouls", "HasStats",
                ]
                vals_s = [hf, af, hy, ay, hr, ar, hy + ay, hr + ar, hf + af, 1]
                df_new.loc[idx, cols_s] = vals_s
        except Exception:
            continue
    rest = ex[ex["League"] != lname] if not ex.empty else pd.DataFrame()
    out = pd.concat([df_new, rest], ignore_index=True).drop_duplicates(subset=["EventID"])
    out.to_csv(API_CACHE_F, index=False, encoding="utf-8-sig")
    return len(need)
def sync_refs_fd(lname, lid, dfl, key, seasons=(2022, 2023, 2024, 2025, 2026)):
    if not key:
        return 0
    ex = safe_read(REF_F)
    tms_csv = sorted(dfl["HomeTeam"].dropna().unique())
    dfl_c = dfl.copy()
    dfl_c["DT"] = pd.to_datetime(
        dfl_c["Date"], dayfirst=True, errors="coerce"
    ).dt.strftime("%Y-%m-%d")
    rows = []
    for sz in seasons:
        try:
            u = f"https://v3.football.api-sports.io/fixtures?league={lid}&season={sz}&status=FT"
            for it in fjson(u, key).get("response", []):
                fx = it.get("fixture", {})
                ref = (fx.get("referee") or "").split(",")[0].strip()
                if not ref:
                    continue
                dt_iso = fx.get("date", "")[:10]
                hn = map_tm(it.get("teams", {}).get("home", {}).get("name", ""), tms_csv)
                an = map_tm(it.get("teams", {}).get("away", {}).get("name", ""), tms_csv)
                m_csv = dfl_c[
                    (dfl_c["DT"] == dt_iso)
                    & (dfl_c["HomeTeam"] == hn)
                    & (dfl_c["AwayTeam"] == an)
                ]
                if m_csv.empty:
                    continue
                r0 = m_csv.iloc[0]
                rows.append({
                    "EventID": str(fx.get("id", "")),
                    "League": lname,
                    "Date": dt_iso,
                    "HomeTeam": hn,
                    "AwayTeam": an,
                    "Referee": ref,
                    "HF": r0["HF"], "AF": r0["AF"],
                    "HY": r0["HY"], "AY": r0["AY"],
                    "HR": r0["HR"], "AR": r0["AR"],
                    "Total_YC": r0["Total_YC"],
                    "Total_RC": r0["Total_RC"],
                    "Total_Fouls": r0["Total_Fouls"],
                })
        except Exception:
            continue
    if rows:
        out = pd.concat([pd.DataFrame(rows), ex], ignore_index=True)
        out.drop_duplicates(subset=["EventID"]).to_csv(
            REF_F, index=False, encoding="utf-8-sig"
        )
    return len(rows)


def build_fd_csv(cb=None):
    fr, tot, stp = [], len(FD_LEAGUES) * len(SEASONS), 0
    cols = [
        "Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG",
        "Referee", "HF", "AF", "HY", "AY", "HR", "AR",
    ]
    for ln, c in FD_LEAGUES.items():
        for s in SEASONS:
            stp += 1
            if cb:
                cb(stp / tot, f"{ln} ({s})")
            try:
                u = f"https://www.football-data.co.uk/mmz4281/{s}/{c}.csv"
                d = pd.read_csv(u, encoding="latin1")
                d = d[[x for x in cols if x in d.columns]].copy()
                if "Referee" not in d.columns:
                    d["Referee"] = "Brak w CSV"
                d["League"], d["Season"] = ln, s
                fr.append(d)
            except Exception:
                continue
    if not fr:
        return pd.DataFrame()
    full = pd.concat(fr, ignore_index=True)
    full["Referee"] = full["Referee"].fillna("Brak w CSV")
    for c in ["FTHG", "FTAG", "HF", "AF", "HY", "AY", "HR", "AR"]:
        full[c] = pd.to_numeric(full[c], errors="coerce") if c in full.columns else np.nan
    full["Total_Fouls"] = full["HF"] + full["AF"]
    full["Total_YC"] = full["HY"] + full["AY"]
    full["Total_RC"] = full["HR"] + full["AR"]
    full["PD"] = pd.to_datetime(full["Date"], dayfirst=True, errors="coerce")
    full = full.sort_values("PD", ascending=False).drop(columns=["PD"])
    full.to_csv(CSV_F, index=False, encoding="utf-8-sig")
    return full


def r_stats(dfl, rdf, liga, ref, gosp, gosc):
    if not ref or ref in ["Brak w CSV", "Brak"]:
        return {}
    if not rdf.empty and liga in rdf["League"].values:
        src = rdf[rdf["League"] == liga]
    else:
        src = dfl
    last_name = ref.split()[-1]
    sub = src[src["Referee"].str.contains(last_name, case=False, na=False)]
    sub = sub.dropna(subset=["Total_YC"])
    if sub.empty:
        return {}
    yc = sub["Total_YC"].mean()
    f = sub["Total_Fouls"].mean()
    rc_sum = int(sub["Total_RC"].fillna(0).sum()) if "Total_RC" in sub.columns else 0
    lg_yc = round(src["Total_YC"].dropna().mean(), 2) if not src["Total_YC"].dropna().empty else 4.2
    lg_f = round(src["Total_Fouls"].dropna().mean(), 1) if not src["Total_Fouls"].dropna().empty else 24.0
    m_h = sub[(sub["HomeTeam"] == gosp) | (sub["AwayTeam"] == gosp)]
    m_a = sub[(sub["HomeTeam"] == gosc) | (sub["AwayTeam"] == gosc)]
    m_both = sub[
        ((sub["HomeTeam"] == gosp) & (sub["AwayTeam"] == gosc))
        | ((sub["HomeTeam"] == gosc) & (sub["AwayTeam"] == gosp))
    ]
    c_all = ["Date", "HomeTeam", "AwayTeam", "HY", "AY", "Total_YC", "Total_RC", "Total_Fouls"]
    cols_show = [c for c in c_all if c in sub.columns]
    return {
        "m": len(sub),
        "yc_sum": int(sub["Total_YC"].sum()),
        "rc_sum": rc_sum,
        "yc": round(yc, 2),
        "lg_yc": lg_yc,
        "f": round(f, 1) if pd.notna(f) else 0.0,
        "lg_f": lg_f,
        "fc": round(f / yc, 2) if (pd.notna(f) and yc > 0) else 0.0,
        "o35": round((sub["Total_YC"] > 3.5).mean() * 100, 1),
        "o45": round((sub["Total_YC"] > 4.5).mean() * 100, 1),
        "s3a": f"{m_h['Total_YC'].mean():.2f} ({len(m_h)}m)" if len(m_h) else "Brak",
        "s3b": f"{m_a['Total_YC'].mean():.2f} ({len(m_a)}m)" if len(m_a) else "Brak",
        "df_all": sub[cols_show],
        "df_h": m_h[cols_show],
        "df_a": m_a[cols_show],
        "df_both": m_both[cols_show],
    }


def t_stats(dfl, tm, n=5):
    m = dfl[(dfl["HomeTeam"] == tm) | (dfl["AwayTeam"] == tm)]
    m = m.dropna(subset=["Total_YC"]).head(n)
    if m.empty:
        return {}
    yw, yr, fw, fr, rw, rr = [], [], [], [], [], []
    for _, r in m.iterrows():
        h = r["HomeTeam"] == tm
        yw.append(r["HY"] if h else r["AY"])
        yr.append(r["AY"] if h else r["HY"])
        fw.append(r["HF"] if h else r["AF"])
        fr.append(r["AF"] if h else r["HF"])
        rw.append(r.get("HR", 0) if h else r.get("AR", 0))
        rr.append(r.get("AR", 0) if h else r.get("HR", 0))
    sy, syo = pd.Series(yw).dropna(), pd.Series(yr).dropna()
    sf, sfo = pd.Series(fw).dropna(), pd.Series(fr).dropna()
    srw, srr = pd.Series(rw).fillna(0), pd.Series(rr).fillna(0)
    sry = sy.mean() if not sy.empty else 0.0
    sy_opp = syo.mean() if not syo.empty else 0.0
    srf = sf.mean() if not sf.empty else 0.0
    srf_opp = sfo.mean() if not sfo.empty else 0.0
    t_cols = ["Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG", "HF", "AF", "HY", "AY", "Total_YC"]
    return {
        "yc": round(sry, 2),
        "yc_opp": round(sy_opp, 2),
        "ycm": round((sy + syo).mean(), 2) if not sy.empty else 0.0,
        "o15": int(round((sy > 1.5).mean() * 100, 0)) if not sy.empty else 0,
        "fp": round(srf, 1),
        "fw": round(srf_opp, 1),
        "fc_own": round(srf / sry, 2) if sry > 0 else 0.0,
        "fc_opp": round(srf_opp / sy_opp, 2) if sy_opp > 0 else 0.0,
        "rc_own": round(srw.mean(), 2),
        "rc_opp": round(srr.mean(), 2),
        "tab": m[t_cols],
    }


def run_ai(key, txt):
    sp = (
        "Jesteś Senior Data Scientistem i Analitykiem Value Bettingu. "
        "BEZWZGLĘDNY ZAKAZ HALUCYNACJI: korzystaj WYŁĄCZNIE z twardych liczb; "
        "jeśli sekcja ma BRAK DANYCH, nie zgaduj, przypisz wagę 0. "
        "Wykonaj: 1) PROMPT A (S1-S9 + tabela jakości danych). "
        "2) PROMPT B: 4 Prawa (Hitchens, Ockham, Loss Aversion: Kelly 25% max 3%, Owczy Pęd). "
        "Wagi: M1 Sędzia 30%, M2 Taktyka & F/C 20%, M3 Tabela 20%, M4 H2H 15%, M5 Smart Money 15%. "
        "BET tylko gdy EV > +5%, pewność WYSOKA/ŚREDNIA w min. 3/5 modułach, max 2 BRAK DANYCH. "
        "Zakończ KARTĄ WERDYKTU (MECZ, TYP, KURS, SZANSA %, IMPLIED %, EV %, STAWKA, REKOMENDACJA)."
    )
    mods = ["gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-3-flash-preview"]
    errs = []
    for mod in mods:
        try:
            u = f"https://generativelanguage.googleapis.com/v1beta/models/{mod}:generateContent?key={key}"
            body = {
                "contents": [{"parts": [{"text": f"INSTRUKCJA:\n{sp}\n\nDANE:\n{txt}"}]}],
                "generationConfig": {"temperature": 0.1, "maxOutputTokens": 4096},
            }
            req = urllib.request.Request(
                u,
                data=json.dumps(body).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            res = json.loads(urllib.request.urlopen(req, timeout=45).read().decode("utf-8"))
            return f"*Model: `{mod}`*\n\n" + res["candidates"][0]["content"]["parts"][0]["text"]
        except Exception as e:
            errs.append(f"{mod}: {e}")
    raise RuntimeError(" | ".join(errs[:4]))


st.title("🟨 Polowanie na kartki")
apifb_key = st.secrets.get("API_FOOTBALL_KEY", "")
df_fd = safe_read(CSV_F)
df_fd = safe_read(CSV_F)
st.write("CSV exists:", os.path.exists(CSV_F), "rows:", len(df_fd))
df_api = safe_read(API_CACHE_F)
rdf = safe_read(REF_F)

if df_fd.empty:
    if st.button("🔄 Pobierz bazę bazową CSV (12 lig, 5 lat)", type="primary"):
        b, t = st.progress(0), st.empty()
        build_fd_csv(lambda p, s: (b.progress(p), t.caption(s)))
        b.empty()
        t.empty()
        st.rerun()
    st.stop()

if "view" not in st.session_state:
    st.session_state.view = "feed"
if "sel_match" not in st.session_state:
    st.session_state.sel_match = None

if st.session_state.view == "ref" and st.session_state.sel_match is not None:
    sm = st.session_state.sel_match
    if st.button("← Wróć"):
        st.session_state.view = sm.get("back", "feed")
        st.rerun()
    liga, gosp, gosc, ref = sm["liga"], sm["gosp"], sm["gosc"], sm["ref"]
    if liga in FD_LEAGUES:
        dfl = df_fd[df_fd["League"] == liga].copy()
    elif not df_api.empty and liga in df_api["League"].values:
        dfl = df_api[df_api["League"] == liga].copy()
    else:
        dfl = pd.DataFrame()
    pr = r_stats(dfl, rdf, liga, ref, gosp, gosc) if (ref and not dfl.empty) else {}
    st.header(f"👨‍⚖️ {ref or 'Nieznany sędzia'}")
    st.caption(f"⚽ {liga} • Przegląd (dane do 5 lat)")
    if not pr:
        st.warning("Brak danych historycznych dla tego sędziego w bazie CSV.")
    else:
        with st.container(border=True):
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Mecze", pr["m"])
            c2.metric("🟨 Żółte", pr["yc_sum"])
            c3.metric("🟥 Czerwone", pr["rc_sum"])
            c4.metric("F/C Ratio", pr["fc"])
        with st.container(border=True):
            ca, cb = st.columns(2)
            ca.metric(
                "🟨 Żółte kartki / mecz",
                f"{pr['yc']} / mecz",
                f"{round(pr['yc'] - pr['lg_yc'], 2):+} vs śr. ligi ({pr['lg_yc']})",
            )
            cb.metric(
                "🦵 Faule / mecz",
                f"{pr['f']} / mecz",
                f"{round(pr['f'] - pr['lg_f'], 1):+} vs śr. ligi ({pr['lg_f']})",
            )
        if not pr["df_both"].empty:
            st.subheader(f"⚔️ Mecze {gosp} vs {gosc} z tym sędzią ({len(pr['df_both'])})")
            st.dataframe(pr["df_both"], use_container_width=True, hide_index=True)
        st.subheader(f"🏠 Mecze {gosp} z tym sędzią (do 5 lat)")
        if pr["df_h"].empty:
            st.caption("Brak meczów tej drużyny z tym sędzią w bazie.")
        else:
            st.caption(f"Średnia żółtych kartek: **{pr['s3a']}**")
            st.dataframe(pr["df_h"], use_container_width=True, hide_index=True)
        st.subheader(f"✈️ Mecze {gosc} z tym sędzią (do 5 lat)")
        if pr["df_a"].empty:
            st.caption("Brak meczów tej drużyny z tym sędzią w bazie.")
        else:
            st.caption(f"Średnia żółtych kartek: **{pr['s3b']}**")
            st.dataframe(pr["df_a"], use_container_width=True, hide_index=True)
        st.subheader("📋 Ostatnie mecze sędziego ogółem")
        st.dataframe(pr["df_all"].head(15), use_container_width=True, hide_index=True)

elif st.session_state.view == "match" and st.session_state.sel_match is not None:
    sm = st.session_state.sel_match
    if st.button("← Wróć do listy meczów"):
        st.session_state.view = "feed"
        st.rerun()
    liga, lid, dtm = sm["liga"], sm["lid"], sm["dtm"]
    gosp, gosc, aref = sm["gosp"], sm["gosc"], sm.get("ref", "")
    if liga in FD_LEAGUES:
        dfl = df_fd[df_fd["League"] == liga].copy()
    elif not df_api.empty and liga in df_api["League"].values:
        dfl = df_api[df_api["League"] == liga].copy()
    else:
        dfl = pd.DataFrame()
    st.caption(f"⚽ {liga} • {dtm}")
    st.header(f"{gosp}  vs  {gosc}")
    pr_top = r_stats(dfl, rdf, liga, aref, gosp, gosc) if (aref and not dfl.empty) else {}
    with st.container(border=True):
        rs1, rs2 = st.columns([3, 1])
        txt_r = f"**👨‍⚖️ Sędzia:** {aref or 'Nieznany'}"
        if pr_top:
            txt_r += f" • śr. **{pr_top['yc']} YC**"
        rs1.markdown(txt_r)
        if aref and rs2.button("Profil sędziego →", key="ref_from_m", use_container_width=True):
            st.session_state.sel_match["back"] = "match"
            st.session_state.view = "ref"
            st.rerun()
    okno_n = st.radio(
        "Zakres formy", [5, 10],
        format_func=lambda x: f"Ostatnie {x} meczów",
        horizontal=True,
    )
    pg = t_stats(dfl, gosp, okno_n) if not dfl.empty else {}
    pa = t_stats(dfl, gosc, okno_n) if not dfl.empty else {}
    if not dfl.empty:
        h2h = dfl[
            ((dfl["HomeTeam"] == gosp) & (dfl["AwayTeam"] == gosc))
            | ((dfl["HomeTeam"] == gosc) & (dfl["AwayTeam"] == gosp))
        ].copy()
    else:
        h2h = pd.DataFrame()
    dtab = get_tab_apifb(lid, apifb_key)
    tab_cmp, tab_h2h, tab_ai = st.tabs(["📊 Porównanie zespołów", "⚔️ H2H (S2)", "🧠 Kursy & AI"])
    with tab_cmp:
        if pg and pa:
            st.markdown(
                f"**Ost. {okno_n}: {gosp[:3].upper()} {pg['yc']} — "
                f"{pa['yc']} {gosc[:3].upper()} (śr. YC)**"
            )
            comp_df = pd.DataFrame([
                {"Statystyka": "🟨 Żółte kartki otrzymane (śr.)", gosp: pg["yc"], gosc: pa["yc"]},
                {"Statystyka": "🟨 Żółte kartki w całym meczu (śr.)", gosp: pg["ycm"], gosc: pa["ycm"]},
                {"Statystyka": "📈 Mecze z Over 1.5 YC drużyny", gosp: f"{pg['o15']}%", gosc: f"{pa['o15']}%"},
                {"Statystyka": "🦵 Faule popełnione / zrobione (śr.)", gosp: pg["fp"], gosc: pa["fp"]},
                {"Statystyka": "🛡️ Faule sprowokowane / wymuszone (śr.)", gosp: pg["fw"], gosc: pa["fw"]},
                {"Statystyka": "⚖️ Faule zrobione na 1 własną YC (F/C)", gosp: pg["fc_own"], gosc: pa["fc_own"]},
                {"Statystyka": "🎯 Faule wymuszone na 1 YC rywala", gosp: pg["fc_opp"], gosc: pa["fc_opp"]},
                {"Statystyka": "🟥 Czerwone kartki własne / rywala", gosp: f"{pg['rc_own']} / {pg['rc_opp']}", gosc: f"{pa['rc_own']} / {pa['rc_opp']}"},
            ])
            st.dataframe(comp_df, use_container_width=True, hide_index=True)
            with st.expander(f"📋 Ostatnie mecze: {gosp}"):
                st.dataframe(pg["tab"], use_container_width=True, hide_index=True)
            with st.expander(f"📋 Ostatnie mecze: {gosc}"):
                st.dataframe(pa["tab"], use_container_width=True, hide_index=True)
        else:
            st.warning("Brak danych historycznych dla tych drużyn w CSV.")
    with tab_h2h:
        if h2h.empty:
            st.info("Brak bezpośrednich spotkań H2H w bazie.")
        else:
            st.metric("Śr. YC w H2H", f"{h2h['Total_YC'].mean():.2f}", f"Mecze: {len(h2h)}")
            c_h = ["Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG", "HF", "AF", "HY", "AY", "Total_YC"]
            st.dataframe(h2h[c_h], use_container_width=True, hide_index=True)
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
                    gl = "BRAK"
                    al = "BRAK"
                    ref_s = "BRAK DANYCH (M1=0)"
                    tab_s = "BRAK"
                    pkt = (
                        f"MECZ: {gosp} vs {gosc} | {liga} | "
                        f"TYP: {typ_final} @ {kurs}"
                    )
                    try:
                        st.markdown(run_ai(key, pkt))
                    except Exception as e:
                        st.error(f"Błąd AI: {e}")
import datetime as dt
import re
import pandas as pd
import requests

TODAY_STR = dt.date.today().isoformat()

ALLOWED_COUNTRY_LEAGUES = {
    ("spain", "la liga"),
    ("spain", "laliga"),
    ("germany", "bundesliga"),
    ("germany", "2. bundesliga"),
    ("italy", "serie a"),
    ("italy", "serie b"),
    ("netherlands", "eredivisie"),
    ("saudi-arabia", "pro league"),
    ("saudi arabia", "pro league"),
    ("belgium", "jupiler pro league"),
    ("belgium", "first division a"),
    ("czech-republic", "1. liga"),
    ("czech republic", "1. liga"),
    ("greece", "super league 1"),
    ("greece", "super league"),
    ("france", "ligue 1"),
    ("mexico", "liga mx"),
    ("turkey", "süper lig"),
    ("turkey", "super lig"),
    ("portugal", "liga portugal"),
    ("portugal", "primeira liga"),
    ("poland", "ekstraklasa"),
    ("poland", "1. liga"),
    ("poland", "i liga"),
    ("romania", "liga i"),
    ("serbia", "super liga"),
    ("bulgaria", "first professional league"),
    ("argentina", "liga profesional"),
    ("brazil", "serie a"),
}

ALLOWED_TOURNAMENTS = {
    "uefa champions league",
    "champions league",
    "uefa europa league",
    "europa league",
    "uefa europa conference league",
    "conference league",
    "world cup",
    "euro",
    "uefa euro championship",
    "european championship",
}

def get_football_api_key() -> str:
    for k in ("API_FOOTBALL_KEY", "APIFOOTBALL_KEY", "API_SPORTS_KEY", "APISPORTS_KEY", "FOOTBALL_API_KEY"):
        if k in st.secrets and st.secrets[k]:
            return str(st.secrets[k]).strip()
    return ""

def is_tracked_match(country: str, league_name: str) -> bool:
    c = (country or "").strip().lower()
    l = (league_name or "").strip().lower()
    if l in ALLOWED_TOURNAMENTS:
        return True
    return (c, l) in ALLOWED_COUNTRY_LEAGUES

def _parse_referee_name(raw_ref: str | None) -> str | None:
    if not raw_ref:
        return None
    cleaned = str(raw_ref).split(",")[0].strip()
    if not cleaned or cleaned.lower() in {"tbd", "n/a", "none", "brak", "do potwierdzenia"}:
        return None
    return cleaned

def _norm_team(name: str) -> str:
    s = re.sub(r"\b(fc|cf|sc|ac|as|fk|sk|nk|afc|ssc|rc|cd|ud|sd|rcd|bv|sv|vfb|vfl|1\.|fsv)\b", " ", (name or "").lower())
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9ąćęłńóśźż ]+", " ", s)).strip()

def _team_matches_series(series: pd.Series, target_team: str) -> pd.Series:
    t_norm = _norm_team(target_team)
    if not t_norm:
        return pd.Series(False, index=series.index)
    t_tokens = [tok for tok in t_norm.split() if len(tok) > 2]
    main_tok = t_tokens[0] if t_tokens else t_norm

    def _hit(val: str) -> bool:
        v_norm = _norm_team(str(val))
        if not v_norm:
            return False
        if t_norm == v_norm or t_norm in v_norm or v_norm in t_norm:
            return True
        return len(main_tok) >= 4 and re.search(rf"\b{re.escape(main_tok)}\b", v_norm) is not None

    return series.fillna("").astype(str).apply(_hit)

def _season_label_from_date(d: pd.Timestamp) -> str:
    if pd.isna(d):
        return "Nieznany sezon"
    start_year = d.year if d.month >= 7 else d.year - 1
    return f"{start_year}/{str(start_year + 1)[-2:]}"

def _classify_competition_bucket(row_league: str) -> str:
    s = (row_league or "").lower()
    if any(k in s for k in ("world cup", "mistrzostwa świata", "euro", "nations league", "liga narodów", "qualif", "eliminac", "international", "friendly")):
        return "Międzypaństwowe (MŚ / eliminacje / turnieje)"
    if any(k in s for k in ("champions league", "liga mistrzów", "europa league", "liga europy", "conference league", "liga konferencji")):
        return "Puchary europejskie (LM / LE / LKE)"
    if any(k in s for k in ("cup", "puchar", "copa", "coupe", "pokal", "coppa", "taça", "taca")):
        return "Puchary krajowe / ligowe"
    return "Liga"

def _team_yc_avg(team_name: str) -> str:
    df = globals().get("df_fd")
    if not isinstance(df, pd.DataFrame) or df.empty or not team_name:
        return "b/d"
    vals = []
    for col_team, col_yc in [("HomeTeam", "HY"), ("AwayTeam", "AY")]:
        if col_team in df.columns and col_yc in df.columns:
            mask = _team_matches_series(df[col_team], team_name)
            num = pd.to_numeric(df.loc[mask, col_yc], errors="coerce").dropna()
            if not num.empty:
                vals.extend(num.tolist())
    return f"{sum(vals) / len(vals):.2f}" if vals else "b/d"

def _referee_team_history(ref_name: str, home_team: str, away_team: str, years_back: int = 4) -> dict:
    empty = {
        "h2h": pd.DataFrame(),
        "home_hist": pd.DataFrame(),
        "away_hist": pd.DataFrame(),
        "home_yc_avg": "b/d",
        "away_yc_avg": "b/d",
    }
    df = globals().get("df_fd")
    if not ref_name or not isinstance(df, pd.DataFrame) or df.empty or "Referee" not in df.columns:
        return empty

    last_token = ref_name.split()[-1].lower()
    sub = df[df["Referee"].fillna("").astype(str).str.lower().str.contains(re.escape(last_token), na=False)].copy()
    if sub.empty:
        return empty

    if "Date" in sub.columns:
        sub["_dt"] = pd.to_datetime(sub["Date"], format="mixed", dayfirst=True, errors="coerce")
        cutoff = pd.Timestamp.now() - pd.DateOffset(years=years_back)
        recent = sub[sub["_dt"].isna() | (sub["_dt"] >= cutoff)].copy()
        if not recent.empty:
            sub = recent
        sub = sub.sort_values("_dt", ascending=False)
    else:
        sub["_dt"] = pd.NaT

    if "HomeTeam" not in sub.columns or "AwayTeam" not in sub.columns:
        return empty

    h_mask = _team_matches_series(sub["HomeTeam"], home_team) | _team_matches_series(sub["AwayTeam"], home_team)
    a_mask = _team_matches_series(sub["HomeTeam"], away_team) | _team_matches_series(sub["AwayTeam"], away_team)
    h2h_mask = h_mask & a_mask

    hy = pd.to_numeric(sub["HY"], errors="coerce") if "HY" in sub.columns else pd.Series(pd.NA, index=sub.index)
    ay = pd.to_numeric(sub["AY"], errors="coerce") if "AY" in sub.columns else pd.Series(pd.NA, index=sub.index)
    sub["_hy"] = hy
    sub["_ay"] = ay
    sub["_tot_yc"] = hy.fillna(0.0) + ay.fillna(0.0) if ("HY" in sub.columns or "AY" in sub.columns) else pd.Series(pd.NA, index=sub.index)

    def _format_table(frame: pd.DataFrame, focus_team: str | None = None) -> pd.DataFrame:
        if frame.empty:
            return pd.DataFrame()
        out = []
        for _, r in frame.iterrows():
            d_str = r["_dt"].strftime("%Y-%m-%d") if pd.notna(r.get("_dt")) else str(r.get("Date", ""))
            h_n = str(r.get("HomeTeam", ""))
            a_n = str(r.get("AwayTeam", ""))
            hy_v = r.get("_hy")
            ay_v = r.get("_ay")
            tot_v = r.get("_tot_yc")

            focus_yc = "b/d"
            if focus_team:
                if _team_matches_series(pd.Series([h_n]), focus_team).iloc[0] and pd.notna(hy_v):
                    focus_yc = int(hy_v) if float(hy_v).is_integer() else round(float(hy_v), 1)
                elif _team_matches_series(pd.Series([a_n]), focus_team).iloc[0] and pd.notna(ay_v):
                    focus_yc = int(ay_v) if float(ay_v).is_integer() else round(float(ay_v), 1)

            row_dict = {
                "Data": d_str,
                "Rozgrywki": str(r.get("League", "")),
                "Gospodarz": h_n,
                "Gość": a_n,
                "YC Gosp.": int(hy_v) if pd.notna(hy_v) and float(hy_v).is_integer() else (round(float(hy_v), 1) if pd.notna(hy_v) else "b/d"),
                "YC Gość": int(ay_v) if pd.notna(ay_v) and float(ay_v).is_integer() else (round(float(ay_v), 1) if pd.notna(ay_v) else "b/d"),
                "Łącznie YC": int(tot_v) if pd.notna(tot_v) and float(tot_v).is_integer() else (round(float(tot_v), 1) if pd.notna(tot_v) else "b/d"),
            }
            if focus_team:
                row_dict["YC zespołu"] = focus_yc
            out.append(row_dict)
        return pd.DataFrame(out)

    h_sub = sub[h_mask]
    a_sub = sub[a_mask]
    h2h_sub = sub[h2h_mask]

    h_focus_vals = []
    for _, r in h_sub.iterrows():
        if _team_matches_series(pd.Series([r.get("HomeTeam", "")]), home_team).iloc[0] and pd.notna(r.get("_hy")):
            h_focus_vals.append(float(r["_hy"]))
        elif _team_matches_series(pd.Series([r.get("AwayTeam", "")]), home_team).iloc[0] and pd.notna(r.get("_ay")):
            h_focus_vals.append(float(r["_ay"]))

    a_focus_vals = []
    for _, r in a_sub.iterrows():
        if _team_matches_series(pd.Series([r.get("HomeTeam", "")]), away_team).iloc[0] and pd.notna(r.get("_hy")):
            a_focus_vals.append(float(r["_hy"]))
        elif _team_matches_series(pd.Series([r.get("AwayTeam", "")]), away_team).iloc[0] and pd.notna(r.get("_ay")):
            a_focus_vals.append(float(r["_ay"]))

    return {
        "h2h": _format_table(h2h_sub, focus_team=None),
        "home_hist": _format_table(h_sub, focus_team=home_team),
        "away_hist": _format_table(a_sub, focus_team=away_team),
        "home_yc_avg": f"{sum(h_focus_vals) / len(h_focus_vals):.2f}" if h_focus_vals else "b/d",
        "away_yc_avg": f"{sum(a_focus_vals) / len(a_focus_vals):.2f}" if a_focus_vals else "b/d",
    }

def _referee_detailed_stats(ref_name: str | None) -> dict:
    empty = {
        "overall_yc": "b/d",
        "overall_fouls": "b/d",
        "matches": 0,
        "by_season": pd.DataFrame(),
        "by_category": pd.DataFrame(),
    }
    df = globals().get("df_fd")
    if not ref_name or not isinstance(df, pd.DataFrame) or df.empty or "Referee" not in df.columns:
        return empty

    last_token = ref_name.split()[-1].lower()
    mask = df["Referee"].fillna("").astype(str).str.lower().str.contains(re.escape(last_token), na=False)
    sub = df.loc[mask].copy()
    if sub.empty:
        return empty

    if "Date" in sub.columns:
        sub["_dt"] = pd.to_datetime(sub["Date"], format="mixed", dayfirst=True, errors="coerce")
        sub = sub.sort_values("_dt", ascending=False)
        sub["_season"] = sub["_dt"].apply(_season_label_from_date)
        valid_seasons = [s for s in sub["_season"].dropna().unique() if s != "Nieznany sezon"][:5]
        if valid_seasons:
            sub = sub[sub["_season"].isin(valid_seasons)].copy()
    else:
        sub["_season"] = "Baza"

    if sub.empty:
        return empty

    has_yc = any(c in sub.columns for c in ("HY", "AY"))
    if has_yc:
        hy = pd.to_numeric(sub["HY"], errors="coerce") if "HY" in sub.columns else pd.Series(0.0, index=sub.index)
        ay = pd.to_numeric(sub["AY"], errors="coerce") if "AY" in sub.columns else pd.Series(0.0, index=sub.index)
        sub["_yc"] = hy.fillna(0.0) + ay.fillna(0.0)
    else:
        sub["_yc"] = pd.NA

    has_fouls = any(c in sub.columns for c in ("HF", "AF"))
    if has_fouls:
        hf = pd.to_numeric(sub["HF"], errors="coerce") if "HF" in sub.columns else pd.Series(0.0, index=sub.index)
        af = pd.to_numeric(sub["AF"], errors="coerce") if "AF" in sub.columns else pd.Series(0.0, index=sub.index)
        sub["_fouls"] = hf.fillna(0.0) + af.fillna(0.0)
    else:
        sub["_fouls"] = pd.NA

    league_col = "League" if "League" in sub.columns else None
    sub["_cat"] = sub[league_col].astype(str).apply(_classify_competition_bucket) if league_col else "Liga"

    def _agg_frame(group_col: str, col_label: str) -> pd.DataFrame:
        rows_out = []
        for grp, gdf in sub.groupby(group_col, sort=False):
            yc_num = pd.to_numeric(gdf["_yc"], errors="coerce").dropna()
            f_num = pd.to_numeric(gdf["_fouls"], errors="coerce").dropna()
            rows_out.append({
                col_label: grp,
                "Mecze": len(gdf),
                "Śr. kartek": round(float(yc_num.mean()), 2) if not yc_num.empty else "b/d",
                "Śr. fauli": round(float(f_num.mean()), 2) if not f_num.empty else "b/d",
            })
        return pd.DataFrame(rows_out)

    all_yc = pd.to_numeric(sub["_yc"], errors="coerce").dropna()
    all_fouls = pd.to_numeric(sub["_fouls"], errors="coerce").dropna()

    return {
        "overall_yc": f"{all_yc.mean():.2f}" if not all_yc.empty else "b/d",
        "overall_fouls": f"{all_fouls.mean():.2f}" if not all_fouls.empty else "b/d",
        "matches": len(sub),
        "by_season": _agg_frame("_season", "Sezon"),
        "by_category": _agg_frame("_cat", "Kategoria rozgrywek"),
    }

@st.cache_data(ttl=1800)
def fetch_fixtures_for_date(date_str: str, api_key: str):
    url = "https://v3.football.api-sports.io/fixtures"
    headers = {"x-apisports-key": api_key}
    resp = requests.get(url, headers=headers, params={"date": date_str}, timeout=15)
    resp.raise_for_status()
    data = resp.json().get("response", [])
    rows = []
    for item in data:
        fixture = item.get("fixture", {})
        league = item.get("league", {})
        teams = item.get("teams", {})
        country = league.get("country", "")
        lname = league.get("name", "")
        if not is_tracked_match(country, lname):
            continue
        rows.append({
            "fixture_id": fixture.get("id"),
            "date": (fixture.get("date") or "")[:10],
            "time": (fixture.get("date") or "")[11:16],
            "country": country,
            "league": f"{country} - {lname}".strip(" -"),
            "home": teams.get("home", {}).get("name", ""),
            "away": teams.get("away", {}).get("name", ""),
            "referee": _parse_referee_name(fixture.get("referee")),
        })
    return rows

def load_today_or_upcoming(api_key: str, lookahead_days: int = 7):
    today_matches = fetch_fixtures_for_date(TODAY_STR, api_key)
    if today_matches:
        return f"Dzisiejsze mecze ({TODAY_STR})", today_matches

    start_date = dt.date.today()
    for offset in range(1, lookahead_days + 1):
        d_str = (start_date + dt.timedelta(days=offset)).isoformat()
        upcoming = fetch_fixtures_for_date(d_str, api_key)
        if upcoming:
            return "Najbliższe mecze", upcoming

    return "Najbliższe mecze", []

API_KEY = get_football_api_key()

if not API_KEY:
    st.warning("Brak API_FOOTBALL_KEY w st.secrets.")
else:
    try:
        heading, matches = load_today_or_upcoming(API_KEY, lookahead_days=7)
        st.subheader(heading)
        if not matches:
            st.info("Nie ma meczów w wybranych rozgrywkach.")
        else:
            for idx, m in enumerate(matches):
                h_avg = _team_yc_avg(m["home"])
                a_avg = _team_yc_avg(m["away"])
                ref_name = m["referee"]
                ref_stats = _referee_detailed_stats(ref_name) if ref_name else None
                team_hist = _referee_team_history(ref_name, m["home"], m["away"], years_back=4) if ref_name else None

                with st.container(border=True):
                    top_l, top_r = st.columns([4, 1])
                    with top_l:
                        st.caption(f"{m['date']} · {m['time']} · {m['league']}")
                        st.markdown(
                            f"<div style='font-size:0.95rem;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;'>"
                            f"{m['home']} vs {m['away']}</div>",
                            unsafe_allow_html=True,
                        )
                        st.caption(f"Śr. kartek (YC): {m['home']} **{h_avg}** vs **{a_avg}** {m['away']}")
                    with top_r:
                        if st.button("Analizuj", key=f"btn_tile_{m['fixture_id']}_{idx}", use_container_width=True):
                            st.session_state["selected_match"] = m
                            st.session_state["view"] = "match"
                            st.rerun()

                    if not ref_name:
                        st.caption("Sędzia: do potwierdzenia")
                    else:
                        label_ref = f"Sędzia: {ref_name} ({ref_stats['overall_yc']})"
                        with st.expander(label_ref, expanded=False):
                            st.caption(
                                f"Do 5 sezonów: śr. kartek **{ref_stats['overall_yc']}** · "
                                f"śr. fauli **{ref_stats['overall_fouls']}** ({ref_stats['matches']} m.)"
                            )
                            if not ref_stats["by_season"].empty:
                                st.markdown("**Sezony (do 5 wstecz)**")
                                st.dataframe(ref_stats["by_season"], use_container_width=True, hide_index=True)
                            if not ref_stats["by_category"].empty:
                                st.markdown("**Rozbicie na rozgrywki**")
                                st.dataframe(ref_stats["by_category"], use_container_width=True, hide_index=True)

                            if team_hist and not team_hist["h2h"].empty:
                                st.markdown(f"**Ważne: mecze sędziego z udziałem obu rywali ({m['home']} vs {m['away']})**")
                                st.dataframe(team_hist["h2h"], use_container_width=True, hide_index=True)

                            if team_hist and not team_hist["home_hist"].empty:
                                st.markdown(f"**Mecze sędziego z gospodarzami ({m['home']}) — śr. YC zespołu: {team_hist['home_yc_avg']}**")
                                st.dataframe(team_hist["home_hist"], use_container_width=True, hide_index=True)

                            if team_hist and not team_hist["away_hist"].empty:
                                st.markdown(f"**Mecze sędziego z gośćmi ({m['away']}) — śr. YC zespołu: {team_hist['away_yc_avg']}**")
                                st.dataframe(team_hist["away_hist"], use_container_width=True, hide_index=True)

                            if "run_ai" in globals() and callable(globals()["run_ai"]):
                                ai_key = st.secrets.get("GEMINI_API_KEY", "")
                                if ai_key and st.button("Wychwyć tendencje AI", key=f"ai_ref_{m['fixture_id']}_{idx}"):
                                    prompt_txt = (
                                        f"Mecz: {m['home']} vs {m['away']} ({m['league']}). Sędzia: {ref_name}. "
                                        f"Ogólne śr. YC sędziego: {ref_stats['overall_yc']}, śr. fauli: {ref_stats['overall_fouls']}. "
                                        f"Śr. YC gospodarzy z tym sędzią: {team_hist['home_yc_avg']}, gości: {team_hist['away_yc_avg']}.\n"
                                        f"H2H sędziego:\n{team_hist['h2h'].to_string(index=False) if not team_hist['h2h'].empty else 'brak'}\n"
                                        f"Mecze z {m['home']}:\n{team_hist['home_hist'].head(10).to_string(index=False) if not team_hist['home_hist'].empty else 'brak'}\n"
                                        f"Mecze z {m['away']}:\n{team_hist['away_hist'].head(10).to_string(index=False) if not team_hist['away_hist'].empty else 'brak'}\n"
                                        "Wypunktuj krótko i konkretnie: 1) mecze z udziałem obu drużyn, 2) tendencje kartkowe wobec gospodarzy i gości."
                                    )
                                    st.markdown(run_ai(ai_key, prompt_txt))
    except Exception as e:
        st.error(f"Błąd pobierania meczów: {e}")
