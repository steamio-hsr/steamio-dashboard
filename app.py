import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from itertools import combinations
from datetime import date, timedelta
import re
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

st.set_page_config(page_title="Steamio Intelligence Hub", layout="wide", initial_sidebar_state="expanded")

# ── DB CONNECTION & DATA LOAD ──────────────────────────────────────────────────
try:
    db = st.connection("postgresql", type="sql")

    @st.cache_data(ttl=120)
    def load_data():
        df = db.query(
            "SELECT id, sale_date, timestamp, invoice_no, item_name, price, qty, final_total, category "
            "FROM steamio_historical_sales ORDER BY timestamp;",
            ttl="2m"
        )
        df['sale_date']   = pd.to_datetime(df['sale_date'])
        df['timestamp']   = pd.to_datetime(df['timestamp'])
        df['final_total'] = pd.to_numeric(df['final_total']).fillna(0).astype(int)
        df['qty']         = pd.to_numeric(df['qty']).fillna(0).astype(int)
        df['price']       = pd.to_numeric(df['price']).fillna(0).astype(int)
        df['hour']        = df['timestamp'].dt.hour
        df['Week_Start']  = df['sale_date'] - pd.to_timedelta(df['sale_date'].dt.dayofweek, unit='D')
        df['Week_Label']  = df['Week_Start'].dt.strftime('%d %b %Y')
        df['YearMonth']   = df['sale_date'].dt.to_period('M').astype(str)
        df['Day_of_Week'] = df['sale_date'].dt.day_name()
        df['is_weekend']  = df['Day_of_Week'].isin(['Saturday', 'Sunday'])
        df['item_base']   = df['item_name'].str.replace(r'\s*\(\d+\s*pieces?\)', '', regex=True).str.strip()
        return df

    RAW = load_data()
except Exception as e:
    st.error(f"DB connection failed: {e}")
    st.stop()

if RAW.empty:
    st.info("No data found in database.")
    st.stop()

# ── UPI TABLE INIT & LOAD ─────────────────────────────────────────────────────
try:
    _raw = db._instance.engine.raw_connection()
    try:
        _cur = _raw.cursor()
        _cur.execute("""
            CREATE TABLE IF NOT EXISTS steamio_upi_transactions (
                id SERIAL PRIMARY KEY,
                transaction_date DATE NOT NULL,
                transaction_time TIME,
                terminal_id VARCHAR(30),
                transaction_state VARCHAR(30),
                amount INTEGER,
                payer_name VARCHAR(500),
                time_slot VARCHAR(60),
                stall_place VARCHAR(100),
                day_of_week VARCHAR(20),
                time_slot_number INTEGER,
                week_start DATE
            )
        """)
        _raw.commit()
    finally:
        _cur.close()
        _raw.close()
except Exception:
    pass

@st.cache_data(ttl=120)
def load_upi_data():
    try:
        u = db.query(
            "SELECT * FROM steamio_upi_transactions WHERE transaction_state='SaleSuccess' ORDER BY transaction_date DESC",
            ttl="2m"
        )
        if u.empty:
            return pd.DataFrame()
        u['transaction_date'] = pd.to_datetime(u['transaction_date'])
        u['amount'] = pd.to_numeric(u['amount'], errors='coerce').fillna(0).astype(int)
        u['payer_name'] = u['payer_name'].astype(str).str.strip()
        return u
    except Exception:
        return pd.DataFrame()

UPI_RAW = load_upi_data()

# ── SIDEBAR ────────────────────────────────────────────────────────────────────
st.sidebar.title("🍱 Steamio Engine v2.0")
st.sidebar.write("HSR Layout, Bangalore | Pure Veg Gourmet Asian")
st.sidebar.markdown("---")

min_date = RAW['sale_date'].min().date()
max_date = RAW['sale_date'].max().date()
date_range = st.sidebar.date_input("📅 Date Range", value=(min_date, max_date),
                                   min_value=min_date, max_value=max_date)
if isinstance(date_range, tuple) and len(date_range) == 2:
    d_from, d_to = pd.Timestamp(date_range[0]), pd.Timestamp(date_range[1])
else:
    d_from, d_to = pd.Timestamp(min_date), pd.Timestamp(max_date)

df = RAW[(RAW['sale_date'] >= d_from) & (RAW['sale_date'] <= d_to)].copy()

st.sidebar.markdown("---")
tab = st.sidebar.radio("Select Dashboard", [
    "🏆 Executive Performance Cockpit",
    "📋 Performance Report",
    "📊 Sales Intelligence Hub",
    "⏰ Time & Demand Patterns",
    "🥟 Dimsum Segment Hub",
    "🍣 Sushi Segment Hub",
    "🔍 SKU Intelligence Explorer",
    "📦 Central Kitchen Planner",
    "🏥 Operations Health Monitor",
    "💡 Insights & Recommendations",
    "👥 Customer Retention",
    "⬆️ Upload New Data"
])

# ── HELPERS ────────────────────────────────────────────────────────────────────
DOW = ['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday']

def inr(v):  return f"₹{int(v):,}"
def pct(v):  return f"{v:+.1f}%"

def week_sort_key(series, df_ref):
    wm = df_ref[['Week_Label','Week_Start']].drop_duplicates().set_index('Week_Label')['Week_Start']
    return series.map(wm)

def bill_pct(sub_df, total_bills):
    return round(sub_df['invoice_no'].nunique() / total_bills * 100, 1)

# ─────────────────────────────────────────────────────────────────────────────
# TAB 1 — EXECUTIVE PERFORMANCE COCKPIT
# ─────────────────────────────────────────────────────────────────────────────
if tab == "🏆 Executive Performance Cockpit":
    st.title("🏆 Executive Performance Cockpit")

    total_bills   = df['invoice_no'].nunique()
    total_rev     = int(df['final_total'].sum())
    total_units   = int(df['qty'].sum())
    days          = df['sale_date'].nunique()

    # ── AOV — correct method: compute per-day AOV, then average within the subset ──
    # per-day AOV = that day's revenue / that day's distinct bills
    per_day = df.groupby('sale_date').apply(
        lambda x: x['final_total'].sum() / x['invoice_no'].nunique()
                  if x['invoice_no'].nunique() > 0 else None,
        include_groups=False
    ).dropna()
    per_day.index = pd.to_datetime(per_day.index)
    per_day_dow = per_day.index.day_name()

    # Avg Daily AOV  = mean of Mon–Fri day-level AOVs
    wkday_aov = per_day[~per_day_dow.isin(['Saturday','Sunday'])].mean()
    # Avg Weekly AOV = mean across ALL days (Mon–Sun)
    weekly_aov = per_day.mean()
    # Weekend AOV    = mean of Sat–Sun day-level AOVs
    wknd_aov = per_day[per_day_dow.isin(['Saturday','Sunday'])].mean()

    st.subheader("📌 Core KPIs")
    c1,c2,c3,c4 = st.columns(4)
    c1.metric("Gross Revenue",        inr(total_rev))
    c2.metric("Total Bills",          f"{total_bills:,}")
    c3.metric("Total Plates Sold",    f"{total_units:,}")
    c4.metric("Operating Days",       str(days))

    st.markdown("---")
    st.subheader("📐 AOV Breakdown")
    st.caption(
        "AOV = Average Order Value. Method: compute each operating day's AOV (revenue ÷ bills), "
        "then average those day-level AOVs within the subset."
    )
    a1,a2,a3 = st.columns(3)
    a1.metric("Avg Weekday AOV (Mon–Fri)",  inr(wkday_aov),
              help="Mean of per-day AOV values for Mon–Fri days in the selected period")
    a2.metric("Avg Overall AOV (All Days)", inr(weekly_aov),
              help="Mean of per-day AOV values across all 7 days in the selected period")
    a3.metric("Avg Weekend AOV (Sat–Sun)",  inr(wknd_aov)  if not pd.isna(wknd_aov) else "N/A",
              help="Mean of per-day AOV values for Sat–Sun days in the selected period")

    st.caption(
        "💡 **Weekday AOV** (Mon–Fri) — your typical working-day customer spend. "
        "**Overall AOV** (all 7 days) — blended average across the full period. "
        "**Weekend AOV** (Sat–Sun) — weekend customers typically spend more."
    )

    st.markdown("---")
    st.subheader("📈 Growth KPIs")

    # Growth KPIs always use the full RAW dataset so they reflect actual current state
    # regardless of what date filter is applied on the sidebar.
    raw_cutoff  = RAW['sale_date'].max()
    raw_months  = sorted(RAW['YearMonth'].unique())

    st.info(
        f"📌 Growth KPIs are anchored to the **most recent date in your database: {raw_cutoff.date()}**. "
        "They always show current business health regardless of the date filter above."
    )

    # 1. Week-over-Week: last 7 days vs prior 7 days (revenue)
    this_wk_rev  = int(RAW[RAW['sale_date'] > raw_cutoff - pd.Timedelta(days=7)]['final_total'].sum())
    prev_wk_rev  = int(RAW[(RAW['sale_date'] > raw_cutoff - pd.Timedelta(days=14)) &
                            (RAW['sale_date'] <= raw_cutoff - pd.Timedelta(days=7))]['final_total'].sum())
    wow          = ((this_wk_rev - prev_wk_rev) / prev_wk_rev * 100) if prev_wk_rev > 0 else 0

    # 2. Avg Daily Revenue: this 7-day window vs prior 7-day window
    this_wk_days = RAW[RAW['sale_date'] > raw_cutoff - pd.Timedelta(days=7)]['sale_date'].nunique()
    prev_wk_days = RAW[(RAW['sale_date'] > raw_cutoff - pd.Timedelta(days=14)) &
                       (RAW['sale_date'] <= raw_cutoff - pd.Timedelta(days=7))]['sale_date'].nunique()
    this_wk_daily = this_wk_rev / this_wk_days if this_wk_days > 0 else 0
    prev_wk_daily = prev_wk_rev / prev_wk_days if prev_wk_days > 0 else 0
    daily_chg     = ((this_wk_daily - prev_wk_daily) / prev_wk_daily * 100) if prev_wk_daily > 0 else 0

    # 3. Weekend (Sat+Sun) revenue: most recent week vs prior week
    raw_wknd_grp = (RAW[RAW['Day_of_Week'].isin(['Saturday','Sunday'])]
                    .groupby('Week_Label')['final_total'].sum()
                    .reset_index()
                    .merge(RAW[['Week_Label','Week_Start']].drop_duplicates(), on='Week_Label')
                    .sort_values('Week_Start', ascending=False))
    if len(raw_wknd_grp) >= 2:
        this_wknd_rev  = int(raw_wknd_grp.iloc[0]['final_total'])
        prev_wknd_rev  = int(raw_wknd_grp.iloc[1]['final_total'])
        wknd_label     = raw_wknd_grp.iloc[0]['Week_Label']
        prev_wknd_lbl  = raw_wknd_grp.iloc[1]['Week_Label']
        wow_wknd       = ((this_wknd_rev - prev_wknd_rev) / prev_wknd_rev * 100) if prev_wknd_rev > 0 else 0
    elif len(raw_wknd_grp) == 1:
        this_wknd_rev = int(raw_wknd_grp.iloc[0]['final_total'])
        prev_wknd_rev = 0; wow_wknd = 0
        wknd_label = raw_wknd_grp.iloc[0]['Week_Label']; prev_wknd_lbl = "no prior data"
    else:
        this_wknd_rev = prev_wknd_rev = 0; wow_wknd = 0
        wknd_label = prev_wknd_lbl = "—"

    # 4. Month-over-Month: most recent month vs prior month (from RAW)
    this_mo_rev  = int(RAW[RAW['YearMonth'] == raw_months[-1]]['final_total'].sum())
    prev_mo_rev  = int(RAW[RAW['YearMonth'] == raw_months[-2]]['final_total'].sum()) if len(raw_months) >= 2 else 0
    mom          = ((this_mo_rev - prev_mo_rev) / prev_mo_rev * 100) if prev_mo_rev > 0 else 0

    g1, g2, g3, g4 = st.columns(4)
    g1.metric(
        "Revenue — This Week vs Last Week",
        inr(this_wk_rev), pct(wow),
        help=f"Last 7 days (ending {raw_cutoff.date()}) vs the 7 days before that"
    )
    g2.metric(
        "Avg Daily Revenue — This Week vs Last",
        inr(int(this_wk_daily)), pct(daily_chg),
        help=f"This week: ₹{this_wk_rev:,} over {this_wk_days} days vs "
             f"last week: ₹{prev_wk_rev:,} over {prev_wk_days} days"
    )
    g3.metric(
        f"Weekend Revenue (Sat+Sun) — WoW",
        inr(this_wknd_rev) if this_wknd_rev else "No weekend data",
        pct(wow_wknd) if prev_wknd_rev > 0 else None,
        help=f"Week of {wknd_label} vs week of {prev_wknd_lbl}"
    )
    g4.metric(
        f"Month: {raw_months[-1]} vs {raw_months[-2] if len(raw_months) >= 2 else 'N/A'}",
        inr(this_mo_rev), pct(mom) if prev_mo_rev > 0 else None,
        help="Full calendar month comparison from all data in the database"
    )

    st.markdown("---")
    st.subheader("⚡ Productivity KPIs")

    # Operating hours per day (max_hour - min_hour + 1 from timestamps)
    ops = df.groupby('sale_date').agg(min_h=('hour','min'), max_h=('hour','max'))
    ops['op_hrs'] = ops['max_h'] - ops['min_h'] + 1
    ops['rev']    = df.groupby('sale_date')['final_total'].sum()
    ops['rev_per_hr'] = ops['rev'] / ops['op_hrs']
    ops['dow']    = pd.to_datetime(ops.index).day_name()
    ops['is_wknd'] = ops['dow'].isin(['Saturday','Sunday'])

    rev_per_hr_wkday   = ops[~ops['is_wknd']]['rev_per_hr'].mean()
    rev_per_hr_wknd    = ops[ops['is_wknd']]['rev_per_hr'].mean()
    rev_per_hr_overall = ops['rev_per_hr'].mean()

    unique_skus = df['item_name'].nunique()
    rev_per_sku = total_rev / unique_skus if unique_skus > 0 else 0

    p1,p2,p3,p4 = st.columns(4)
    p1.metric("Rev/Hr (Weekday)",  inr(rev_per_hr_wkday),  help="Avg revenue earned per operating hour on Mon–Fri")
    p2.metric("Rev/Hr (Weekend)",  inr(rev_per_hr_wknd),   help="Avg revenue earned per operating hour on Sat–Sun")
    p3.metric("Rev/Hr (Overall)",  inr(rev_per_hr_overall), help="Across all operating days in selected period")
    p4.metric("Revenue per SKU",   inr(rev_per_sku),        help="Total revenue ÷ number of unique menu items")

    st.markdown("---")
    st.subheader("📊 Demand KPIs")

    peak_hour = df.groupby('hour')['final_total'].sum().idxmax()
    peak_hr_rev = int(df.groupby('hour')['final_total'].sum().max())

    daily_rev_s = df.groupby('sale_date')['final_total'].sum()
    peak_day    = daily_rev_s.idxmax()
    peak_day_pct = round(daily_rev_s.max() / daily_rev_s.sum() * 100, 1)

    wknd_rev  = int(df[df['is_weekend']]['final_total'].sum())
    wkday_rev = int(df[~df['is_weekend']]['final_total'].sum())
    wknd_pct  = round(wknd_rev / total_rev * 100, 1) if total_rev > 0 else 0

    d1,d2,d3 = st.columns(3)
    d1.metric("Peak Hour",              f"{peak_hour}:00–{peak_hour+1}:00",
              f"₹{peak_hr_rev:,} cumulative across all days in period")
    d2.metric("Peak Day",               str(peak_day.date()), f"{peak_day_pct}% of period's total revenue")
    d3.metric("Weekend Revenue Share",  f"{wknd_pct}%",
              f"All Sat+Sun in period: ₹{wknd_rev:,}  |  All Mon–Fri: ₹{wkday_rev:,}")
    st.caption(
        f"⚠️ These metrics cover the **full selected period** ({df['sale_date'].min().date()} → {df['sale_date'].max().date()}). "
        f"Peak Hour = hour with highest cumulative revenue summed across all {days} operating days."
    )

    st.markdown("---")
    st.subheader("🍽️ Menu KPIs")

    sku_rev = df.groupby('item_name')['final_total'].sum().sort_values(ascending=False)
    sku_qty = df.groupby('item_name')['qty'].sum().sort_values(ascending=False)
    top5_conc = round(sku_rev.head(5).sum() / sku_rev.sum() * 100, 1) if sku_rev.sum() > 0 else 0

    m1,m2,m3,m4 = st.columns(4)
    m1.metric("Top Revenue Driver",   sku_rev.index[0],      inr(sku_rev.iloc[0]))
    m2.metric("Top Volume Driver",    sku_qty.index[0],      f"{int(sku_qty.iloc[0]):,} plates")
    m3.metric("Slowest Moving SKU",   sku_qty.index[-1],     f"{int(sku_qty.iloc[-1]):,} plates")
    m4.metric("Menu Concentration",   f"Top 5 = {top5_conc}%",
              help="% of total revenue from top 5 SKUs. >60% = high dependency risk")

    st.markdown("---")
    st.subheader("📈 Revenue Time-Series")
    view = st.radio("View", ["Daily","Weekly","Monthly"], horizontal=True, key="exec_view")

    if view == "Daily":
        t = df.groupby('sale_date')['final_total'].sum().reset_index()
        fig = px.area(t, x='sale_date', y='final_total',
                      title="Daily Revenue (₹)", color_discrete_sequence=['#10b981'])
        fig.update_yaxes(tickformat=',d')
        fig.update_traces(mode='lines+markers')
        st.plotly_chart(fig, use_container_width=True)

        t2 = df.groupby('sale_date')['invoice_no'].nunique().reset_index()
        fig2 = px.bar(t2, x='sale_date', y='invoice_no',
                      title="Daily Bills (Footfall)", color_discrete_sequence=['#3b82f6'])
        fig2.update_yaxes(tickformat=',d')
        st.plotly_chart(fig2, use_container_width=True)

    elif view == "Weekly":
        from plotly.subplots import make_subplots
        t = df.groupby('Week_Label').agg(rev=('final_total','sum'),
                                          bills=('invoice_no','nunique')).reset_index()
        t = t.sort_values('Week_Label', key=lambda s: week_sort_key(s, df))
        t['rev_pct']   = t['rev'].pct_change() * 100
        t['bills_pct'] = t['bills'].pct_change() * 100

        # Revenue + WoW % combo
        fig = make_subplots(specs=[[{"secondary_y": True}]])
        fig.add_trace(go.Bar(
            x=t['Week_Label'], y=t['rev'], name='Revenue (₹)',
            marker_color='#10b981',
            text=[f"₹{int(v):,}" for v in t['rev']],
            textposition='outside', textfont_size=11
        ), secondary_y=False)
        fig.add_trace(go.Scatter(
            x=t['Week_Label'], y=t['rev_pct'], name='WoW Change %',
            mode='lines+markers+text', line=dict(color='#f59e0b', width=2),
            marker=dict(size=8),
            text=[f"{v:+.1f}%" if pd.notna(v) else "" for v in t['rev_pct']],
            textposition='top center',
            textfont=dict(color='#f59e0b', size=11)
        ), secondary_y=True)
        fig.update_layout(title="Weekly Revenue (₹) + WoW Growth %",
                          xaxis_title="Week Starting", legend=dict(orientation='h', y=1.12))
        fig.update_yaxes(title_text="Revenue (₹)", tickformat=',d', secondary_y=False)
        fig.update_yaxes(title_text="WoW Change %", ticksuffix='%', secondary_y=True)
        st.plotly_chart(fig, use_container_width=True)

        # Bills + WoW % combo
        fig2 = make_subplots(specs=[[{"secondary_y": True}]])
        fig2.add_trace(go.Bar(
            x=t['Week_Label'], y=t['bills'], name='Bills',
            marker_color='#3b82f6',
            text=[f"{int(v):,}" for v in t['bills']],
            textposition='outside', textfont_size=11
        ), secondary_y=False)
        fig2.add_trace(go.Scatter(
            x=t['Week_Label'], y=t['bills_pct'], name='WoW Bills Change %',
            mode='lines+markers+text', line=dict(color='#ef4444', width=2),
            marker=dict(size=8),
            text=[f"{v:+.1f}%" if pd.notna(v) else "" for v in t['bills_pct']],
            textposition='top center', textfont=dict(color='#ef4444', size=11)
        ), secondary_y=True)
        fig2.update_layout(title="Weekly Bills (Footfall) + WoW Change %",
                           xaxis_title="Week Starting", legend=dict(orientation='h', y=1.12))
        fig2.update_yaxes(title_text="Bills", tickformat=',d', secondary_y=False)
        fig2.update_yaxes(title_text="WoW Change %", ticksuffix='%', secondary_y=True)
        st.plotly_chart(fig2, use_container_width=True)

    else:
        from plotly.subplots import make_subplots
        t = df.groupby('YearMonth').agg(rev=('final_total','sum'),
                                         bills=('invoice_no','nunique')).reset_index()
        t['rev_pct']   = t['rev'].pct_change() * 100
        t['bills_pct'] = t['bills'].pct_change() * 100

        # Monthly Revenue + MoM % combo
        fig = make_subplots(specs=[[{"secondary_y": True}]])
        fig.add_trace(go.Bar(
            x=t['YearMonth'], y=t['rev'], name='Revenue (₹)',
            marker_color='#10b981',
            text=[f"₹{int(v):,}" for v in t['rev']],
            textposition='outside', textfont_size=12
        ), secondary_y=False)
        fig.add_trace(go.Scatter(
            x=t['YearMonth'], y=t['rev_pct'], name='MoM Change %',
            mode='lines+markers+text', line=dict(color='#f59e0b', width=2),
            marker=dict(size=9),
            text=[f"{v:+.1f}%" if pd.notna(v) else "" for v in t['rev_pct']],
            textposition='top center', textfont=dict(color='#f59e0b', size=12)
        ), secondary_y=True)
        fig.update_layout(title="Monthly Revenue (₹) + MoM Growth %",
                          legend=dict(orientation='h', y=1.12))
        fig.update_yaxes(title_text="Revenue (₹)", tickformat=',d', secondary_y=False)
        fig.update_yaxes(title_text="MoM Change %", ticksuffix='%', secondary_y=True)
        st.plotly_chart(fig, use_container_width=True)

        # Monthly Bills + MoM % combo
        fig2 = make_subplots(specs=[[{"secondary_y": True}]])
        fig2.add_trace(go.Bar(
            x=t['YearMonth'], y=t['bills'], name='Bills',
            marker_color='#3b82f6',
            text=[f"{int(v):,}" for v in t['bills']],
            textposition='outside', textfont_size=12
        ), secondary_y=False)
        fig2.add_trace(go.Scatter(
            x=t['YearMonth'], y=t['bills_pct'], name='MoM Bills Change %',
            mode='lines+markers+text', line=dict(color='#ef4444', width=2),
            marker=dict(size=9),
            text=[f"{v:+.1f}%" if pd.notna(v) else "" for v in t['bills_pct']],
            textposition='top center', textfont=dict(color='#ef4444', size=12)
        ), secondary_y=True)
        fig2.update_layout(title="Monthly Bills (Footfall) + MoM Change %",
                           legend=dict(orientation='h', y=1.12))
        fig2.update_yaxes(title_text="Bills", tickformat=',d', secondary_y=False)
        fig2.update_yaxes(title_text="MoM Change %", ticksuffix='%', secondary_y=True)
        st.plotly_chart(fig2, use_container_width=True)

