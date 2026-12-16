import streamlit as st
import datetime
import requests
import pyotp
import yfinance as yf
import plotly.graph_objects as go
from streamlit_autorefresh import st_autorefresh

# मोबाईल व लॅपटॉपसाठी वाईड ब्रोकर लेआउट
st.set_page_config(page_title="Dhan Pro Scalper", layout="wide")

# दर 2 सेकंदांनी रिअल-टाइम रिफ्रेश
st_autorefresh(interval=2000, key="dhan_pro_refresh")

# भारतीय प्रमाणवेळ (IST = UTC + 5:30)
def get_ist_now():
    return datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=5, minutes=30)

# ब्रोकर टर्मिनल CSS (Zero-Scroll + Mobile Horizontal Lock)
st.markdown("""
    <style>
    .block-container {
        padding-top: 0.25rem !important;
        padding-bottom: 0.25rem !important;
        padding-left: 0.35rem !important;
        padding-right: 0.35rem !important;
    }
    header, footer {visibility: hidden; height: 0px;}
    div[data-testid="stVerticalBlock"] > div {
        gap: 0.18rem !important;
    }
    div[data-testid="stHorizontalBlock"] {
        flex-direction: row !important;
        flex-wrap: nowrap !important;
        gap: 0.2rem !important;
    }
    div[data-testid="column"] {
        min-width: 0px !important;
        flex: 1 1 0px !important;
    }
    .stButton>button {
        width: 100%;
        height: 30px !important;
        padding: 0px 2px !important;
        font-size: 11px !important;
        font-weight: bold;
        border-radius: 4px;
    }
    p, label {
        margin-bottom: 0px !important;
        font-size: 11px !important;
    }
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
    expiries = [first_exp + datetime.timedelta(weeks=i) for i in range(3)]
    return [exp.strftime("%Y-%m-%d") for exp in expiries]

# Session State आणि Streamlit Secrets मधून सुरक्षित क्रेडेन्शियल्स घेणे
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

# Secrets मधून माहिती लोड करणे (असल्यास)
sec_cid = st.secrets.get("DHAN_CLIENT_ID", "") if hasattr(st, "secrets") else ""
sec_key = st.secrets.get("DHAN_API_KEY", "") if hasattr(st, "secrets") else ""
sec_secret = st.secrets.get("DHAN_API_SECRET", "") if hasattr(st, "secrets") else ""
sec_totp = st.secrets.get("DHAN_TOTP_KEY", "") if hasattr(st, "secrets") else ""
sec_pin = st.secrets.get("APP_PIN", "1234") if hasattr(st, "secrets") else "1234"

if 'dhan_client_id' not in st.session_state:
    st.session_state.dhan_client_id = sec_cid
if 'dhan_api_key' not in st.session_state:
    st.session_state.dhan_api_key = sec_key
if 'dhan_api_secret' not in st.session_state:
    st.session_state.dhan_api_secret = sec_secret
if 'dhan_totp_key' not in st.session_state:
    st.session_state.dhan_totp_key = sec_totp
if 'dhan_access_token' not in st.session_state:
    st.session_state.dhan_access_token = ""
if 'unlocked_app' not in st.session_state:
    st.session_state.unlocked_app = False

# --- सुरक्षा लॉक (App PIN Protection) ---
if not st.session_state.unlocked_app:
    st.markdown("<div style='text-align:center; padding-top:20px;'><h4>🔐 सुरक्षित ट्रेडिंग टर्मिनल</h4></div>", unsafe_allow_html=True)
    pin_col1, pin_col2, pin_col3 = st.columns([1, 2, 1])
    with pin_col2:
        entered_pin = st.text_input("तुमचा ४ अंकी PIN टाका (डिफॉल्ट: 1234)", type="password")
        if st.button("🔓 टर्मिनल उघडा"):
            if entered_pin == str(sec_pin):
                st.session_state.unlocked_app = True
                st.rerun()
            else:
                st.error("❌ चुकीचा PIN!")
    st.stop()

# ऑटो-TOTP लॉगिन फंक्शन (रोज वेबसाइटवर न जाता एका क्लिकवर Access Token जनरेट करणे)
def generate_auto_token():
    cid = st.session_state.dhan_client_id.strip()
    akey = st.session_state.dhan_api_key.strip()
    asec = st.session_state.dhan_api_secret.strip()
    tkey = st.session_state.dhan_totp_key.strip().replace(" ", "")
    
    if not (cid and akey and asec and tkey):
        return False, "सर्व ४ Dhan API तपशील भरा!"
    try:
        totp_code = pyotp.TOTP(tkey).now()
        url = "https://dhan.co"
        params = {
            "dhanClientId": cid,
            "pin": str(sec_pin),
            "totp": totp_code
        }
        headers = {"app_id": akey, "app_secret": asec}
        res = requests.post(url, params=params, headers=headers, timeout=5)
        data = res.json()
        if "accessToken" in data:
            st.session_state.dhan_access_token = data["accessToken"]
            return True, f"✅ ऑटो-लॉगिन यशस्वी! (TOTP: {totp_code})"
        else:
            return False, f"Dhan प्रतिसाद: {data}"
    except Exception as e:
        return False, f"त्रुटी: {e}"

# --- Dhan API सेटिंग्ज आणि वन-क्लिक ऑटो-लॉगिन पॅनल ---
with st.expander("⚙️ Dhan API व Auto-TOTP लॉगिन सेटिंग्ज", expanded=False):
    c1, c2 = st.columns(2)
    with c1:
        st.session_state.dhan_client_id = st.text_input("Client ID", value=st.session_state.dhan_client_id)
        st.session_state.dhan_api_key = st.text_input("API Key", value=st.session_state.dhan_api_key)
    with c2:
        st.session_state.dhan_api_secret = st.text_input("API Secret", value=st.session_state.dhan_api_secret, type="password")
        st.session_state.dhan_totp_key = st.text_input("TOTP Setup Key", value=st.session_state.dhan_totp_key, type="password")
    
    b_log1, b_log2 = st.columns(2)
    with b_log1:
        if st.button("⚡ ऑटो TOTP लॉगिन करा"):
            ok, msg = generate_auto_token()
            if ok:
                st.success(msg)
            else:
                st.warning(msg)
    with b_log2:
        st.session_state.dhan_access_token = st.text_input("किंवा थेट Access Token पेस्ट करा", value=st.session_state.dhan_access_token, type="password", label_visibility="collapsed")

# --- भाग १: ब्रोकर टॉप बार (Mode | Index | Expiry | Lot | Lock) ---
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

# Dhan API वरून रिअल ऑप्शन चेन व स्पॉट प्राईस आणणे
def fetch_dhan_option_chain(index_name, expiry_date):
    cid = st.session_state.dhan_client_id.strip()
    tok = st.session_state.dhan_access_token.strip()
    if not cid or not tok:
        return None, {}
    url = "https://dhan.co"
    headers = {"access-token": tok, "client-id": cid, "Content-Type": "application/json"}
    scrip = 13 if index_name == "NIFTY" else 51
    payload = {"UnderlyingScrip": scrip, "UnderlyingSeg": "IDX_I", "Expiry": expiry_date}
    try:
        res = requests.post(url, json=payload, headers=headers, timeout=1.5)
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

def get_spot_candles_and_price(index_name):
    ticker = "^NSEI" if index_name == "NIFTY" else "^BSESN"
    try:
        df = yf.download(ticker, period="1d", interval="1m", progress=False)
        if not df.empty:
            if isinstance(df.columns, tuple) or hasattr(df.columns, 'levels'):
                df.columns = [c[0] if isinstance(c, tuple) else c for c in df.columns]
            last_c = float(df['Close'].iloc[-1])
            if last_c > 0:
                st.session_state.last_spot[index_name] = last_c
            return df.tail(30), st.session_state.last_spot[index_name]
    except Exception:
        pass
    return None, st.session_state.last_spot[index_name]

dhan_spot, dhan_ltp_map = fetch_dhan_option_chain(index_choice, selected_api_exp)
candles_df, yf_spot = get_spot_candles_and_price(index_choice)

if dhan_spot:
    spot_price = dhan_spot
    feed_badge = "⚡ DHAN LIVE"
else:
    spot_price = yf_spot
    feed_badge = "🟢 FREE FEED"

step = 50 if index_choice == "NIFTY" else 100
lot_qty = (65 if index_choice == "NIFTY" else 20) * lots
now_time = get_ist_now().strftime("%H:%M:%S")

st.markdown(f"<div style='background:#161920; padding:3px 6px; border-radius:4px; text-align:center; font-size:11px;'>{feed_badge} | <b>{index_choice}: {spot_price:.2f}</b> | Exp: <b>{selected_disp_exp}</b> | Qty: <b>{lot_qty}</b> | 🕒 {now_time}</div>", unsafe_allow_html=True)