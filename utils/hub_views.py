"""
ODTÜ Oryantiring Mali Yönetim Portalı — Kart Tabanlı Ana Sayfa ve Kategori Detay Görünümleri.

Ana Sayfa 4 Ana Kart:
  1. 🏕️ Kademeler (4 Kademe sezon takibi)
  2. 👕 Formalar (Tüm takım ürünleri & satışlar)
  3. 🏆 ODTÜ OPEN (Organizasyon bütçe modülü — hazır)
  4. 🏠 Takım Giderleri & Diğer (Takım Odası, Harita Çıktı, Evrak, Sosyal Medya, Piknik + Dış Parkur)

Ek Hızlı Modüller:
  - 🎓 Aidatlar (Öğrenci / Mezun dönem aidatı takibi)
  - 🤝 Borç & Alacak
  - 📑 Tüm İşlemler, Grafikler & Ayarlar
"""

import html as _html
import pandas as pd
import altair as alt
import streamlit as st

from utils.fees import (
    _fmt_tl,
    _match_tariff_label,
    _tariff_option_label,
    _rerun_fragment,
    _fragment,
    render_fees_page,
)

FORMA_CAT_NAMES = {
    "gri forma",
    "25. yıl forma",
    "kırmızı tişört",
    "yeni kırmızı tişört",
    "mor sweat",
    "lacivert tişört",
    "mavi eski forma",
    "trail forma",
}

FORMA_PRICE_HINTS = {
    "Gri Forma": 500.0,
    "25. Yıl Forma": 480.0,
    "Kırmızı Tişört": 370.0,
    "Mor Sweat": 700.0,
    "Lacivert Tişört": 280.0,
    "Mavi Eski Forma": 250.0,
    "Trail Forma": 200.0,
}

KADEME_INCOME_CATS = {"kademe otel", "kademe ulaşım", "kademe kahvaltı", "denizli kademesi"}
KADEME_EXPENSE_CATS = {"konaklama", "ulaşım"}
DIS_PARKUR_CATS = {"dış parkur geliri", "dış parkur planlama"}


def _tr_low(s: str) -> str:
    return str(s or "").replace("İ", "i").replace("I", "ı").strip().casefold()


def _is_forma_cat(name: str) -> bool:
    return _tr_low(name) in FORMA_CAT_NAMES


def _is_open_text(text: str) -> bool:
    low = _tr_low(text)
    return ("odtü open" in low) or ("odtu open" in low) or ("metu open" in low)


def _is_kademe_tx(tx: dict) -> bool:
    cname = _tr_low(tx.get("category_name") or "")
    desc = _tr_low(tx.get("description") or "")
    if "beynam" in desc or "antrenman" in desc:
        return False
    if cname in KADEME_INCOME_CATS or cname in KADEME_EXPENSE_CATS:
        return True
    if cname == "takımla yemek" and ("tokat" in desc or "kahvaltı restoran" in desc):
        return True
    return False


def _render_back_header(title: str, subtitle: str, nav_cb):
    c1, c2 = st.columns([1.2, 5.8])
    with c1:
        st.markdown("<div style='height: 6px;'></div>", unsafe_allow_html=True)
        if st.button("⬅️ Ana Sayfa", key=f"back_home_{title}", use_container_width=True):
            nav_cb("🏠 Ana Sayfa")
    with c2:
        st.markdown(
            f"<h1 style='margin: 0; padding: 0; font-size: 1.75rem;'>{title}</h1>"
            + (f"<div style='font-size: 0.84rem; color: #94A3B8; margin-top: 2px;'>{subtitle}</div>" if subtitle else ""),
            unsafe_allow_html=True,
        )
    st.markdown("<div style='height: 8px;'></div>", unsafe_allow_html=True)


