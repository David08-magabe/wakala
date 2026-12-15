"""Mfumo wa kufunga hesabu za wakala (Streamlit)."""
import hmac
import io
import json
import time
import urllib.parse
from datetime import date, datetime, timedelta, timezone

import pandas as pd
import requests
import streamlit as st

WAKALA_ID = "#WAK-0001"  # badilisha hapa
MITANDAO = [("mpesa", "M-Pesa", "Vodacom", "#d9232e"), ("mixx", "Mixx by Yas", "Tigo", "#2456a6"),
            ("airtel", "Airtel Money", "Airtel", "#d9232e"), ("halo", "HaloPesa", "Halotel", "#f28c18")]
NOTI = [10000, 5000, 2000, 1000, 500]
ORODHA = [("deni", "Unaowadai"), ("wadai", "Pesa za watu ulizoshika"), ("matumizi", "Matumizi ya leo")]
MIEZI = ("Januari Februari Machi Aprili Mei Juni Julai Agosti "
         "Septemba Oktoba Novemba Desemba").split()
SAA = datetime.now(timezone(timedelta(hours=3)))


def _url():
    return st.secrets["SUPABASE_URL"].rstrip("/") + "/rest/v1/kumbukumbu"


def _headers():
    key = st.secrets["SUPABASE_KEY"]
    h = {"apikey": key}
    if key.startswith("eyJ"):  # funguo za zamani (JWT) zinahitaji Authorization pia
        h["Authorization"] = "Bearer " + key
    return h


@st.cache_data(ttl=30, show_spinner=False)
def soma(kid):
    r = requests.get(_url(), headers=_headers(), params={"select": "data", "id": "eq." + kid}, timeout=15)
    r.raise_for_status()
    j = r.json()
    return j[0]["data"] if j else {}


def hifadhi(kid, d):
    h = {**_headers(), "Content-Type": "application/json", "Prefer": "resolution=merge-duplicates"}
    requests.post(_url(), headers=h, json={"id": kid, "data": d}, timeout=15).raise_for_status()
    soma.clear()
    siku_zote.clear()
    mitaji.clear()


@st.cache_data(ttl=30, show_spinner=False)
def siku_zote():
    out, n = {}, 0
    while True:
        r = requests.get(_url(), headers=_headers(), timeout=15,
                         params={"select": "id,data", "order": "id", "limit": 1000, "offset": n})
        r.raise_for_status()
        rows = r.json()
        out.update({x["id"]: x["data"] for x in rows if len(x["id"]) == 10})
        if len(rows) < 1000:
            return out
        n += 1000


def num(s):
    return int("".join(c for c in str(s) if c in "0123456789") or 0)


def tzs(n):
    return f"{n:,} TZS"


def hesabu(d):
    tills = sum(d.get(k, 0) for k, *_ in MITANDAO)
    lipa = sum(d.get("lp_" + k, 0) for k, *_ in MITANDAO) - d.get("duka", 0)
    cash = sum(n * d.get(f"n{n}", 0) for n in NOTI) + d.get("sarafu", 0)
    jumla = tills + lipa + cash + d["jumla_deni"] - d["jumla_wadai"]
    return dict(tills=tills, lipa=lipa, cash=cash, jumla=jumla)


@st.cache_data(ttl=30, show_spinner=False)
def mitaji():
    r = requests.get(_url(), headers=_headers(), params={"select": "id,data", "id": "like.mtaji-*"}, timeout=15)
    r.raise_for_status()
    return {x["id"][6:]: x["data"].get("mtaji", 0) for x in r.json()}


def mtaji_wa(m):  # mtaji wa mwezi; kama haujawekwa, unatumika wa mwezi uliopita
    mt = {k: v for k, v in mitaji().items() if k <= m}
    return mt[max(mt)] if mt else 0


def tofauti_ya(siku, d, zote):
    """Jumla halisi minus tunachotarajia: mtaji + makato yote ya mwezi - matumizi yote ya mwezi."""
    kabla = [v for k, v in zote.items() if k.startswith(siku[:7]) and k < siku]
    tarajio = (mtaji_wa(siku[:7]) + d["makato"] - d["jumla_matumizi"]
               + sum(v["makato"] - v["jumla_matumizi"] for v in kabla))
    return hesabu(d)["jumla"] - tarajio


PESA = (["duka", "sarafu", "makato"]
        + [p + k for k, *_ in MITANDAO for p in ("", "lp_")])


