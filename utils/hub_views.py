"""
ODTÜ Oryantiring Mali Yönetim Portalı — Kart Tabanlı Ana Sayfa ve Kategori Detay Görünümleri.

Ana Sayfa 4 Ana Kart:
  1. 🏕️ Kademeler (4 Kademe sezon takibi + canlı tahsilat çubukları & bütçe tahmini)
  2. 👕 Formalar (Adet/Ciro analizi, sahiplik oranı, XS-XL stok takibi & ön talep)
  3. 🏆 ODTÜ OPEN (Organizasyon bütçe modülü — hazır)
  4. 🏠 Takım Giderleri & Diğer (Takım Odası, Harita Çıktı, Evrak, Sosyal Medya, Antrenman + Dış Parkur)

Alttaki 4 Hızlı Modül:
  - 🎓 Aidatlar (canlı doluluk çubuğu ile)
  - 🤝 Borç & Alacak
  - 📊 Genel İstatistikler
  - 📑 İşlemler & Ayarlar
"""

import html as _html
from collections import Counter
from itertools import combinations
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

FORMA_SIZES = ["XS", "S", "M", "L", "XL"]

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


def _style_dark_chart(chart: alt.Chart) -> alt.Chart:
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


def _progress_bar_html(label: str, pct: float, color: str = "#10B981", right_txt: str = "") -> str:
    p = max(0.0, min(100.0, float(pct)))
    r_str = right_txt or f"%{p:.0f}"
    return (
        f"<div style='margin-top:6px;'>"
        f"  <div style='display:flex; justify-content:space-between; font-size:0.71rem; color:#CBD5E1; margin-bottom:3px;'>"
        f"    <span>{_html.escape(label)}</span><span style='font-weight:700; color:{color};'>{_html.escape(r_str)}</span>"
        f"  </div>"
        f"  <div style='height:6px; border-radius:999px; background:rgba(148,163,184,0.16); overflow:hidden;'>"
        f"    <div style='width:{p:.1f}%; height:100%; border-radius:999px; background:{color}; transition:width 0.4s ease;'></div>"
        f"  </div>"
        f"</div>"
    )


