"""
ODTÜ Oryantiring Mali Yönetim Portalı — Genel İstatistikler & Kulüp Analizi.

İçerik:
  1. Gelir & Gider Yapısı (Faiz katkısı, Dış Parkur etkisi, Aylık trend)
  2. Kademe Karşılaştırması & Sporcu Başına Kulüp Desteği (Sübvansiyon)
  3. Sporcu Katılım & Tahsilat Performansı (Aidat / Kademe / Aktiflik)
  4. Sezon Sonu Kasa Projeksiyonu (İnteraktif bütçe simülatörü)
"""

import pandas as pd
import altair as alt
import streamlit as st

from utils.fees import _fmt_tl

FORMA_CAT_SET = {
    "gri forma", "25. yıl forma", "kırmızı tişört", "yeni kırmızı tişört",
    "mor sweat", "lacivert tişört", "mavi eski forma", "trail forma",
}
KADEME_INC_SET = {"kademe otel", "kademe ulaşım", "kademe kahvaltı", "denizli kademesi"}
KADEME_EXP_SET = {"konaklama", "ulaşım"}
DIS_PARKUR_SET = {"dış parkur geliri", "dış parkur planlama"}

MONTH_TR = {
    "01": "Oca", "02": "Şub", "03": "Mar", "04": "Nis", "05": "May", "06": "Haz",
    "07": "Tem", "08": "Ağu", "09": "Eyl", "10": "Eki", "11": "Kas", "12": "Ara",
}


def _tr_low(s: str) -> str:
    return str(s or "").replace("İ", "i").replace("I", "ı").strip().casefold()


def _is_kademe_tx(tx: dict) -> bool:
    cname = _tr_low(tx.get("category_name"))
    desc = _tr_low(tx.get("description"))
    if "beynam" in desc or "antrenman" in desc:
        return False
    if cname in KADEME_INC_SET or cname in KADEME_EXP_SET:
        return True
    if cname == "takımla yemek" and ("tokat" in desc or "kahvaltı restoran" in desc):
        return True
    return False


def _style_chart(chart: alt.Chart) -> alt.Chart:
    return (
        chart.configure(background="transparent")
        .configure_view(strokeWidth=0)
        .configure_axis(
            labelColor="#CBD5E1",
            titleColor="#94A3B8",
            gridColor="rgba(148,163,184,0.12)",
            domainColor="rgba(148,163,184,0.25)",
        )
        .configure_legend(labelColor="#CBD5E1", titleColor="#94A3B8")
    )