def compute_hub_summaries(transactions, categories, debts, fee_store):
    """4 ana kart + Aidatlar + Borç özeti için canlı istatistikleri hesaplar."""
    txs = transactions or []
    debts = debts or []
    cats = categories or []

    fees_ok = False
    kademeler = []
    fee_items = []
    fee_debts_all = []
    try:
        fees_ok = fee_store.ensure()[0]
        if fees_ok:
            kademeler = fee_store.kademeler()
            fee_items = fee_store.fee_items()
            fee_debts_all = fee_store.get_fee_assignments_as_debts(categories=cats, only_pending=False)
    except Exception:
        fees_ok = False

    # 1. KADEMELER
    kademe_fee_ids = {f["id"] for f in fee_items if f.get("kademe_id") is not None}
    kademe_income = sum(float(t["amount"]) for t in txs if t.get("type") == "Gelir" and _is_kademe_tx(t))
    kademe_expense = sum(float(t["amount"]) for t in txs if t.get("type") == "Gider" and _is_kademe_tx(t))
    kademe_pending = sum(
        float(d["amount"])
        for d in fee_debts_all
        if d["status"] == "Bekliyor" and d["fee_item"]["id"] in kademe_fee_ids
    )
    kademe_collected_active = sum(
        float(d["amount"])
        for d in fee_debts_all
        if d["status"] == "Ödendi" and d["fee_item"]["id"] in kademe_fee_ids
    )

    # 2. FORMALAR
    forma_txs = [t for t in txs if t.get("type") == "Gelir" and _is_forma_cat(t.get("category_name"))]
    forma_income = sum(float(t["amount"]) for t in forma_txs)
    forma_pending_manual = sum(
        float(d["amount"])
        for d in debts
        if d.get("status") == "Bekliyor" and d.get("type") == "Alınacak" and _is_forma_cat(d.get("category_name"))
    )
    forma_pending_fees = sum(
        float(d["amount"])
        for d in fee_debts_all
        if d["status"] == "Bekliyor" and _is_forma_cat(d["fee_item"].get("name"))
    )
    forma_pending = forma_pending_manual + forma_pending_fees

    # 3. ODTÜ OPEN
    open_txs = [t for t in txs if _is_open_text(t.get("category_name")) or _is_open_text(t.get("description"))]
    open_income = sum(float(t["amount"]) for t in open_txs if t.get("type") == "Gelir")
    open_expense = sum(float(t["amount"]) for t in open_txs if t.get("type") == "Gider")
    open_cats = [c for c in cats if _is_open_text(c.get("name"))]

    # 4. TAKIM GİDERLERİ & DİĞER
    takim_gider_txs = [
        t for t in txs
        if t.get("type") == "Gider"
        and not _is_kademe_tx(t)
        and not _is_open_text(t.get("category_name"))
        and not _is_open_text(t.get("description"))
    ]
    takim_gider_total = sum(float(t["amount"]) for t in takim_gider_txs)
    dis_parkur_txs = [t for t in txs if t.get("type") == "Gelir" and _tr_low(t.get("category_name")) in DIS_PARKUR_CATS]
    dis_parkur_total = sum(float(t["amount"]) for t in dis_parkur_txs)

    # 5. AİDATLAR
    aidat_fee = next((f for f in fee_items if "aidat" in _tr_low(f.get("name"))), None)
    aidat_paid_cnt = 0
    aidat_total_cnt = 0
    aidat_collected = 0.0
    aidat_pending = 0.0
    if aidat_fee:
        aidat_asgs = [d for d in fee_debts_all if d["fee_item"]["id"] == aidat_fee["id"]]
        aidat_total_cnt = len(aidat_asgs)
        aidat_paid_cnt = sum(1 for d in aidat_asgs if d["status"] == "Ödendi")
        aidat_collected = sum(float(d["amount"]) for d in aidat_asgs if d["status"] == "Ödendi")
        aidat_pending = sum(float(d["amount"]) for d in aidat_asgs if d["status"] == "Bekliyor")

    return {
        "kademeler": kademeler,
        "kademe_count": len(kademeler),
        "kademe_income": kademe_income,
        "kademe_expense": kademe_expense,
        "kademe_collected_active": kademe_collected_active,
        "kademe_pending": kademe_pending,
        "forma_income": forma_income,
        "forma_count": len(forma_txs),
        "forma_pending": forma_pending,
        "open_txs": open_txs,
        "open_income": open_income,
        "open_expense": open_expense,
        "open_cats": open_cats,
        "takim_gider_txs": takim_gider_txs,
        "takim_gider_total": takim_gider_total,
        "dis_parkur_txs": dis_parkur_txs,
        "dis_parkur_total": dis_parkur_total,
        "aidat_fee": aidat_fee,
        "aidat_paid_cnt": aidat_paid_cnt,
        "aidat_total_cnt": aidat_total_cnt,
        "aidat_collected": aidat_collected,
        "aidat_pending": aidat_pending,
        "fee_debts_all": fee_debts_all,
        "fees_ok": fees_ok,
    }


