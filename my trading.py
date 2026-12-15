import streamlit as st
import datetime
import yfinance as yf
from streamlit_autorefresh import st_autorefresh

# मोबाईल स्क्रीनसाठी पेज सेटअप
st.set_page_config(page_title="Live OTM Scalper", layout="centered")

# दर 2 सेकंदांनी स्क्रीन आपोआप रिफ्रेश करणे
st_autorefresh(interval=2000, key="live_market_refresh")

# CSS: वरची पट्टी न हलण्यासाठी आणि बटणे सुटसुटीत दिसण्यासाठी
st.markdown("""
    <style>
    .fixed-header {
        position: sticky;
        top: 0;
        background-color: #0e1117;
        z-index: 999;
        padding: 10px 0px;
        border-bottom: 2px solid #262730;
    }
    .stButton>button {
        width: 100%;
        height: 48px;
        font-size: 14px;
        font-weight: bold;
        border-radius: 8px;
    }
    </style>
""", unsafe_allow_html=True)

# वारानुसार डिफॉल्ट इंडेक्स ठरवणे (Wed=2, Thu=3 -> SENSEX, बाकी दिवस -> NIFTY)
today = datetime.date.today()
today_weekday = today.weekday()
default_index = 1 if today_weekday in [2, 3] else 0

# येणाऱ्या 3 एक्सपायरी तारखा काढणे (Nifty = मंगळवार, Sensex = गुरुवार)
def get_upcoming_expiries(index_name):
    target_day = 1 if index_name == "NIFTY" else 3
    days_ahead = target_day - today.weekday()
    if days_ahead < 0:
        days_ahead += 7
    first_exp = today + datetime.timedelta(days=days_ahead)
    expiries = [first_exp + datetime.timedelta(weeks=i) for i in range(3)]
    return [exp.strftime("%d %b %Y (%a)") for exp in expiries]

# Session State: चालू पोझिशन्स, बंद केलेले ट्रेड (History) आणि रोजचा P&L
if 'positions' not in st.session_state:
    st.session_state.positions = []
if 'trade_history' not in st.session_state:
    st.session_state.trade_history = []
if 'realized_pnl' not in st.session_state:
    st.session_state.realized_pnl = 0.0
if 'last_spot' not in st.session_state:
    st.session_state.last_spot = {"NIFTY": 25900.0, "SENSEX": 85200.0}

# लाइव्ह स्पॉट प्राईस आणणे
def get_live_spot(index_name):
    ticker = "^NSEI" if index_name == "NIFTY" else "^BSESN"
    try:
        data = yf.Ticker(ticker).fast_info
        price = float(data['lastPrice'])
        if price > 0:
            st.session_state.last_spot[index_name] = price
            return price
    except Exception:
        pass
    return st.session_state.last_spot[index_name]

# --- भाग १: न हलणारी सेटिंग पट्टी (Fixed Top Settings) ---
st.markdown('<div class="fixed-header">', unsafe_allow_html=True)
st.subheader("⚡ लाइव्ह पेपर ट्रेडिंग (2s Auto)")

col_set1, col_set2 = st.columns(2)
with col_set1:
    index_choice = st.selectbox("इंडेक्स (Fixed)", ["NIFTY", "SENSEX"], index=default_index)
with col_set2:
    lots = st.number_input("लॉट साईज (Fixed)", min_value=1, max_value=50, value=1, step=1)

expiry_list = get_upcoming_expiries(index_choice)
selected_expiry = st.selectbox("एक्सपायरी निवडा (Fixed)", expiry_list, index=0)

one_tap_active = st.toggle("🔓 One-Tap Order अनलॉक करा (ऑर्डरसाठी चालू ठेवा)", value=False)
st.markdown('</div>', unsafe_allow_html=True)

# --- भाग २: लाइव्ह प्राईस आणि OTM स्ट्राइक्स ---
spot_price = get_live_spot(index_choice)

if index_choice == "NIFTY":
    step = 50
    lot_qty = 65 * lots