# ─────────────────────────────────────────────────────────────────────────────
# TAB 2 — SALES INTELLIGENCE HUB
# ─────────────────────────────────────────────────────────────────────────────
elif tab == "📊 Sales Intelligence Hub":
    st.title("📊 Sales Intelligence Hub")
    total_bills = df['invoice_no'].nunique()

    # A. CATEGORY PERFORMANCE
    st.subheader("A. Category Performance")
    cat = df.groupby('category').agg(
        Revenue=('final_total','sum'),
        Volume=('qty','sum'),
        Bills=('invoice_no','nunique')
    ).reset_index()
    cat['Revenue Share %'] = (cat['Revenue'] / cat['Revenue'].sum() * 100).round(1)
    cat['Volume Share %']  = (cat['Volume']  / cat['Volume'].sum()  * 100).round(1)
    cat['Bill Penetration %'] = (cat['Bills'] / total_bills * 100).round(1)
    cat = cat.sort_values('Revenue', ascending=False)

    fig = px.bar(cat, x='category', y='Revenue', title="Revenue by Category",
                 color='Revenue', color_continuous_scale='Greens', text='Revenue Share %')
    fig.update_traces(texttemplate='%{text}%', textposition='outside')
    fig.update_yaxes(tickformat=',d')
    st.plotly_chart(fig, use_container_width=True)

    fig2 = px.bar(cat, x='category', y='Bill Penetration %',
                  title="Bill Penetration % — How often does each category appear in a bill?",
                  color='Bill Penetration %', color_continuous_scale='Blues', text='Bill Penetration %')
    fig2.update_traces(texttemplate='%{text}%', textposition='outside')
    st.plotly_chart(fig2, use_container_width=True)

    cat_display = cat[['category','Revenue','Revenue Share %','Volume','Volume Share %',
                        'Bill Penetration %']].copy()
    cat_display.columns = ['Category','Revenue (₹)','Rev Share %','Plates','Vol Share %','Bill Penetration %']
    cat_display['Revenue (₹)'] = cat_display['Revenue (₹)'].apply(lambda x: f"₹{x:,}")
    st.dataframe(cat_display, use_container_width=True, hide_index=True)

    st.caption("📌 **Bill Penetration %** = % of bills that included this category. "
               "E.g. 'Dimsum 61%' means Dimsum appeared in 61 out of every 100 bills.")

    # B. MENU ENGINEERING MATRIX
    st.markdown("---")
    st.subheader("B. Menu Engineering Matrix")
    st.caption("**Stars** = High volume + high price (bestsellers worth premium positioning). "
               "**Workhorses** = High volume + low price (volume drivers, essential). "
               "**Puzzles** = Low volume + high price (premium but underperforming — needs marketing push). "
               "**Dogs** = Low volume + low price (review for removal or reinvention).")

    me = df.groupby(['item_name','category']).agg(
        total_qty=('qty','sum'),
        total_rev=('final_total','sum')
    ).reset_index()
    me['avg_price'] = (me['total_rev'] / me['total_qty']).round(0)

    # Kasavana & Smith method:
    # Popularity threshold = 70% of equal share (if N items split total qty equally, each gets total/N)
    n_items = len(me)
    total_qty_all = me['total_qty'].sum()
    pop_threshold = 0.70 * (total_qty_all / n_items) if n_items > 0 else 0
    # Profitability threshold = weighted average selling price across all items
    price_threshold = (me['total_rev'].sum() / me['total_qty'].sum()) if me['total_qty'].sum() > 0 else 0

    def classify(row):
        hi_vol = row['total_qty'] >= pop_threshold
        hi_pri = row['avg_price'] >= price_threshold
        if hi_vol and hi_pri:     return 'Stars ⭐'
        if hi_vol and not hi_pri: return 'Workhorses 🐎'
        if not hi_vol and hi_pri: return 'Puzzles 🧩'
        return 'Dogs 🐕'

    me['Quadrant'] = me.apply(classify, axis=1)

    color_map = {'Stars ⭐':'#10b981','Workhorses 🐎':'#3b82f6',
                 'Puzzles 🧩':'#f59e0b','Dogs 🐕':'#ef4444'}

    fig = px.scatter(me, x='total_qty', y='avg_price', color='Quadrant',
                     color_discrete_map=color_map,
                     hover_name='item_name',
                     hover_data={'category':True,'total_qty':True,
                                 'total_rev':True,'avg_price':True},
                     title="Menu Engineering Matrix (Volume × Avg Selling Price)",
                     labels={'total_qty':'Total Plates Sold','avg_price':'Avg Selling Price (₹)'})
    fig.add_vline(x=pop_threshold, line_dash='dash', line_color='gray', opacity=0.5)
    fig.add_hline(y=price_threshold, line_dash='dash', line_color='gray', opacity=0.5)
    fig.add_annotation(x=pop_threshold*1.05, y=price_threshold*1.05,
                       text=f"Popularity threshold={int(pop_threshold)} plates | Avg price=₹{int(price_threshold)}",
                       showarrow=False, font_size=11, opacity=0.7)
    st.plotly_chart(fig, use_container_width=True)

    st.info("📌 Popularity threshold = **70% of equal share** (classic Kasavana & Smith). "
            "An item needs to sell at least 70% of what it would if volume were evenly split — "
            "so rare items that sell 1–2 times won't falsely appear as 'Workhorses'. "
            "Adding food cost data would upgrade the Y-axis from selling price to true margin.")

    for q in ['Stars ⭐','Workhorses 🐎','Puzzles 🧩','Dogs 🐕']:
        items = me[me['Quadrant']==q][['item_name','category','total_qty','avg_price']].copy()
        items.columns = ['Item','Category','Plates Sold','Avg Price (₹)']
        with st.expander(f"{q} — {len(items)} items"):
            st.dataframe(items.sort_values('Plates Sold', ascending=False),
                         use_container_width=True, hide_index=True)

    # C. BASKET ANALYSIS
    st.markdown("---")
    st.subheader("C. Basket Analysis — What Gets Bought Together?")
    st.caption("Items that most frequently appear in the same bill. Use for combos, upsells, and bundling.")

    @st.cache_data(ttl=300)
    def basket_pairs(_df):
        pairs = {}
        for inv, grp in _df.groupby('invoice_no')['item_name']:
            items = sorted(grp.unique())
            if len(items) > 1:
                for a, b in combinations(items, 2):
                    pairs[(a,b)] = pairs.get((a,b), 0) + 1
        top = sorted(pairs.items(), key=lambda x: -x[1])[:20]
        return pd.DataFrame([(a, b, c) for (a,b),c in top],
                            columns=['Item A','Item B','Times Ordered Together'])

    pairs_df = basket_pairs(df)
    if not pairs_df.empty:
        fig = px.bar(pairs_df, x='Times Ordered Together', y='Item A',
                     orientation='h', hover_data=['Item B'],
                     title="Top 20 Item Pairs (hover for Item B)",
                     color='Times Ordered Together', color_continuous_scale='Oranges')
        fig.update_layout(yaxis={'categoryorder':'total ascending'})
        st.plotly_chart(fig, use_container_width=True)
        st.dataframe(pairs_df, use_container_width=True, hide_index=True)

    # D. TOP SELLERS TABLE WITH TOTAL ROW
    st.markdown("---")
    st.subheader("D. Top Selling Items — All Menu")
    st.caption("% of Total Revenue = this item's share of ALL revenue in the selected period.")
    all_rev = int(df['final_total'].sum())
    top = df.groupby(['item_name','category']).agg(
        Qty=('qty','sum'), Revenue=('final_total','sum')
    ).reset_index().sort_values('Revenue', ascending=False).head(20)
    top['Rev %'] = (top['Revenue'] / all_rev * 100).round(2)
    total_row = pd.DataFrame([{'item_name':'TOTAL (top 20)','category':'—',
                                'Qty': int(top['Qty'].sum()),
                                'Revenue': int(top['Revenue'].sum()),
                                'Rev %': round(top['Revenue'].sum() / all_rev * 100, 2)}])
    top_display = pd.concat([top, total_row], ignore_index=True)
    top_display.columns = ['Item Name','Category','Total Plates','Total Revenue (₹)','% of Total Rev']
    top_display['Total Revenue (₹)'] = top_display['Total Revenue (₹)'].apply(lambda x: f"₹{x:,}")
    top_display['% of Total Rev']    = top_display['% of Total Rev'].apply(lambda x: f"{x:.2f}%")
    st.dataframe(top_display, use_container_width=True, hide_index=True)

    st.markdown("---")
    st.subheader("E. Top Selling Items — By Number of Orders (Plates Sold)")
    st.caption("Ranked by plates sold, not revenue. A cheap item ordered 500 times ranks above an expensive item ordered 50 times.")
    all_plates = int(df['qty'].sum())
    top_ord = df.groupby(['item_name','category']).agg(
        Plates=('qty','sum'), Revenue=('final_total','sum')
    ).reset_index().sort_values('Plates', ascending=False).head(20)
    top_ord['Order %'] = (top_ord['Plates'] / all_plates * 100).round(2)
    top_ord['Avg Price (₹)'] = (top_ord['Revenue'] / top_ord['Plates']).round(0).astype(int)
    tot_ord = pd.DataFrame([{'item_name':'TOTAL (top 20)','category':'—',
                              'Plates': int(top_ord['Plates'].sum()),
                              'Revenue': int(top_ord['Revenue'].sum()),
                              'Order %': round(top_ord['Plates'].sum() / all_plates * 100, 2),
                              'Avg Price (₹)': 0}])
    top_ord_disp = pd.concat([top_ord, tot_ord], ignore_index=True)
    top_ord_disp.columns = ['Item Name','Category','Plates Sold','Revenue (₹)','% of Total Plates','Avg Price (₹)']
    top_ord_disp['Revenue (₹)'] = top_ord_disp['Revenue (₹)'].apply(lambda x: f"₹{x:,}")
    top_ord_disp['% of Total Plates'] = top_ord_disp['% of Total Plates'].apply(lambda x: f"{x:.2f}%")
    top_ord_disp['Avg Price (₹)'] = top_ord_disp['Avg Price (₹)'].astype(object)
    top_ord_disp.loc[top_ord_disp['Item Name']=='TOTAL (top 20)','Avg Price (₹)'] = '—'
    top_ord_disp['Avg Price (₹)'] = top_ord_disp['Avg Price (₹)'].apply(
        lambda x: f"₹{int(x):,}" if x != '—' else '—')
    st.dataframe(top_ord_disp, use_container_width=True, hide_index=True)