def render_home_hub_cards(summary: dict, total_payable: float, total_receivable: float, tx_count: int, nav_cb):
    """Ana sayfadaki 4 ana modül kartını + 3 hızlı erişim kartını çizer."""
    st.markdown(
        """
        <style>
        .hub-card {
            background: var(--secondary-background-color, #1E293B);
            border: 1px solid rgba(148, 163, 184, 0.22);
            border-radius: 18px;
            padding: 20px 22px 16px 22px;
            position: relative;
            overflow: hidden;
            box-shadow: 0 6px 18px -6px rgba(0, 0, 0, 0.18);
            margin-bottom: 8px;
            min-height: 178px;
            display: flex;
            flex-direction: column;
            justify-content: space-between;
        }
        .hub-card::before {
            content: '';
            position: absolute;
            top: 0; left: 0; right: 0;
            height: 4px;
        }
        .hub-kademe::before { background: linear-gradient(90deg, #10B981, #3B82F6); }
        .hub-forma::before  { background: linear-gradient(90deg, #EF4444, #F59E0B); }
        .hub-open::before   { background: linear-gradient(90deg, #F59E0B, #8B5CF6); }
        .hub-takim::before  { background: linear-gradient(90deg, #06B6D4, #6366F1); }

        .hub-top {
            display: flex;
            justify-content: space-between;
            align-items: flex-start;
            gap: 10px;
            margin-bottom: 10px;
        }
        .hub-title {
            font-size: 1.18rem;
            font-weight: 800;
            color: var(--text-color, #F8FAFC);
            letter-spacing: -0.3px;
        }
        .hub-pill {
            font-size: 0.70rem;
            font-weight: 700;
            padding: 3px 10px;
            border-radius: 999px;
            white-space: nowrap;
            border: 1px solid rgba(148, 163, 184, 0.25);
            background: rgba(148, 163, 184, 0.10);
            color: #CBD5E1;
        }
        .hub-desc {
            font-size: 0.78rem;
            color: #94A3B8;
            line-height: 1.45;
            margin-bottom: 14px;
        }
        .hub-stats {
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 10px;
            padding-top: 10px;
            border-top: 1px solid rgba(148, 163, 184, 0.14);
        }
        .hub-stat-lbl {
            font-size: 0.67rem;
            text-transform: uppercase;
            letter-spacing: 0.7px;
            color: #94A3B8;
            font-weight: 700;
        }
        .hub-stat-val {
            font-size: 1.05rem;
            font-weight: 800;
            color: var(--text-color, #F8FAFC);
            margin-top: 2px;
        }
        .mini-strip-card {
            background: var(--secondary-background-color, #1E293B);
            border: 1px solid rgba(148, 163, 184, 0.18);
            border-radius: 14px;
            padding: 13px 16px;
            margin-bottom: 8px;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    k_names = [k["name"] for k in summary["kademeler"]]
    k_desc = " · ".join(k_names) if k_names else "Henüz kademe eklenmedi"
    if len(k_names) < 4:
        k_desc += f" · (+{4 - len(k_names)} planlanan)"

    # ROW 1: Card 1 (Kademeler) & Card 2 (Formalar)
    r1_c1, r1_c2 = st.columns(2, gap="medium")
    with r1_c1:
        st.markdown(
            f"""
            <div class="hub-card hub-kademe">
                <div>
                    <div class="hub-top">
                        <div class="hub-title">🏕️ Kademeler</div>
                        <span class="hub-pill" style="color:#10B981; border-color:rgba(16,185,129,0.35); background:rgba(16,185,129,0.10);">{summary['kademe_count']} / 4 Kademe</span>
                    </div>
                    <div class="hub-desc">{_html.escape(k_desc)}</div>
                </div>
                <div class="hub-stats">
                    <div>
                        <div class="hub-stat-lbl">Kademe Gelir / Gider</div>
                        <div class="hub-stat-val" style="color:#10B981;">+{summary['kademe_income']:,.0f} TL</div>
                        <div style="font-size:0.72rem; color:#EF4444; font-weight:600;">-{summary['kademe_expense']:,.0f} TL gider</div>
                    </div>
                    <div>
                        <div class="hub-stat-lbl">Bekleyen Tahsilat</div>
                        <div class="hub-stat-val" style="color:#F59E0B;">{summary['kademe_pending']:,.0f} TL</div>
                        <div style="font-size:0.72rem; color:#94A3B8;">Otel, ulaşım & kahvaltı</div>
                    </div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if st.button("🏕️ Kademe Detaylarını Gör →", key="hub_btn_kademeler", use_container_width=True, type="primary"):
            nav_cb("🏕️ Kademeler")

    with r1_c2:
        st.markdown(
            f"""
            <div class="hub-card hub-forma">
                <div>
                    <div class="hub-top">
                        <div class="hub-title">👕 Formalar</div>
                        <span class="hub-pill" style="color:#F59E0B; border-color:rgba(245,158,11,0.35); background:rgba(245,158,11,0.10);">7 Ürün Kalemi</span>
                    </div>
                    <div class="hub-desc">Gri, 25. Yıl, Kırmızı Tişört, Mor Sweat, Lacivert, Mavi Eski ve Trail forma satış & takip merkezi.</div>
                </div>
                <div class="hub-stats">
                    <div>
                        <div class="hub-stat-lbl">Toplam Satış Geliri</div>
                        <div class="hub-stat-val" style="color:#10B981;">+{summary['forma_income']:,.0f} TL</div>
                        <div style="font-size:0.72rem; color:#94A3B8;">{summary['forma_count']} tahsilat kaydı</div>
                    </div>
                    <div>
                        <div class="hub-stat-lbl">Bekleyen Forma Alacağı</div>
                        <div class="hub-stat-val" style="color:#F59E0B;">{summary['forma_pending']:,.0f} TL</div>
                        <div style="font-size:0.72rem; color:#94A3B8;">Ödeme bekleyen ürünler</div>
                    </div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if st.button("👕 Forma Detaylarını Gör →", key="hub_btn_formalar", use_container_width=True, type="primary"):
            nav_cb("👕 Formalar")

    st.markdown("<div style='height: 10px;'></div>", unsafe_allow_html=True)

    # ROW 2: Card 3 (ODTÜ OPEN) & Card 4 (Takım Giderleri & Diğer)
    r2_c1, r2_c2 = st.columns(2, gap="medium")
    with r2_c1:
        has_open_data = len(summary["open_txs"]) > 0
        open_pill = "🟢 Aktif" if has_open_data else "⏳ Hazır / Yakında"
        open_val_1 = f"+{summary['open_income']:,.0f} TL" if has_open_data else "Henüz başlamadı"
        open_val_2 = f"-{summary['open_expense']:,.0f} TL" if has_open_data else "Modül hazır"
        st.markdown(
            f"""
            <div class="hub-card hub-open">
                <div>
                    <div class="hub-top">
                        <div class="hub-title">🏆 ODTÜ OPEN</div>
                        <span class="hub-pill" style="color:#C084FC; border-color:rgba(192,132,252,0.35); background:rgba(139,92,246,0.12);">{open_pill}</span>
                    </div>
                    <div class="hub-desc">ODTÜ OPEN organizasyonunun kayıt gelirleri, sponsorluklar, harita/malzeme giderleri ve net bilançosu burada toplanacak.</div>
                </div>
                <div class="hub-stats">
                    <div>
                        <div class="hub-stat-lbl">Organizasyon Geliri</div>
                        <div class="hub-stat-val" style="color:#10B981;">{open_val_1}</div>
                    </div>
                    <div>
                        <div class="hub-stat-lbl">Organizasyon Gideri</div>
                        <div class="hub-stat-val" style="color:#A78BFA;">{open_val_2}</div>
                    </div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if st.button("🏆 ODTÜ OPEN Panelini Aç →", key="hub_btn_open", use_container_width=True):
            nav_cb("🏆 ODTÜ OPEN")

    with r2_c2:
        st.markdown(
            f"""
            <div class="hub-card hub-takim">
                <div>
                    <div class="hub-top">
                        <div class="hub-title">🏠 Takım Giderleri & Diğer</div>
                        <span class="hub-pill" style="color:#38BDF8; border-color:rgba(56,189,248,0.35); background:rgba(6,182,212,0.10);">{len(summary['takim_gider_txs'])} Gider</span>
                    </div>
                    <div class="hub-desc">Takım Odası, Harita Çıktı, Evrak İşleri, Sosyal Medya, Piknik/Yemek ve Dışarı Açık Parkur gelirleri.</div>
                </div>
                <div class="hub-stats">
                    <div>
                        <div class="hub-stat-lbl">Toplam Takım Gideri</div>
                        <div class="hub-stat-val" style="color:#EF4444;">-{summary['takim_gider_total']:,.0f} TL</div>
                        <div style="font-size:0.72rem; color:#94A3B8;">Kademe dışı giderler</div>
                    </div>
                    <div>
                        <div class="hub-stat-lbl">Dış Parkur Geliri</div>
                        <div class="hub-stat-val" style="color:#10B981;">+{summary['dis_parkur_total']:,.0f} TL</div>
                        <div style="font-size:0.72rem; color:#94A3B8;">Açık parkur & planlama</div>
                    </div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if st.button("🏠 Takım Giderleri & Diğer Detaylar →", key="hub_btn_takim", use_container_width=True, type="primary"):
            nav_cb("🏠 Takım Giderleri")

    # ROW 3: Compact secondary strip (Aidatlar · Borç & Alacak · İşlemler & Ayarlar)
    st.markdown("<div style='height: 16px;'></div>", unsafe_allow_html=True)
    s1, s2, s3 = st.columns(3, gap="medium")
    with s1:
        st.markdown(
            f"""
            <div class="mini-strip-card">
                <div style="font-weight:700; font-size:0.92rem;">🎓 Dönem Aidatları</div>
                <div style="font-size:0.76rem; color:#94A3B8; margin-top:3px;">
                    <b style="color:#10B981;">{summary['aidat_paid_cnt']}/{summary['aidat_total_cnt']}</b> ödedi ·
                    <b style="color:#F59E0B;">{summary['aidat_pending']:,.0f} TL</b> bekliyor
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if st.button("🎓 Aidat Takibine Git", key="hub_btn_aidat", use_container_width=True):
            nav_cb("🎓 Aidatlar")

    with s2:
        st.markdown(
            f"""
            <div class="mini-strip-card">
                <div style="font-weight:700; font-size:0.92rem;">🤝 Borç & Alacak</div>
                <div style="font-size:0.76rem; color:#94A3B8; margin-top:3px;">
                    Alınacak: <b style="color:#10B981;">{total_receivable:,.0f} TL</b> ·
                    Verilecek: <b style="color:#EF4444;">{total_payable:,.0f} TL</b>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if st.button("🤝 Borç & Alacak'a Git", key="hub_btn_borc", use_container_width=True):
            nav_cb("🤝 Borç & Alacak")

    with s3:
        st.markdown(
            f"""
            <div class="mini-strip-card">
                <div style="font-weight:700; font-size:0.92rem;">📑 İşlemler, Grafikler & Rapor</div>
                <div style="font-size:0.76rem; color:#94A3B8; margin-top:3px;">
                    {tx_count} toplam kayıt · Kasa/faiz grafikleri · Excel & yedek
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if st.button("📑 İşlemler & Ayarlar'a Git", key="hub_btn_more", use_container_width=True):
            nav_cb("📑 İşlemler & Ayarlar")


# =========================================================================
# 1. KADEMELER DETAIL VIEW
# =========================================================================
def render_kademeler_hub_view(fee_store, categories, transactions, invalidate_cb, today_date, nav_cb):
    _render_back_header(
        "🏕️ Kademeler (4 Kademe Sezon Takibi)",
        "Her kademenin kafile listesi, ücret tarifeleri, ödeme durumu ve gelir/gider bilançosu.",
        nav_cb,
    )

    kademeler = fee_store.kademeler() if fee_store.ensure()[0] else []
    fee_items = fee_store.fee_items() if fee_store.ensure()[0] else []
    txs = transactions or []

    # 4-Stage Visual Slot Cards
    cols = st.columns(4)
    for idx in range(4):
        with cols[idx]:
            if idx < len(kademeler):
                k = kademeler[idx]
                linked = [f for f in fee_items if f.get("kademe_id") == k["id"]]
                exp_tot = col_tot = 0.0
                for f in linked:
                    for a in fee_store.assignments(f["id"]):
                        amt = float(a.get("amount") or 0.0)
                        exp_tot += amt
                        if a.get("status") == "Ödendi":
                            col_tot += amt
                rem = max(0.0, exp_tot - col_tot)
                km = k.get("meta") or {}
                budget_line = ""
                if km.get("bus_budget") or km.get("hotel_match_income"):
                    o_inc = sum(
                        float(a.get("amount") or 0.0)
                        for f in linked if ("otel" in (f["name"] or "").lower() or "konaklama" in (f["name"] or "").lower())
                        for a in fee_store.assignments(f["id"])
                    )
                    tot_b_exp = (o_inc if km.get("hotel_match_income") else float(km.get("hotel_budget") or 0.0)) + float(km.get("bus_budget") or 0.0)
                    est_n = exp_tot - tot_b_exp
                    budget_line = f"<div style='font-size:0.72rem; color:#EF4444; font-weight:700; margin-top:3px;'>Tahmini net: {est_n:+,.0f} TL</div>"
                st.markdown(
                    f"""
                    <div class="metric-card" style="text-align:left; padding:14px 16px; min-height:132px;">
                        <div style="font-size:0.72rem; color:#10B981; font-weight:700; text-transform:uppercase;">● AKTİF KADEME</div>
                        <div style="font-size:1.0rem; font-weight:800; margin:4px 0 6px 0;">{_html.escape(k['name'])}</div>
                        <div style="font-size:0.75rem; color:#94A3B8;">👥 {len(k['member_ids'])} sporcu · 🧾 {len(linked)} kalem</div>
                        <div style="font-size:0.78rem; margin-top:6px;">
                            <span style="color:#10B981; font-weight:700;">+{col_tot:,.0f} TL</span>
                            <span style="color:#64748B;"> / </span>
                            <span style="color:#F59E0B; font-weight:700;">{rem:,.0f} TL kalan</span>
                        </div>
                        {budget_line}
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            else:
                st.markdown(
                    f"""
                    <div class="metric-card" style="text-align:left; padding:14px 16px; min-height:126px; opacity:0.65; border-style:dashed;">
                        <div style="font-size:0.72rem; color:#94A3B8; font-weight:700; text-transform:uppercase;">○ PLANLANAN</div>
                        <div style="font-size:1.0rem; font-weight:800; margin:4px 0 6px 0;">{idx+1}. Kademe</div>
                        <div style="font-size:0.75rem; color:#94A3B8;">Tarih & ücretler belli olunca eklenecek</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

    st.markdown("<div style='height: 10px;'></div>", unsafe_allow_html=True)

    # Interactive Stage & Payment Manager (reuses full proven FeeStore UI)
    render_fees_page(fee_store, categories, invalidate_cb, today_date, default_tab="kademeler", transactions=txs)

    # Collapsible Stage Expenses Table (Konaklama, Ulaşım, Tokat Kahvaltı Restoranı)
    kademe_exp_txs = [t for t in txs if t.get("type") == "Gider" and _is_kademe_tx(t)]
    if kademe_exp_txs:
        st.markdown("<div style='height: 8px;'></div>", unsafe_allow_html=True)
        tot_k_exp = sum(float(t["amount"]) for t in kademe_exp_txs)
        with st.expander(f"🧾 Kademe Gider Dökümü — Toplam {tot_k_exp:,.2f} TL ({len(kademe_exp_txs)} ödeme)", expanded=False):
            df_ke = pd.DataFrame([
                {
                    "Tarih": t["date"],
                    "Kategori": f"{t.get('emoji', '')} {t.get('category_name', '')}".strip(),
                    "Tutar (TL)": float(t["amount"]),
                    "Açıklama": (t.get("description") or "").split(" · EFT")[0],
                }
                for t in kademe_exp_txs
            ])
            st.dataframe(
                df_ke,
                column_config={"Tutar (TL)": st.column_config.NumberColumn(format="%.2f TL")},
                hide_index=True,
                use_container_width=True,
            )


# =========================================================================
# 2. FORMALAR DETAIL VIEW
# =========================================================================
def render_formalar_hub_view(fee_store, categories, transactions, debts, invalidate_cb, today_date, nav_cb):
    _render_back_header(
        "👕 Formalar & Takım Ürünleri",
        "Tüm takım formalarının satış gelirleri, ürün bazlı dağılımı ve ödeme bekleyen kayıtlar.",
        nav_cb,
    )

    txs = transactions or []
    debts = debts or []
    forma_txs = [t for t in txs if t.get("type") == "Gelir" and _is_forma_cat(t.get("category_name"))]
    forma_pending_debts = [
        d for d in debts
        if d.get("status") == "Bekliyor" and d.get("type") == "Alınacak" and _is_forma_cat(d.get("category_name"))
    ]
    fee_debts_forma = []
    try:
        if fee_store.ensure()[0]:
            all_fd = fee_store.get_fee_assignments_as_debts(categories=categories, only_pending=True)
            fee_debts_forma = [d for d in all_fd if _is_forma_cat(d["fee_item"].get("name"))]
    except Exception:
        fee_debts_forma = []

    tot_sales = sum(float(t["amount"]) for t in forma_txs)
    tot_pending = sum(float(d["amount"]) for d in forma_pending_debts) + sum(float(d["amount"]) for d in fee_debts_forma)

    k1, k2, k3 = st.columns(3)
    k1.metric("💰 Toplam Forma Geliri", _fmt_tl(tot_sales))
    k2.metric("🧾 Tahsilat Kaydı", f"{len(forma_txs)} işlem")
    k3.metric("⏳ Bekleyen Forma Alacağı", _fmt_tl(tot_pending))

    # Build product summary
    prod_rows = []
    for pname, unit_p in FORMA_PRICE_HINTS.items():
        p_txs = [t for t in forma_txs if _tr_low(t.get("category_name")) == _tr_low(pname)]
        p_col = sum(float(t["amount"]) for t in p_txs)
        p_pend = sum(float(d["amount"]) for d in forma_pending_debts if _tr_low(d.get("category_name")) == _tr_low(pname))
        p_pend += sum(float(d["amount"]) for d in fee_debts_forma if _tr_low(d["fee_item"].get("name")) == _tr_low(pname))
        est_qty = int(round(p_col / unit_p)) if unit_p > 0 else 0
        prod_rows.append({
            "Ürün": f"👕 {pname}",
            "Birim Fiyat": unit_p,
            "Satılan Adet": est_qty,
            "Tahsil Edilen": p_col,
            "Bekleyen Borç": p_pend,
        })

    tab_ov, tab_buyers, tab_pending = st.tabs([
        "📊 Ürün Bazlı Özet",
        f"👥 Alan Sporcular ({len(forma_txs)})",
        f"⏳ Bekleyenler ({len(forma_pending_debts) + len(fee_debts_forma)})",
    ])

    with tab_ov:
        df_prod = pd.DataFrame(prod_rows)
        st.dataframe(
            df_prod,
            column_config={
                "Birim Fiyat": st.column_config.NumberColumn(format="%.0f TL"),
                "Tahsil Edilen": st.column_config.NumberColumn(format="%.2f TL"),
                "Bekleyen Borç": st.column_config.NumberColumn(format="%.2f TL"),
            },
            hide_index=True,
            use_container_width=True,
        )
        df_nz = df_prod[df_prod["Tahsil Edilen"] > 0]
        if not df_nz.empty:
            chart = (
                alt.Chart(df_nz)
                .mark_bar(cornerRadiusEnd=6, color="#F59E0B")
                .encode(
                    x=alt.X("Tahsil Edilen:Q", title="Gelir (TL)"),
                    y=alt.Y("Ürün:N", sort="-x", title=None),
                    tooltip=["Ürün", "Satılan Adet", "Tahsil Edilen"],
                )
                .properties(height=240)
            )
            st.altair_chart(chart, use_container_width=True)

    with tab_buyers:
        f_search = st.text_input("🔍 Sporcu veya Ürün Ara", placeholder="Örn: Berkay, Gri Forma...", key="forma_buyer_search").strip().casefold()
        shown = [
            t for t in forma_txs
            if not f_search
            or f_search in (t.get("description") or "").casefold()
            or f_search in (t.get("category_name") or "").casefold()
        ]
        if not shown:
            st.info("Eşleşen forma satışı bulunamadı.")
        else:
            df_b = pd.DataFrame([
                {
                    "Tarih": t["date"],
                    "Ürün": t.get("category_name", ""),
                    "Tutar (TL)": float(t["amount"]),
                    "Sporcu / Detay": (t.get("description") or "").split(" · EFT")[0],
                }
                for t in shown
            ])
            st.dataframe(
                df_b,
                column_config={"Tutar (TL)": st.column_config.NumberColumn(format="%.2f TL")},
                hide_index=True,
                use_container_width=True,
            )

    with tab_pending:
        if not forma_pending_debts and not fee_debts_forma:
            st.success("🎉 Ödeme bekleyen forma kaydı bulunmuyor!")
        else:
            for d in forma_pending_debts:
                st.warning(f"👕 **{d['name']}** — {d.get('category_name', 'Forma')} · **{float(d['amount']):,.2f} TL** *(Borç & Alacak'ta kayıtlı)*")
            for d in fee_debts_forma:
                st.info(f"💳 **{d['name']}** — {d['fee_name']} · **{float(d['amount']):,.2f} TL**")
            if st.button("🤝 Borç & Alacak Sayfasında Yönet", key="forma_goto_debts"):
                nav_cb("🤝 Borç & Alacak")


# =========================================================================
# 3. ODTÜ OPEN DETAIL VIEW
# =========================================================================
def render_odtu_open_hub_view(categories, transactions, add_category_cb, nav_cb):
    _render_back_header(
        "🏆 ODTÜ OPEN",
        "ODTÜ OPEN yarışmasının bütçe, katılım gelirleri, sponsorluk ve organizasyon giderleri merkezi.",
        nav_cb,
    )

    txs = transactions or []
    open_txs = [t for t in txs if _is_open_text(t.get("category_name")) or _is_open_text(t.get("description"))]
    open_cats = [c for c in (categories or []) if _is_open_text(c.get("name"))]

    if open_txs:
        inc = sum(float(t["amount"]) for t in open_txs if t.get("type") == "Gelir")
        exp = sum(float(t["amount"]) for t in open_txs if t.get("type") == "Gider")
        m1, m2, m3 = st.columns(3)
        m1.metric("💰 ODTÜ OPEN Geliri", _fmt_tl(inc))
        m2.metric("💸 ODTÜ OPEN Gideri", _fmt_tl(exp))
        m3.metric("⚖️ Net Bilanço", _fmt_tl(inc - exp))
        df_o = pd.DataFrame([
            {
                "Tarih": t["date"],
                "Tür": t["type"],
                "Kategori": t.get("category_name", ""),
                "Tutar (TL)": float(t["amount"]),
                "Açıklama": (t.get("description") or "").split(" · EFT")[0],
            }
            for t in open_txs
        ])
        st.dataframe(df_o, column_config={"Tutar (TL)": st.column_config.NumberColumn(format="%.2f TL")}, hide_index=True, use_container_width=True)
    else:
        st.markdown(
            """
            <div class="hub-card hub-open" style="min-height:auto; padding:24px;">
                <div style="font-size:1.15rem; font-weight:800; margin-bottom:8px;">🚀 ODTÜ OPEN Modülü Hazır</div>
                <div style="color:#94A3B8; font-size:0.88rem; line-height:1.6;">
                    Henüz ODTÜ OPEN'a ait bir gelir veya gider kaydı bulunmuyor. Yarışma hazırlıkları başladığında
                    hesap özetlerindeki tüm ODTÜ OPEN hareketleri otomatik olarak bu panelde toplanacak:
                </div>
                <div style="display:grid; grid-template-columns:repeat(auto-fit, minmax(180px, 1fr)); gap:10px; margin-top:14px;">
                    <div style="padding:10px 12px; border-radius:10px; background:rgba(16,185,129,0.08); border:1px solid rgba(16,185,129,0.22);">
                        <b>🎟️ Kayıt & Katılım</b><div style="font-size:0.75rem; color:#94A3B8;">Bireysel & kulüp kayıt gelirleri</div>
                    </div>
                    <div style="padding:10px 12px; border-radius:10px; background:rgba(59,130,246,0.08); border:1px solid rgba(59,130,246,0.22);">
                        <b>🤝 Sponsorluk</b><div style="font-size:0.75rem; color:#94A3B8;">Destek & malzeme sponsorları</div>
                    </div>
                    <div style="padding:10px 12px; border-radius:10px; background:rgba(245,158,11,0.08); border:1px solid rgba(245,158,11,0.22);">
                        <b>🗺️ Harita & Parkur</b><div style="font-size:0.75rem; color:#94A3B8;">Harita baskı, kontrol & çip giderleri</div>
                    </div>
                    <div style="padding:10px 12px; border-radius:10px; background:rgba(139,92,246,0.08); border:1px solid rgba(139,92,246,0.22);">
                        <b>🏅 Ödül & İkram</b><div style="font-size:0.75rem; color:#94A3B8;">Madalya, kupa, su ve alan giderleri</div>
                    </div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    if not open_cats:
        st.markdown("<div style='height:8px;'></div>", unsafe_allow_html=True)
        if st.button("➕ ODTÜ OPEN Gelir & Gider Kategorilerini Şimdiden Oluştur", key="btn_init_odtu_open", type="primary"):
            add_category_cb("ODTÜ OPEN Gelir", "🏆", "#10B981", "Gelir")
            add_category_cb("ODTÜ OPEN Gider", "🏆", "#8B5CF6", "Gider")
            st.toast("✅ ODTÜ OPEN Gelir ve Gider kategorileri oluşturuldu!")
            st.rerun()
    else:
        st.caption("Kayıtlı ODTÜ OPEN kategorileri: " + ", ".join(f"{c['emoji']} {c['name']} ({c['type']})" for c in open_cats))


# =========================================================================
# 4. TAKIM GİDERLERİ & DİĞER DETAIL VIEW
# =========================================================================
def render_takim_giderleri_hub_view(categories, transactions, nav_cb):
    _render_back_header(
        "🏠 Takım Giderleri & Diğer Hareketler",
        "Takım Odası, Harita Çıktı, Evrak İşleri, Sosyal Medya, Piknik/Yemek ve Dışarı Açık Parkur özeti.",
        nav_cb,
    )

    txs = transactions or []
    exp_txs = [
        t for t in txs
        if t.get("type") == "Gider"
        and not _is_kademe_tx(t)
        and not _is_open_text(t.get("category_name"))
        and not _is_open_text(t.get("description"))
    ]
    other_inc_txs = [
        t for t in txs
        if t.get("type") == "Gelir"
        and not _is_kademe_tx(t)
        and not _is_forma_cat(t.get("category_name"))
        and _tr_low(t.get("category_name")) not in {"aidat", "devredilen para"}
        and not _is_open_text(t.get("category_name"))
    ]

    tot_exp = sum(float(t["amount"]) for t in exp_txs)
    tot_other_inc = sum(float(t["amount"]) for t in other_inc_txs)

    m1, m2, m3 = st.columns(3)
    m1.metric("💸 Toplam Takım Gideri", _fmt_tl(tot_exp), delta=f"{len(exp_txs)} harcama", delta_color="off")
    m2.metric("🧭 Dış Parkur & Diğer Gelirler", _fmt_tl(tot_other_inc), delta=f"{len(other_inc_txs)} kayıt", delta_color="off")
    m3.metric("⚖️ Net (Dış Gelir - Takım Gideri)", _fmt_tl(tot_other_inc - tot_exp))

    tab_gider, tab_gelir = st.tabs([
        f"💸 Takım Giderleri ({len(exp_txs)})",
        f"🧭 Dış Parkur & Diğer Gelirler ({len(other_inc_txs)})",
    ])

    with tab_gider:
        if not exp_txs:
            st.info("Bu grupta gider kaydı yok.")
        else:
            grouped = {}
            for t in exp_txs:
                cname = f"{t.get('emoji', '')} {t.get('category_name', 'Diğer')}".strip()
                grouped.setdefault(cname, []).append(t)
            sum_rows = sorted(
                [{"Kategori": k, "İşlem Sayısı": len(v), "Toplam (TL)": sum(float(x["amount"]) for x in v)} for k, v in grouped.items()],
                key=lambda r: -r["Toplam (TL)"],
            )
            c_tbl, c_ch = st.columns([1.2, 1])
            with c_tbl:
                st.dataframe(
                    pd.DataFrame(sum_rows),
                    column_config={"Toplam (TL)": st.column_config.NumberColumn(format="%.2f TL")},
                    hide_index=True,
                    use_container_width=True,
                )
            with c_ch:
                chart = (
                    alt.Chart(pd.DataFrame(sum_rows))
                    .mark_bar(cornerRadiusEnd=6, color="#EF4444")
                    .encode(
                        x=alt.X("Toplam (TL):Q", title="Tutar (TL)"),
                        y=alt.Y("Kategori:N", sort="-x", title=None),
                        tooltip=["Kategori", "İşlem Sayısı", "Toplam (TL)"],
                    )
                    .properties(height=230)
                )
                st.altair_chart(chart, use_container_width=True)

            pick_cat = st.selectbox("📂 Detayını görmek istediğiniz gider kategorisi", ["Tümü"] + [r["Kategori"] for r in sum_rows], key="takim_exp_cat_pick")
            shown = exp_txs if pick_cat == "Tümü" else grouped.get(pick_cat, [])
            with st.expander(f"📋 Seçili Harcama Detayları ({len(shown)} kayıt)", expanded=True):
                df_e = pd.DataFrame([
                    {
                        "Tarih": t["date"],
                        "Kategori": f"{t.get('emoji', '')} {t.get('category_name', '')}".strip(),
                        "Tutar (TL)": float(t["amount"]),
                        "Açıklama": (t.get("description") or "").split(" · EFT")[0],
                    }
                    for t in shown
                ])
                st.dataframe(df_e, column_config={"Tutar (TL)": st.column_config.NumberColumn(format="%.2f TL")}, hide_index=True, use_container_width=True)

    with tab_gelir:
        if not other_inc_txs:
            st.info("Bu grupta gelir kaydı yok.")
        else:
            grouped_i = {}
            for t in other_inc_txs:
                cname = f"{t.get('emoji', '')} {t.get('category_name', 'Diğer')}".strip()
                grouped_i.setdefault(cname, []).append(t)
            i_rows = sorted(
                [{"Kategori": k, "Kayıt": len(v), "Toplam (TL)": sum(float(x["amount"]) for x in v)} for k, v in grouped_i.items()],
                key=lambda r: -r["Toplam (TL)"],
            )
            st.dataframe(
                pd.DataFrame(i_rows),
                column_config={"Toplam (TL)": st.column_config.NumberColumn(format="%.2f TL")},
                hide_index=True,
                use_container_width=True,
            )
            with st.expander(f"📋 Tüm Dış Parkur & Diğer Gelir Kayıtları ({len(other_inc_txs)})", expanded=False):
                df_i = pd.DataFrame([
                    {
                        "Tarih": t["date"],
                        "Kategori": f"{t.get('emoji', '')} {t.get('category_name', '')}".strip(),
                        "Tutar (TL)": float(t["amount"]),
                        "Açıklama": (t.get("description") or "").split(" · EFT")[0],
                    }
                    for t in other_inc_txs
                ])
                st.dataframe(df_i, column_config={"Tutar (TL)": st.column_config.NumberColumn(format="%.2f TL")}, hide_index=True, use_container_width=True)


# =========================================================================
# 5. AİDATLAR DETAIL VIEW
# =========================================================================
@_fragment
def render_aidatlar_hub_view(fee_store, categories, invalidate_cb, today_date, nav_cb):
    _render_back_header(
        "🎓 Dönem Aidatları",
        "Öğrenci (500 TL) ve Mezun (1.600 TL) aidat takibi — tablodan tek tıkla tarife değiştirip ödeme işaretleyebilirsiniz.",
        nav_cb,
    )

    if not fee_store.ensure()[0]:
        st.error("Aidat verilerine ulaşılamadı.")
        return

    aidat_fee = next((f for f in fee_store.fee_items() if "aidat" in _tr_low(f.get("name"))), None)
    if not aidat_fee:
        st.info("Henüz aidat kalemi oluşturulmamış.")
        return

    tariffs = aidat_fee.get("tariffs") or [{"name": "Öğrenci", "amount": 500.0}, {"name": "Mezun", "amount": 1600.0}]
    rows = fee_store.assignments(aidat_fee["id"])
    paid_rows = [r for r in rows if r["status"] == "Ödendi"]
    unpaid_rows = [r for r in rows if r["status"] != "Ödendi"]
    mezun_cnt = sum(1 for r in rows if float(r["amount"]) >= 1000)
    ogr_cnt = len(rows) - mezun_cnt
    tot_col = sum(float(r["amount"]) for r in paid_rows)
    tot_rem = sum(float(r["amount"]) for r in unpaid_rows)

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("👥 Ödeyen", f"{len(paid_rows)} / {len(rows)}")
    c2.metric("💰 Toplanan", _fmt_tl(tot_col))
    c3.metric("⏳ Kalan Aidat", _fmt_tl(tot_rem))
    c4.metric("🎓 Tarife Dağılımı", f"{mezun_cnt} Mezun · {ogr_cnt} Öğr.")

    f1, f2, f3, f4 = st.columns([2, 1.5, 1.5, 1.4])
    a_search = f1.text_input("🔍 Sporcu Ara", placeholder="İsim yaz...", key="aidat_hub_search", label_visibility="collapsed").strip().casefold()
    a_status = f2.selectbox("Durum", ["Tümü", "Ödemeyenler", "Ödeyenler"], key="aidat_hub_status", label_visibility="collapsed")
    a_role = f3.selectbox("Tarife", ["Tüm Tarifeler", "Mezun (1.600 TL)", "Öğrenci (500 TL)"], key="aidat_hub_role", label_visibility="collapsed")
    with f4:
        with st.popover("📋 WhatsApp Listesi", use_container_width=True):
            if not unpaid_rows:
                st.success("🎉 Herkes aidatını ödemiş!")
            else:
                wa_lines = [f"🎓 *{aidat_fee['name']} — Ödeme Bekleyenler ({len(unpaid_rows)} kişi)*", ""]
                for idx_u, u in enumerate(unpaid_rows, 1):
                    r_lbl = "Mezun" if float(u["amount"]) >= 1000 else "Öğrenci"
                    wa_lines.append(f"{idx_u}. {u['member_name']} ({r_lbl} — {_fmt_tl(u['amount'])})")
                wa_lines.extend(["", f"💰 Toplam Kalan: *{_fmt_tl(tot_rem)}*"])
                st.code("\n".join(wa_lines), language=None)

    shown = []
    for r in rows:
        if a_search and a_search not in (r.get("member_name") or "").casefold():
            continue
        if a_status == "Ödemeyenler" and r["status"] == "Ödendi":
            continue
        if a_status == "Ödeyenler" and r["status"] != "Ödendi":
            continue
        if a_role.startswith("Mezun") and float(r["amount"]) < 1000:
            continue
        if a_role.startswith("Öğrenci") and float(r["amount"]) >= 1000:
            continue
        shown.append(r)

    if not shown:
        st.info("Filtreye uyan sporcu bulunamadı.")
        return

    tariff_opts = [_tariff_option_label(t) for t in tariffs]
    tariff_by_lbl = {_tariff_option_label(t): float(t["amount"]) for t in tariffs}
    df_a = pd.DataFrame([
        {
            "_id": r["id"],
            "Sporcu": r["member_name"],
            "Tarife": _match_tariff_label(r["amount"], tariffs),
            "Tutar": float(r["amount"]),
            "Ödedi": r["status"] == "Ödendi",
            "Tarih": pd.to_datetime(r["paid_date"]).date() if r.get("paid_date") else None,
        }
        for r in shown
    ])

    edited = st.data_editor(
        df_a,
        key=f"aidat_hub_ed_{a_status}_{a_role}_{a_search}",
        hide_index=True,
        use_container_width=True,
        disabled=["_id", "Sporcu", "Tutar"],
        column_order=["Sporcu", "Tarife", "Tutar", "Ödedi", "Tarih"],
        column_config={
            "_id": None,
            "Sporcu": st.column_config.TextColumn("Sporcu"),
            "Tarife": st.column_config.SelectboxColumn("Tarife", options=tariff_opts, required=True),
            "Tutar": st.column_config.NumberColumn("Tutar", format="%.0f TL"),
            "Ödedi": st.column_config.CheckboxColumn("Ödedi"),
            "Tarih": st.column_config.DateColumn("Ödeme Tarihi", format="YYYY-MM-DD"),
        },
    )

    by_id = {r["id"]: r for r in shown}
    changed = False
    tx_changed = False
    for _, er in edited.iterrows():
        orig = by_id[int(er["_id"])]
        was_paid = orig["status"] == "Ödendi"
        now_paid = bool(er["Ödedi"])
        new_lbl = er["Tarife"]
        new_amt = tariff_by_lbl.get(new_lbl, float(orig["amount"]))
        orig_amt = float(orig["amount"])
        amt_ch = abs(new_amt - orig_amt) >= 0.01

        d_val = er["Tarih"]
        d_str = d_val.strftime("%Y-%m-%d") if pd.notna(d_val) else today_date.strftime("%Y-%m-%d")

        if amt_ch and not now_paid and not was_paid:
            fee_store.set_assignment_amount(orig, new_amt)
            changed = True
        elif not was_paid and now_paid:
            fee_store.mark_paid(orig, aidat_fee, orig["member_name"], date_str=d_str, override_amount=new_amt)
            changed = True
            tx_changed = True
        elif was_paid and not now_paid:
            fee_store.unmark_paid(orig)
            changed = True
            tx_changed = True
        elif was_paid and now_paid:
            if amt_ch:
                fee_store.set_assignment_amount(orig, new_amt)
                changed = True
                tx_changed = True
            if d_str != orig.get("paid_date"):
                fee_store.set_paid_date(orig, d_str)
                changed = True
                tx_changed = True

    if changed:
        if tx_changed:
            invalidate_cb()
        st.toast("✅ Aidat tablosu güncellendi.")
        _rerun_fragment()