else:
    step = 100
    lot_qty = 20 * lots

atm_strike = round(spot_price / step) * step
ce_strikes = [atm_strike + step, atm_strike + (2 * step), atm_strike + (3 * step)]
pe_strikes = [atm_strike - step, atm_strike - (2 * step), atm_strike - (3 * step)]

now_time = datetime.datetime.now().strftime("%H:%M:%S")
short_exp = selected_expiry.split(" (")[0]
st.info(f"🟢 **LIVE ({now_time})** | **{index_choice}:** {spot_price:.2f} | **Exp:** {short_exp} | **Qty:** {lot_qty}")

if not one_tap_active:
    st.warning("🔒 ऑर्डर लॉक आहे. ट्रेडिंग करण्यासाठी वरचा 'One-Tap Order' स्विच चालू करा.")

def get_estimated_ltp(spot, strike, opt_type, index_name, exp_idx):
    base = (120.0 if index_name == "NIFTY" else 320.0) + (exp_idx * 65.0)
    dist = abs(strike - spot)
    decay = dist * (0.35 if index_name == "NIFTY" else 0.40)
    return round(max(5.0, base - decay), 2)

exp_idx = expiry_list.index(selected_expiry)

# ऑर्डर घेण्याचे आणि बंद करण्याचे फंक्शन्स (रोजचा P&L मोजण्यासाठी)
def handle_buy(symbol, strike, opt_type, qty, price, exp_str, idx_name, e_idx):
    st.session_state.positions.append({
        "symbol": symbol,
        "strike": strike,
        "type": opt_type,
        "qty": qty,
        "entry_price": price,
        "expiry": exp_str,
        "index_name": idx_name,
        "exp_idx": e_idx,
        "time": datetime.datetime.now().strftime("%H:%M:%S")
    })
    st.toast(f"✅ BUY ऑर्डर लागली: {symbol} @ ₹{price}")

def handle_exit_single(symbol, exit_price):
    remaining = []
    closed_any = False
    for pos in st.session_state.positions:
        if pos["symbol"] == symbol:
            pnl = (exit_price - pos["entry_price"]) * pos["qty"]
            st.session_state.realized_pnl += pnl
            st.session_state.trade_history.append({
                "symbol": pos["symbol"],
                "qty": pos["qty"],
                "buy": pos["entry_price"],
                "sell": exit_price,
                "pnl": pnl,
                "exit_time": datetime.datetime.now().strftime("%H:%M:%S")
            })
            closed_any = True
        else:
            remaining.append(pos)
    st.session_state.positions = remaining
    if closed_any:
        st.toast(f"🛑 पोझिशन बंद (Exit): {symbol} @ ₹{exit_price}")
    else:
        st.toast(f"⚠️ {symbol} ची कोणतीही Buy पोझिशन सुरू नाही!")

# --- भाग ३: पहिले 3 CALL (CE) OTM ऑप्शन्स ---
st.markdown(f"### 🟢 CALL (CE) - पहिले ३ OTM ({short_exp})")
for strike in ce_strikes:
    ltp = get_estimated_ltp(spot_price, strike, "CE", index_choice, exp_idx)
    symbol = f"{index_choice} [{short_exp}] {strike} CE"
    
    c1, c2, c3 = st.columns([2, 1, 1])
    with c1:
        st.markdown(f"**{strike} CE**<br>Est. LTP: **₹{ltp}**", unsafe_allow_html=True)
    with c2:
        if st.button("🟢 BUY", key=f"buy_ce_{strike}_{short_exp}", disabled=not one_tap_active):
            handle_buy(symbol, strike, "CE", lot_qty, ltp, short_exp, index_choice, exp_idx)
    with c3:
        if st.button("🔴 SELL", key=f"sell_ce_{strike}_{short_exp}", disabled=not one_tap_active):
            handle_exit_single(symbol, ltp)

st.divider()