# ─────────────────────────────────────────────────────────────────────────────
# TAB 3 — TIME & DEMAND PATTERNS
# ─────────────────────────────────────────────────────────────────────────────
elif tab == "⏰ Time & Demand Patterns":
    st.title("⏰ Time & Demand Pattern Analysis")

    # Hourly heatmap
    st.subheader("🔥 Hourly Revenue Heatmap")
    st.caption("Revenue concentration by hour and day-of-week. Identifies staffing and prep windows.")

    heat = df.groupby(['Day_of_Week','hour'])['final_total'].sum().reset_index()
    pivot = heat.pivot(index='Day_of_Week', columns='hour', values='final_total').reindex(DOW).fillna(0)
    fig = px.imshow(pivot, text_auto=False, color_continuous_scale='YlOrRd',
                    title="Revenue Heatmap — Hour × Day of Week",
                    labels=dict(x="Hour of Day", y="Day of Week", color="Revenue (₹)"))
    fig.update_xaxes(dtick=1)
    st.plotly_chart(fig, use_container_width=True)

    # Bills heatmap
    heat_b = df.groupby(['Day_of_Week','hour'])['invoice_no'].nunique().reset_index()
    pivot_b = heat_b.pivot(index='Day_of_Week', columns='hour', values='invoice_no').reindex(DOW).fillna(0)
    fig2 = px.imshow(pivot_b, text_auto=False, color_continuous_scale='Blues',
                     title="Footfall Heatmap — Bills per Hour × Day",
                     labels=dict(x="Hour of Day", y="Day of Week", color="Bills"))
    fig2.update_xaxes(dtick=1)
    st.plotly_chart(fig2, use_container_width=True)

    st.markdown("---")
    st.subheader("📊 Revenue by Hour of Day")
    hr_rev = df.groupby('hour')['final_total'].sum().reset_index()
    fig3 = px.bar(hr_rev, x='hour', y='final_total',
                  title="Total Revenue by Hour",
                  color='final_total', color_continuous_scale='Greens')
    fig3.update_yaxes(tickformat=',d')
    fig3.update_xaxes(dtick=1, title="Hour of Day")
    st.plotly_chart(fig3, use_container_width=True)

    st.markdown("---")
    st.subheader("📊 Category Peak Hours — When Each Category Wins")
    st.caption("Which hour does each category generate the most revenue?")
    cat_hr = df.groupby(['category','hour'])['final_total'].sum().reset_index()
    fig4 = px.line(cat_hr, x='hour', y='final_total', color='category',
                   title="Revenue by Hour — Category Breakdown",
                   markers=True)
    fig4.update_yaxes(tickformat=',d')
    fig4.update_xaxes(dtick=1, title="Hour of Day")
    st.plotly_chart(fig4, use_container_width=True)

    st.markdown("---")
    st.subheader("📊 Weekday vs Weekend Revenue Pattern")
    dow_rev = df.groupby('Day_of_Week')['final_total'].sum().reindex(DOW).reset_index()
    dow_rev['Type'] = dow_rev['Day_of_Week'].apply(lambda d: 'Weekend' if d in ['Saturday','Sunday'] else 'Weekday')
    fig5 = px.bar(dow_rev, x='Day_of_Week', y='final_total',
                  color='Type', title="Revenue by Day of Week",
                  color_discrete_map={'Weekday':'#3b82f6','Weekend':'#f59e0b'})
    fig5.update_yaxes(tickformat=',d')
    st.plotly_chart(fig5, use_container_width=True)

# ─────────────────────────────────────────────────────────────────────────────
# TAB 4 — DIMSUM SEGMENT HUB
# ─────────────────────────────────────────────────────────────────────────────
elif tab == "🥟 Dimsum Segment Hub":
    st.title("🥟 Dimsum Segment Hub")
    dim = df[df['category'].str.lower().str.strip() == 'dimsum'].copy()
    if dim.empty:
        st.warning("No Dimsum data in selected date range."); st.stop()

    total_bills = df['invoice_no'].nunique()
    d_rev  = int(dim['final_total'].sum())
    d_qty  = int(dim['qty'].sum())
    d_bp   = bill_pct(dim, total_bills)
    d_skus = dim['item_name'].nunique()
    champ  = dim.groupby('item_name')['qty'].sum().idxmax()
    rev_per_sku = d_rev / d_skus if d_skus > 0 else 0
    qty_per_sku = d_qty / d_skus if d_skus > 0 else 0

    k1,k2,k3,k4 = st.columns(4)
    k1.metric("Total Revenue",     inr(d_rev))
    k2.metric("Total Plates",      f"{d_qty:,}")
    k3.metric("Bill Penetration",  f"{d_bp}%",  help="% of all bills in the period that included a Dimsum item")
    k4.metric("Unique SKUs",       str(d_skus))

    k5,k6,_,_ = st.columns(4)
    k5.metric("Revenue / SKU",     inr(rev_per_sku))
    k6.metric("🏆 Champion SKU",   champ)

    st.markdown("---")
    st.subheader("📊 All Dimsum Items — Volume & Revenue")
    d_agg = dim.groupby('item_name').agg(qty=('qty','sum'), revenue=('final_total','sum')).reset_index()
    d_agg['Bill Pct'] = d_agg['item_name'].apply(
        lambda x: bill_pct(dim[dim['item_name']==x], total_bills))
    d_agg = d_agg.sort_values('qty', ascending=False)

    fig = px.bar(d_agg, x='qty', y='item_name', orientation='h',
                 title="Plates Sold per Dimsum Item",
                 color='qty', color_continuous_scale='Purples',
                 text='qty')
    fig.update_traces(texttemplate='%{text:,}', textposition='outside')
    fig.update_layout(yaxis={'categoryorder':'total ascending'})
    st.plotly_chart(fig, use_container_width=True)

    fig2 = px.bar(d_agg.sort_values('revenue',ascending=False),
                  x='revenue', y='item_name', orientation='h',
                  title="Revenue per Dimsum Item (₹)",
                  color='revenue', color_continuous_scale='Greens',
                  text='revenue')
    fig2.update_traces(texttemplate='₹%{text:,}', textposition='outside')
    fig2.update_layout(yaxis={'categoryorder':'total ascending'})
    fig2.update_xaxes(tickformat=',d')
    st.plotly_chart(fig2, use_container_width=True)

    st.markdown("---")
    st.subheader("📈 Dimsum Category Trend")
    tv = st.radio("Horizon", ["Daily","Weekly","Monthly"], horizontal=True, key="dim_cat_trend")

    if tv == "Daily":
        t = dim.groupby('sale_date').agg(qty=('qty','sum'), revenue=('final_total','sum')).reset_index()
        fig = px.area(t, x='sale_date', y='qty', title="Daily Dimsum Plates", color_discrete_sequence=['#8b5cf6'])
        fig.update_yaxes(tickformat=',d'); fig.update_traces(mode='lines+markers'); st.plotly_chart(fig, use_container_width=True)
        fig2 = px.area(t, x='sale_date', y='revenue', title="Daily Dimsum Revenue (₹)", color_discrete_sequence=['#6d28d9'])
        fig2.update_yaxes(tickformat=',d'); fig2.update_traces(mode='lines+markers'); st.plotly_chart(fig2, use_container_width=True)
    elif tv == "Weekly":
        t = dim.groupby('Week_Label').agg(qty=('qty','sum'), revenue=('final_total','sum')).reset_index()
        t = t.sort_values('Week_Label', key=lambda s: week_sort_key(s, dim))
        fig = px.line(t, x='Week_Label', y='qty', markers=True, title="Weekly Dimsum Plates", color_discrete_sequence=['#8b5cf6'])
        fig.update_xaxes(title="Week Starting"); fig.update_yaxes(tickformat=',d'); st.plotly_chart(fig, use_container_width=True)
        fig2 = px.line(t, x='Week_Label', y='revenue', markers=True, title="Weekly Dimsum Revenue (₹)", color_discrete_sequence=['#6d28d9'])
        fig2.update_xaxes(title="Week Starting"); fig2.update_yaxes(tickformat=',d'); st.plotly_chart(fig2, use_container_width=True)
    else:
        t = dim.groupby('YearMonth').agg(qty=('qty','sum'), revenue=('final_total','sum')).reset_index()
        fig = px.bar(t, x='YearMonth', y='qty', title="Monthly Dimsum Plates", color_discrete_sequence=['#8b5cf6'], text='qty')
        fig.update_traces(texttemplate='%{text:,}', textposition='outside')
        fig.update_yaxes(tickformat=',d'); st.plotly_chart(fig, use_container_width=True)
        fig2 = px.bar(t, x='YearMonth', y='revenue', title="Monthly Dimsum Revenue (₹)", color_discrete_sequence=['#6d28d9'], text='revenue')
        fig2.update_traces(texttemplate='₹%{text:,}', textposition='outside')
        fig2.update_yaxes(tickformat=',d'); st.plotly_chart(fig2, use_container_width=True)

    # RANK CHANGES
    st.markdown("---")
    st.subheader("📉 Rank Trend — Climbing vs Falling Items")
    cutoff = dim['sale_date'].max()
    recent = dim[dim['sale_date'] > cutoff - pd.Timedelta(days=30)]
    prev   = dim[(dim['sale_date'] > cutoff - pd.Timedelta(days=60)) &
                 (dim['sale_date'] <= cutoff - pd.Timedelta(days=30))]
    r_now  = recent.groupby('item_name')['qty'].sum().rank(ascending=False)
    r_prev = prev.groupby('item_name')['qty'].sum().rank(ascending=False)
    rank_df = pd.DataFrame({'Rank (Last 30d)': r_now, 'Rank (Prior 30d)': r_prev}).dropna()
    rank_df['Change'] = (rank_df['Rank (Prior 30d)'] - rank_df['Rank (Last 30d)']).astype(int)
    rank_df['Trend']  = rank_df['Change'].apply(lambda x: '🟢 Rising' if x > 0 else ('🔴 Falling' if x < 0 else '⚪ Stable'))
    rank_df = rank_df.sort_values('Rank (Last 30d)')
    rank_df.index.name = 'Item'
    st.dataframe(rank_df.reset_index(), use_container_width=True, hide_index=True)

    # PER-ITEM DRILLDOWN
    st.markdown("---")
    st.subheader("🔍 Per-Item Dimsum Drilldown")
    sel = st.selectbox("Select Dimsum Item", sorted(dim['item_name'].unique()), key="dim_item_sel")
    idf = dim[dim['item_name'] == sel]
    ia,ib,ic = st.columns(3)
    ia.metric("Item Revenue",  inr(idf['final_total'].sum()))
    ib.metric("Item Plates",   f"{int(idf['qty'].sum()):,}")
    ic.metric("Bill Pct",      f"{bill_pct(idf, total_bills)}%")

    iv = st.radio("Breakdown", ["Daily","Weekly","Monthly"], horizontal=True, key="dim_item_view")
    if iv == "Daily":
        it = idf.groupby('sale_date').agg(qty=('qty','sum'), revenue=('final_total','sum')).reset_index()
        fig = px.bar(it, x='sale_date', y='qty', title=f"Daily Plates — {sel}", color_discrete_sequence=['#8b5cf6'])
        fig.update_yaxes(tickformat=',d'); st.plotly_chart(fig, use_container_width=True)
        fig2 = px.bar(it, x='sale_date', y='revenue', title=f"Daily Revenue — {sel}", color_discrete_sequence=['#6d28d9'])
        fig2.update_yaxes(tickformat=',d'); st.plotly_chart(fig2, use_container_width=True)
    elif iv == "Weekly":
        it = idf.groupby('Week_Label').agg(qty=('qty','sum'), revenue=('final_total','sum')).reset_index()
        it = it.sort_values('Week_Label', key=lambda s: week_sort_key(s, idf))
        fig = px.bar(it, x='Week_Label', y='qty', title=f"Weekly Plates — {sel}", color_discrete_sequence=['#8b5cf6'], text='qty')
        fig.update_traces(texttemplate='%{text:,}', textposition='outside')
        fig.update_xaxes(title="Week Starting"); fig.update_yaxes(tickformat=',d'); st.plotly_chart(fig, use_container_width=True)
        fig2 = px.bar(it, x='Week_Label', y='revenue', title=f"Weekly Revenue — {sel}", color_discrete_sequence=['#6d28d9'], text='revenue')
        fig2.update_traces(texttemplate='₹%{text:,}', textposition='outside')
        fig2.update_xaxes(title="Week Starting"); fig2.update_yaxes(tickformat=',d'); st.plotly_chart(fig2, use_container_width=True)
    else:
        it = idf.groupby('YearMonth').agg(qty=('qty','sum'), revenue=('final_total','sum')).reset_index()
        fig = px.bar(it, x='YearMonth', y='qty', title=f"Monthly Plates — {sel}", color_discrete_sequence=['#8b5cf6'], text='qty')
        fig.update_traces(texttemplate='%{text:,}', textposition='outside')
        fig.update_yaxes(tickformat=',d'); st.plotly_chart(fig, use_container_width=True)
        fig2 = px.bar(it, x='YearMonth', y='revenue', title=f"Monthly Revenue — {sel}", color_discrete_sequence=['#6d28d9'], text='revenue')
        fig2.update_traces(texttemplate='₹%{text:,}', textposition='outside')
        fig2.update_yaxes(tickformat=',d'); st.plotly_chart(fig2, use_container_width=True)