def pakia():
    s = st.session_state
    siku = s.siku.isoformat()
    zote = siku_zote()
    d = zote.get(siku, {})
    awali = [k for k in zote if k < siku]
    p = zote[awali[-1]] if awali and not d else {}
    values = {k: d.get(k, 0) for k in PESA}
    for k, v in values.items():
        s[k] = f"{v:,}" if v else ""
    for n in NOTI:
        s[f"n{n}"] = d.get(f"n{n}", 0)
    s.maelezo = d.get("maelezo", "")
    s.toleo = s.get("toleo", 0) + 1
    for k, _ in ORODHA:  # madeni yanahamia siku inayofuata
        rows = d.get(k, p.get(k, []) if k != "matumizi" else [])
        s["msingi_" + k] = pd.DataFrame(rows, columns=["Jina", "Kiasi"]).astype({"Jina": "str", "Kiasi": "float"})


def panga(k):
    n = num(st.session_state[k])
    st.session_state[k] = f"{n:,}" if n else ""


def sehemu(label, k, rangi=None):
    a, b = st.columns([1.2, 1], vertical_alignment="center")
    if rangi:
        label = f"<span class='beji' style='background:{rangi}'>{label}</span>"
    a.markdown(label, unsafe_allow_html=True)
    b.text_input(k, key=k, on_change=panga, args=(k,), placeholder="0 TZS", label_visibility="collapsed")


def kijani(maandishi):
    st.markdown(f"<div class='jumla'>{maandishi}</div>", unsafe_allow_html=True)


def excel(mwezi):
    siku = {k: d for k, d in siku_zote().items() if k.startswith(mwezi)}
    muhtasari, maelezo = [], []
    for k, d in siku.items():
        h = hesabu(d)
        muhtasari.append({"Tarehe": k, "Mtaji": mtaji_wa(mwezi), "Tills": h["tills"], "Lipa Namba": h["lipa"],
                          "Cash": h["cash"], "Jumla": h["jumla"], "Makato": d["makato"],
                          "Matumizi": d["jumla_matumizi"], "Tofauti": tofauti_ya(k, d, siku),
                          "Maelezo": d["maelezo"].lstrip("=")})
        maelezo += [{"Tarehe": k, "Aina": jina, "Jina au maelezo": str(n).lstrip("="), "Kiasi": a}
                    for o, jina in ORODHA for n, a in d[o]]
    com = soma("com-" + mwezi)
    faili = io.BytesIO()
    with pd.ExcelWriter(faili, engine="openpyxl") as w:
        pd.DataFrame(muhtasari).to_excel(w, sheet_name="Siku", index=False)
        pd.DataFrame(maelezo).to_excel(w, sheet_name="Madeni na Matumizi", index=False)
        pd.DataFrame([{"Mtandao": n, "Kamisheni": com.get(k, 0)} for k, n, *_ in MITANDAO]
                     ).to_excel(w, sheet_name="Kamisheni", index=False)
    return faili.getvalue()


st.set_page_config(page_title="Funga Hesabu - Wakala", page_icon="📊", layout="wide")
st.markdown("""<style>
.block-container{max-width:1100px;padding-top:2.5rem}
.beji{color:#fff;padding:3px 10px;border-radius:8px;font-size:.8rem;font-weight:600}
.jumla{background:#e9f8ee;color:#14723b;border:1px solid #bfe8cd;border-radius:8px;padding:10px 12px;font-weight:700;margin-bottom:8px}
.kadi{border:1px solid #ddd;border-radius:10px;padding:14px;margin-bottom:10px}
.kadi b{display:block;font-size:1.7rem}
input{text-align:right}
</style>""", unsafe_allow_html=True)

s = st.session_state
if "jukumu" not in s:
    st.title("📊 Funga Hesabu")
    with st.form("ingia"):
        neno = st.text_input("Nenosiri", type="password")
        if st.form_submit_button("Ingia", type="primary"):
            for jukumu, ufunguo in (("mmiliki", "NENOSIRI_MMILIKI"), ("mfanyakazi", "NENOSIRI_MFANYAKAZI")):
                if hmac.compare_digest(neno.encode(), st.secrets[ufunguo].encode()):
                    s.jukumu = jukumu
                    st.rerun()
            time.sleep(1.5)
            st.error("Nenosiri si sahihi.")
    st.stop()
MMILIKI = s.jukumu == "mmiliki"
if "siku" not in s:
    s.siku = SAA.date()
    pakia()

st.title("📊 Mfumo wa Kufunga Hesabu")
st.caption(f"Ripoti: {s.siku.day} {MIEZI[s.siku.month - 1]} {s.siku.year} | Wakala ID: {WAKALA_ID} "
           f"| Saa: {SAA:%H:%M} EAT")
st.button("Toka", on_click=lambda: s.pop("jukumu"))
if MMILIKI:
    leo, ripoti = st.tabs(["Funga siku", "Ripoti ya mwezi"])
else:
    leo, ripoti = st.container(), st.container()

