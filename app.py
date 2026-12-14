st.title("🟨 Polowanie na kartki")
apifb_key = st.secrets.get("API_FOOTBALL_KEY", "")

def safe_read(path):
    try:
        return pd.read_csv(path) if os.path.exists(path) else pd.DataFrame()
    except Exception:
        return pd.DataFrame()

df_fd = safe_read(CSV_F)
df_api = safe_read(API_CACHE_F)
rdf = safe_read(REF_F)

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
        st.session_state.view = sm.get("back", "feed")
        st.rerun()
    liga, gosp, gosc, ref = sm["liga"], sm["gosp"], sm["gosc"], sm["ref"]
    dfl = df_fd[df_fd["League"] == liga].copy() if liga in FD_LEAGUES else (df_api[df_api["League"] == liga].copy() if (not df_api.empty and liga in df_api["League"].values) else pd.DataFrame())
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
            dyc = round(pr["yc"] - pr["lg_yc"], 2)
            df_diff = round(pr["f"] - pr["lg_f"], 1)
            ca.metric("🟨 Żółte kartki / mecz", f"{pr['yc']} / mecz", f"{dyc:+} vs śr. ligi ({pr['lg_yc']})")
            cb.metric("🦵 Faule / mecz", f"{pr['f']} / mecz", f"{df_diff:+} vs śr. ligi ({pr['lg_f']})")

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
        st.session_state.view = "feed"
        st.rerun()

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
            st.session_state.sel_match["back"] = "match"
            st.session_state.view = "ref"
            st.rerun()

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
        else:
            st.warning("Brak danych historycznych dla tych drużyn w CSV.")

    with tab_h2h:
        if h2h.empty: st.info("Brak bezpośrednich spotkań H2H w bazie.")
        else:
            st.metric("Śr. YC w H2H", f"{h2h['Total_YC'].mean():.2f}", f"Mecze: {len(h2h)}")
            st.dataframe(h2h[["Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG", "HF", "AF", "HY", "AY", "Total_YC"]], use_container_width=True, hide_index=True)

    with tab_ai:
        cb1, cb2 = st.columns([2, 1])
        wyb_rynek = cb1.selectbox("Wybierz rynek / zdarzenie", RYNKI_KARTKI)
        typ_final = st.text_input("Nazwa własnego rynku", "Over 4.5 YC") if wyb_rynek == "Inny / Własny rynek" else wyb_rynek
        kurs = cb2.number_input("Kurs bukmachera", min_value=1.01, max_value=50.0, value=1.90, step=0.05)
        if st.button("🚀 Policz EV i Werdykt AI (Prompt A + B)", type="primary", use_container_width=True):
            key = st.secrets.get("GEMINI_API_KEY", "")
            if not key: st.error("Brak GEMINI_API_KEY w Secrets!")
            else:
                with st.spinner("Analiza twardych danych..."):
                    hl = "\n".join([f"{r['Date']} {r['HomeTeam']}-{r['AwayTeam']} YC:{r['HY']}+{r['AY']}={r['Total_YC']} F:{r['HF']}+{r['AF']}" for _, r in h2h.head(10).iterrows()]) if not h2h.empty else "BRAK DANYCH"
                    gl = "\n".join([f"{r['Date']} {r['HomeTeam']}-{r['AwayTeam']} YC:{r['HY']}-{r['AY']} F:{r['HF']}-{r['AF']}" for _, r in pg["tab"].head(5).iterrows()]) if pg else "BRAK"
                    al = "\n".join([f"{r['Date']} {r['HomeTeam']}-{r['AwayTeam']} YC:{r['HY']}-{r['AY']} F:{r['HF']}-{r['AF']}" for _, r in pa["tab"].head(5).iterrows()]) if pa else "BRAK"
                    ref_s = {k: v for k, v in pr_top.items() if not str(k).startswith("df_")} if pr_top else "BRAK DANYCH (M1=0)"
                    pkt = f"MECZ: {gosp} vs {gosc} | {liga} | {dtm} | Sędzia: {aref or 'BRAK'} | BADANE ZDARZENIE: {typ_final} @ {kurs}\nS2 H2H ({len(h2h)}):\n{hl}\nS3 Ref CSV: {ref_s}\nS4 {gosp}: YC={pg.get('yc')}/{pg.get('ycm')} (O1.5={pg.get('o15')}%), F_pop={pg.get('fp')}, F_wym={pg.get('fw')}, FC_own={pg.get('fc_own')}, FC_opp={pg.get('fc_opp')}\n{gl}\nS4 {gosc}: YC={pa.get('yc')}/{pa.get('ycm')} (O1.5={pa.get('o15')}%), F_pop={pa.get('fp')}, F_wym={pa.get('fw')}, FC_own={pa.get('fc_own')}, FC_opp={pa.get('fc_opp')}\n{al}\nS6 TABELA:\n{dtab.to_string(index=False) if not dtab.empty else 'BRAK'}\nS1/S5/S7/S8/S9: BRAK DANYCH"
                    try: st.markdown(run_ai(key, pkt))
                    except Exception as e: st.error(f"Błąd API: {e}")