# ─────────────────────────────────────────────────────────────────────────────
# TAB 5 — SUSHI SEGMENT HUB
# ─────────────────────────────────────────────────────────────────────────────
elif tab == "🍣 Sushi Segment Hub":
    st.title("🍣 Sushi Segment Hub")
    sus = df[df['category'].str.lower().str.strip() == 'sushi'].copy()
    if sus.empty:
        st.warning("No Sushi data in selected date range."); st.stop()

    total_bills = df['invoice_no'].nunique()
    s_rev  = int(sus['final_total'].sum())
    s_qty  = int(sus['qty'].sum())
    s_bp   = bill_pct(sus, total_bills)
    s_skus = sus['item_name'].nunique()
    champ  = sus.groupby('item_base')['qty'].sum().idxmax()

    k1,k2,k3,k4 = st.columns(4)
    k1.metric("Total Revenue",    inr(s_rev))
    k2.metric("Total Plates",     f"{s_qty:,}")
    k3.metric("Bill Penetration", f"{s_bp}%", help="% of all bills in the period that included a Sushi item")
    k4.metric("Exact SKUs",       str(s_skus))

    k5,_,_,_ = st.columns(4)
    k5.metric("🏆 Champion SKU",  champ)

    st.markdown("---")
    mode = st.radio("View Mode", ["Grouped (e.g. California Veg = 4pc+8pc combined)",
                                   "Exact SKU (4pc / 8pc separate)"],
                    horizontal=True, key="sushi_mode")
    use_group = "Grouped" in mode
    name_col  = 'item_base' if use_group else 'item_name'

    s_agg = sus.groupby(name_col).agg(qty=('qty','sum'), revenue=('final_total','sum')).reset_index()
    s_agg = s_agg.sort_values('qty', ascending=False)

    fig = px.bar(s_agg, x='qty', y=name_col, orientation='h',
                 title=f"Plates Sold — {'Grouped' if use_group else 'Exact SKU'}",
                 color='qty', color_continuous_scale='Pinkyl', text='qty')
    fig.update_traces(texttemplate='%{text:,}', textposition='outside')
    fig.update_layout(yaxis={'categoryorder':'total ascending'})
    st.plotly_chart(fig, use_container_width=True)

    fig2 = px.bar(s_agg.sort_values('revenue',ascending=False),
                  x='revenue', y=name_col, orientation='h',
                  title=f"Revenue (₹) — {'Grouped' if use_group else 'Exact SKU'}",
                  color='revenue', color_continuous_scale='RdPu', text='revenue')
    fig2.update_traces(texttemplate='₹%{text:,}', textposition='outside')
    fig2.update_layout(yaxis={'categoryorder':'total ascending'})
    fig2.update_xaxes(tickformat=',d')
    st.plotly_chart(fig2, use_container_width=True)

    st.markdown("---")
    st.subheader("📈 Sushi Category Trend")
    tv2 = st.radio("Horizon", ["Daily","Weekly","Monthly"], horizontal=True, key="sus_trend")
    if tv2 == "Daily":
        t = sus.groupby('sale_date').agg(qty=('qty','sum'), revenue=('final_total','sum')).reset_index()
        fig = px.area(t, x='sale_date', y='qty', title="Daily Sushi Plates", color_discrete_sequence=['#ec4899'])
        fig.update_yaxes(tickformat=',d'); fig.update_traces(mode='lines+markers'); st.plotly_chart(fig, use_container_width=True)
        fig2 = px.area(t, x='sale_date', y='revenue', title="Daily Sushi Revenue (₹)", color_discrete_sequence=['#be185d'])
        fig2.update_yaxes(tickformat=',d'); fig2.update_traces(mode='lines+markers'); st.plotly_chart(fig2, use_container_width=True)
    elif tv2 == "Weekly":
        t = sus.groupby('Week_Label').agg(qty=('qty','sum'), revenue=('final_total','sum')).reset_index()
        t = t.sort_values('Week_Label', key=lambda s: week_sort_key(s, sus))
        fig = px.line(t, x='Week_Label', y='qty', markers=True, title="Weekly Sushi Plates", color_discrete_sequence=['#ec4899'])
        fig.update_xaxes(title="Week Starting"); fig.update_yaxes(tickformat=',d'); st.plotly_chart(fig, use_container_width=True)
        fig2 = px.line(t, x='Week_Label', y='revenue', markers=True, title="Weekly Sushi Revenue (₹)", color_discrete_sequence=['#be185d'])
        fig2.update_xaxes(title="Week Starting"); fig2.update_yaxes(tickformat=',d'); st.plotly_chart(fig2, use_container_width=True)
    else:
        t = sus.groupby('YearMonth').agg(qty=('qty','sum'), revenue=('final_total','sum')).reset_index()
        fig = px.bar(t, x='YearMonth', y='qty', title="Monthly Sushi Plates", color_discrete_sequence=['#ec4899'], text='qty')
        fig.update_traces(texttemplate='%{text:,}', textposition='outside')
        fig.update_yaxes(tickformat=',d'); st.plotly_chart(fig, use_container_width=True)
        fig2 = px.bar(t, x='YearMonth', y='revenue', title="Monthly Sushi Revenue (₹)", color_discrete_sequence=['#be185d'], text='revenue')
        fig2.update_traces(texttemplate='₹%{text:,}', textposition='outside')
        fig2.update_yaxes(tickformat=',d'); st.plotly_chart(fig2, use_container_width=True)

    # RANK TREND
    st.markdown("---")
    st.subheader("📉 Sushi Rank Trend")
    cutoff = sus['sale_date'].max()
    r_now  = sus[sus['sale_date'] > cutoff - pd.Timedelta(days=30)].groupby('item_base')['qty'].sum().rank(ascending=False)
    r_prev = sus[(sus['sale_date'] > cutoff - pd.Timedelta(days=60)) &
                 (sus['sale_date'] <= cutoff - pd.Timedelta(days=30))].groupby('item_base')['qty'].sum().rank(ascending=False)
    rdf = pd.DataFrame({'Rank (Last 30d)': r_now, 'Rank (Prior 30d)': r_prev}).dropna()
    rdf['Change'] = (rdf['Rank (Prior 30d)'] - rdf['Rank (Last 30d)']).astype(int)
    rdf['Trend']  = rdf['Change'].apply(lambda x: '🟢 Rising' if x>0 else ('🔴 Falling' if x<0 else '⚪ Stable'))
    rdf.index.name = 'Item (Grouped)'
    st.dataframe(rdf.sort_values('Rank (Last 30d)').reset_index(), use_container_width=True, hide_index=True)

    # PER-ITEM DRILLDOWN
    st.markdown("---")
    st.subheader("🔍 Per-Item Sushi Drilldown")
    dm = st.radio("Drill by", ["Grouped","Exact SKU"], horizontal=True, key="sus_drill_mode")
    if dm == "Grouped":
        opts = sorted(sus['item_base'].unique())
        sel = st.selectbox("Select Sushi Group", opts, key="sus_g_sel")
        idf = sus[sus['item_base'] == sel]
    else:
        opts = sorted(sus['item_name'].unique())
        sel = st.selectbox("Select Exact SKU", opts, key="sus_e_sel")
        idf = sus[sus['item_name'] == sel]

    ia,ib,ic = st.columns(3)
    ia.metric("Revenue",    inr(idf['final_total'].sum()))
    ib.metric("Plates",     f"{int(idf['qty'].sum()):,}")
    ic.metric("Bill Pct",   f"{bill_pct(idf, total_bills)}%")

    iv2 = st.radio("Breakdown", ["Daily","Weekly","Monthly"], horizontal=True, key="sus_item_view")
    if iv2 == "Daily":
        it = idf.groupby('sale_date').agg(qty=('qty','sum'), revenue=('final_total','sum')).reset_index()
        fig = px.bar(it, x='sale_date', y='qty', title=f"Daily Plates — {sel}", color_discrete_sequence=['#ec4899'])
        fig.update_yaxes(tickformat=',d'); st.plotly_chart(fig, use_container_width=True)
        fig2 = px.bar(it, x='sale_date', y='revenue', title=f"Daily Revenue — {sel}", color_discrete_sequence=['#be185d'])
        fig2.update_yaxes(tickformat=',d'); st.plotly_chart(fig2, use_container_width=True)
    elif iv2 == "Weekly":
        it = idf.groupby('Week_Label').agg(qty=('qty','sum'), revenue=('final_total','sum')).reset_index()
        it = it.sort_values('Week_Label', key=lambda s: week_sort_key(s, idf))
        fig = px.bar(it, x='Week_Label', y='qty', title=f"Weekly Plates — {sel}", color_discrete_sequence=['#ec4899'], text='qty')
        fig.update_traces(texttemplate='%{text:,}', textposition='outside')
        fig.update_xaxes(title="Week Starting"); fig.update_yaxes(tickformat=',d'); st.plotly_chart(fig, use_container_width=True)
        fig2 = px.bar(it, x='Week_Label', y='revenue', title=f"Weekly Revenue — {sel}", color_discrete_sequence=['#be185d'], text='revenue')
        fig2.update_traces(texttemplate='₹%{text:,}', textposition='outside')
        fig2.update_xaxes(title="Week Starting"); fig2.update_yaxes(tickformat=',d'); st.plotly_chart(fig2, use_container_width=True)
    else:
        it = idf.groupby('YearMonth').agg(qty=('qty','sum'), revenue=('final_total','sum')).reset_index()
        fig = px.bar(it, x='YearMonth', y='qty', title=f"Monthly Plates — {sel}", color_discrete_sequence=['#ec4899'], text='qty')
        fig.update_traces(texttemplate='%{text:,}', textposition='outside')
        fig.update_yaxes(tickformat=',d'); st.plotly_chart(fig, use_container_width=True)
        fig2 = px.bar(it, x='YearMonth', y='revenue', title=f"Monthly Revenue — {sel}", color_discrete_sequence=['#be185d'], text='revenue')
        fig2.update_traces(texttemplate='₹%{text:,}', textposition='outside')
        fig2.update_yaxes(tickformat=',d'); st.plotly_chart(fig2, use_container_width=True)

# ─────────────────────────────────────────────────────────────────────────────
# TAB 6 — SKU INTELLIGENCE EXPLORER
# ─────────────────────────────────────────────────────────────────────────────
elif tab == "🔍 SKU Intelligence Explorer":
    st.title("🔍 SKU Intelligence Explorer")
    st.caption("Everything about one menu item — revenue, velocity, penetration, growth, rank.")

    total_bills = df['invoice_no'].nunique()
    cats = ['All'] + sorted(df['category'].unique())
    sel_cat = st.selectbox("Filter by Category", cats, key="sku_cat")
    pool = df if sel_cat == 'All' else df[df['category'] == sel_cat]
    sel_item = st.selectbox("Select Menu Item", sorted(pool['item_name'].unique()), key="sku_item")
    idf = df[df['item_name'] == sel_item]

    total_rev = int(df['final_total'].sum())
    i_rev  = int(idf['final_total'].sum())
    i_qty  = int(idf['qty'].sum())
    i_bp   = bill_pct(idf, total_bills)
    avg_qty_per_bill = round(idf.groupby('invoice_no')['qty'].sum().mean(), 2)
    best_day  = idf.groupby('Day_of_Week')['qty'].sum().idxmax()
    peak_hour = idf.groupby('hour')['qty'].sum().idxmax()
    contrib   = round(i_rev / total_rev * 100, 2) if total_rev > 0 else 0

    # Rank trend
    cutoff = df['sale_date'].max()
    all_rev_now  = df[df['sale_date'] > cutoff - pd.Timedelta(days=30)].groupby('item_name')['qty'].sum()
    all_rev_prev = df[(df['sale_date'] > cutoff - pd.Timedelta(days=60)) &
                      (df['sale_date'] <= cutoff - pd.Timedelta(days=30))].groupby('item_name')['qty'].sum()
    rank_now  = int(all_rev_now.rank(ascending=False).get(sel_item, 0))
    rank_prev = int(all_rev_prev.rank(ascending=False).get(sel_item, 0))
    rank_delta = rank_prev - rank_now

    c1,c2,c3 = st.columns(3)
    c1.metric("Total Revenue",      inr(i_rev))
    c2.metric("Total Plates Sold",  f"{i_qty:,}")
    c3.metric("Menu Contribution",  f"{contrib}%", help="This item's share of total revenue")

    c4,c5,c6 = st.columns(3)
    c4.metric("Bill Penetration",   f"{i_bp}%",   help="% of bills that included this item")
    c5.metric("Avg Qty per Bill",   str(avg_qty_per_bill), help="How many units per bill on average")
    c6.metric("Peak Selling Hour",  f"{peak_hour}:00–{peak_hour+1}:00")

    c7,c8,c9 = st.columns(3)
    c7.metric("Best Selling Day",   best_day)
    c8.metric("Rank (Last 30d)",    f"#{rank_now}")
    c9.metric("Rank Change",        f"{'↑' if rank_delta>0 else '↓' if rank_delta<0 else '='}{abs(rank_delta)}",
              help="vs prior 30 days. ↑ = improving rank (lower number)")

    st.markdown("---")
    st.subheader("📈 Item Trend")
    iv3 = st.radio("View", ["Daily","Weekly","Monthly"], horizontal=True, key="sku_view")

    if iv3 == "Daily":
        t = idf.groupby('sale_date').agg(qty=('qty','sum'), revenue=('final_total','sum')).reset_index()
        fig = px.line(t, x='sale_date', y='qty', title=f"Daily Plates — {sel_item}",
                      markers=True, color_discrete_sequence=['#f59e0b'])
        fig.update_yaxes(tickformat=',d'); st.plotly_chart(fig, use_container_width=True)
        fig2 = px.line(t, x='sale_date', y='revenue', title=f"Daily Revenue — {sel_item}",
                       markers=True, color_discrete_sequence=['#d97706'])
        fig2.update_yaxes(tickformat=',d'); st.plotly_chart(fig2, use_container_width=True)
    elif iv3 == "Weekly":
        t = idf.groupby('Week_Label').agg(qty=('qty','sum'), revenue=('final_total','sum')).reset_index()
        t = t.sort_values('Week_Label', key=lambda s: week_sort_key(s, idf))
        fig = px.bar(t, x='Week_Label', y='qty', title=f"Weekly Plates — {sel_item}", color_discrete_sequence=['#f59e0b'], text='qty')
        fig.update_traces(texttemplate='%{text:,}', textposition='outside')
        fig.update_xaxes(title="Week Starting"); fig.update_yaxes(tickformat=',d'); st.plotly_chart(fig, use_container_width=True)
        fig2 = px.bar(t, x='Week_Label', y='revenue', title=f"Weekly Revenue — {sel_item}", color_discrete_sequence=['#d97706'], text='revenue')
        fig2.update_traces(texttemplate='₹%{text:,}', textposition='outside')
        fig2.update_xaxes(title="Week Starting"); fig2.update_yaxes(tickformat=',d'); st.plotly_chart(fig2, use_container_width=True)
    else:
        t = idf.groupby('YearMonth').agg(qty=('qty','sum'), revenue=('final_total','sum')).reset_index()
        fig = px.bar(t, x='YearMonth', y='qty', title=f"Monthly Plates — {sel_item}", color_discrete_sequence=['#f59e0b'], text='qty')
        fig.update_traces(texttemplate='%{text:,}', textposition='outside')
        fig.update_yaxes(tickformat=',d'); st.plotly_chart(fig, use_container_width=True)
        fig2 = px.bar(t, x='YearMonth', y='revenue', title=f"Monthly Revenue — {sel_item}", color_discrete_sequence=['#d97706'], text='revenue')
        fig2.update_traces(texttemplate='₹%{text:,}', textposition='outside')
        fig2.update_yaxes(tickformat=',d'); st.plotly_chart(fig2, use_container_width=True)

    st.subheader("🕐 Hourly Sales Pattern")
    hr_agg = idf.groupby('hour')['qty'].sum().reset_index()
    fig3 = px.bar(hr_agg, x='hour', y='qty', title=f"Sales by Hour — {sel_item}",
                  color='qty', color_continuous_scale='YlOrRd')
    fig3.update_xaxes(dtick=1, title="Hour"); fig3.update_yaxes(tickformat=',d')
    st.plotly_chart(fig3, use_container_width=True)

