import streamlit as st
import datetime
import random

# मोबाईल स्क्रीनसाठी पेज सेटअप
st.set_page_config(page_title="One-Tap OTM Scalper", layout="centered")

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
today_weekday = datetime.datetime.today().weekday()
default_index = 1 if today_weekday in [2, 3] else 0

# पेपर ट्रेडिंग डेटा साठवण्यासाठी Session State
if 'positions' not in st.session_state:
    st.session_state.positions = []
if 'nifty_spot' not in st.session_state:
    st.session_state.nifty_spot = 24520.0
if 'sensex_spot' not in st.session_state:
    st.session_state.sensex_spot = 81240.0

# --- भाग १: न हलणारी सेटिंग पट्टी (Fixed Top Settings) ---
st.markdown('<div class="fixed-header">', unsafe_allow_html=True)
st.subheader("⚡ पेपर ट्रेडिंग टर्मिनल (Option Buying)")

col_set1, col_set2 = st.columns(2)
with col_set1:
    index_choice = st.selectbox("इंडेक्स (Fixed)", ["NIFTY", "SENSEX"], index=default_index)
with col_set2:
    lots = st.number_input("लॉट साईज (Fixed)", min_value=1, max_value=50, value=1, step=1)

# Safety Lock स्विच
one_tap_active = st.toggle("🔓 One-Tap Order अनलॉक करा (ऑर्डरसाठी चालू ठेवा)", value=False)
st.markdown('</div>', unsafe_allow_html=True)

# --- भाग २: प्राईस सिम्युलेशन ---
if index_choice == "NIFTY":
    st.session_state.nifty_spot += random.choice([-15, -10, 0, 10, 15])
    spot_price = st.session_state.nifty_spot
    step = 50
    lot_qty = 75 * lots
else:
    st.session_state.sensex_spot += random.choice([-40, -25, 0, 25, 40])
    spot_price = st.session_state.sensex_spot
    step = 100
    lot_qty = 20 * lots

# ATM आणि पहिले 3 OTM स्ट्राइक्स मोजणे
atm_strike = round(spot_price / step) * step
ce_strikes = [atm_strike + step, atm_strike + (2 * step), atm_strike + (3 * step)]
pe_strikes = [atm_strike - step, atm_strike - (2 * step), atm_strike - (3 * step)]

st.info(f"📊 **{index_choice} Spot:** {spot_price:.2f} | **ATM:** {atm_strike} | **Qty:** {lot_qty}")

if st.button("🔄 प्राईस अपडेट करा (Market Move)"):
    st.rerun()

if not one_tap_active:
    st.warning("🔒 ऑर्डर लॉक आहे. ट्रेडिंग करण्यासाठी वरचा 'One-Tap Order' स्विच चालू करा.")

# फक्त Option Buying साठी ऑर्डर हाताळण्याचे फंक्शन (No Option Selling)
def handle_buy(symbol, qty, price):
    st.session_state.positions.append({
        "symbol": symbol,
        "qty": qty,
        "entry_price": price,
        "current_price": price
    })
    st.toast(f"✅ BUY ऑर्डर लागली: {symbol} @ ₹{price}")

def handle_exit_single(symbol, price):
    # संबंधित स्ट्राइकची चालू पोझिशन शोधून तीच बंद करणे
    matching_positions = [p for p in st.session_state.positions if p["symbol"] == symbol]
    if len(matching_positions) > 0:
        st.session_state.positions = [p for p in st.session_state.positions if p["symbol"] != symbol]
        st.toast(f"🛑 पोझिशन बंद (Exit): {symbol} @ ₹{price}")
    else:
        st.toast(f"⚠️ {symbol} ची कोणतीही Buy पोझिशन सुरू नाही!")

# --- भाग ३: पहिले 3 CALL (CE) OTM ऑप्शन्स (Buy & Exit बटणांसह) ---
st.markdown("### 🟢 CALL (CE) - पहिले ३ OTM")
for i, strike in enumerate(ce_strikes):
    ltp = round(120 - (i * 25) + random.uniform(-3, 3), 2)
    symbol = f"{index_choice} {strike} CE"
    
    c1, c2, c3 = st.columns([2, 1, 1])
    with c1:
        st.markdown(f"**{strike} CE**<br>LTP: **₹{ltp}**", unsafe_allow_html=True)
    with c2:
        if st.button("🟢 BUY", key=f"buy_ce_{strike}", disabled=not one_tap_active):
            handle_buy(symbol, lot_qty, ltp)
    with c3:
        if st.button("🔴 SELL", key=f"sell_ce_{strike}", disabled=not one_tap_active):
            handle_exit_single(symbol, ltp)

st.divider()

# --- भाग ४: पहिले 3 PUT (PE) OTM ऑप्शन्स (Buy & Exit बटणांसह) ---
st.markdown("### 🔴 PUT (PE) - पहिले ३ OTM")
for i, strike in enumerate(pe_strikes):
    ltp = round(115 - (i * 25) + random.uniform(-3, 3), 2)
    symbol = f"{index_choice} {strike} PE"
    
    p1, p2, p3 = st.columns([2, 1, 1])
    with p1:
        st.markdown(f"**{strike} PE**<br>LTP: **₹{ltp}**", unsafe_allow_html=True)
    with p2:
        if st.button("🟢 BUY", key=f"buy_pe_{strike}", disabled=not one_tap_active):
            handle_buy(symbol, lot_qty, ltp)
    with p3:
        if st.button("🔴 SELL", key=f"sell_pe_{strike}", disabled=not one_tap_active):
            handle_exit_single(symbol, ltp)

st.divider()

# --- भाग ५: चालू पोझिशन्स आणि One-Tap Exit ---
st.write("### 💼 चालू पोझिशन्स (Paper MTM)")

total_pnl = 0.0
if len(st.session_state.positions) > 0:
    for pos in st.session_state.positions:
        pos["current_price"] = round(max(1.0, pos["current_price"] + random.uniform(-4, 5)), 2)
        pnl = (pos["current_price"] - pos["entry_price"]) * pos["qty"]
        total_pnl += pnl
        st.write(f"**[BUY] {pos['symbol']}** | Qty: {pos['qty']} | Entry: ₹{pos['entry_price']} | LTP: ₹{pos['current_price']} | P&L: **₹{pnl:.2f}**")
    
    if total_pnl >= 0:
        st.success(f"💰 एकूण नफा (Total MTM): +₹{total_pnl:.2f}")
    else:
        st.error(f"🔻 एकूण तोटा (Total MTM): ₹{total_pnl:.2f}")
        
    if st.button("🚨 EXIT ALL (सर्व पोझिशन्स बंद करा)", type="primary"):
        st.session_state.positions = []
        st.warning("सर्व पोझिशन्स एका क्लिकवर बंद केल्या गेल्या आहेत!")
        st.rerun()
else:
    st.caption("सध्या कोणतीही पोझिशन सुरू नाही.")