with leo:
    if MMILIKI:
        st.date_input("Tarehe", key="siku", on_change=pakia)
    else:  # mfanyakazi anaweza kufungua leo na jana tu
        st.date_input("Tarehe", key="siku", on_change=pakia,
                      min_value=SAA.date() - timedelta(days=1), max_value=SAA.date())
    mtaji = mtaji_wa(s.siku.isoformat()[:7])
    if mtaji:
        st.info(f"💰 **Mtaji wa mwezi {MIEZI[s.siku.month - 1]}: {tzs(mtaji)}**")
    else:
        st.warning("Mmiliki bado hajaweka mtaji wa mwezi.")

    c1, c2, c3 = st.columns(3)
    with c1.container(border=True):
        st.subheader("📲 Laini za Uwakala")
        for k, jina, kampuni, rangi in MITANDAO:
            sehemu(f"{jina} <span class='beji' style='background:{rangi}'>{kampuni}</span>", k)
        kijani(f"Jumla ya Tills: {tzs(sum(num(s[k]) for k, *_ in MITANDAO))}")
    with c2.container(border=True):
        st.subheader("🏪 Salio la Lipa Namba")
        for k, jina, _, rangi in MITANDAO:
            sehemu(f"{jina} Lipa", "lp_" + k, rangi)
        sehemu("Toa: Mauzo ya duka", "duka", "#111827")
        kijani(f"Lipa Namba (uwakala): {tzs(sum(num(s['lp_' + k]) for k, *_ in MITANDAO) - num(s.duka))}")
    with c3.container(border=True):
        st.subheader("💵 Cash (Drooni)")
        for n in NOTI:
            a, b, c = st.columns([1, 1.1, 1], vertical_alignment="center")
            a.write(f"Noti {n:,}")
            b.number_input(f"n{n}", min_value=0, step=1, key=f"n{n}", label_visibility="collapsed")
            c.write(f"{n * s[f'n{n}']:,}")
        sehemu("Sarafu / chenji", "sarafu")
        kijani(f"Jumla ya Cash: {tzs(sum(n * s[f'n{n}'] for n in NOTI) + num(s.sarafu))}")

    orodha = {}
    for col, (k, jina) in zip(st.columns(3), ORODHA):
        with col.container(border=True):
            st.markdown(f"**{jina}**")
            df = st.data_editor(
                s["msingi_" + k], key=f"{k}_{s.toleo}", num_rows="dynamic", hide_index=True,
                column_config={"Kiasi": st.column_config.NumberColumn(min_value=0, step=1, format="%d")})
            rows = [[str(n) if pd.notna(n) else "", int(a) if pd.notna(a) else 0]
                    for n, a in zip(df["Jina"], df["Kiasi"])]
            orodha[k] = [r for r in rows if r[0] not in ("", "nan", "None") or r[1]]
            st.write(f"Jumla: **{tzs(sum(r[1] for r in orodha[k]))}**")
    a, b = st.columns(2)
    with a:
        sehemu("Jumla ya makato ya Lipa leo", "makato")
    b.text_input("Maelezo ya siku", key="maelezo", placeholder="Maelezo ya siku", label_visibility="collapsed")

    d = {k: num(s[k]) for k in PESA}
    d.update({f"n{n}": s[f"n{n}"] for n in NOTI}, maelezo=s.maelezo, **orodha)
    d.update({"jumla_" + k: sum(r[1] for r in orodha[k]) for k, _ in ORODHA})
    h = hesabu(d)
    x = tofauti_ya(s.siku.isoformat(), d, siku_zote())
    hali = "Weka mtaji" if not mtaji else "❌ Upungufu" if x < 0 else "⚠️ Ziada" if x else "✅ Sawa kabisa"
    st.subheader("📊 Muhtasari wa kufunga hesabu")
    for col, jina, thamani, rangi in zip(
            st.columns(3), ["Mtaji wa mwezi", "Jumla ya kufungia jioni", f"Hali: {hali}"],
            [mtaji, h["jumla"], x], ["#64748b", "#2b2fb8", "#d9232e" if x < 0 else "#16a34a"]):
        col.markdown(f"<div class='kadi'>{jina}<b style='color:{rangi}'>{tzs(thamani)}</b></div>",
                     unsafe_allow_html=True)

    st.caption(f"Cash {tzs(h['cash'])} + Tills {tzs(h['tills'])} + Lipa Namba {tzs(h['lipa'])} "
               f"+ Unaowadai {tzs(d['jumla_deni'])} − Pesa za watu {tzs(d['jumla_wadai'])} = {tzs(h['jumla'])}")
    a, b, c = st.columns([3, 1, 1])
    if a.button("💾 Hifadhi hesabu ya siku", type="primary", use_container_width=True):
        if mtaji:
            try:
                hifadhi(s.siku.isoformat(), d)
                st.success("Hesabu imehifadhiwa.")
            except requests.RequestException:
                st.error("Haikuhifadhiwa. Angalia internet kisha bonyeza tena.")
        else:
            st.warning("Weka mtaji kwanza.")
    if MMILIKI:
        b.download_button("⬇️ Excel ya mwezi", excel(s.siku.isoformat()[:7]), f"hesabu-{s.siku:%Y-%m}.xlsx",
                          use_container_width=True)
    ujumbe = (f"Hesabu {s.siku}\nMtaji: {tzs(mtaji)}\nJumla: {tzs(h['jumla'])}\n"
              f"Tofauti: {tzs(x)} ({hali})")
    c.link_button("💬 Tuma WhatsApp", "https://wa.me/?text=" + urllib.parse.quote(ujumbe),
                  use_container_width=True)