# ─────────────────────────────────────────────────────────────────────────────
# TAB 7 — CENTRAL KITCHEN PLANNER
# ─────────────────────────────────────────────────────────────────────────────
elif tab == "📦 Central Kitchen Planner":
    st.title("📦 Central Kitchen Production Planner")

    cats = ['All'] + sorted(df['category'].unique())
    sel_cat = st.selectbox("Filter by Category", cats, key="ck_cat")
    pool = df if sel_cat == 'All' else df[df['category'] == sel_cat]

    buffer_pct = st.slider("Safety Buffer %", 0, 50, 25, 5)

    st.markdown("---")
    st.subheader("🗓️ Day-of-Week Profile — Selected Item")
    sel_item = st.selectbox("Select Item", sorted(pool['item_name'].unique()), key="ck_item")
    sku = pool[pool['item_name'] == sel_item]

    dow_avg = sku.groupby(['Day_of_Week','sale_date'])['qty'].sum().reset_index() \
                 .groupby('Day_of_Week')['qty'].mean().reindex(DOW).fillna(0).reset_index()
    dow_avg.columns = ['Day','Avg Sold']
    dow_avg['Recommended Prep'] = (dow_avg['Avg Sold'] * (1 + buffer_pct/100)).round(0).astype(int)

    fig = px.bar(dow_avg, x='Day', y='Recommended Prep',
                 title=f"Recommended Daily Prep — {sel_item} ({buffer_pct}% buffer)",
                 color='Recommended Prep', color_continuous_scale='Viridis', text='Recommended Prep')
    fig.update_traces(textposition='outside'); fig.update_yaxes(tickformat=',d')
    st.plotly_chart(fig, use_container_width=True)
    st.dataframe(dow_avg.rename(columns={'Avg Sold':'Avg Historic Sales/Day'}),
                 use_container_width=True, hide_index=True)

    # ROLLING FORECAST (last 4 weeks weighted)
    st.markdown("---")
    st.subheader("📊 Rolling Forecast vs Historical Average")
    st.caption("Rolling uses last 4 weeks (weighted: 40%/30%/20%/10% most→least recent). "
               "Use this to detect demand shifts not visible in the flat average.")

    cutoff = pool['sale_date'].max()
    weights = [(1, 0.40), (2, 0.30), (3, 0.20), (4, 0.10)]

    all_items = sorted(pool['item_name'].unique())
    roll_rows = []
    for item in all_items:
        idf = pool[pool['item_name'] == item]
        hist_avg = idf.groupby(['Day_of_Week','sale_date'])['qty'].sum().reset_index() \
                      .groupby('Day_of_Week')['qty'].mean().reindex(DOW).fillna(0)

        roll_dow = pd.Series(0.0, index=DOW)
        for (wk, wt) in weights:
            wk_data = idf[(idf['sale_date'] > cutoff - pd.Timedelta(weeks=wk)) &
                          (idf['sale_date'] <= cutoff - pd.Timedelta(weeks=wk-1))]
            if not wk_data.empty:
                wk_avg = wk_data.groupby(['Day_of_Week','sale_date'])['qty'].sum().reset_index() \
                                .groupby('Day_of_Week')['qty'].mean().reindex(DOW).fillna(0)
                roll_dow += wk_avg * wt

        row = {'Item': item}
        for d in DOW:
            row[f"{d[:3]} (Hist)"] = int(round(hist_avg.get(d, 0) * (1+buffer_pct/100)))
            row[f"{d[:3]} (Roll)"] = int(round(roll_dow.get(d, 0) * (1+buffer_pct/100)))

        hist_total = sum(int(round(hist_avg.get(d,0)*(1+buffer_pct/100))) for d in DOW)
        roll_total = sum(int(round(roll_dow.get(d,0)*(1+buffer_pct/100))) for d in DOW)
        delta = roll_total - hist_total

        if delta > hist_total * 0.2:
            risk = "🔴 Underprep Risk"
        elif delta < -hist_total * 0.2:
            risk = "🟡 Overstock Risk"
        else:
            risk = "🟢 Stable"

        row['Risk'] = risk
        roll_rows.append(row)

    roll_df = pd.DataFrame(roll_rows)
    st.dataframe(roll_df, use_container_width=True, hide_index=True)
    st.caption("🔴 Underprep Risk = rolling forecast >20% above historical avg. "
               "🟡 Overstock Risk = rolling forecast >20% below historical avg.")

    # FULL PRODUCTION TABLE
    st.markdown("---")
    st.subheader(f"📋 Full Production Schedule ({sel_cat}) — Historical Avg")
    kit_rows = []
    for item, grp in pool.groupby('item_name'):
        row = {'Item': item}
        weekly = 0
        for d in DOW:
            avg = grp[grp['Day_of_Week']==d].groupby('sale_date')['qty'].sum().mean()
            rec = int(round((avg if not pd.isna(avg) else 0) * (1+buffer_pct/100)))
            row[d[:3]] = rec
            weekly += rec
        row['Weekly Total'] = weekly
        kit_rows.append(row)
    st.dataframe(pd.DataFrame(kit_rows).sort_values('Weekly Total', ascending=False),
                 use_container_width=True, hide_index=True)

# ─────────────────────────────────────────────────────────────────────────────
# TAB 8 — OPERATIONS HEALTH MONITOR
# ─────────────────────────────────────────────────────────────────────────────
elif tab == "🏥 Operations Health Monitor":
    st.title("🏥 Operations Health Monitor")

    total_bills = df['invoice_no'].nunique()

    # Bills per hour
    st.subheader("⚡ Order Throughput — Bills per Hour")
    st.caption("How many bills are processed per hour? Indicates kitchen velocity and counter load.")
    ops = df.groupby('sale_date').agg(min_h=('hour','min'), max_h=('hour','max'),
                                       bills=('invoice_no','nunique')).reset_index()
    ops['op_hrs'] = (ops['max_h'] - ops['min_h'] + 1).clip(lower=1)
    ops['bills_per_hr'] = (ops['bills'] / ops['op_hrs']).round(1)
    ops['dow'] = pd.to_datetime(ops['sale_date']).dt.day_name()

    fig = px.line(ops, x='sale_date', y='bills_per_hr', markers=True,
                  title="Daily Bills per Operating Hour", color_discrete_sequence=['#10b981'])
    fig.update_yaxes(title="Bills/Hr")
    st.plotly_chart(fig, use_container_width=True)

    dow_thr = ops.groupby('dow')['bills_per_hr'].mean().reindex(DOW).reset_index()
    dow_thr.columns = ['Day', 'Avg Bills/Hr']
    fig2 = px.bar(dow_thr, x='Day', y='Avg Bills/Hr',
                  title="Avg Bills per Hour by Day of Week", color='Avg Bills/Hr',
                  color_continuous_scale='Blues')
    fig2.update_yaxes(tickformat='.1f')
    st.plotly_chart(fig2, use_container_width=True)

    # Ticket size trend
    st.markdown("---")
    st.subheader("🎟️ Ticket Size (AOV) Trend by Hour")
    hr_aov = df.groupby('hour').apply(
        lambda x: x['final_total'].sum() / x['invoice_no'].nunique() if x['invoice_no'].nunique()>0 else 0
    ).reset_index()
    hr_aov.columns = ['Hour', 'AOV']
    fig3 = px.line(hr_aov, x='Hour', y='AOV', markers=True,
                   title="Average Order Value by Hour of Day", color_discrete_sequence=['#f59e0b'])
    fig3.update_xaxes(dtick=1); fig3.update_yaxes(tickformat=',d', title="AOV (₹)")
    st.plotly_chart(fig3, use_container_width=True)

    # Menu efficiency
    st.markdown("---")
    st.subheader("🍽️ Menu Efficiency")
    st.caption("How much revenue comes from top 10 vs bottom 20 SKUs?")

    sku_rev = df.groupby('item_name')['final_total'].sum().sort_values(ascending=False)
    total_rev = int(sku_rev.sum())
    top10_rev  = int(sku_rev.head(10).sum())
    bot20_rev  = int(sku_rev.tail(20).sum())
    top10_pct  = round(top10_rev / total_rev * 100, 1) if total_rev > 0 else 0
    bot20_pct  = round(bot20_rev / total_rev * 100, 1) if total_rev > 0 else 0

    e1,e2,e3 = st.columns(3)
    e1.metric("Total SKUs",            str(len(sku_rev)))
    e2.metric("Top 10 SKUs Revenue",   f"{top10_pct}% of total",
              help=f"₹{top10_rev:,} from just 10 items")
    e3.metric("Bottom 20 SKUs Revenue", f"{bot20_pct}% of total",
              help=f"₹{bot20_rev:,} — evaluate for removal or reinvention")

    sku_df = sku_rev.reset_index()
    sku_df.columns = ['Item','Revenue']
    sku_df['Cumulative %'] = (sku_df['Revenue'].cumsum() / sku_df['Revenue'].sum() * 100).round(1)
    fig4 = px.line(sku_df, x=sku_df.index+1, y='Cumulative %',
                   title="Revenue Pareto — Cumulative % as SKU Count Grows",
                   labels={'x':'SKU Rank (sorted by revenue)','Cumulative %':'Cumulative Revenue %'})
    fig4.add_hline(y=80, line_dash='dash', line_color='red',
                   annotation_text="80% revenue threshold", annotation_position="bottom right")
    st.plotly_chart(fig4, use_container_width=True)

    # SKU Complexity
    st.markdown("---")
    st.subheader("🔧 SKU Complexity Index")
    st.caption("How many slow-moving SKUs are cluttering your menu?")
    avg_sku_rev = total_rev / len(sku_rev)
    slow = sku_rev[sku_rev < avg_sku_rev * 0.3]
    st.metric("Slow-Moving SKUs (< 30% of avg)", f"{len(slow)} items",
              help="Items generating less than 30% of the average SKU revenue. Consider bundling, promoting, or removing.")
    with st.expander("View Slow-Moving SKUs"):
        s_df = slow.reset_index()
        s_df.columns = ['Item','Revenue (₹)']
        st.dataframe(s_df, use_container_width=True, hide_index=True)

# ─────────────────────────────────────────────────────────────────────────────
# TAB 9 — INSIGHTS & RECOMMENDATIONS
# ─────────────────────────────────────────────────────────────────────────────
elif tab == "💡 Insights & Recommendations":
    st.title("💡 Insights & Recommendations")
    st.caption("Actionable, data-driven guidance from your sales patterns. Each insight tells you **what to do**, not just what happened.")

    total_bills  = df['invoice_no'].nunique()
    total_rev    = int(df['final_total'].sum())
    total_plates = int(df['qty'].sum())
    n_days       = df['sale_date'].nunique()
    avg_daily    = total_rev / n_days if n_days > 0 else 0
    cutoff       = df['sale_date'].max()

    # ── Build Menu Engineering data (same logic as Sales Intelligence) ──
    me = df.groupby(['item_name','category']).agg(
        qty=('qty','sum'), revenue=('final_total','sum')
    ).reset_index()
    me['avg_price'] = (me['revenue'] / me['qty']).round(0)
    n_skus = len(me)
    pop_thresh   = 0.70 * (me['qty'].sum() / n_skus) if n_skus > 0 else 0
    price_thresh = (me['revenue'].sum() / me['qty'].sum()) if me['qty'].sum() > 0 else 0

    def _q(row):
        hv = row['qty'] >= pop_thresh
        hp = row['avg_price'] >= price_thresh
        if hv and hp:     return 'Stars'
        if hv and not hp: return 'Workhorses'
        if not hv and hp: return 'Puzzles'
        return 'Dogs'
    me['q'] = me.apply(_q, axis=1)
    stars      = me[me['q']=='Stars'].sort_values('revenue', ascending=False)
    puzzles    = me[me['q']=='Puzzles'].sort_values('revenue', ascending=False)
    dogs       = me[me['q']=='Dogs'].sort_values('qty')
    workhorses = me[me['q']=='Workhorses'].sort_values('revenue', ascending=False)

    # ── WoW from RAW (never filtered) ──
    rc = RAW['sale_date'].max()
    rw_this = int(RAW[RAW['sale_date'] > rc - pd.Timedelta(days=7)]['final_total'].sum())
    rw_prev = int(RAW[(RAW['sale_date'] > rc - pd.Timedelta(days=14)) &
                      (RAW['sale_date'] <= rc - pd.Timedelta(days=7))]['final_total'].sum())
    wow_now = ((rw_this - rw_prev) / rw_prev * 100) if rw_prev > 0 else None

    # ── Day-of-week averages ──
    dow_avg = df.groupby(['Day_of_Week','sale_date'])['final_total'].sum().reset_index()
    dow_avg = dow_avg.groupby('Day_of_Week')['final_total'].mean()
    dow_order = ['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday']
    weakest_day  = dow_avg.reindex(dow_order).dropna().idxmin()
    strongest_day = dow_avg.reindex(dow_order).dropna().idxmax()
    weakest_rev  = int(dow_avg[weakest_day])
    strongest_rev = int(dow_avg[strongest_day])

    # ── Peak & slow hours ──
    hr_rev = df.groupby('hour')['final_total'].sum()
    peak_hr  = int(hr_rev.idxmax())
    slow_hr  = int(hr_rev.idxmin())
    peak_pct = round(hr_rev.max() / total_rev * 100, 1)

    # ── Bill size distribution ──
    bill_totals = df.groupby('invoice_no')['final_total'].sum()
    small_bills = int((bill_totals < 200).sum())
    small_pct   = round(small_bills / len(bill_totals) * 100, 1) if len(bill_totals) > 0 else 0

    # ── Basket pairs ──
    pairs = {}
    for inv, grp in df.groupby('invoice_no')['item_name']:
        items = sorted(grp.unique())
        if len(items) > 1:
            for a, b in combinations(items, 2):
                pairs[(a, b)] = pairs.get((a, b), 0) + 1
    top_pair = max(pairs.items(), key=lambda x: x[1]) if pairs else None

    # ── Dead SKUs (0 plates in selected period) vs all-time menu ──
    all_items_raw  = RAW['item_name'].nunique()
    active_items   = df['item_name'].nunique()
    dead_count     = all_items_raw - active_items

    # ── Pricing opportunity: high-volume items priced below average ──
    price_opp = me[(me['qty'] >= pop_thresh) & (me['avg_price'] < price_thresh)].sort_values('qty', ascending=False)

    # ─────────────────────────────────────────────────────────────────────────────
    # SECTION 1 — REVENUE MOMENTUM
    # ─────────────────────────────────────────────────────────────────────────────
    st.subheader("📊 Revenue Momentum")
    if wow_now is not None:
        if wow_now >= 10:
            st.success(f"**Strong week.** Revenue is up **{wow_now:.1f}%** vs the week before (₹{rw_this:,} vs ₹{rw_prev:,}). "
                       "Keep the current menu mix and staffing — don't fix what isn't broken.")
        elif wow_now >= 3:
            st.success(f"**Positive momentum.** Revenue up **{wow_now:.1f}%** WoW. "
                       "Push the top 2–3 Puzzles harder on social this week to build on the trend.")
        elif wow_now <= -10:
            st.error(f"**Revenue is down {abs(wow_now):.1f}% this week** vs last week (₹{rw_this:,} vs ₹{rw_prev:,}). "
                     f"**Action:** Check if a popular item ran out of stock, or if there was a closure/shortened hours day. "
                     f"Run a limited-time offer (e.g. ₹50 off any combo order) this weekend to recover.")
        elif wow_now <= -3:
            st.warning(f"**Slight dip.** Revenue down **{abs(wow_now):.1f}%** WoW. "
                       "Not alarming yet — but push a weekend special and monitor. "
                       "Check if your {weakest_day} numbers are dragging the average down.")
        else:
            st.info(f"Revenue is flat WoW ({wow_now:+.1f}%). Stability is good for a food kiosk, but there is clear upside. "
                    "Consider promoting a Puzzle item this week to unlock growth.")

    wknd_rev_p  = int(df[df['is_weekend']]['final_total'].sum())
    wknd_days_p = df[df['is_weekend']]['sale_date'].nunique()
    wkday_days_p = df[~df['is_weekend']]['sale_date'].nunique()
    if wknd_days_p > 0 and wkday_days_p > 0:
        wknd_d = wknd_rev_p / wknd_days_p
        wkday_d = int(df[~df['is_weekend']]['final_total'].sum()) / wkday_days_p
        wknd_premium = (wknd_d / wkday_d - 1) * 100 if wkday_d > 0 else 0
        if wknd_premium >= 20:
            st.success(f"**Weekend premium is healthy at +{wknd_premium:.0f}%** — weekends generate {inr(int(wknd_d))} vs {inr(int(wkday_d))} on weekdays. "
                       "Your weekend customers spend more. Consider a weekend-only premium combo or add-on item.")
        elif wknd_premium < 5:
            st.warning(f"**Weekends are barely outperforming weekdays** (+{wknd_premium:.0f}%). "
                       "A food kiosk should see 20–40% higher weekend numbers. "
                       "**Action:** Create a weekend-exclusive item or bundle (e.g. 'Saturday Special Dimsum Platter') to drive trial.")

    # ─────────────────────────────────────────────────────────────────────────────
    # SECTION 2 — MENU ACTIONS
    # ─────────────────────────────────────────────────────────────────────────────
    st.markdown("---")
    st.subheader("🍽️ Menu Actions")

    with st.expander(f"⭐ Protect your Stars ({len(stars)} items) — Never let these run out", expanded=True):
        if not stars.empty:
            star_list = ", ".join(f"**{r['item_name']}** ({int(r['qty'])} plates)"
                                  for _, r in stars.head(5).iterrows())
            st.success(
                f"These items drive your revenue and volume: {star_list}. "
                "**Actions:** (1) Always have ingredients stocked for these. "
                "(2) Put them at eye-level on your display board. "
                "(3) Train staff to recommend these first when asked. "
                "(4) Never discount these — they sell themselves."
            )
        else:
            st.info("No Stars identified in the selected period. Broaden your date range.")

    with st.expander(f"🧩 Promote your Puzzles ({len(puzzles)} items) — Good price, low awareness", expanded=True):
        if not puzzles.empty:
            for _, row in puzzles.head(4).iterrows():
                st.warning(
                    f"**{row['item_name']}** (₹{int(row['avg_price'])}/plate, only {int(row['qty'])} plates sold) — "
                    f"This item earns above-average revenue per plate but customers aren't ordering it enough. "
                    f"**Try:** Feature it in your next Instagram story, place it as 'Chef's Pick' on the board, "
                    f"or offer a free taste to walk-ins this weekend."
                )
        else:
            st.info("No Puzzles found — every item either sells well or earns well. Great balance.")

    with st.expander(f"🐕 Review your Dogs ({len(dogs)} items) — Low volume + low price", expanded=False):
        if not dogs.empty:
            truly_dead = dogs[dogs['qty'] <= 5]
            if not truly_dead.empty:
                dead_names = ", ".join(f"**{r['item_name']}** ({int(r['qty'])} plates)"
                                       for _, r in truly_dead.head(8).iterrows())
                st.error(
                    f"These items sold almost nothing: {dead_names}. "
                    "**Action:** Remove them from the menu in the next 2 weeks unless they have a strategic reason to stay. "
                    "A shorter menu reduces kitchen complexity, speeds up service, and reduces food waste."
                )
            low_dogs = dogs[dogs['qty'] > 5]
            if not low_dogs.empty:
                st.warning(
                    f"{len(low_dogs)} items are in the Dog zone but still sell a few plates. "
                    "Try repricing them ₹20–30 lower or bundling with a Star to test if demand responds."
                )
        else:
            st.success("No Dogs in your menu. Every item is earning its place.")

    with st.expander(f"💰 Pricing Opportunity ({len(price_opp)} items) — High volume, below-average price"):
        if not price_opp.empty:
            for _, row in price_opp.head(4).iterrows():
                gap = int(price_thresh - row['avg_price'])
                potential = int(row['qty'] * gap)
                st.info(
                    f"**{row['item_name']}** — sells {int(row['qty'])} plates but priced ₹{int(row['avg_price'])}, "
                    f"which is ₹{gap} below the menu average. "
                    f"A ₹{min(gap, 20)} price increase would add ~{inr(int(row['qty'] * min(gap, 20)))} revenue "
                    f"without hurting volume significantly."
                )
        else:
            st.success("Pricing looks well-calibrated. No obvious underpriced high-volume items.")

    # ─────────────────────────────────────────────────────────────────────────────
    # SECTION 3 — OPERATIONAL ACTIONS
    # ─────────────────────────────────────────────────────────────────────────────
    st.markdown("---")
    st.subheader("⚙️ Operational Actions")

    col1, col2 = st.columns(2)
    with col1:
        st.info(
            f"**Peak Hour: {peak_hr}:00–{peak_hr+1}:00** generates **{peak_pct}%** of daily revenue. "
            f"Ensure all ingredients are prepped, all staff are on station, and the display board is clean and visible "
            f"at least 30 minutes before this window."
        )
        if small_pct > 30:
            st.warning(
                f"**{small_pct}% of bills are under ₹200.** That's {small_bills:,} small-ticket orders. "
                "These customers are ordering single items. "
                "**Action:** Train staff to say: *'Would you like to add [Star item] for ₹X?'* — "
                "even converting 20% of these to ₹300+ bills adds significant monthly revenue."
            )
        else:
            st.success(f"Only {small_pct}% of bills are under ₹200. Customers are buying well.")

    with col2:
        st.warning(
            f"**{weakest_day} is your slowest day** — avg revenue {inr(weakest_rev)} vs "
            f"{inr(strongest_rev)} on {strongest_day}. "
            f"**Action:** Run a {weakest_day}-only deal (e.g. 'Free extra piece on any Dimsum order every {weakest_day}') "
            f"to drive foot traffic on slow days."
        )
        if dead_count > 0:
            st.warning(
                f"**{dead_count} menu items** from your full history have zero orders in the selected period. "
                "Review and remove items that haven't sold in 30+ days — this simplifies operations and "
                "lets kitchen staff focus on what moves."
            )

    # ─────────────────────────────────────────────────────────────────────────────
    # SECTION 4 — UPSELL & COMBO OPPORTUNITIES
    # ─────────────────────────────────────────────────────────────────────────────
    st.markdown("---")
    st.subheader("🤝 Upsell & Combo Opportunities")

    if top_pair:
        a, b = top_pair[0]
        cnt  = top_pair[1]
        a_price = int(me[me['item_name']==a]['avg_price'].values[0]) if a in me['item_name'].values else 0
        b_price = int(me[me['item_name']==b]['avg_price'].values[0]) if b in me['item_name'].values else 0
        combo_price = int((a_price + b_price) * 0.93)
        st.success(
            f"**Top basket pair: '{a}' + '{b}'** — ordered together **{cnt} times** "
            f"(natural combo). Normal price: ₹{a_price + b_price}. "
            f"**Action:** Create a named combo (e.g. 'Steamio Signature Duo') at ₹{combo_price} "
            f"and put it on your board. It bundles existing demand into a single named offer — "
            f"easier for customers to decide and slightly increases ticket size."
        )

    # Low bill penetration Puzzles = good items customers don't know about
    low_pen_puzzles = []
    for _, row in puzzles.iterrows():
        bp = bill_pct(df[df['item_name']==row['item_name']], total_bills)
        if bp < 5:
            low_pen_puzzles.append((row['item_name'], bp, int(row['avg_price'])))
    if low_pen_puzzles:
        for item_name, bp, price in low_pen_puzzles[:2]:
            st.info(
                f"**{item_name}** (₹{price}) only appears in **{bp}%** of bills but commands a good price. "
                "Most customers have never tried it — it's a hidden gem. "
                "**Action:** Add it to your verbal upsell script: *'Have you tried our [item]? It's a chef favourite.'*"
            )

    # ─────────────────────────────────────────────────────────────────────────────
    # SECTION 5 — THIS WEEK'S ACTION LIST
    # ─────────────────────────────────────────────────────────────────────────────
    st.markdown("---")
    st.subheader("✅ This Week's Action List")
    st.caption("Five specific things to do in the next 7 days, based on your data.")

    actions = []

    if not stars.empty:
        top_star = stars.iloc[0]['item_name']
        actions.append(f"**Stock up on {top_star}** — it's your top seller. Do not let it run out on any single day.")

    if not puzzles.empty:
        top_puzzle = puzzles.iloc[0]['item_name']
        actions.append(f"**Feature '{top_puzzle}' on your board and social** — it's priced well but underordered. "
                       "One Instagram reel or story featuring it could move the needle this week.")

    if not price_opp.empty:
        opp_item = price_opp.iloc[0]['item_name']
        gap = int(price_thresh - price_opp.iloc[0]['avg_price'])
        actions.append(f"**Test a ₹{min(gap,20)} price increase on '{opp_item}'** — it's selling above the popularity threshold "
                       "but priced below average. A small price bump is unlikely to reduce demand significantly.")

    actions.append(f"**Run a {weakest_day} special** — your weakest revenue day. "
                   f"Even a small deal (free add-on, extra piece) can move the avg from {inr(weakest_rev)} closer to your "
                   f"{strongest_day} numbers of {inr(strongest_rev)}.")

    if small_pct > 25:
        actions.append(f"**Brief your team on one upsell line** — {small_pct}% of bills are under ₹200. "
                       "One trained prompt ('Would you like to add X?') during peak hour can meaningfully raise AOV.")
    elif top_pair:
        a2, b2 = top_pair[0]
        actions.append(f"**List '{a2} + {b2}' as a named combo** on your board this week "
                       f"— they're your most co-ordered pair. A named combo converts browsers to buyers faster.")

    for i, action in enumerate(actions[:5], 1):
        st.markdown(f"**{i}.** {action}")

    st.markdown("---")
    st.caption("Insights use the date range selected in the sidebar. "
               "Widen the range for more reliable patterns. Narrow it to focus on a specific period.")