else:
    st.markdown("""
    <style>
    div[data-testid="stVerticalBlockBorderWrapper"] { padding: 8px 10px !important; margin-bottom: -6px !important; }
    div[data-testid="stVerticalBlockBorderWrapper"] div[data-testid="stVerticalBlock"] { gap: 0.35rem !important; }
    div[data-testid="stHorizontalBlock"] { flex-direction: row !important; flex-wrap: nowrap !important; gap: 6px !important; }
    div[data-testid="stHorizontalBlock"] > div { flex: 1 1 0% !important; min-width: 0 !important; }
    button[kind="secondary"] { padding: 2px 8px !important; min-height: 32px !important; font-size: 12px !important; }
    </style>
    """, unsafe_allow_html=True)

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
            if df_show.empty: df_show = df_today
            st.caption(f"Data: **{dzis_str}** • Mecze: **{len(df_show)}**")

            for idx, r in df_show.iterrows():
                lg, lid = r["League"], int(r["LeagueID"])
                dfl = df_fd[df_fd["League"] == lg] if lg in FD_LEAGUES else (df_api[df_api["League"] == lg] if (not df_api.empty and lg in df_api["League"].values) else pd.DataFrame())
                tms_c = sorted(dfl["HomeTeam"].dropna().unique()) if not dfl.empty else []
                gh = map_tm(r["HomeTeam"], tms_c) if tms_c else r["HomeTeam"]
                ga = map_tm(r["AwayTeam"], tms_c) if tms_c else r["AwayTeam"]
                ref = str(r["Referee"]) if (pd.notna(r["Referee"]) and str(r["Referee"]).strip()) else ""

                pg5 = t_stats(dfl, gh, 5) if not dfl.empty else {}
                pa5 = t_stats(dfl, ga, 5) if not dfl.empty else {}
                pr = r_stats(dfl, rdf, lg, ref, gh, ga) if (ref and not dfl.empty) else {}

                if pg5 and pa5:
                    pill_txt = f"🟨 Ost. 5: <b>{gh[:3].upper()} {pg5['yc']} — {pa5['yc']} {ga[:3].upper()}</b> (Σ {round(pg5['yc']+pa5['yc'], 2)})"
                else:
                    pill_txt = "🟨 Ost. 5: brak w CSV"

                with st.container(border=True):
                    st.markdown(
                        f"<div style='font-size:11px; color:#9e9e9e; line-height:1.2;'>{r['Time']} • {lg}</div>"
                        f"<div style='font-size:15px; font-weight:700; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; line-height:1.3; margin:2px 0;'>{gh} vs {ga}</div>"
                        f"<div style='background:#1e2126; border-radius:6px; padding:4px 8px; font-size:12px; color:#e0e0e0; margin:2px 0;'>{pill_txt}</div>",
                        unsafe_allow_html=True
                    )

                    b1, b2 = st.columns(2)
                    if ref:
                        ref_lbl = f"👨‍⚖️ {ref} ({pr['yc']} YC)" if pr else f"👨‍⚖️ {ref}"
                        if b1.button(ref_lbl, key=f"ref_{idx}_{r['EventID']}", use_container_width=True):
                            st.session_state.sel_match = {"liga": lg, "lid": lid, "dtm": f"{dzis_str} {r['Time']}", "gosp": gh, "gosc": ga, "ref": ref, "back": "feed"}
                            st.session_state.view = "ref"
                            st.rerun()
                    else:
                        b1.markdown("<div style='font-size:11px; color:#777; padding-top:6px;'>👨‍⚖️ Brak sędziego</div>", unsafe_allow_html=True)

                    if b2.button("📊 Statystyki & AI →", key=f"m_{idx}_{r['EventID']}", use_container_width=True):
                        st.session_state.sel_match = {"liga": lg, "lid": lid, "dtm": f"{dzis_str} {r['Time']}", "gosp": gh, "gosc": ga, "ref": ref}
                        st.session_state.view = "match"
                        st.rerun()

    with t_data:
        wyb_l = st.selectbox("Wybierz ligę", sorted(list(NAME_TO_ID.keys())))
        lid_m = NAME_TO_ID[wyb_l]
        dfl_m = df_fd[df_fd["League"] == wyb_l].copy() if wyb_l in FD_LEAGUES else (df_api[df_api["League"] == wyb_l].copy() if (not df_api.empty and wyb_l in df_api["League"].values) else pd.DataFrame())

        if wyb_l in FD_LEAGUES:
            c_u1, c_u2 = st.columns(2)
            if c_u1.button("⚡ Update sędziów (2026, 1 req)", use_container_width=True):
                n = sync_refs_fd(wyb_l, lid_m, dfl_m, apifb_key, (2026,))
                st.success(f"Zsynchronizowano {n} meczów!"); st.rerun()
            if c_u2.button("📚 Archiwum sędziów (5 lat: 2022-26, 5 req)", use_container_width=True):
                n = sync_refs_fd(wyb_l, lid_m, dfl_m, apifb_key, (2022, 2023, 2024, 2025, 2026))
                st.success(f"Zapisano {n} meczów!"); st.rerun()
        else:
            ile_req = st.slider("Ile ostatnich meczów uzupełnić o kartki i faule (1 req = 1 mecz)", 5, 40, 20)
            if st.button(f"📥 Pobierz statystyki kartek i fauli: {wyb_l}", type="primary", use_container_width=True):
                b, t = st.progress(0), st.empty()
                n = fetch_apifb_league_history(wyb_l, lid_m, apifb_key, (2025, 2026), ile_req, lambda p, s: (b.progress(p), t.caption(s)))
                b.empty(); t.empty(); st.success(f"Uzupełniono {n} meczów!"); st.rerun()

        st.divider()
        st.subheader("🔍 Otwórz dowolny mecz ręcznie")
        tms_m = sorted(dfl_m["HomeTeam"].dropna().unique()) if not dfl_m.empty else ["Brak drużyn"]
        cm1, cm2 = st.columns(2)
        gm_h = cm1.selectbox("Gospodarze", tms_m)
        gm_a = cm2.selectbox("Goście", tms_m, index=min(1, len(tms_m)-1))
        if st.button("Otwórz ten mecz →", use_container_width=True):
            st.session_state.sel_match = {"liga": wyb_l, "lid": lid_m, "dtm": "Wybór ręczny", "gosp": gm_h, "gosc": gm_a, "ref": ""}
            st.session_state.view = "match"
            st.rerun()