def render_general_stats_view(
    transactions,
    categories,
    debts,
    fee_store,
    current_vault: float,
    total_interest_earned: float,
    total_payable: float,
    total_receivable: float,
    nav_cb,
):
    c_back, c_title = st.columns([1.2, 5.8])
    with c_back:
        st.markdown("<div style='height: 6px;'></div>", unsafe_allow_html=True)
        if st.button("⬅️ Ana Sayfa", key="back_home_genel_stats", use_container_width=True):
            nav_cb("🏠 Ana Sayfa")
    with c_title:
        st.markdown(
            "<h1 style='margin:0; padding:0; font-size:1.75rem;'>📊 Genel İstatistikler & Kulüp Analizi</h1>"
            "<div style='font-size:0.84rem; color:#94A3B8; margin-top:2px;'>"
            "Gelir/gider yapısı, kademe maliyet karşılaştırması, tahsilat hızı ve sezon sonu kasa projeksiyonu."
            "</div>",
            unsafe_allow_html=True,
        )
    st.markdown("<div style='height: 10px;'></div>", unsafe_allow_html=True)

    txs = transactions or []
    debts = debts or []
    cats = categories or []

    fees_ok = fee_store.ensure()[0]
    kademeler = fee_store.kademeler() if fees_ok else []
    fee_items = fee_store.fee_items() if fees_ok else []
    members = fee_store.members() if fees_ok else []
    fee_debts_all = fee_store.get_fee_assignments_as_debts(categories=cats, only_pending=False) if fees_ok else []

    # High-level insights
    non_kademe_exp = sum(float(t["amount"]) for t in txs if t.get("type") == "Gider" and not _is_kademe_tx(t))
    dis_parkur_inc = sum(float(t["amount"]) for t in txs if t.get("type") == "Gelir" and _tr_low(t.get("category_name")) in DIS_PARKUR_SET)
    interest_cover_pct = (total_interest_earned / non_kademe_exp * 100.0) if non_kademe_exp > 0 else 0.0
    projected_after_pending = current_vault + total_receivable - total_payable

    # Top KPI Executive Strip
    k1, k2, k3, k4 = st.columns(4)
    k1.metric(
        "📈 Faiz Katkısı",
        _fmt_tl(total_interest_earned),
        delta=f"Takım giderlerinin %{interest_cover_pct:.0f}'ini karşıladı",
        delta_color="normal",
    )
    k2.metric(
        "🧭 Dış Parkur Geliri",
        _fmt_tl(dis_parkur_inc),
        delta="Kademe otobüs desteğinin ana kaynağı",
        delta_color="off",
    )
    k3.metric(
        "🎯 Tahmini Kalan Kasa",
        _fmt_tl(projected_after_pending),
        delta="Alacak - Verilecek sonrası",
        delta_color="off",
    )
    k4.metric(
        "👥 Havuzdaki Sporcu",
        f"{len(members)} kişi",
        delta=f"{len(kademeler)} aktif kademe",
        delta_color="off",
    )

    st.markdown("<div style='height: 6px;'></div>", unsafe_allow_html=True)

    tab_flow, tab_kademe, tab_members, tab_proj = st.tabs([
        "💰 Gelir & Gider Yapısı",
        "🏕️ Kademe Maliyetleri",
        "👥 Katılım & Tahsilat",
        "🔮 Sezon Sonu Projeksiyon",
    ])

    # ------------------------------------------------------------------ TAB 1: GELİR & GİDER YAPISI
    with tab_flow:
        inc_excl_devir = st.checkbox("Devredilen açılış parasını (136.128 TL) gelir dağılımı dışında tut", value=True, key="stats_excl_devir")

        # Income buckets (including Bank Net Interest!)
        inc_buckets = {
            "🏕️ Kademe Tahsilatları": 0.0,
            "🧭 Dış Parkur & Planlama": 0.0,
            "📈 Banka Net Faiz Geliri": float(total_interest_earned),
            "👕 Forma & Ürün Satışı": 0.0,
            "🎓 Dönem Aidatları": 0.0,
            "🛠️ Diğer Gelirler": 0.0,
        }
        if not inc_excl_devir:
            inc_buckets["💵 Devredilen Para"] = 0.0

        for t in txs:
            if t.get("type") != "Gelir":
                continue
            cn = _tr_low(t.get("category_name"))
            amt = float(t["amount"])
            if cn == "devredilen para":
                if not inc_excl_devir:
                    inc_buckets["💵 Devredilen Para"] += amt
            elif cn in KADEME_INC_SET:
                inc_buckets["🏕️ Kademe Tahsilatları"] += amt
            elif cn in DIS_PARKUR_SET:
                inc_buckets["🧭 Dış Parkur & Planlama"] += amt
            elif cn in FORMA_CAT_SET:
                inc_buckets["👕 Forma & Ürün Satışı"] += amt
            elif cn == "aidat":
                inc_buckets["🎓 Dönem Aidatları"] += amt
            else:
                inc_buckets["🛠️ Diğer Gelirler"] += amt

        exp_buckets = {}
        for t in txs:
            if t.get("type") != "Gider":
                continue
            lbl = f"{t.get('emoji', '')} {t.get('category_name', 'Diğer')}".strip()
            exp_buckets[lbl] = exp_buckets.get(lbl, 0.0) + float(t["amount"])

        c_left, c_right = st.columns(2, gap="large")
        with c_left:
            st.markdown("#### 🟢 Gelir Kaynakları Dağılımı")
            df_inc = pd.DataFrame([{"Kaynak": k, "Tutar": v} for k, v in inc_buckets.items() if v > 0]).sort_values("Tutar", ascending=False)
            if not df_inc.empty:
                tot_i = df_inc["Tutar"].sum()
                df_inc["Pay"] = df_inc["Tutar"] / tot_i * 100
                df_inc["Etiket"] = df_inc.apply(lambda r: f"{r['Tutar']:,.0f} TL (%{r['Pay']:.1f})", axis=1)
                bars = alt.Chart(df_inc).mark_bar(cornerRadiusEnd=6, color="#10B981").encode(
                    x=alt.X("Tutar:Q", title="Tutar (TL)"),
                    y=alt.Y("Kaynak:N", sort="-x", title=None),
                    tooltip=["Kaynak", alt.Tooltip("Tutar:Q", format=",.2f"), alt.Tooltip("Pay:Q", format=".1f")],
                )
                txt = bars.mark_text(align="left", dx=5, color="#E2E8F0", fontSize=11, fontWeight="bold").encode(text="Etiket:N")
                st.altair_chart(_style_chart((bars + txt).properties(height=270)), use_container_width=True)

        with c_right:
            st.markdown("#### 🔴 Gider Kalemleri Dağılımı")
            df_exp = pd.DataFrame([{"Kategori": k, "Tutar": v} for k, v in exp_buckets.items() if v > 0]).sort_values("Tutar", ascending=False)
            if not df_exp.empty:
                tot_e = df_exp["Tutar"].sum()
                df_exp["Pay"] = df_exp["Tutar"] / tot_e * 100
                df_exp["Etiket"] = df_exp.apply(lambda r: f"{r['Tutar']:,.0f} TL (%{r['Pay']:.1f})", axis=1)
                bars_e = alt.Chart(df_exp).mark_bar(cornerRadiusEnd=6, color="#EF4444").encode(
                    x=alt.X("Tutar:Q", title="Tutar (TL)"),
                    y=alt.Y("Kategori:N", sort="-x", title=None),
                    tooltip=["Kategori", alt.Tooltip("Tutar:Q", format=",.2f"), alt.Tooltip("Pay:Q", format=".1f")],
                )
                txt_e = bars_e.mark_text(align="left", dx=5, color="#E2E8F0", fontSize=11, fontWeight="bold").encode(text="Etiket:N")
                st.altair_chart(_style_chart((bars_e + txt_e).properties(height=270)), use_container_width=True)

        st.markdown("#### 📅 Aylık Gelir & Gider Trendi")
        monthly = {}
        for t in txs:
            if inc_excl_devir and _tr_low(t.get("category_name")) == "devredilen para":
                continue
            ym = str(t.get("date") or "")[:7]
            if len(ym) != 7:
                continue
            m = monthly.setdefault(ym, {"Gelir": 0.0, "Gider": 0.0})
            if t.get("type") == "Gelir":
                m["Gelir"] += float(t["amount"])
            else:
                m["Gider"] += float(t["amount"])
        if monthly:
            m_rows = []
            for ym in sorted(monthly.keys()):
                y, mo = ym.split("-")
                lbl = f"{MONTH_TR.get(mo, mo)} {y[2:]}"
                m_rows.append({"Ay": lbl, "Sıra": ym, "Tür": "Gelir", "Tutar": monthly[ym]["Gelir"]})
                m_rows.append({"Ay": lbl, "Sıra": ym, "Tür": "Gider", "Tutar": monthly[ym]["Gider"]})
            df_m = pd.DataFrame(m_rows)
            m_chart = (
                alt.Chart(df_m)
                .mark_bar(cornerRadiusTopLeft=5, cornerRadiusTopRight=5)
                .encode(
                    x=alt.X("Ay:N", sort=alt.SortField("Sıra"), title=None, axis=alt.Axis(labelAngle=0)),
                    xOffset="Tür:N",
                    y=alt.Y("Tutar:Q", title="Tutar (TL)"),
                    color=alt.Color("Tür:N", scale=alt.Scale(domain=["Gelir", "Gider"], range=["#10B981", "#EF4444"])),
                    tooltip=["Ay", "Tür", alt.Tooltip("Tutar:Q", format=",.2f")],
                )
                .properties(height=280)
            )
            st.altair_chart(_style_chart(m_chart), use_container_width=True)

    # ------------------------------------------------------------------ TAB 2: KADEME MALİYETLERİ
    with tab_kademe:
        st.markdown("#### 🏕️ Kademeler Arası Bütçe & Sporcu Başına Kulüp Desteği")
        st.caption("Her kademede sporculardan toplanan (veya beklenen) tutar ile toplam otel/otobüs/kahvaltı giderlerinin karşılaştırması.")

        k_rows = []
        for k in kademeler:
            k_name = k["name"]
            k_low = _tr_low(k_name)
            n_ath = len(k["member_ids"])
            linked = [f for f in fee_items if f.get("kademe_id") == k["id"]]
            exp_inc = col_inc = 0.0
            otel_inc = 0.0
            for f in linked:
                for a in fee_store.assignments(f["id"]):
                    amt = float(a.get("amount") or 0.0)
                    exp_inc += amt
                    if a.get("status") == "Ödendi":
                        col_inc += amt
                    if "otel" in _tr_low(f["name"]):
                        otel_inc += amt

            # Estimate or compute actual stage expense
            km = k.get("meta") or {}
            if km.get("bus_budget") or km.get("hotel_match_income"):
                stage_exp = (otel_inc if km.get("hotel_match_income") else float(km.get("hotel_budget") or 0.0)) + float(km.get("bus_budget") or 0.0)
                exp_mode = "Planlanan Bütçe"
            else:
                # Match actual expenses for Tokat (etc.)
                stage_exp = 0.0
                for t in txs:
                    if t.get("type") != "Gider" or not _is_kademe_tx(t):
                        continue
                    d_low = _tr_low(t.get("description"))
                    # Match stage keyword (e.g., "tokat" or dates in Nov for Tokat)
                    if "tokat" in k_low:
                        if "aydın" in d_low or "aydin" in d_low:
                            continue
                        stage_exp += float(t["amount"])
                    elif any(tok in d_low for tok in k_low.replace("(", " ").replace(")", " ").split() if len(tok) > 3 and tok != "kademe"):
                        stage_exp += float(t["amount"])
                exp_mode = "Gerçekleşen"

            net = exp_inc - stage_exp
            per_ath_support = abs(min(0.0, net)) / n_ath if n_ath > 0 else 0.0
            col_pct = (col_inc / exp_inc * 100.0) if exp_inc > 0 else 0.0
            k_rows.append({
                "Kademe": k_name,
                "Sporcu": n_ath,
                "Beklenen Gelir": exp_inc,
                "Toplanan": col_inc,
                "Tahsilat %": col_pct,
                "Toplam Gider": stage_exp,
                "Gider Türü": exp_mode,
                "Net Bilanço": net,
                "Sporcu Başı Destek": per_ath_support,
            })

        if k_rows:
            df_k = pd.DataFrame(k_rows)
            st.dataframe(
                df_k,
                column_config={
                    "Beklenen Gelir": st.column_config.NumberColumn(format="%.0f TL"),
                    "Toplanan": st.column_config.NumberColumn(format="%.0f TL"),
                    "Tahsilat %": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.0f%%"),
                    "Toplam Gider": st.column_config.NumberColumn(format="%.0f TL"),
                    "Net Bilanço": st.column_config.NumberColumn(format="%+.0f TL"),
                    "Sporcu Başı Destek": st.column_config.NumberColumn(format="%.0f TL/kişi"),
                },
                hide_index=True,
                use_container_width=True,
            )

            # Side-by-side Gelir vs Gider chart
            chart_rows = []
            for r in k_rows:
                chart_rows.append({"Kademe": r["Kademe"], "Kalem": "Beklenen Gelir", "Tutar": r["Beklenen Gelir"]})
                chart_rows.append({"Kademe": r["Kademe"], "Kalem": "Toplam Gider", "Tutar": r["Toplam Gider"]})
            k_ch = (
                alt.Chart(pd.DataFrame(chart_rows))
                .mark_bar(cornerRadiusTopLeft=6, cornerRadiusTopRight=6)
                .encode(
                    x=alt.X("Kademe:N", title=None, axis=alt.Axis(labelAngle=0)),
                    xOffset="Kalem:N",
                    y=alt.Y("Tutar:Q", title="Tutar (TL)"),
                    color=alt.Color("Kalem:N", scale=alt.Scale(domain=["Beklenen Gelir", "Toplam Gider"], range=["#10B981", "#EF4444"])),
                    tooltip=["Kademe", "Kalem", alt.Tooltip("Tutar:Q", format=",.0f")],
                )
                .properties(height=270)
            )
            st.altair_chart(_style_chart(k_ch), use_container_width=True)
        else:
            st.info("Henüz kademe kaydı yok.")

    # ------------------------------------------------------------------ TAB 3: KATILIM & TAHSİLAT
    with tab_members:
        st.markdown("#### 🎓 Aidat Tahsilat Oranı (Mezun vs Öğrenci)")
        aidat_fee = next((f for f in fee_items if "aidat" in _tr_low(f.get("name"))), None)
        if aidat_fee:
            a_rows = fee_store.assignments(aidat_fee["id"])
            mez = [r for r in a_rows if float(r["amount"]) >= 1000]
            ogr = [r for r in a_rows if float(r["amount"]) < 1000]
            mez_p = sum(1 for r in mez if r["status"] == "Ödendi")
            ogr_p = sum(1 for r in ogr if r["status"] == "Ödendi")
            c_m1, c_m2 = st.columns(2)
            with c_m1:
                pct_m = (mez_p / len(mez) * 100) if mez else 0
                st.metric("🎓 Mezun Aidat Ödeme", f"{mez_p} / {len(mez)} kişi", delta=f"%{pct_m:.0f} tahsilat", delta_color="off")
                st.progress(min(1.0, pct_m / 100.0))
            with c_m2:
                pct_o = (ogr_p / len(ogr) * 100) if ogr else 0
                st.metric("🎒 Öğrenci Aidat Ödeme", f"{ogr_p} / {len(ogr)} kişi", delta=f"%{pct_o:.0f} tahsilat", delta_color="off")
                st.progress(min(1.0, pct_o / 100.0))

        st.markdown("---")
        st.markdown("#### 🏅 Kademe Katılım & Aktiflik Özeti")
        mem_k_count = {m["id"]: 0 for m in members}
        mem_names = {m["id"]: m["name"] for m in members}
        for k in kademeler:
            for mid in k["member_ids"]:
                mem_k_count[mid] = mem_k_count.get(mid, 0) + 1

        both_k = [mem_names[mid] for mid, cnt in mem_k_count.items() if cnt >= 2 and mid in mem_names]
        one_k = [mem_names[mid] for mid, cnt in mem_k_count.items() if cnt == 1 and mid in mem_names]
        zero_k = [mem_names[mid] for mid, cnt in mem_k_count.items() if cnt == 0 and mid in mem_names]

        p1, p2, p3 = st.columns(3)
        p1.metric("🔥 Her İki Kademeye Gelenler", f"{len(both_k)} sporcu")
        p2.metric("🏕️ 1 Kademeye Gelenler", f"{len(one_k)} sporcu")
        p3.metric("👥 Henüz Kademeye Gelmeyenler", f"{len(zero_k)} sporcu")
        if both_k:
            st.caption("**Her iki kademeye (Tokat + Aydın) de katılanlar:** " + ", ".join(sorted(both_k)))

    # ------------------------------------------------------------------ TAB 4: SEZON SONU PROJEKSİYON
    with tab_proj:
        st.markdown("#### 🔮 Sezon Sonu Kasa Projeksiyonu (Bütçe Simülatörü)")
        st.caption("Mevcut kasa + tüm bekleyen alacaklar (Tokat, Aydın, Aidat, Formalar) - tüm bekleyen verilecekler (Aydın Otel+Otobüs dahil) baz alınarak sezon sonu kasası hesaplanır.")

        p_col1, p_col2, p_col3 = st.columns(3)
        p_col1.metric("🏦 Bugünkü Kasa", _fmt_tl(current_vault))
        p_col2.metric("🟢 + Tüm Bekleyen Alacak", _fmt_tl(total_receivable))
        p_col3.metric("🔴 - Tüm Bekleyen Verilecek", _fmt_tl(total_payable))

        st.markdown("---")
        s1, s2 = st.columns(2)
        with s1:
            k3_supp = st.number_input("3. Kademe Tahmini Kulüp Desteği (TL)", min_value=0.0, max_value=300000.0, value=45000.0, step=5000.0, key="proj_k3")
            k4_supp = st.number_input("4. Kademe Tahmini Kulüp Desteği (TL)", min_value=0.0, max_value=300000.0, value=45000.0, step=5000.0, key="proj_k4")
        with s2:
            future_int = st.number_input("Kalan Sezon Tahmini Faiz Geliri (TL)", min_value=0.0, max_value=200000.0, value=20000.0, step=2500.0, key="proj_int")
            future_open = st.number_input("ODTÜ OPEN / Dış Parkur Beklenen Net Gelir (TL)", min_value=0.0, max_value=300000.0, value=30000.0, step=5000.0, key="proj_open")

        season_end = projected_after_pending - k3_supp - k4_supp + future_int + future_open
        se_color = "#10B981" if season_end >= 50000 else ("#F59E0B" if season_end >= 0 else "#EF4444")
        st.markdown(
            f"""
            <div class="metric-card" style="margin-top:12px; padding:22px; text-align:center;">
                <div class="metric-title">🏁 TAHMİNİ SEZON SONU KASA BAKİYESİ</div>
                <div style="font-size:2.2rem; font-weight:900; color:{se_color}; margin:6px 0;">{season_end:,.2f} TL</div>
                <div class="metric-sub">
                    Aydın & Aidat Sonrası Baz: {projected_after_pending:,.0f} TL &nbsp;|&nbsp;
                    3.&4. Kademe: -{k3_supp + k4_supp:,.0f} TL &nbsp;|&nbsp;
                    Ek Faiz & Etkinlik: +{future_int + future_open:,.0f} TL
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