# --- भाग ४: पहिले 3 PUT (PE) OTM ऑप्शन्स ---
st.markdown(f"### 🔴 PUT (PE) - पहिले ३ OTM ({short_exp})")
for strike in pe_strikes:
    ltp = get_estimated_ltp(spot_price, strike, "PE", index_choice, exp_idx)
    symbol = f"{index_choice} [{short_exp}] {strike} PE"
    
    p1, p2, p3 = st.columns([2, 1, 1])
    with p1:
        st.markdown(f"**{strike} PE**<br>Est. LTP: **₹{ltp}**", unsafe_allow_html=True)
    with p2:
        if st.button("🟢 BUY", key=f"buy_pe_{strike}_{short_exp}", disabled=not one_tap_active):
            handle_buy(symbol, strike, "PE", lot_qty, ltp, short_exp, index_choice, exp_idx)
    with p3:
        if st.button("🔴 SELL", key=f"sell_pe_{strike}_{short_exp}", disabled=not one_tap_active):
            handle_exit_single(symbol, ltp)

st.divider()

# --- भाग ५: चालू पोझिशन्स आणि One-Tap Exit ---
st.write("### 💼 चालू पोझिशन्स (Open Positions)")

unrealized_pnl = 0.0
if len(st.session_state.positions) > 0:
    for pos in st.session_state.positions:
        curr_spot = get_live_spot(pos["index_name"])
        curr_ltp = get_estimated_ltp(curr_spot, pos["strike"], pos["type"], pos["index_name"], pos["exp_idx"])
        pnl = (curr_ltp - pos["entry_price"]) * pos["qty"]
        unrealized_pnl += pnl
        st.write(f"**[BUY] {pos['symbol']}** | Qty: {pos['qty']} | Entry: ₹{pos['entry_price']} | LTP: ₹{curr_ltp} | P&L: **₹{pnl:.2f}**")
        
    if st.button("🚨 EXIT ALL (सर्व पोझिशन्स बंद करा)", type="primary"):
        for pos in st.session_state.positions:
            curr_spot = get_live_spot(pos["index_name"])
            exit_ltp = get_estimated_ltp(curr_spot, pos["strike"], pos["type"], pos["index_name"], pos["exp_idx"])
            pnl = (exit_ltp - pos["entry_price"]) * pos["qty"]
            st.session_state.realized_pnl += pnl
            st.session_state.trade_history.append({
                "symbol": pos["symbol"],
                "qty": pos["qty"],
                "buy": pos["entry_price"],
                "sell": exit_ltp,
                "pnl": pnl,
                "exit_time": datetime.datetime.now().strftime("%H:%M:%S")
            })
        st.session_state.positions = []
        st.warning("सर्व पोझिशन्स एका क्लिकवर बंद केल्या गेल्या आहेत!")
        st.rerun()
else:
    st.caption("सध्या कोणतीही चालू पोझिशन नाही.")

st.divider()

# --- भाग ६: आजचा एकूण नफा-तोटा (Today's Daily P&L Summary) ---
st.write("### 📊 आजचा एकूण हिशोब (Today's Total P&L)")
todays_total_pnl = st.session_state.realized_pnl + unrealized_pnl

col_pnl1, col_pnl2, col_pnl3 = st.columns(3)
col_pnl1.metric("बंद ट्रेड (Realized)", f"₹{st.session_state.realized_pnl:.2f}")
col_pnl2.metric("चालू ट्रेड (Unrealized)", f"₹{unrealized_pnl:.2f}")
col_pnl3.metric("आजचा एकूण P&L", f"₹{todays_total_pnl:.2f}")

# दिवसभरातील पूर्ण झालेल्या ट्रेड्सची यादी
if len(st.session_state.trade_history) > 0:
    with st.expander(f"📜 आजचे पूर्ण झालेले ट्रेड पहा ({len(st.session_state.trade_history)})"):
        for t in reversed(st.session_state.trade_history):
            st.write(f"🕒 {t['exit_time']} | **{t['symbol']}** (Qty: {t['qty']}) | Buy: ₹{t['buy']} -> Sell: ₹{t['sell']} | P&L: **₹{t['pnl']:.2f}**")