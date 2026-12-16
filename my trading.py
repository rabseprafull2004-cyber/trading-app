import streamlit as st
import datetime
import random
import requests
import pyotp
import pandas as pd
import plotly.graph_objects as go
from streamlit_autorefresh import st_autorefresh

st.set_page_config(page_title="Dhan Pro Scalper", layout="wide", initial_sidebar_state="collapsed")
st_autorefresh(interval=3000, key="dhan_fast_refresh")

def get_ist_now():
    return datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=5, minutes=30)

st.markdown("""
    <style>
    .stApp { background-color: #0e1117; color: #ffffff; }
    .block-container { padding: 0.3rem 0.4rem !important; }
    header, footer { visibility: hidden; height: 0px; }
    div[data-testid="stVerticalBlock"] > div { gap: 0.2rem !important; }
    div[data-testid="stHorizontalBlock"] { flex-direction: row !important; flex-wrap: nowrap !important; gap: 0.2rem !important; }
    div[data-testid="column"] { min-width: 0px !important; flex: 1 1 0px !important; }
    .stButton>button { width: 100%; height: 32px !important; padding: 0px 2px !important; font-size: 11px !important; font-weight: bold; border-radius: 4px; }
    p, label { margin-bottom: 0px !important; font-size: 11px !important; color: #e5e7eb !important; }
    </style>
""", unsafe_allow_html=True)

ist_now = get_ist_now()
today = ist_now.date()
default_index = 1 if today.weekday() in [2, 3] else 0

def get_upcoming_expiries(index_name):
    target_day = 1 if index_name == "NIFTY" else 3
    days_ahead = target_day - today.weekday()
    if days_ahead < 0:
        days_ahead += 7
    first_exp = today + datetime.timedelta(days=days_ahead)
    return [(first_exp + datetime.timedelta(weeks=i)).strftime("%Y-%m-%d") for i in range(3)]

if 'positions' not in st.session_state:
    st.session_state.positions = {}
if 'trade_history' not in st.session_state:
    st.session_state.trade_history = []
if 'realized_pnl' not in st.session_state:
    st.session_state.realized_pnl = 0.0
if 'last_spot' not in st.session_state:
    st.session_state.last_spot = {"NIFTY": 25700.0, "SENSEX": 83750.0}
if 'pos_counter' not in st.session_state:
    st.session_state.pos_counter = 0
if 'spot_history' not in st.session_state:
    st.session_state.spot_history = {"NIFTY": [], "SENSEX": []}

sec_cid = str(st.secrets.get("DHAN_CLIENT_ID", "")).strip() if hasattr(st, "secrets") else ""
sec_key = str(st.secrets.get("DHAN_API_KEY", "")).strip() if hasattr(st, "secrets") else ""
sec_secret = str(st.secrets.get("DHAN_API_SECRET", "")).strip() if hasattr(st, "secrets") else ""
sec_totp = str(st.secrets.get("DHAN_TOTP_KEY", "")).strip().replace(" ", "") if hasattr(st, "secrets") else ""
sec_pin = str(st.secrets.get("APP_PIN", "1234")).strip() if hasattr(st, "secrets") else "1234"

if 'dhan_access_token' not in st.session_state:
    st.session_state.dhan_access_token = ""
if 'unlocked_app' not in st.session_state:
    st.session_state.unlocked_app = False
if 'login_msg' not in st.session_state:
    st.session_state.login_msg = ""

def auto_login_dhan():
    if st.session_state.dhan_access_token:
        return
    if not (sec_cid and sec_key and sec_secret and sec_totp):
        st.session_state.login_msg = "Secrets Missing"
        return
    try:
        totp_code = pyotp.TOTP(sec_totp).now()
        url = "https://dhan.co"
        params = {"dhanClientId": sec_cid, "pin": sec_pin, "totp": totp_code}
        headers = {"app_id": sec_key, "app_secret": sec_secret}
        res = requests.post(url, params=params, headers=headers, timeout=3)
        data = res.json()
        if "accessToken" in data:
            st.session_state.dhan_access_token = data["accessToken"]
            st.session_state.login_msg = "DHAN CONNECTED"
        else:
            st.session_state.login_msg = "DHAN DEMO"
    except Exception:
        st.session_state.login_msg = "DEMO FEED"

if not st.session_state.unlocked_app:
    st.markdown("<div style='text-align:center; padding-top:40px;'><h3>🔐 सुरक्षित ट्रेडिंग टर्मिनल</h3></div>", unsafe_allow_html=True)
    c1, c2, c3 = st.columns([1, 2, 1])
    with c2:
        entered_pin = st.text_input("तुमचा Dhan PIN टाका", type="password")
        if st.button("🔓 टर्मिनल उघडा"):
            if entered_pin == sec_pin:
                st.session_state.unlocked_app = True
                auto_login_dhan()
                st.rerun()
            else:
                st.error("❌ चुकीचा PIN!")
    st.stop()

if not st.session_state.dhan_access_token and not st.session_state.login_msg:
    auto_login_dhan()

# --- भाग १: ब्रोकर टॉप बार ---
t1, t2, t3, t4, t5 = st.columns([1.1, 1.1, 1.1, 0.8, 1.0])
with t1:
    trade_mode = st.selectbox("Mode", ["🟡 PAPER", "🔴 REAL"], index=0, label_visibility="collapsed")
with t2:
    index_choice = st.selectbox("Idx", ["NIFTY", "SENSEX"], index=default_index, label_visibility="collapsed")
with t3:
    raw_expiries = get_upcoming_expiries(index_choice)
    display_expiries = [datetime.datetime.strptime(d, "%Y-%m-%d").strftime("%d %b") for d in raw_expiries]
    selected_disp_exp = st.selectbox("Exp", display_expiries, index=0, label_visibility="collapsed")
    exp_idx = display_expiries.index(selected_disp_exp)
    selected_api_exp = raw_expiries[exp_idx]