# ─────────────────────────────────────────────────────────────────────────────
# TAB 11 — PERFORMANCE REPORT
# ─────────────────────────────────────────────────────────────────────────────
elif tab == "📋 Performance Report":
    st.title("📋 Performance Report")
    st.caption("Daily, weekly, and monthly operating summary — top sellers, revenue, orders, and UPI reconciliation.")

    period = st.radio("Report Period", ["Daily", "Weekly", "Monthly"], horizontal=True, key="rpt_period")
    st.markdown("---")

    if period == "Daily":
        sel_date = st.date_input("Select Date", value=max_date, min_value=min_date, max_value=max_date, key="rpt_date")
        rdf = RAW[RAW['sale_date'] == pd.Timestamp(sel_date)].copy()
        period_label = pd.Timestamp(sel_date).strftime('%A, %d %b %Y')
        prev_date = sel_date - timedelta(days=1)
        pdf = RAW[RAW['sale_date'] == pd.Timestamp(prev_date)].copy()
        prev_label = prev_date.strftime('%d %b')
        upi_filter = UPI_RAW[UPI_RAW['transaction_date'] == pd.Timestamp(sel_date)] if not UPI_RAW.empty else pd.DataFrame()
        # Chart: hourly breakdown
        c_df = rdf.groupby('hour').agg(revenue=('final_total','sum'), orders=('invoice_no','nunique')).reset_index()
        c_df['label'] = c_df['hour'].apply(lambda h: f"{h:02d}:00")
        c_x = 'label'; c_xtitle = 'Hour'

    elif period == "Weekly":
        avail_weeks = sorted(RAW[['Week_Label','Week_Start']].drop_duplicates()
                             .set_index('Week_Label')['Week_Start'].items(),
                             key=lambda x: x[1], reverse=True)
        avail_week_labels = [w[0] for w in avail_weeks]
        sel_week = st.selectbox("Select Week (starting Monday)", avail_week_labels, key="rpt_week")
        rdf = RAW[RAW['Week_Label'] == sel_week].copy()
        period_label = f"Week of {sel_week}"
        wk_start = rdf['Week_Start'].iloc[0]
        prev_wk_start = wk_start - timedelta(days=7)
        prev_wk_label = prev_wk_start.strftime('%d %b %Y')
        pdf = RAW[RAW['Week_Label'] == prev_wk_label].copy()
        prev_label = f"week of {prev_wk_label}"
        upi_filter = (UPI_RAW[(UPI_RAW['transaction_date'] >= wk_start) &
                               (UPI_RAW['transaction_date'] < wk_start + timedelta(days=7))]
                      if not UPI_RAW.empty else pd.DataFrame())
        # Chart: daily breakdown
        c_df = rdf.groupby('sale_date').agg(revenue=('final_total','sum'), orders=('invoice_no','nunique')).reset_index()
        c_df['label'] = c_df['sale_date'].dt.strftime('%a %d %b')
        c_x = 'label'; c_xtitle = 'Date'

    else:
        avail_months = sorted(RAW['YearMonth'].unique(), reverse=True)
        sel_month = st.selectbox("Select Month", avail_months, key="rpt_month")
        rdf = RAW[RAW['YearMonth'] == sel_month].copy()
        period_label = sel_month
        prev_m = str(pd.Period(sel_month) - 1)
        pdf = RAW[RAW['YearMonth'] == prev_m].copy()
        prev_label = prev_m
        m_start = pd.Timestamp(rdf['sale_date'].min())
        m_end   = pd.Timestamp(rdf['sale_date'].max())
        upi_filter = (UPI_RAW[(UPI_RAW['transaction_date'] >= m_start) &
                               (UPI_RAW['transaction_date'] <= m_end)]
                      if not UPI_RAW.empty else pd.DataFrame())
        # Chart: weekly breakdown
        c_df = rdf.groupby('Week_Label').agg(revenue=('final_total','sum'), orders=('invoice_no','nunique')).reset_index()
        c_df = c_df.sort_values('Week_Label', key=lambda s: week_sort_key(s, rdf))
        c_df['label'] = c_df['Week_Label']
        c_x = 'label'; c_xtitle = 'Week'

    if rdf.empty:
        st.warning(f"No Petpooja data found for {period_label}.")
        st.stop()

    # ── KPI BANNER ──
    st.subheader(f"Summary — {period_label}")
    rev       = int(rdf['final_total'].sum())
    bills     = rdf['invoice_no'].nunique()
    plates    = int(rdf['qty'].sum())
    aov       = rev / bills if bills > 0 else 0
    p_rev     = int(pdf['final_total'].sum()) if not pdf.empty else 0
    p_bills   = pdf['invoice_no'].nunique() if not pdf.empty else 0
    p_plates  = int(pdf['qty'].sum()) if not pdf.empty else 0
    p_aov     = p_rev / p_bills if p_bills > 0 else 0

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Revenue (Petpooja)", f"₹{rev:,}", f"vs ₹{p_rev:,} ({prev_label})" if p_rev else None)
    k2.metric("Total Bills", f"{bills:,}", f"vs {p_bills:,}" if p_bills else None)
    k3.metric("Plates Sold", f"{plates:,}", f"vs {p_plates:,}" if p_plates else None)
    k4.metric("Avg Order Value", f"₹{aov:,.0f}", f"vs ₹{p_aov:,.0f}" if p_aov else None)

    # ── UPI RECONCILIATION ──
    st.markdown("---")
    st.subheader("Revenue Reconciliation — Petpooja vs UPI Bank")
    if upi_filter.empty:
        st.info("No UPI data found for this period. Upload your HDFC Smart Vyapar CSV in **Upload New Data** to see reconciliation.")
    else:
        upi_rev = int(upi_filter['amount'].sum())
        upi_txns = len(upi_filter)
        diff = rev - upi_rev
        r1, r2, r3 = st.columns(3)
        r1.metric("Petpooja Revenue", f"₹{rev:,}")
        r2.metric("UPI Collected", f"₹{upi_rev:,}", f"{upi_txns} transactions")
        if diff > 0:
            r3.metric("Difference (Petpooja − UPI)", f"₹{diff:,}",
                      "Positive = possible test/erroneous bills in Petpooja", delta_color="inverse")
        elif diff < 0:
            r3.metric("Difference (Petpooja − UPI)", f"₹{diff:,}",
                      "Negative = cash/other payments not in UPI", delta_color="off")
        else:
            r3.metric("Difference", "₹0", "Perfectly balanced")
        st.caption("Difference may also reflect partial cash payments, refunds, or timing gaps. "
                   "Use this as a flag — investigate bills on days where difference > ₹2,000.")

    # ── TOP SELLERS ──
    st.markdown("---")
    c_left, c_right = st.columns(2)

    with c_left:
        st.subheader("Top 10 Items by Revenue")
        t_rev = rdf.groupby(['item_name','category']).agg(
            Revenue=('final_total','sum'), Plates=('qty','sum')
        ).reset_index().sort_values('Revenue', ascending=False).head(10)
        t_rev['Rev %'] = (t_rev['Revenue'] / rev * 100).round(1)
        t_rev_disp = t_rev[['item_name','category','Revenue','Rev %','Plates']].copy()
        t_rev_disp.columns = ['Item','Category','Revenue (₹)','% of Period Rev','Plates']
        t_rev_disp['Revenue (₹)'] = t_rev_disp['Revenue (₹)'].apply(lambda x: f"₹{x:,}")
        t_rev_disp['% of Period Rev'] = t_rev_disp['% of Period Rev'].apply(lambda x: f"{x:.1f}%")
        st.dataframe(t_rev_disp, use_container_width=True, hide_index=True)

    with c_right:
        st.subheader("Top 10 Items by Plates Sold")
        t_plates = rdf.groupby(['item_name','category']).agg(
            Plates=('qty','sum'), Revenue=('final_total','sum')
        ).reset_index().sort_values('Plates', ascending=False).head(10)
        t_plates['Plate %'] = (t_plates['Plates'] / plates * 100).round(1)
        t_plates_disp = t_plates[['item_name','category','Plates','Plate %','Revenue']].copy()
        t_plates_disp.columns = ['Item','Category','Plates','% of Total Plates','Revenue (₹)']
        t_plates_disp['Revenue (₹)'] = t_plates_disp['Revenue (₹)'].apply(lambda x: f"₹{x:,}")
        t_plates_disp['% of Total Plates'] = t_plates_disp['% of Total Plates'].apply(lambda x: f"{x:.1f}%")
        st.dataframe(t_plates_disp, use_container_width=True, hide_index=True)

    # ── CATEGORY BREAKDOWN ──
    st.markdown("---")
    st.subheader("Category Performance")
    cat_rpt = rdf.groupby('category').agg(
        Revenue=('final_total','sum'), Plates=('qty','sum'), Bills=('invoice_no','nunique')
    ).reset_index().sort_values('Revenue', ascending=False)
    cat_rpt['Rev %'] = (cat_rpt['Revenue'] / rev * 100).round(1)
    cat_rpt['Plate %'] = (cat_rpt['Plates'] / plates * 100).round(1)
    cat_rpt_disp = cat_rpt.copy()
    cat_rpt_disp['Revenue'] = cat_rpt_disp['Revenue'].apply(lambda x: f"₹{x:,}")
    cat_rpt_disp['Rev %'] = cat_rpt_disp['Rev %'].apply(lambda x: f"{x:.1f}%")
    cat_rpt_disp['Plate %'] = cat_rpt_disp['Plate %'].apply(lambda x: f"{x:.1f}%")
    cat_rpt_disp.columns = ['Category','Revenue (₹)','Plates','Bills','Rev %','Plate %']
    st.dataframe(cat_rpt_disp, use_container_width=True, hide_index=True)

    # ── REVENUE & ORDERS CHART ──
    st.markdown("---")
    st.subheader("Revenue & Orders Chart")
    from plotly.subplots import make_subplots
    fig_r = make_subplots(specs=[[{"secondary_y": True}]])
    fig_r.add_trace(go.Bar(
        x=c_df['label'], y=c_df['revenue'], name='Revenue (₹)',
        marker_color='#10b981',
        text=[f"₹{int(v):,}" for v in c_df['revenue']],
        textposition='outside', textfont_size=10
    ), secondary_y=False)
    fig_r.add_trace(go.Scatter(
        x=c_df['label'], y=c_df['orders'], name='Bills',
        mode='lines+markers+text', line=dict(color='#f59e0b', width=2),
        marker=dict(size=8),
        text=[str(int(v)) for v in c_df['orders']],
        textposition='top center', textfont=dict(color='#f59e0b', size=10)
    ), secondary_y=True)
    fig_r.update_layout(title=f"{period} Revenue (₹) + Bills",
                        xaxis_title=c_xtitle, legend=dict(orientation='h', y=1.1))
    fig_r.update_yaxes(title_text="Revenue (₹)", tickformat=',d', secondary_y=False)
    fig_r.update_yaxes(title_text="Bills", secondary_y=True)
    st.plotly_chart(fig_r, use_container_width=True)

    # ── EMAIL REPORT ──
    st.markdown("---")
    st.subheader("Send This Report by Email")
    with st.expander("Configure & Send Email Report", expanded=False):
        import json as _json
        _cfg_path = "email_config.json"
        _cfg_defaults = {
            "smtp_host": "smtp.gmail.com", "smtp_port": 587,
            "smtp_user": "", "smtp_pass": "", "recipients": "",
            "daily_enabled": False,   "daily_time": "23:30",
            "weekly_enabled": False,  "weekly_time": "23:30",
            "monthly_enabled": False, "monthly_time": "23:30"
        }
        try:
            with open(_cfg_path) as _f:
                _cfg = {**_cfg_defaults, **_json.load(_f)}
        except Exception:
            _cfg = _cfg_defaults.copy()

        e1, e2 = st.columns(2)
        smtp_host = e1.text_input("SMTP Host", value=_cfg["smtp_host"], key="smtp_host")
        smtp_port = e2.number_input("SMTP Port", value=int(_cfg["smtp_port"]), step=1, key="smtp_port")
        e3, e4 = st.columns(2)
        smtp_user = e3.text_input("From Email (your Gmail)", value=_cfg["smtp_user"], key="smtp_user")
        smtp_pass = e4.text_input("App Password", value=_cfg["smtp_pass"], type="password", key="smtp_pass",
                                  help="Gmail: Settings → Security → App Passwords → create one for 'Mail'")
        to_email = st.text_input("Send To (comma-separated)", value=_cfg["recipients"], key="smtp_to")

        st.markdown("**Scheduled Email Reports**")
        sc1, sc2, sc3 = st.columns(3)
        daily_on   = sc1.checkbox("Daily report", value=bool(_cfg["daily_enabled"]),   key="sch_daily")
        weekly_on  = sc2.checkbox("Weekly report (Sunday)", value=bool(_cfg["weekly_enabled"]),  key="sch_weekly")
        monthly_on = sc3.checkbox("Monthly report (last day)", value=bool(_cfg["monthly_enabled"]), key="sch_monthly")
        s1, s2, s3 = st.columns(3)
        daily_time   = s1.text_input("Daily send time (HH:MM)",   value=_cfg["daily_time"],   key="sch_daily_t",   disabled=not daily_on)
        weekly_time  = s2.text_input("Weekly send time (HH:MM)",  value=_cfg["weekly_time"],  key="sch_weekly_t",  disabled=not weekly_on)
        monthly_time = s3.text_input("Monthly send time (HH:MM)", value=_cfg["monthly_time"], key="sch_monthly_t", disabled=not monthly_on)

        col_save, col_send = st.columns(2)
        if col_save.button("💾 Save Email & Schedule Config", key="save_email_cfg"):
            _new_cfg = {
                "smtp_host": smtp_host, "smtp_port": int(smtp_port),
                "smtp_user": smtp_user, "smtp_pass": smtp_pass,
                "recipients": to_email,
                "daily_enabled": daily_on,   "daily_time": daily_time,
                "weekly_enabled": weekly_on, "weekly_time": weekly_time,
                "monthly_enabled": monthly_on, "monthly_time": monthly_time
            }
            with open(_cfg_path, "w") as _f:
                _json.dump(_new_cfg, _f, indent=2)
            st.success("Configuration saved. The email scheduler will pick up the new settings on its next check.")

        if col_send.button("📧 Send Report Now", key="send_email"):
            if not all([smtp_host, smtp_user, smtp_pass, to_email]):
                st.error("Please fill in all email fields.")
            else:
                # Build HTML report
                top5_rev_rows = "".join(
                    f"<tr><td>{r['item_name']}</td><td>₹{int(r['Revenue']):,}</td><td>{r['Rev %']:.1f}%</td></tr>"
                    for _, r in t_rev.head(5).iterrows()
                )
                top5_plates_rows = "".join(
                    f"<tr><td>{r['item_name']}</td><td>{int(r['Plates']):,}</td><td>{r['Plate %']:.1f}%</td></tr>"
                    for _, r in t_plates.head(5).iterrows()
                )
                cat_rows = "".join(
                    f"<tr><td>{r['Category']}</td><td>₹{int(r['Revenue']):,}</td><td>{r['Rev %']:.1f}%</td><td>{int(r['Plates']):,}</td></tr>"
                    for _, r in cat_rpt.iterrows()
                )
                html_body = f"""
                <html><body style="font-family:Arial,sans-serif;color:#222;max-width:700px;margin:auto">
                <h2 style="color:#10b981">Steamio Engine — {period} Report</h2>
                <h3>{period_label}</h3>
                <table border=0 cellpadding=8 style="width:100%;background:#f9fafb;border-radius:8px">
                <tr><td><b>Revenue (Petpooja)</b></td><td style="font-size:1.3em;color:#10b981">₹{rev:,}</td>
                    <td><b>Bills</b></td><td style="font-size:1.3em">{bills:,}</td></tr>
                <tr><td><b>Plates Sold</b></td><td style="font-size:1.3em">{plates:,}</td>
                    <td><b>Avg Order Value</b></td><td style="font-size:1.3em">₹{aov:,.0f}</td></tr>
                {"<tr><td><b>UPI Revenue</b></td><td style='font-size:1.3em;color:#3b82f6'>₹" + str(upi_rev) + f":,</td><td><b>Difference</b></td><td style='font-size:1.3em;color:{'#ef4444' if diff>500 else '#10b981'}'>₹{diff:,}</td></tr>" if not upi_filter.empty else ""}
                </table>
                <h3 style="margin-top:24px">Top 5 Items by Revenue</h3>
                <table border=1 cellpadding=6 style="width:100%;border-collapse:collapse">
                <tr style="background:#10b981;color:white"><th>Item</th><th>Revenue</th><th>Rev %</th></tr>
                {top5_rev_rows}</table>
                <h3 style="margin-top:24px">Top 5 Items by Plates Sold</h3>
                <table border=1 cellpadding=6 style="width:100%;border-collapse:collapse">
                <tr style="background:#3b82f6;color:white"><th>Item</th><th>Plates</th><th>% of Total</th></tr>
                {top5_plates_rows}</table>
                <h3 style="margin-top:24px">Category Breakdown</h3>
                <table border=1 cellpadding=6 style="width:100%;border-collapse:collapse">
                <tr style="background:#6d28d9;color:white"><th>Category</th><th>Revenue</th><th>Rev %</th><th>Plates</th></tr>
                {cat_rows}</table>
                <p style="color:#888;font-size:0.85em;margin-top:32px">
                Generated by Steamio Intelligence Hub | {pd.Timestamp.now().strftime('%d %b %Y %H:%M')}</p>
                </body></html>
                """
                try:
                    msg = MIMEMultipart('alternative')
                    msg['Subject'] = f"Steamio {period} Report — {period_label}"
                    msg['From']    = smtp_user
                    msg['To']     = to_email
                    msg.attach(MIMEText(html_body, 'html'))
                    recipients = [e.strip() for e in to_email.split(',')]
                    with smtplib.SMTP(smtp_host, int(smtp_port)) as server:
                        server.starttls()
                        server.login(smtp_user, smtp_pass)
                        server.sendmail(smtp_user, recipients, msg.as_string())
                    st.success(f"Report sent to {to_email}")
                except Exception as e_mail:
                    st.error(f"Email failed: {e_mail}")