def _render_back_header(title: str, subtitle: str, nav_cb):
    c1, c2 = st.columns([1.2, 5.8])
    with c1:
        st.markdown("<div style='height: 6px;'></div>", unsafe_allow_html=True)
        if st.button("⬅️ Ana Sayfa", key=f"back_home_{title}", use_container_width=True):
            nav_cb("🏠 Ana Sayfa")
    with c2:
        st.markdown(
            f"<div style='font-size:0.72rem; color:#64748B; font-weight:600; margin-bottom:2px;'>Ana Sayfa &nbsp;/&nbsp; {_html.escape(title)}</div>"
            f"<h1 style='margin: 0; padding: 0; font-size: 1.7rem;'>{title}</h1>"
            + (f"<div style='font-size: 0.83rem; color: #94A3B8; margin-top: 2px;'>{subtitle}</div>" if subtitle else ""),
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

    # 1. KADEMELER (+ per-stage collection progress & pending payables!)
    kademe_fee_ids = {f["id"] for f in fee_items if f.get("kademe_id") is not None}
    kademe_income = sum(float(t["amount"]) for t in txs if t.get("type") == "Gelir" and _is_kademe_tx(t))
    kademe_expense = sum(float(t["amount"]) for t in txs if t.get("type") == "Gider" and _is_kademe_tx(t))
    kademe_pending = sum(
        float(d["amount"])
        for d in fee_debts_all
        if d["status"] == "Bekliyor" and d["fee_item"]["id"] in kademe_fee_ids
    )
    kademe_pending_expense = sum(
        float(d["amount"])
        for d in debts
        if d.get("status") == "Bekliyor"
        and d.get("type") == "Verilecek"
        and _tr_low(d.get("category_name")) in KADEME_EXPENSE_CATS
    )
    kademe_progress = []
    for k in kademeler:
        linked = [f for f in fee_items if f.get("kademe_id") == k["id"]]
        exp_t = col_t = 0.0
        for f in linked:
            for a in fee_store.assignments(f["id"]):
                amt = float(a.get("amount") or 0.0)
                exp_t += amt
                if a.get("status") == "Ödendi":
                    col_t += amt
        pct = (col_t / exp_t * 100.0) if exp_t > 0 else 0.0
        kademe_progress.append({"name": k["name"], "pct": pct, "col": col_t, "exp": exp_t})

    # 2. FORMALAR (+ top popular item!)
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

    top_forma_lbl = ""
    best_qty = 0
    for pname, unit_p in FORMA_PRICE_HINTS.items():
        p_sum = sum(float(t["amount"]) for t in forma_txs if _tr_low(t.get("category_name")) == _tr_low(pname))
        qty = int(round(p_sum / unit_p)) if unit_p > 0 else 0
        if qty > best_qty:
            best_qty = qty
            top_forma_lbl = f"{pname} ({qty} adet)"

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
        "kademe_pending": kademe_pending,
        "kademe_pending_expense": kademe_pending_expense,
        "kademe_progress": kademe_progress,
        "forma_income": forma_income,
        "forma_count": len(forma_txs),
        "forma_pending": forma_pending,
        "top_forma_lbl": top_forma_lbl,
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
    """Ana sayfadaki bütünleşik 4 ana modül kartını + 4 hızlı erişim modülünü çizer."""
    st.markdown(
        """
        <style>
        .hub-card {
            background: linear-gradient(180deg, rgba(30,41,59,0.92) 0%, rgba(15,23,42,0.96) 100%);
            border: 1px solid rgba(148, 163, 184, 0.22);
            border-bottom: none;
            border-radius: 18px 18px 0 0;
            padding: 20px 22px 16px 22px;
            position: relative;
            overflow: hidden;
            box-shadow: 0 8px 22px -10px rgba(0, 0, 0, 0.35);
            margin-bottom: -16px;
            min-height: 215px;
            display: flex;
            flex-direction: column;
            justify-content: space-between;
            transition: border-color 0.25s ease, transform 0.25s ease;
        }
        .hub-card::before {
            content: '';
            position: absolute;
            top: 0; left: 0; right: 0;
            height: 4px;
        }
        .hub-kademe::before { background: linear-gradient(90deg, #10B981, #3B82F6); }
        .hub-forma::before  { background: linear-gradient(90deg, #E63946, #F59E0B); }
        .hub-open::before   { background: linear-gradient(90deg, #F59E0B, #8B5CF6); }
        .hub-takim::before  { background: linear-gradient(90deg, #06B6D4, #6366F1); }

        .hub-top {
            display: flex;
            justify-content: space-between;
            align-items: flex-start;
            gap: 10px;
            margin-bottom: 8px;
        }
        .hub-title {
            font-size: 1.18rem;
            font-weight: 800;
            color: #F8FAFC;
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
            font-size: 0.77rem;
            color: #94A3B8;
            line-height: 1.45;
            margin-bottom: 10px;
        }
        .hub-stats {
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 10px;
            padding-top: 10px;
            border-top: 1px solid rgba(148, 163, 184, 0.14);
        }
        .hub-stat-lbl {
            font-size: 0.66rem;
            text-transform: uppercase;
            letter-spacing: 0.7px;
            color: #94A3B8;
            font-weight: 700;
        }
        .hub-stat-val {
            font-size: 1.04rem;
            font-weight: 800;
            color: #F8FAFC;
            margin-top: 2px;
        }
        .mini-strip-card {
            background: linear-gradient(180deg, rgba(30,41,59,0.88) 0%, rgba(15,23,42,0.92) 100%);
            border: 1px solid rgba(148, 163, 184, 0.18);
            border-bottom: none;
            border-radius: 14px 14px 0 0;
            padding: 13px 15px 12px 15px;
            margin-bottom: -16px;
            min-height: 88px;
        }
        /* Seamlessly attach hub card footer button to its own column card ONLY */
        div[data-testid="stColumn"]:has(.hub-card):not(:has(div[data-testid="stColumn"])) div[data-testid="stButton"] > button,
        div[data-testid="stColumn"]:has(.mini-strip-card):not(:has(div[data-testid="stColumn"])) div[data-testid="stButton"] > button {
            border-radius: 0 0 16px 16px !important;
            border-top: 1px solid rgba(148,163,184,0.16) !important;
            font-weight: 700 !important;
            padding-top: 0.55rem !important;
            padding-bottom: 0.55rem !important;
        }
        @media (max-width: 768px) {
            /* Mobile stVerticalBlock gap is 0.5rem (8px) -> match negative margin cleanly with zero overlap */
            .hub-card {
                min-height: auto;
                padding: 15px 15px 14px 15px;
                margin-bottom: -8px !important;
            }
            .mini-strip-card {
                min-height: auto;
                padding: 12px 14px;
                margin-bottom: -8px !important;
            }
            .hub-title { font-size: 1.05rem; }
            .hub-stat-val { font-size: 0.96rem; }
            div[data-testid="stColumn"]:has(.hub-card):not(:has(div[data-testid="stColumn"])),
            div[data-testid="stColumn"]:has(.mini-strip-card):not(:has(div[data-testid="stColumn"])) {
                margin-bottom: 6px !important;
            }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    # Progress bars inside Kademeler card
    k_bars_html = ""
    for kp in summary["kademe_progress"][:2]:
        col_c = "#10B981" if kp["pct"] >= 60 else ("#F59E0B" if kp["pct"] > 0 else "#64748B")
        k_bars_html += _progress_bar_html(kp["name"], kp["pct"], color=col_c, right_txt=f"%{kp['pct']:.0f} tahsilat")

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
                    {k_bars_html or "<div class='hub-desc'>Henüz kademe eklenmedi.</div>"}
                </div>
                <div class="hub-stats" style="margin-top:12px;">
                    <div>
                        <div class="hub-stat-lbl">Gerçekleşen Gelir / Gider</div>
                        <div class="hub-stat-val" style="color:#10B981;">+{summary['kademe_income']:,.0f} TL <span style="font-size:0.70rem; color:#94A3B8; font-weight:500;">alınan</span></div>
                        <div style="font-size:0.80rem; color:#EF4444; font-weight:700; margin-top:2px;">−{summary['kademe_expense']:,.0f} TL <span style="font-size:0.70rem; color:#94A3B8; font-weight:500;">ödenen</span></div>
                    </div>
                    <div>
                        <div class="hub-stat-lbl">Beklenen Gelir / Gider</div>
                        <div class="hub-stat-val" style="color:#F59E0B;">+{summary['kademe_pending']:,.0f} TL <span style="font-size:0.70rem; color:#94A3B8; font-weight:500;">gelecek</span></div>
                        <div style="font-size:0.80rem; color:#F87171; font-weight:700; margin-top:2px;">−{summary['kademe_pending_expense']:,.0f} TL <span style="font-size:0.70rem; color:#94A3B8; font-weight:500;">ödenecek</span></div>
                    </div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if st.button("🏕️ Kademe Detaylarını Gör →", key="hub_btn_kademeler", use_container_width=True, type="primary"):
            nav_cb("🏕️ Kademeler")

    with r1_c2:
        top_badge = (
            f"<div style='display:inline-block; margin-bottom:10px; padding:3px 10px; border-radius:8px; "
            f"font-size:0.73rem; font-weight:700; background:rgba(245,158,11,0.12); color:#FBBF24; border:1px solid rgba(245,158,11,0.28);'>"
            f"🔥 En Popüler: {_html.escape(summary['top_forma_lbl'])}</div>"
            if summary.get("top_forma_lbl")
            else ""
        )
        st.markdown(
            f"""
            <div class="hub-card hub-forma">
                <div>
                    <div class="hub-top">
                        <div class="hub-title">👕 Formalar</div>
                        <span class="hub-pill" style="color:#F59E0B; border-color:rgba(245,158,11,0.35); background:rgba(245,158,11,0.10);">7 Ürün · Stok & Talep</span>
                    </div>
                    <div class="hub-desc">Gri, 25. Yıl, Kırmızı Tişört, Mor Sweat, Lacivert, Mavi Eski ve Trail satış, beden stoğu ve ön talep merkezi.</div>
                    {top_badge}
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
        if st.button("👕 Forma, Stok & Talep Detayları →", key="hub_btn_formalar", use_container_width=True, type="primary"):
            nav_cb("👕 Formalar")

    st.markdown("<div style='height: 14px;'></div>", unsafe_allow_html=True)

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
        dp_cover = (summary["dis_parkur_total"] / summary["takim_gider_total"] * 100.0) if summary["takim_gider_total"] > 0 else 0.0
        t_bar = _progress_bar_html("Dış Parkur / Takım Gideri Karşılama", min(100.0, dp_cover), color="#38BDF8", right_txt=f"%{dp_cover:.0f}")
        st.markdown(
            f"""
            <div class="hub-card hub-takim">
                <div>
                    <div class="hub-top">
                        <div class="hub-title">🏠 Takım Giderleri & Diğer</div>
                        <span class="hub-pill" style="color:#38BDF8; border-color:rgba(56,189,248,0.35); background:rgba(6,182,212,0.10);">{len(summary['takim_gider_txs'])} Harcama</span>
                    </div>
                    <div class="hub-desc">Takım Odası, Harita Çıktı, Antrenman Servisi (Beynam), Evrak, Sosyal Medya, Piknik ve Dış Parkur gelirleri.</div>
                    {t_bar}
                </div>
                <div class="hub-stats" style="margin-top:10px;">
                    <div>
                        <div class="hub-stat-lbl">Toplam Takım Gideri</div>
                        <div class="hub-stat-val" style="color:#EF4444;">-{summary['takim_gider_total']:,.0f} TL</div>
                    </div>
                    <div>
                        <div class="hub-stat-lbl">Dış Parkur Geliri</div>
                        <div class="hub-stat-val" style="color:#10B981;">+{summary['dis_parkur_total']:,.0f} TL</div>
                    </div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if st.button("🏠 Takım Giderleri & Diğer Detaylar →", key="hub_btn_takim", use_container_width=True, type="primary"):
            nav_cb("🏠 Takım Giderleri")

    # ROW 3: Compact 4-column secondary strip (Aidatlar · Borç & Alacak · Genel İstatistikler · İşlemler & Ayarlar)
    st.markdown("<div style='height: 18px;'></div>", unsafe_allow_html=True)
    aid_pct = (summary["aidat_paid_cnt"] / summary["aidat_total_cnt"] * 100.0) if summary["aidat_total_cnt"] > 0 else 0.0
    aid_bar = _progress_bar_html(f"{summary['aidat_paid_cnt']}/{summary['aidat_total_cnt']} ödedi", aid_pct, color="#10B981", right_txt=f"%{aid_pct:.0f}")

    s1, s2, s3, s4 = st.columns(4, gap="medium")
    with s1:
        st.markdown(
            f"""
            <div class="mini-strip-card">
                <div style="font-weight:700; font-size:0.90rem;">🎓 Dönem Aidatları</div>
                {aid_bar}
                <div style="font-size:0.72rem; color:#F59E0B; font-weight:600; margin-top:4px;">{summary['aidat_pending']:,.0f} TL bekliyor</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if st.button("🎓 Aidatlara Git", key="hub_btn_aidat", use_container_width=True):
            nav_cb("🎓 Aidatlar")

    with s2:
        st.markdown(
            f"""
            <div class="mini-strip-card">
                <div style="font-weight:700; font-size:0.90rem;">🤝 Borç & Alacak</div>
                <div style="font-size:0.75rem; color:#94A3B8; margin-top:6px;">
                    Alınacak: <b style="color:#10B981;">{total_receivable:,.0f} TL</b><br>
                    Verilecek: <b style="color:#EF4444;">{total_payable:,.0f} TL</b>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if st.button("🤝 Borç & Alacak", key="hub_btn_borc", use_container_width=True):
            nav_cb("🤝 Borç & Alacak")

    with s3:
        st.markdown(
            """
            <div class="mini-strip-card">
                <div style="font-weight:700; font-size:0.90rem;">📊 Genel İstatistikler</div>
                <div style="font-size:0.74rem; color:#94A3B8; margin-top:6px;">
                    Gelir/gider yapısı, kademe desteği & sezon sonu projeksiyonu
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if st.button("📊 İstatistikleri Aç", key="hub_btn_stats", use_container_width=True):
            nav_cb("📊 İstatistikler")

    with s4:
        st.markdown(
            f"""
            <div class="mini-strip-card">
                <div style="font-weight:700; font-size:0.90rem;">📑 İşlemler & Ayarlar</div>
                <div style="font-size:0.74rem; color:#94A3B8; margin-top:6px;">
                    {tx_count} kayıt · Grafikler, resmi Excel raporu & yedek
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if st.button("📑 İşlemler & Ayarlar", key="hub_btn_more", use_container_width=True):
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
                pct = (col_tot / exp_tot * 100.0) if exp_tot > 0 else 0.0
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
                    budget_line = f"<div style='font-size:0.72rem; color:#EF4444; font-weight:700; margin-top:4px;'>Tahmini net: {est_n:+,.0f} TL</div>"
                bar_html = _progress_bar_html("Tahsilat", pct, color="#10B981" if pct >= 50 else "#F59E0B")
                st.markdown(
                    f"""
                    <div class="metric-card" style="text-align:left; padding:14px 16px; min-height:152px;">
                        <div style="font-size:0.70rem; color:#10B981; font-weight:700; text-transform:uppercase;">● AKTİF KADEME</div>
                        <div style="font-size:0.98rem; font-weight:800; margin:4px 0 4px 0;">{_html.escape(k['name'])}</div>
                        <div style="font-size:0.74rem; color:#94A3B8;">👥 {len(k['member_ids'])} sporcu · 🧾 {len(linked)} kalem</div>
                        {bar_html}
                        <div style="font-size:0.75rem; margin-top:6px;">
                            <span style="color:#10B981; font-weight:700;">+{col_tot:,.0f}</span>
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
                    <div class="metric-card" style="text-align:left; padding:14px 16px; min-height:152px; opacity:0.62; border-style:dashed;">
                        <div style="font-size:0.70rem; color:#94A3B8; font-weight:700; text-transform:uppercase;">○ PLANLANAN</div>
                        <div style="font-size:0.98rem; font-weight:800; margin:4px 0 6px 0;">{idx+1}. Kademe</div>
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
# 2. FORMALAR DETAIL VIEW (İstatistik + Stok/Beden + Ön Talep + Alıcılar)
# =========================================================================
def render_formalar_hub_view(fee_store, categories, transactions, debts, invalidate_cb, today_date, nav_cb):
    _render_back_header(
        "👕 Formalar & Takım Ürünleri",
        "Satış & talep istatistikleri, takım forma sahipliği, XS–XL beden stoğu ve yeni baskı ön talep listesi.",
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
    members = []
    forma_meta = {}
    fees_ok = False
    try:
        fees_ok = fee_store.ensure()[0]
        if fees_ok:
            all_fd = fee_store.get_fee_assignments_as_debts(categories=categories, only_pending=True)
            fee_debts_forma = [d for d in all_fd if _is_forma_cat(d["fee_item"].get("name"))]
            members = fee_store.members()
            forma_meta = fee_store.get_forma_meta()
    except Exception:
        fees_ok = False

    tot_sales = sum(float(t["amount"]) for t in forma_txs)
    tot_pending = sum(float(d["amount"]) for d in forma_pending_debts) + sum(float(d["amount"]) for d in fee_debts_forma)

    # Build product summary
    prod_rows = []
    total_est_qty = 0
    for pname, unit_p in FORMA_PRICE_HINTS.items():
        p_txs = [t for t in forma_txs if _tr_low(t.get("category_name")) == _tr_low(pname)]
        p_col = sum(float(t["amount"]) for t in p_txs)
        p_pend = sum(float(d["amount"]) for d in forma_pending_debts if _tr_low(d.get("category_name")) == _tr_low(pname))
        p_pend += sum(float(d["amount"]) for d in fee_debts_forma if _tr_low(d["fee_item"].get("name")) == _tr_low(pname))
        est_qty = int(round(p_col / unit_p)) if unit_p > 0 else 0
        total_est_qty += est_qty
        prod_rows.append({
            "Ürün": pname,
            "Etiket": f"👕 {pname}",
            "Birim Fiyat": unit_p,
            "Satılan Adet": est_qty,
            "Tahsil Edilen": p_col,
            "Bekleyen Borç": p_pend,
        })

    # Compute unique buyers & team penetration + product bundles
    buyer_products = {}
    for t in forma_txs:
        raw_d = (t.get("description") or "").split(" · EFT")[0].split("[")[0].strip()
        if "–" in raw_d:
            buyer = raw_d.split("–")[-1].strip()
        else:
            buyer = raw_d.replace("(Borç Kapatma)", "").strip()
        if buyer:
            buyer_products.setdefault(_tr_low(buyer), {"name": buyer, "prods": set()})["prods"].add(t.get("category_name", ""))

    unique_buyers = len(buyer_products)
    pool_cnt = max(1, len(members))
    penetration_pct = unique_buyers / pool_cnt * 100.0

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("💰 Toplam Forma Geliri", _fmt_tl(tot_sales))
    k2.metric("📦 Tahmini Satılan Adet", f"{total_est_qty} adet", delta=f"{len(forma_txs)} ödeme", delta_color="off")
    k3.metric("👥 Forma Alan Sporcu", f"{unique_buyers} / {len(members)}", delta=f"%{penetration_pct:.0f} sahiplik", delta_color="off")
    k4.metric("⏳ Bekleyen Forma Alacağı", _fmt_tl(tot_pending))

    preorders = list(forma_meta.get("preorders") or [])
    tab_stats, tab_stock, tab_pre, tab_buyers = st.tabs([
        "📊 Satış & Talep Analizi",
        "📦 Beden & Stok Takibi",
        f"📝 Ön Talep & Baskı ({len(preorders)})",
        f"👥 Alan Sporcular ({len(forma_txs)})",
    ])

    # ---- TAB 1: SATIŞ & TALEP ANALİZİ
    with tab_stats:
        df_prod = pd.DataFrame(prod_rows)
        st.dataframe(
            df_prod[["Etiket", "Birim Fiyat", "Satılan Adet", "Tahsil Edilen", "Bekleyen Borç"]].rename(columns={"Etiket": "Ürün"}),
            column_config={
                "Birim Fiyat": st.column_config.NumberColumn(format="%.0f TL"),
                "Tahsil Edilen": st.column_config.NumberColumn(format="%.2f TL"),
                "Bekleyen Borç": st.column_config.NumberColumn(format="%.2f TL"),
            },
            hide_index=True,
            use_container_width=True,
        )

        df_nz = df_prod[df_prod["Tahsil Edilen"] > 0].copy()
        if not df_nz.empty:
            ch1, ch2 = st.columns(2, gap="large")
            with ch1:
                st.markdown("##### 📦 Adet Bazlı Popülerlik")
                df_nz["AdetLbl"] = df_nz["Satılan Adet"].apply(lambda x: f"{x} adet")
                b1 = alt.Chart(df_nz).mark_bar(cornerRadiusEnd=6, color="#3B82F6").encode(
                    x=alt.X("Satılan Adet:Q", title="Adet"),
                    y=alt.Y("Ürün:N", sort="-x", title=None),
                    tooltip=["Ürün", "Satılan Adet", "Tahsil Edilen"],
                )
                t1 = b1.mark_text(align="left", dx=5, color="#E2E8F0", fontSize=11, fontWeight="bold").encode(text="AdetLbl:N")
                st.altair_chart(_style_dark_chart((b1 + t1).properties(height=230)), use_container_width=True)

            with ch2:
                st.markdown("##### 💰 Ciro (TL) Payı")
                tot_c = df_nz["Tahsil Edilen"].sum()
                df_nz["CiroLbl"] = df_nz["Tahsil Edilen"].apply(lambda x: f"{x:,.0f} TL (%{x/tot_c*100:.0f})")
                b2 = alt.Chart(df_nz).mark_bar(cornerRadiusEnd=6, color="#F59E0B").encode(
                    x=alt.X("Tahsil Edilen:Q", title="Gelir (TL)"),
                    y=alt.Y("Ürün:N", sort="-x", title=None),
                    tooltip=["Ürün", "Satılan Adet", "Tahsil Edilen"],
                )
                t2 = b2.mark_text(align="left", dx=5, color="#E2E8F0", fontSize=11, fontWeight="bold").encode(text="CiroLbl:N")
                st.altair_chart(_style_dark_chart((b2 + t2).properties(height=230)), use_container_width=True)

        # Bundle / combo insights
        pair_counter = Counter()
        for info in buyer_products.values():
            if len(info["prods"]) >= 2:
                for p1, p2 in combinations(sorted(info["prods"]), 2):
                    pair_counter[(p1, p2)] += 1
        if pair_counter:
            top_pairs = pair_counter.most_common(3)
            pair_txt = " · ".join(f"**{a} + {b}** ({c} kişi)" for (a, b), c in top_pairs)
            st.info(f"🧩 **En Çok Birlikte Alınan İkililer:** {pair_txt}")

    # ---- TAB 2: BEDEN & STOK TAKİBİ (XS / S / M / L / XL)
    with tab_stock:
        st.caption("Her forma türünün elinizde kalan beden sayılarını girip **💾 Stoğu Kaydet** butonuna basabilirsiniz. Kritik stok (1–2 adet) otomatik uyarır.")
        saved_stock = forma_meta.get("stock") or {}
        stock_rows = []
        for pname, unit_p in FORMA_PRICE_HINTS.items():
            row_s = saved_stock.get(pname) or {}
            entry = {"Ürün": pname, "Birim Fiyat": unit_p}
            tot_p = 0
            for sz in FORMA_SIZES:
                val = int(row_s.get(sz, 0) or 0)
                entry[sz] = val
                tot_p += val
            entry["Toplam Adet"] = tot_p
            entry["Stok Değeri"] = tot_p * unit_p
            stock_rows.append(entry)

        df_stock = pd.DataFrame(stock_rows)
        ed_stock = st.data_editor(
            df_stock,
            key="forma_stock_editor",
            hide_index=True,
            use_container_width=True,
            disabled=["Ürün", "Birim Fiyat", "Toplam Adet", "Stok Değeri"],
            column_config={
                "Birim Fiyat": st.column_config.NumberColumn(format="%.0f TL"),
                "XS": st.column_config.NumberColumn(min_value=0, max_value=200, step=1),
                "S": st.column_config.NumberColumn(min_value=0, max_value=200, step=1),
                "M": st.column_config.NumberColumn(min_value=0, max_value=200, step=1),
                "L": st.column_config.NumberColumn(min_value=0, max_value=200, step=1),
                "XL": st.column_config.NumberColumn(min_value=0, max_value=200, step=1),
                "Stok Değeri": st.column_config.NumberColumn(format="%.0f TL"),
            },
        )

        # Show live stock totals & critical warnings
        tot_inv_qty = int(ed_stock[FORMA_SIZES].sum().sum())
        tot_inv_val = float(sum(int(r[FORMA_SIZES].sum()) * float(r["Birim Fiyat"]) for _, r in ed_stock.iterrows()))
        sc1, sc2 = st.columns([3, 1.3])
        sc1.markdown(f"**📦 Toplam Eldeki Stok:** `{tot_inv_qty} adet` · **💰 Tahmini Stok Değeri:** `{_fmt_tl(tot_inv_val)}`")
        if sc2.button("💾 Stoğu Kaydet", type="primary", key="btn_save_forma_stock", use_container_width=True):
            new_stock = {}
            for _, r in ed_stock.iterrows():
                new_stock[r["Ürün"]] = {sz: int(r[sz] or 0) for sz in FORMA_SIZES}
            updated_meta = dict(forma_meta)
            updated_meta["stock"] = new_stock
            fee_store.set_forma_meta(updated_meta)
            invalidate_cb()
            st.toast("✅ Forma stok tablosu kaydedildi!")
            st.rerun()

        crit_msgs = []
        for _, r in ed_stock.iterrows():
            low_sz = [f"{sz} ({int(r[sz])})" for sz in FORMA_SIZES if 0 < int(r[sz]) <= 2]
            if low_sz:
                crit_msgs.append(f"**{r['Ürün']}**: {', '.join(low_sz)}")
        if crit_msgs:
            st.warning("⚠️ **Kritik Stok (1–2 adet kalan bedenler):** " + " · ".join(crit_msgs))

    # ---- TAB 3: ÖN TALEP & BASKI ÖZETİ
    with tab_pre:
        st.caption("Yeni baskı veya sipariş öncesinde sporcuların forma & beden taleplerini burada toplayıp tek tıkla üretici özeti çıkarabilirsiniz.")
        with st.form("forma_preorder_form", clear_on_submit=True):
            pc1, pc2, pc3, pc4 = st.columns([2.2, 2.0, 1.0, 0.9])
            mem_opts = [m["name"] for m in members]
            po_who = pc1.selectbox("Sporcu", options=mem_opts if mem_opts else ["Sporcu"], key="po_who")
            po_prod = pc2.selectbox("Ürün", options=list(FORMA_PRICE_HINTS.keys()), key="po_prod")
            po_size = pc3.selectbox("Beden", options=FORMA_SIZES, index=2, key="po_size")
            po_qty = pc4.number_input("Adet", min_value=1, max_value=20, value=1, step=1, key="po_qty")
            if st.form_submit_button("➕ Ön Talep Ekle", type="primary"):
                updated_meta = dict(forma_meta)
                po_list = list(updated_meta.get("preorders") or [])
                po_list.append({"who": po_who, "product": po_prod, "size": po_size, "qty": int(po_qty)})
                updated_meta["preorders"] = po_list
                fee_store.set_forma_meta(updated_meta)
                invalidate_cb()
                st.toast(f"✅ Ön talep eklendi: {po_who} — {po_prod} ({po_size})")
                st.rerun()

        if not preorders:
            st.info("Henüz ön talep eklenmedi. Yeni baskı açacağınız zaman yukarıdan talepleri hızlıca toplayabilirsiniz.")
        else:
            df_po = pd.DataFrame([
                {"#": i + 1, "Sporcu": p["who"], "Ürün": p["product"], "Beden": p["size"], "Adet": int(p.get("qty", 1))}
                for i, p in enumerate(preorders)
            ])
            st.dataframe(df_po, hide_index=True, use_container_width=True)

            # Aggregated printing summary for manufacturer
            agg = {}
            for p in preorders:
                agg.setdefault(p["product"], Counter())[p["size"]] += int(p.get("qty", 1))
            print_lines = ["👕 *ODTÜ Oryantiring — Forma Baskı / Sipariş Özeti*", ""]
            grand_po = 0
            for prod, sz_cnt in agg.items():
                parts = [f"{sz_cnt[sz]}× {sz}" for sz in FORMA_SIZES if sz_cnt[sz] > 0]
                sub_t = sum(sz_cnt.values())
                grand_po += sub_t
                print_lines.append(f"• *{prod}* ({sub_t} adet): {', '.join(parts)}")
            print_lines.extend(["", f"📦 Toplam Sipariş: *{grand_po} adet*"])

            b_po1, b_po2 = st.columns([2, 1])
            with b_po1:
                with st.expander("📋 Üretici / Matbaa Baskı Özeti (Kopyala)", expanded=True):
                    st.code("\n".join(print_lines), language=None)
            with b_po2:
                del_idx = st.selectbox(
                    "Talep Sil",
                    options=list(range(len(preorders))),
                    format_func=lambda i: f"#{i+1} {preorders[i]['who']} — {preorders[i]['product']} ({preorders[i]['size']})",
                    key="po_del_idx",
                )
                if st.button("🗑️ Seçili Talebi Sil", key="btn_del_po", use_container_width=True):
                    updated_meta = dict(forma_meta)
                    po_list = list(updated_meta.get("preorders") or [])
                    po_list.pop(del_idx)
                    updated_meta["preorders"] = po_list
                    fee_store.set_forma_meta(updated_meta)
                    invalidate_cb()
                    st.toast("🗑️ Ön talep silindi.")
                    st.rerun()

    # ---- TAB 4: ALAN SPORCULAR & BEKLEYENLER
    with tab_buyers:
        if forma_pending_debts or fee_debts_forma:
            with st.expander(f"⏳ Ödeme Bekleyen Forma Kayıtları ({len(forma_pending_debts) + len(fee_debts_forma)})", expanded=True):
                for d in forma_pending_debts:
                    st.warning(f"👕 **{d['name']}** — {d.get('category_name', 'Forma')} · **{float(d['amount']):,.2f} TL**")
                for d in fee_debts_forma:
                    st.info(f"💳 **{d['name']}** — {d['fee_name']} · **{float(d['amount']):,.2f} TL**")
                if st.button("🤝 Borç & Alacak Sayfasında Yönet", key="forma_goto_debts"):
                    nav_cb("🤝 Borç & Alacak")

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
            <div style="background:linear-gradient(180deg, rgba(30,41,59,0.92), rgba(15,23,42,0.96)); border:1px solid rgba(139,92,246,0.3); border-radius:18px; padding:24px;">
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
        st.markdown("<div style='height:10px;'></div>", unsafe_allow_html=True)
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
        "Takım Odası, Harita Çıktı, Antrenman Servisi (Beynam), Evrak, Sosyal Medya, Piknik ve Dışarı Açık Parkur özeti.",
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
            df_sr = pd.DataFrame(sum_rows)
            df_sr["Lbl"] = df_sr["Toplam (TL)"].apply(lambda x: f"{x:,.0f} TL")
            c_tbl, c_ch = st.columns([1.15, 1])
            with c_tbl:
                st.dataframe(
                    df_sr[["Kategori", "İşlem Sayısı", "Toplam (TL)"]],
                    column_config={"Toplam (TL)": st.column_config.NumberColumn(format="%.2f TL")},
                    hide_index=True,
                    use_container_width=True,
                )
            with c_ch:
                b = alt.Chart(df_sr).mark_bar(cornerRadiusEnd=6, color="#EF4444").encode(
                    x=alt.X("Toplam (TL):Q", title="Tutar (TL)"),
                    y=alt.Y("Kategori:N", sort="-x", title=None),
                    tooltip=["Kategori", "İşlem Sayısı", "Toplam (TL)"],
                )
                tx_l = b.mark_text(align="left", dx=5, color="#E2E8F0", fontSize=11, fontWeight="bold").encode(text="Lbl:N")
                st.altair_chart(_style_dark_chart((b + tx_l).properties(height=240)), use_container_width=True)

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