with ripoti:
    if not MMILIKI:
        st.stop()
    st.button("🔄 Onesha upya", on_click=lambda: (siku_zote.clear(), mitaji.clear(), soma.clear()))
    zote = siku_zote()
    miezi = sorted({k[:7] for k in zote} | {s.siku.isoformat()[:7]}, reverse=True)
    mwezi = st.selectbox("Mwezi", miezi)
    com = soma("com-" + mwezi)
    with st.form("mtaji_" + mwezi):
        mt = st.number_input(f"Mtaji wa mwezi {mwezi} (TZS)", min_value=0, step=10000, value=mtaji_wa(mwezi))
        if st.form_submit_button("Hifadhi mtaji"):
            try:
                hifadhi("mtaji-" + mwezi, {"mtaji": int(mt)})
                st.success("Mtaji umehifadhiwa.")
            except requests.RequestException:
                st.error("Haikuhifadhiwa. Angalia internet.")
    with st.form("kamisheni_" + mwezi):
        st.markdown("**Kamisheni za mwezi**")
        mpya = {k: col.number_input(jina, min_value=0, step=1000, value=com.get(k, 0), key=f"c{k}{mwezi}")
                for col, (k, jina, *_) in zip(st.columns(4), MITANDAO)}
        if st.form_submit_button("Hifadhi kamisheni"):
            try:
                hifadhi("com-" + mwezi, mpya)
                com = mpya
            except requests.RequestException:
                st.error("Haikuhifadhiwa. Angalia internet.")
    siku = {k: v for k, v in zote.items() if k.startswith(mwezi)}
    makato = sum(v["makato"] for v in siku.values())
    matumizi = sum(v["jumla_matumizi"] for v in siku.values())
    for col, jina, v in zip(st.columns(4), ["Kamisheni", "Makato", "Matumizi", "Faida"],
                            [sum(com.values()), makato, matumizi, sum(com.values()) + makato - matumizi]):
        col.metric(jina, tzs(v))
    if siku:
        tof = {k[8:]: tofauti_ya(k, v, siku) for k, v in siku.items()}
        st.markdown(f"**Ziada / upungufu kwa siku** (siku zenye upungufu: {sum(t < 0 for t in tof.values())})")
        st.bar_chart(pd.Series(tof))
        st.markdown("**Makato kwa siku**")
        st.bar_chart(pd.Series({k[8:]: v["makato"] for k, v in siku.items()}))
    else:
        st.write("Bado hujafunga siku yoyote mwezi huu.")

    st.subheader("📈 Uchambuzi")
    faida_m = {m: sum(soma("com-" + m).values())
               + sum(v["makato"] - v["jumla_matumizi"] for k, v in zote.items() if k.startswith(m))
               for m in sorted({k[:7] for k in zote})[-6:]}
    if faida_m:
        st.markdown("**Faida ya miezi 6 ya karibuni**")
        st.bar_chart(pd.Series(faida_m))
    st.markdown("**Kamisheni kwa mtandao (mwezi huu)**")
    st.bar_chart(pd.Series({n: com.get(k, 0) for k, n, *_ in MITANDAO}))
    upungufu = [{"Tarehe": k, "Upungufu": tofauti_ya(k, v, siku), "Maelezo": v.get("maelezo", "")}
                for k, v in siku.items() if tofauti_ya(k, v, siku) < 0]
    st.markdown("**Siku zenye upungufu**")
    st.dataframe(pd.DataFrame(upungufu), hide_index=True) if upungufu else st.write("Hakuna.")
    st.markdown("**Matumizi ya mwezi**")
    mtm = [{"Tarehe": k, "Maelezo": n, "Kiasi": a} for k, v in siku.items() for n, a in v["matumizi"]]
    st.dataframe(pd.DataFrame(mtm), hide_index=True) if mtm else st.write("Hakuna.")
    if zote:
        mwisho = zote[max(zote)]
        for o, jina in ORODHA[:2]:
            st.markdown(f"**{jina} (hadi {max(zote)})**")
            st.dataframe(pd.DataFrame(mwisho[o], columns=["Jina", "Kiasi"]), hide_index=True) \
                if mwisho[o] else st.write("Hakuna.")