# ─────────────────────────────────────────────────────────────────────────────
# TAB 12 — CUSTOMER RETENTION
# ─────────────────────────────────────────────────────────────────────────────
elif tab == "👥 Customer Retention":
    st.title("👥 Customer Retention")
    st.caption("Repeat customer analysis from UPI transaction names. Not 100% accurate (names vary by UPI app) but gives solid directional insight on loyalty.")

    if UPI_RAW.empty:
        st.info("No UPI data uploaded yet. Go to **Upload New Data** → UPI Bank Statement section to upload your HDFC Smart Vyapar CSV.")
        st.stop()

    upi = UPI_RAW.copy()

    # ── SUMMARY METRICS ──
    total_upi_txns = len(upi)
    total_upi_rev  = int(upi['amount'].sum())
    total_customers = upi['payer_name'].nunique()

    k1, k2, k3 = st.columns(3)
    k1.metric("Total UPI Transactions", f"{total_upi_txns:,}")
    k2.metric("Total UPI Revenue", f"₹{total_upi_rev:,}")
    k3.metric("Unique Payer Names", f"{total_customers:,}")

    st.markdown("---")

    # ── REPEAT CUSTOMER ANALYSIS ──
    cust = upi.groupby('payer_name').agg(
        Visits=('transaction_date', 'nunique'),
        Transactions=('id', 'count'),
        Total_Spend=('amount', 'sum'),
        First_Visit=('transaction_date', 'min'),
        Last_Visit=('transaction_date', 'max'),
    ).reset_index()
    cust['Avg Spend/Visit'] = (cust['Total_Spend'] / cust['Visits']).round(0).astype(int)
    cust['Days Since Last'] = (pd.Timestamp.now().normalize() - cust['Last_Visit']).dt.days

    repeat = cust[cust['Visits'] >= 2].sort_values('Visits', ascending=False)
    one_time = cust[cust['Visits'] == 1]

    r1, r2, r3 = st.columns(3)
    r1.metric("Repeat Customers (2+ visits)", f"{len(repeat):,}",
              f"{len(repeat)/total_customers*100:.1f}% of all")
    r2.metric("One-Time Customers", f"{len(one_time):,}",
              f"{len(one_time)/total_customers*100:.1f}% of all")
    r3.metric("Avg Spend per Visit (repeats)",
              f"₹{int(repeat['Avg Spend/Visit'].mean()):,}" if not repeat.empty else "—")

    st.markdown("---")
    st.subheader("Top Repeat Customers")
    st.caption("Sorted by number of visit days. Each visit day = a day they made at least one UPI payment.")

    if repeat.empty:
        st.info("No repeat customers found yet in the uploaded UPI data.")
    else:
        top_repeats = repeat.head(50).copy()
        top_repeats['First_Visit'] = top_repeats['First_Visit'].dt.strftime('%d %b %Y')
        top_repeats['Last_Visit']  = top_repeats['Last_Visit'].dt.strftime('%d %b %Y')
        top_repeats['Total_Spend'] = top_repeats['Total_Spend'].apply(lambda x: f"₹{x:,}")
        top_repeats['Avg Spend/Visit'] = top_repeats['Avg Spend/Visit'].apply(lambda x: f"₹{x:,}")
        top_repeats.columns = ['Customer Name','Visit Days','Transactions','Total Spend',
                                'First Visit','Last Visit','Avg Spend/Visit','Days Since Last']
        st.dataframe(top_repeats, use_container_width=True, hide_index=True)

        # Visit frequency chart
        st.markdown("---")
        st.subheader("Visit Frequency Distribution")
        freq = cust['Visits'].value_counts().sort_index().reset_index()
        freq.columns = ['Visit Days','Customers']
        fig_freq = px.bar(freq, x='Visit Days', y='Customers',
                          title="How many customers visited X times?",
                          color='Customers', color_continuous_scale='Blues',
                          text='Customers')
        fig_freq.update_traces(texttemplate='%{text:,}', textposition='outside')
        st.plotly_chart(fig_freq, use_container_width=True)

        # Top spenders
        st.markdown("---")
        st.subheader("Top 20 Customers by Total Spend")
        top_spend = cust.sort_values('Total_Spend', ascending=False).head(20).copy()
        fig_spend = px.bar(top_spend, x='Total_Spend', y='payer_name', orientation='h',
                           title="Top 20 Spenders — UPI Total",
                           color='Total_Spend', color_continuous_scale='Greens',
                           text='Total_Spend')
        fig_spend.update_traces(texttemplate='₹%{text:,}', textposition='outside')
        fig_spend.update_layout(yaxis={'categoryorder':'total ascending'})
        fig_spend.update_xaxes(tickformat=',d')
        st.plotly_chart(fig_spend, use_container_width=True)

        # ── CHURN SIGNAL ──
        st.markdown("---")
        st.subheader("Churn Signal — Customers Who Haven't Come Back")
        churn_days = st.slider("Flag customers not seen in last N days", 14, 90, 30, key="churn_days")
        churned = cust[cust['Days Since Last'] > churn_days].sort_values('Total_Spend', ascending=False)
        st.metric(f"Customers not seen in >{churn_days} days", f"{len(churned):,}")
        if not churned.empty:
            ch = churned.head(30).copy()
            ch['Total_Spend'] = ch['Total_Spend'].apply(lambda x: f"₹{x:,}")
            ch['Last_Visit']  = ch['Last_Visit'].dt.strftime('%d %b %Y')
            ch.columns = ['Name','Visit Days','Txns','Total Spend','First Visit','Last Visit',
                          'Avg Spend/Visit','Days Since Last']
            st.dataframe(ch[['Name','Visit Days','Total Spend','Last Visit','Days Since Last']],
                         use_container_width=True, hide_index=True)