with t4:
    lots = st.number_input("Lot", min_value=1, max_value=50, value=1, step=1, label_visibility="collapsed")
with t5:
    one_tap_active = st.toggle("🔓 Lock", value=True)

def fetch_dhan_data(index_name, expiry_date):
    tok = st.session_state.dhan_access_token
    if not sec_cid or not tok:
        return None, {}
    url = "https://dhan.co"
    headers = {"access-token": tok, "client-id": sec_cid, "Content-Type": "application/json"}
    scrip = 13 if index_name == "NIFTY" else 51
    payload = {"UnderlyingScrip": scrip, "UnderlyingSeg": "IDX_I", "Expiry": expiry_date}
    try:
        res = requests.post(url, json=payload, headers=headers, timeout=1.2)
        if res.status_code == 200:
            data = res.json().get("data", {})
            spot = float(data.get("last_price", 0))
            oc = data.get("oc", {})
            ltp_map = {}
            for strike_str, sides in oc.items():
                stk = int(float(strike_str))
                ltp_map[(stk, "CE")] = float(sides.get("ce", {}).get("last_price", 0))
                ltp_map[(stk, "PE")] = float(sides.get("pe", {}).get("last_price", 0))
            if spot > 0:
                st.session_state.last_spot[index_name] = spot
                return spot, ltp_map
    except Exception:
        pass
    return None, {}

dhan_spot, dhan_ltp_map = fetch_dhan_data(index_choice, selected_api_exp)

if dhan_spot:
    spot_price = dhan_spot
    feed_badge = "⚡ DHAN LIVE"
else:
    move = random.choice([-12, -6, 0, 6, 12]) if index_choice == "NIFTY" else random.choice([-35, -18, 0, 18, 35])
    st.session_state.last_spot[index_choice] = round(st.session_state.last_spot[index_choice] + move, 2)
    spot_price = st.session_state.last_spot[index_choice]
    feed_badge = f"🟢 {st.session_state.login_msg}"

now_ist = get_ist_now()
now_time = now_ist.strftime("%H:%M:%S")
hist = st.session_state.spot_history[index_choice]
if len(hist) == 0:
    base_p = spot_price
    for k in range(25):
        o = base_p + random.uniform(-20, 20)
        c = o + random.uniform(-25, 25)
        h = max(o, c) + random.uniform(2, 15)
        l = min(o, c) - random.uniform(2, 15)
        hist.append({"time": (now_ist - datetime.timedelta(minutes=25-k)).strftime("%H:%M"), "Open": o, "High": h, "Low": l, "Close": c})
    hist[-1]["Close"] = spot_price
else:
    last_bar = hist[-1]
    last_bar["Close"] = spot_price
    last_bar["High"] = max(last_bar["High"], spot_price)
    last_bar["Low"] = min(last_bar["Low"], spot_price)
    if len(hist) > 40:
        hist.pop(0)

step = 50 if index_choice == "NIFTY" else 100
lot_qty = (65 if index_choice == "NIFTY" else 20) * lots

st.markdown(f"<div style='background:#161920; padding:4px 6px; border-radius:4px; text-align:center; font-size:11px; border:1px solid #2d3139;'>{feed_badge} | <b>{index_choice}: {spot_price:.2f}</b> | Exp: <b>{selected_disp_exp}</b> | Qty: <b>{lot_qty}</b> | 🕒 {now_time}</div>", unsafe_allow_html=True)

atm_strike = round(spot_price / step) * step
ce_strikes = [atm_strike + step, atm_strike + (2 * step), atm_strike + (3 * step)]
pe_strikes = [atm_strike - step, atm_strike - (2 * step), atm_strike - (3 * step)]

def get_option_ltp(spot, strike, opt_type, index_name, e_idx):
    if (strike, opt_type) in dhan_ltp_map and dhan_ltp_map[(strike, opt_type)] > 0:
        return round(dhan_ltp_map[(strike, opt_type)], 2)
    atm_base = (140.0 if index_name == "NIFTY" else 340.0) + (e_idx * 70.0)
    delta = 0.45
    diff = (spot - strike) * delta if opt_type == "CE" else (strike - spot) * delta
    return round(max(5.0, atm_base + diff), 2)

def execute_buy(symbol, strike, opt_type, qty, opt_price, cur_spot, exp_str, idx_name, e_idx):
    if trade_mode == "🔴 REAL":
        if not st.session_state.dhan_access_token:
            st.error("⚠️ Real Trading साठी Dhan लॉगिन सक्रिय नाही!")
            return
        st.toast(f"🚀 REAL ORDER: {symbol} ({qty})")
    st.session_state.pos_counter += 1
    pos_id = f"P{st.session_state.pos_counter}"
    tp_pts = 40.0 if idx_name == "NIFTY" else 120.0
    sl_pts = 20.0 if idx_name == "NIFTY" else 60.0
    default_tp = round(cur_spot + tp_pts, 1) if opt_type == "CE" else round(cur_spot - tp_pts, 1)
    default_sl = round(cur_spot - sl_pts, 1) if opt_type == "CE" else round(cur_spot + sl_pts, 1)
    st.session_state.positions[pos_id] = {
        "id": pos_id, "symbol": symbol, "strike": strike, "type": opt_type,
        "qty": qty, "entry_opt_price": opt_price, "entry_spot": round(cur_spot, 1),
        "tp_spot": default_tp, "sl_spot": default_sl,
        "expiry": exp_str, "index_name": idx_name, "exp_idx": e_idx
    }
    st.toast(f"✅ BUY #{pos_id}: {strike}{opt_type} @ ₹{opt_price}")