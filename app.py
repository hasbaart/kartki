import streamlit as st
import pandas as pd
from data_engine import pobierz_baze_csv, wczytaj_baze, profil_sedziego, profil_druzyny, CSV_CACHE_FILE

st.set_page_config(page_title="Cards & Fouls Analyzer", page_icon="🟨", layout="wide")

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

c1, c2, c3 = st.columns(3)
with c1:
    gosp = st.selectbox("Gospodarze", druzyny, index=0)
with c2:
    gosc = st.selectbox("Goście", druzyny, index=min(1, len(druzyny) - 1))
with c3:
    sedzia = st.selectbox("Sędzia spotkania", sedziowie)

p_ref = profil_sedziego(df_liga, sedzia)
p_gosp = profil_druzyny(df_liga, gosp, ile_ostatnich=10)
p_gosc = profil_druzyny(df_liga, gosc, ile_ostatnich=10)

fc_val = p_ref.get("fc_ratio", 0)
if fc_val > 0 and fc_val < 5.0:
    st.success(f"Mecz: **{gosp} vs {gosc}** | Sędzia: **{sedzia}** (RYGORYSTYCZNY, F/C: {fc_val})")
elif fc_val <= 6.8:
    st.warning(f"Mecz: **{gosp} vs {gosc}** | Sędzia: **{sedzia}** (ŚREDNI, F/C: {fc_val})")
else:
    st.error(f"Mecz: **{gosp} vs {gosc}** | Sędzia: **{sedzia}** (POBŁAŻLIWY, F/C: {fc_val})")

tab_ref, tab_teams, tab_h2h, tab_csv = st.tabs(["👨‍⚖️ Sędzia (S3)", "👟 Drużyny & Faule (S4)", "⚔️ Head-to-Head (S2)", "📥 Eksport CSV"])

with tab_ref:
    if p_ref:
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