# ─────────────────────────────────────────────────────────────────────────────
# TAB 13 — UPLOAD NEW DATA
# ─────────────────────────────────────────────────────────────────────────────
elif tab == "⬆️ Upload New Data":
    st.title("⬆️ Upload New Sales Data")
    st.caption("Upload your Petpooja CSV export. New rows are inserted; duplicates are automatically skipped.")

    # ── HOW TO EXPORT FROM PETPOOJA ──
    with st.expander("📖 How to export from Petpooja (click to expand)", expanded=False):
        st.markdown("""
**Steps to get the Item-wise Sales report from Petpooja:**

1. Log in to your **Petpooja dashboard** → go to **Reports**
2. Select **Item-wise Sales Report**
3. Set the date range to the period you want to add (e.g. yesterday, last 7 days)
4. Click **Export → CSV / Excel**
5. Come back here and upload that file below

The dashboard will automatically map columns, skip any rows already in the database, and refresh your charts.
        """)

    st.markdown("---")

    # ── EXPECTED FORMAT ──
    st.subheader("Expected CSV Format")
    st.caption("Your CSV should have these columns (column names are flexible — we auto-detect them):")
    st.dataframe(pd.DataFrame([{
        'sale_date': '2026-05-24',
        'timestamp': '2026-05-24 19:30:00',
        'invoice_no': '1042',
        'item_name': 'Chilli Cream Cheese',
        'price': '239',
        'qty': '1',
        'final_total': '239',
        'category': 'Dimsum'
    }]), use_container_width=True, hide_index=True)

    st.markdown("---")

    # ── FILE UPLOADER ──
    uploaded = st.file_uploader(
        "Drop your Petpooja CSV here",
        type=["csv"],
        help="Export the Item-wise Sales report from Petpooja and upload it here."
    )

    if uploaded is not None:
        try:
            raw_upload = pd.read_csv(uploaded)
        except Exception as e:
            st.error(f"Could not read file: {e}")
            st.stop()

        st.subheader("📋 Preview of Uploaded File")
        st.dataframe(raw_upload.head(10), use_container_width=True, hide_index=True)
        st.caption(f"File has **{len(raw_upload):,} rows** and columns: `{list(raw_upload.columns)}`")

        # ── COLUMN MAPPING ──
        # Flexible detection: map common Petpooja column variations to standard names
        COL_MAP = {
            'sale_date':   ['sale_date', 'date', 'bill_date', 'order_date', 'Sale Date', 'Date'],
            'timestamp':   ['timestamp', 'time', 'bill_time', 'order_time', 'Timestamp', 'Time', 'DateTime'],
            'invoice_no':  ['invoice_no', 'invoice', 'bill_no', 'order_no', 'Invoice No', 'Bill No', 'Invoice Number'],
            'item_name':   ['item_name', 'item', 'product', 'dish', 'menu_item', 'Item Name', 'Item', 'Product Name'],
            'price':       ['price', 'unit_price', 'rate', 'Price', 'Unit Price', 'Rate'],
            'qty':         ['qty', 'quantity', 'units', 'Qty', 'Quantity', 'Units'],
            'final_total': ['final_total', 'total', 'amount', 'net_amount', 'Final Total', 'Total', 'Amount', 'Net Amount'],
            'category':    ['category', 'dept', 'department', 'group', 'Category', 'Department', 'Group'],
        }

        # Build rename mapping
        cols_lower = {c.lower().strip(): c for c in raw_upload.columns}
        rename = {}
        missing = []
        for std, variants in COL_MAP.items():
            found = False
            for v in variants:
                if v.lower().strip() in cols_lower:
                    rename[cols_lower[v.lower().strip()]] = std
                    found = True
                    break
            if not found:
                missing.append(std)

        if missing:
            st.error(
                f"⚠️ Could not find columns for: **{', '.join(missing)}**. "
                f"Your file has: `{list(raw_upload.columns)}`. "
                "Please rename them to match the expected format above."
            )
            st.stop()

        upload_df = raw_upload.rename(columns=rename)[list(COL_MAP.keys())].copy()

        # ── CLEAN & VALIDATE ──
        upload_df['sale_date']   = pd.to_datetime(upload_df['sale_date'],   errors='coerce').dt.date
        upload_df['timestamp']   = pd.to_datetime(upload_df['timestamp'],   errors='coerce')
        upload_df['final_total'] = pd.to_numeric(upload_df['final_total'],  errors='coerce').fillna(0).astype(int)
        upload_df['qty']         = pd.to_numeric(upload_df['qty'],          errors='coerce').fillna(0).astype(int)
        upload_df['price']       = pd.to_numeric(upload_df['price'],        errors='coerce').fillna(0).astype(int)
        upload_df['invoice_no']  = upload_df['invoice_no'].astype(str).str.strip()
        upload_df['item_name']   = upload_df['item_name'].astype(str).str.strip()
        upload_df['category']    = upload_df['category'].astype(str).str.strip()

        bad_rows = upload_df[upload_df['sale_date'].isna() | upload_df['timestamp'].isna()]
        if not bad_rows.empty:
            st.warning(f"⚠️ {len(bad_rows)} rows have unparseable dates and will be skipped.")
            upload_df = upload_df.dropna(subset=['sale_date', 'timestamp'])

        # ── DUPLICATE DETECTION — targeted DB query for upload date range only ──
        with st.spinner("Checking for duplicates in the database…"):
            u_min = str(upload_df['sale_date'].min())
            u_max = str(upload_df['sale_date'].max())
            existing_db = db.query(
                f"SELECT invoice_no::text, item_name, "
                f"to_char(timestamp, 'YYYY-MM-DD HH24:MI:SS') AS ts "
                f"FROM steamio_historical_sales "
                f"WHERE sale_date BETWEEN '{u_min}' AND '{u_max}';",
                ttl=0
            )
            existing_keys = set(
                existing_db['ts'].astype(str) + '|' +
                existing_db['invoice_no'].astype(str) + '|' +
                existing_db['item_name']
            )

        upload_df['_key'] = (
            upload_df['timestamp'].dt.strftime('%Y-%m-%d %H:%M:%S') + '|' +
            upload_df['invoice_no'] + '|' +
            upload_df['item_name']
        )
        new_rows = upload_df[~upload_df['_key'].isin(existing_keys)].drop(columns=['_key'])
        dupes    = len(upload_df) - len(new_rows)

        # ── SUMMARY BEFORE INSERT ──
        st.markdown("---")
        st.subheader("📊 Upload Summary")
        s1, s2, s3 = st.columns(3)
        s1.metric("Rows in File",    f"{len(upload_df):,}")
        s2.metric("Already in DB",   f"{dupes:,}",   help="Skipped — already exist for this date range")
        s3.metric("New Rows to Add", f"{len(new_rows):,}")

        if not new_rows.empty:
            date_min = new_rows['sale_date'].min()
            date_max = new_rows['sale_date'].max()
            st.info(f"📅 New data covers **{date_min}** → **{date_max}**")
            st.dataframe(new_rows.head(20), use_container_width=True, hide_index=True)
        else:
            st.success("✅ All rows in this file already exist in the database. Nothing to insert.")
            st.stop()

        # ── CONFIRM & BULK INSERT ──
        st.markdown("---")
        st.warning(
            f"You're about to insert **{len(new_rows):,} new rows** into the database. "
            "Duplicates are already excluded."
        )

        confirm = st.button("✅ Confirm & Insert", type="primary")

        if confirm:
            try:
                from psycopg2.extras import execute_values

                insert_rows = new_rows[['sale_date','timestamp','invoice_no',
                                        'item_name','price','qty','final_total','category']].copy()

                tuples = [
                    (
                        str(r.sale_date),
                        r.timestamp.strftime('%Y-%m-%d %H:%M:%S'),
                        str(r.invoice_no),
                        str(r.item_name),
                        int(r.price),
                        int(r.qty),
                        int(r.final_total),
                        str(r.category),
                    )
                    for r in insert_rows.itertuples(index=False)
                ]

                engine = db._instance.engine

                with st.spinner(f"Inserting {len(tuples):,} rows… please wait"):
                    raw_conn = engine.raw_connection()
                    try:
                        cur = raw_conn.cursor()
                        # Reset sequence to current max id so auto-generated ids don't clash
                        cur.execute("""
                            SELECT setval(
                                pg_get_serial_sequence('steamio_historical_sales', 'id'),
                                (SELECT MAX(id) FROM steamio_historical_sales)
                            )
                        """)
                        execute_values(
                            cur,
                            """INSERT INTO steamio_historical_sales
                               (sale_date, timestamp, invoice_no, item_name,
                                price, qty, final_total, category)
                               VALUES %s""",
                            tuples,
                            page_size=500
                        )
                        raw_conn.commit()
                    finally:
                        cur.close()
                        raw_conn.close()

                st.success(
                    f"🎉 Successfully inserted **{len(tuples):,} rows**! "
                    "Press **R** to refresh the dashboard now, or wait ~2 minutes for auto-refresh."
                )
                st.cache_data.clear()
                st.balloons()

            except Exception as e:
                st.error(f"Insert failed: {e}")

    # ── UPI BANK STATEMENT UPLOAD ──────────────────────────────────────────────
    st.markdown("---")
    st.header("UPI Bank Statement Upload")
    st.caption("Upload your HDFC Smart Vyapar UPI transaction CSV. Used for revenue reconciliation and repeat customer analysis.")

    with st.expander("📖 How to export from HDFC Smart Vyapar (click to expand)", expanded=False):
        st.markdown("""
**Steps to get your UPI transaction CSV:**

1. Open the **HDFC Smart Vyapar** app on your phone
2. Go to **Transactions** → **Download / Export**
3. Select the date range (export at least the same period as your Petpooja data)
4. Download the CSV file and upload it here

**Expected columns:** `transaction date`, `transaction time`, `terminal id`, `transaction state`, `transaction amount`, `payer's name`
        """)

    st.subheader("Expected UPI CSV Format")
    st.dataframe(pd.DataFrame([{
        'transaction date': '2026-03-01',
        'transaction time': '10:30:00 PM',
        'terminal id': '82033394',
        'transaction state': 'SaleSuccess',
        'transaction amount': '349',
        "payer's name": 'RAHUL SHARMA'
    }]), use_container_width=True, hide_index=True)

    upi_file = st.file_uploader(
        "Drop your UPI CSV here",
        type=["csv"],
        key="upi_uploader",
        help="Export from HDFC Smart Vyapar and upload here."
    )

    if upi_file is not None:
        try:
            upi_raw = pd.read_csv(upi_file)
        except Exception as e:
            st.error(f"Could not read UPI file: {e}")
            st.stop()

        st.subheader("Preview of UPI File")
        st.dataframe(upi_raw.head(5), use_container_width=True, hide_index=True)
        st.caption(f"File has **{len(upi_raw):,} rows** | Columns: `{list(upi_raw.columns)}`")

        # Normalise column names
        upi_raw.columns = upi_raw.columns.str.strip().str.lower()
        col_map_upi = {
            'transaction_date':    ['transaction date','date'],
            'transaction_time':    ['transaction time','time'],
            'terminal_id':         ['terminal id','terminal_id'],
            'transaction_state':   ['transaction state','transaction_state','state'],
            'amount':              ['transaction amount','amount','transaction_amount'],
            'payer_name':          ["payer's name","payer name","payer_name","name"],
            'time_slot':           ['time slot','time_slot'],
            'stall_place':         ['stall place','stall_place','stall'],
            'day_of_week':         ['day'],
            'time_slot_number':    ['time slot number','time_slot_number','slot number'],
            'week_start':          ['week'],
        }
        rename_upi = {}
        for std, variants in col_map_upi.items():
            for v in variants:
                if v in upi_raw.columns:
                    rename_upi[v] = std
                    break

        upi_raw = upi_raw.rename(columns=rename_upi)
        required_upi = ['transaction_date','transaction_state','amount','payer_name']
        missing_upi = [c for c in required_upi if c not in upi_raw.columns]
        if missing_upi:
            st.error(f"Could not find required columns: **{', '.join(missing_upi)}**. Your file has: `{list(upi_raw.columns)}`")
            st.stop()

        # Clean
        upi_raw['transaction_date'] = pd.to_datetime(upi_raw['transaction_date'], errors='coerce').dt.date
        upi_raw['amount']           = pd.to_numeric(upi_raw['amount'], errors='coerce').fillna(0).astype(int)
        upi_raw['payer_name']       = upi_raw['payer_name'].astype(str).str.strip()
        upi_raw['terminal_id']      = upi_raw.get('terminal_id', pd.Series([''] * len(upi_raw))).astype(str)
        upi_raw['transaction_state']= upi_raw['transaction_state'].astype(str).str.strip()
        upi_raw['time_slot']        = upi_raw['time_slot'].astype(str) if 'time_slot' in upi_raw.columns else ''
        upi_raw['stall_place']      = upi_raw['stall_place'].astype(str) if 'stall_place' in upi_raw.columns else ''
        upi_raw['day_of_week']      = upi_raw['day_of_week'].astype(str) if 'day_of_week' in upi_raw.columns else ''
        upi_raw['time_slot_number'] = pd.to_numeric(upi_raw.get('time_slot_number', 0), errors='coerce').fillna(0).astype(int)

        # Parse week_start
        if 'week_start' in upi_raw.columns:
            upi_raw['week_start'] = pd.to_datetime(upi_raw['week_start'], errors='coerce').dt.date
        else:
            upi_raw['week_start'] = None

        # Parse time
        if 'transaction_time' in upi_raw.columns:
            upi_raw['transaction_time'] = pd.to_datetime(
                upi_raw['transaction_time'].astype(str), format='mixed', errors='coerce'
            ).dt.time
        else:
            upi_raw['transaction_time'] = None

        upi_bad = upi_raw[upi_raw['transaction_date'].isna()]
        if not upi_bad.empty:
            st.warning(f"⚠️ {len(upi_bad)} rows have unparseable dates and will be skipped.")
            upi_raw = upi_raw[upi_raw['transaction_date'].notna()]

        all_success = upi_raw[upi_raw['transaction_state'] == 'SaleSuccess']
        st.info(f"File has **{len(upi_raw):,} total rows** — **{len(all_success):,} SaleSuccess** transactions "
                f"covering dates **{upi_raw['transaction_date'].min()}** to **{upi_raw['transaction_date'].max()}**.")

        # Duplicate check
        date_min = str(upi_raw['transaction_date'].min())
        date_max = str(upi_raw['transaction_date'].max())
        try:
            existing_upi = db.query(
                f"SELECT transaction_date, amount, payer_name FROM steamio_upi_transactions "
                f"WHERE transaction_date BETWEEN '{date_min}' AND '{date_max}' "
                f"AND transaction_state = 'SaleSuccess'",
                ttl="0s"
            )
        except Exception:
            existing_upi = pd.DataFrame()

        if not existing_upi.empty:
            existing_upi['transaction_date'] = pd.to_datetime(existing_upi['transaction_date']).dt.date
            existing_upi['key'] = (existing_upi['transaction_date'].astype(str) + '|' +
                                   existing_upi['amount'].astype(str) + '|' +
                                   existing_upi['payer_name'].str.strip())
            upi_raw['key'] = (upi_raw['transaction_date'].astype(str) + '|' +
                              upi_raw['amount'].astype(str) + '|' +
                              upi_raw['payer_name'])
            new_upi = upi_raw[~upi_raw['key'].isin(existing_upi['key'])].drop(columns=['key'])
        else:
            new_upi = upi_raw.copy()

        st.success(f"**{len(new_upi):,} new rows** to insert (skipping {len(upi_raw) - len(new_upi):,} duplicates).")

        if len(new_upi) == 0:
            st.info("All rows already exist in the database for this date range.")
        else:
            if st.button("Confirm — Insert UPI Data", key="upi_insert"):
                try:
                    from psycopg2.extras import execute_values
                    upi_tuples = []
                    for r in new_upi.itertuples(index=False):
                        upi_tuples.append((
                            str(r.transaction_date),
                            str(r.transaction_time) if r.transaction_time else None,
                            str(r.terminal_id)[:30],
                            str(r.transaction_state)[:30],
                            int(r.amount),
                            str(r.payer_name)[:500],
                            str(getattr(r, 'time_slot', ''))[:60],
                            str(getattr(r, 'stall_place', ''))[:100],
                            str(getattr(r, 'day_of_week', ''))[:20],
                            int(getattr(r, 'time_slot_number', 0) or 0),
                            str(r.week_start) if r.week_start else None,
                        ))

                    engine = db._instance.engine
                    with st.spinner(f"Inserting {len(upi_tuples):,} UPI rows…"):
                        rc = engine.raw_connection()
                        try:
                            uc = rc.cursor()
                            uc.execute("""
                                SELECT setval(
                                    pg_get_serial_sequence('steamio_upi_transactions','id'),
                                    COALESCE((SELECT MAX(id) FROM steamio_upi_transactions), 0)
                                )
                            """)
                            execute_values(
                                uc,
                                """INSERT INTO steamio_upi_transactions
                                   (transaction_date, transaction_time, terminal_id, transaction_state,
                                    amount, payer_name, time_slot, stall_place, day_of_week,
                                    time_slot_number, week_start)
                                   VALUES %s""",
                                upi_tuples, page_size=500
                            )
                            rc.commit()
                        finally:
                            uc.close()
                            rc.close()

                    st.success(f"Inserted **{len(upi_tuples):,} UPI rows**! Go to **Customer Retention** tab to explore.")
                    st.cache_data.clear()
                    st.balloons()

                except Exception as e:
                    st.error(f"UPI insert failed: {e}")
