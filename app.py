import streamlit as str_visuals
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import re

# 1. PAGE SETUP
str_visuals.set_page_config(
    page_title="Steamio Executive Intelligence Hub",
    layout="wide",
    initial_sidebar_state="expanded"
)

# 2. DATABASE CONNECTION
try:
    db_connection = str_visuals.connection("postgresql", type="sql")

    @str_visuals.cache_data(ttl=120)
    def fetch_analytics_vault():
        df = db_connection.query(
            "SELECT id, sale_date, timestamp, invoice_no, item_name, price, qty, final_total, category FROM steamio_historical_sales;",
            ttl="2m"
        )
        df['sale_date'] = pd.to_datetime(df['sale_date'])
        df['final_total'] = pd.to_numeric(df['final_total']).fillna(0).astype(int)
        df['qty'] = pd.to_numeric(df['qty']).fillna(0).astype(int)
        df['price'] = pd.to_numeric(df['price']).fillna(0).astype(int)

        # Week start (Monday) as a date label
        df['Week_Start'] = df['sale_date'] - pd.to_timedelta(df['sale_date'].dt.dayofweek, unit='D')
        df['Week_Label'] = df['Week_Start'].dt.strftime('%d %b %Y')

        df['YearMonth'] = df['sale_date'].dt.to_period('M').astype(str)
        df['Day_of_Week'] = df['sale_date'].dt.day_name()

        # Grouped sushi base name: strip "(4 pieces)" / "(8 pieces)" etc.
        df['item_base'] = df['item_name'].str.replace(r'\s*\(\d+\s*pieces?\)', '', regex=True).str.strip()

        return df

    data_frame = fetch_analytics_vault()
except Exception as e:
    str_visuals.error(f"Database connection failed. Details: {e}")
    str_visuals.stop()

if data_frame.empty:
    str_visuals.info("Cloud vault connected but table is empty.")
    str_visuals.stop()

# 3. SIDEBAR
str_visuals.sidebar.title("🍱 Steamio Engine v2.0")
str_visuals.sidebar.write("HSR Layout, Bangalore | Pure Veg Gourmet Asian")
str_visuals.sidebar.markdown("---")

dashboard_tab = str_visuals.sidebar.radio(
    "Select Dashboard",
    [
        "🏆 Executive Command Center",
        "📊 Menu Mix & Category Share",
        "🥟 Dimsum Segment Hub",
        "🍣 Sushi Segment Hub",
        "🔍 Granular Item Explorer",
        "📦 Central Kitchen Production Planner"
    ]
)

# ─── HELPER ───────────────────────────────────────────────────────────────────
def fmt_inr(val):
    return f"₹{int(val):,}"

DOW_ORDER = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']

# ─── SECTION 1: EXECUTIVE COMMAND CENTER ──────────────────────────────────────
if dashboard_tab == "🏆 Executive Command Center":
    str_visuals.title("📈 Executive Command Center")

    total_revenue = int(data_frame['final_total'].sum())
    total_bills   = data_frame['invoice_no'].nunique()
    aov_metric    = round(total_revenue / total_bills, 2) if total_bills > 0 else 0
    total_units   = int(data_frame['qty'].sum())

    k1, k2, k3, k4 = str_visuals.columns(4)
    k1.metric("Gross Revenue",                    fmt_inr(total_revenue))
    k2.metric("Total Distinct Bills",             f"{total_bills:,}")
    k3.metric("Average Order Value (AOV)",        fmt_inr(aov_metric))
    k4.metric("Total Plates Sold",                f"{total_units:,}")

    str_visuals.markdown("---")
    str_visuals.subheader("📈 Time-Series Performance")

    trend = str_visuals.radio("View", ["Daily", "Weekly", "Monthly"], horizontal=True)

    if trend == "Daily":
        daily_rev = data_frame.groupby('sale_date')['final_total'].sum().reset_index()
        daily_ord = data_frame.groupby('sale_date')['invoice_no'].nunique().reset_index()
        daily_rev['final_total'] = daily_rev['final_total'].astype(int)

        c1, c2 = str_visuals.columns(2)
        fig1 = px.area(daily_rev, x='sale_date', y='final_total',
                       title="Daily Revenue (₹)", color_discrete_sequence=['#10b981'])
        fig1.update_yaxes(tickformat=',d')
        c1.plotly_chart(fig1, use_container_width=True)

        fig2 = px.bar(daily_ord, x='sale_date', y='invoice_no',
                      title="Daily Bills (Footfall)", color_discrete_sequence=['#3b82f6'])
        fig2.update_yaxes(tickformat=',d')
        c2.plotly_chart(fig2, use_container_width=True)

    elif trend == "Weekly":
        weekly_rev = data_frame.groupby('Week_Label')['final_total'].sum().reset_index()
        weekly_ord = data_frame.groupby('Week_Label')['invoice_no'].nunique().reset_index()
        # sort by actual week start date
        week_map = data_frame[['Week_Label', 'Week_Start']].drop_duplicates().set_index('Week_Label')['Week_Start']
        weekly_rev = weekly_rev.sort_values('Week_Label', key=lambda s: s.map(week_map))
        weekly_ord = weekly_ord.sort_values('Week_Label', key=lambda s: s.map(week_map))

        c1, c2 = str_visuals.columns(2)
        fig1 = px.line(weekly_rev, x='Week_Label', y='final_total',
                       title="Weekly Revenue (₹)", markers=True, color_discrete_sequence=['#10b981'])
        fig1.update_yaxes(tickformat=',d')
        fig1.update_xaxes(title="Week Starting")
        c1.plotly_chart(fig1, use_container_width=True)

        fig2 = px.bar(weekly_ord, x='Week_Label', y='invoice_no',
                      title="Weekly Bill Count", color_discrete_sequence=['#3b82f6'])
        fig2.update_xaxes(title="Week Starting")
        c2.plotly_chart(fig2, use_container_width=True)

    elif trend == "Monthly":
        monthly_rev = data_frame.groupby('YearMonth')['final_total'].sum().reset_index()
        monthly_ord = data_frame.groupby('YearMonth')['invoice_no'].nunique().reset_index()

        c1, c2 = str_visuals.columns(2)
        fig1 = px.bar(monthly_rev, x='YearMonth', y='final_total',
                      title="Monthly Revenue (₹)", color_discrete_sequence=['#10b981'])
        fig1.update_yaxes(tickformat=',d')
        c1.plotly_chart(fig1, use_container_width=True)

        fig2 = px.line(monthly_ord, x='YearMonth', y='invoice_no',
                       title="Monthly Bill Count", markers=True, color_discrete_sequence=['#3b82f6'])
        c2.plotly_chart(fig2, use_container_width=True)

# ─── SECTION 2: MENU MIX ──────────────────────────────────────────────────────
elif dashboard_tab == "📊 Menu Mix & Category Share":
    str_visuals.title("📊 Strategic Menu Mix Diagnostics")

    col_left, col_right = str_visuals.columns(2)
    with col_left:
        str_visuals.subheader("Revenue Share by Category")
        cat_rev = data_frame.groupby('category')['final_total'].sum().reset_index()
        str_visuals.plotly_chart(
            px.pie(cat_rev, values='final_total', names='category', hole=0.4,
                   color_discrete_sequence=px.colors.qualitative.Pastel),
            use_container_width=True
        )
    with col_right:
        str_visuals.subheader("Plates Volume by Category")
        cat_qty = data_frame.groupby('category')['qty'].sum().reset_index().sort_values('qty', ascending=False)
        str_visuals.plotly_chart(
            px.bar(cat_qty, x='qty', y='category', orientation='h',
                   color='category', color_discrete_sequence=px.colors.qualitative.Safe),
            use_container_width=True
        )

    str_visuals.markdown("---")
    str_visuals.subheader("🏆 Top 15 Best-Selling Items (All Menu)")
    top = data_frame.groupby(['item_name', 'category']).agg(
        qty=('qty', 'sum'), revenue=('final_total', 'sum')
    ).reset_index().sort_values('qty', ascending=False).head(15)
    top.columns = ['Item Name', 'Category', 'Total Units', 'Total Revenue (₹)']
    str_visuals.dataframe(top, use_container_width=True, hide_index=True)

# ─── SECTION 3: DIMSUM SEGMENT HUB ────────────────────────────────────────────
elif dashboard_tab == "🥟 Dimsum Segment Hub":
    str_visuals.title("🥟 Dimsum Segment Hub")

    dimsum_df = data_frame[data_frame['category'].str.lower().str.strip() == 'dimsum'].copy()

    if dimsum_df.empty:
        str_visuals.warning("No Dimsum data found.")
        str_visuals.stop()

    # Category-level KPIs
    d_rev  = int(dimsum_df['final_total'].sum())
    d_qty  = int(dimsum_df['qty'].sum())
    d_items = dimsum_df['item_name'].nunique()
    champion = dimsum_df.groupby('item_name')['qty'].sum().idxmax()

    k1, k2, k3, k4 = str_visuals.columns(4)
    k1.metric("Total Dimsum Revenue", fmt_inr(d_rev))
    k2.metric("Total Plates Sold",    f"{d_qty:,}")
    k3.metric("Unique SKUs",          str(d_items))
    k4.metric("🏆 Champion",          champion)

    str_visuals.markdown("---")

    # ── A: ALL-DIMSUM DISTRIBUTION ──
    str_visuals.subheader("📊 All Dimsum Items — Volume & Revenue Distribution")
    d_agg = dimsum_df.groupby('item_name').agg(
        qty=('qty', 'sum'), revenue=('final_total', 'sum')
    ).reset_index().sort_values('qty', ascending=False)

    ca, cb = str_visuals.columns(2)
    with ca:
        fig = px.bar(d_agg, x='qty', y='item_name', orientation='h',
                     title="Plates Sold per Dimsum Item",
                     color='qty', color_continuous_scale='Greens',
                     labels={'item_name': 'Item', 'qty': 'Plates'})
        fig.update_layout(yaxis={'categoryorder': 'total ascending'})
        str_visuals.plotly_chart(fig, use_container_width=True)
    with cb:
        fig = px.bar(d_agg.sort_values('revenue', ascending=False),
                     x='revenue', y='item_name', orientation='h',
                     title="Revenue per Dimsum Item (₹)",
                     color='revenue', color_continuous_scale='Teal',
                     labels={'item_name': 'Item', 'revenue': '₹'})
        fig.update_layout(yaxis={'categoryorder': 'total ascending'})
        fig.update_xaxes(tickformat=',d')
        str_visuals.plotly_chart(fig, use_container_width=True)

    str_visuals.markdown("---")

    # ── B: TIME-TREND FOR ALL DIMSUMS (category total) ──
    str_visuals.subheader("📈 Dimsum Category Trend Over Time")
    time_view = str_visuals.radio("Time Horizon", ["Daily", "Weekly", "Monthly"],
                                   horizontal=True, key="dimsum_trend")

    if time_view == "Daily":
        t = dimsum_df.groupby('sale_date').agg(qty=('qty','sum'), revenue=('final_total','sum')).reset_index()
        c1, c2 = str_visuals.columns(2)
        fig1 = px.area(t, x='sale_date', y='qty', title="Daily Dimsum Plates",
                       color_discrete_sequence=['#8b5cf6'])
        fig1.update_yaxes(tickformat=',d')
        c1.plotly_chart(fig1, use_container_width=True)
        fig2 = px.area(t, x='sale_date', y='revenue', title="Daily Dimsum Revenue (₹)",
                       color_discrete_sequence=['#6d28d9'])
        fig2.update_yaxes(tickformat=',d')
        c2.plotly_chart(fig2, use_container_width=True)

    elif time_view == "Weekly":
        t = dimsum_df.groupby('Week_Label').agg(qty=('qty','sum'), revenue=('final_total','sum')).reset_index()
        week_map = dimsum_df[['Week_Label','Week_Start']].drop_duplicates().set_index('Week_Label')['Week_Start']
        t = t.sort_values('Week_Label', key=lambda s: s.map(week_map))
        c1, c2 = str_visuals.columns(2)
        fig1 = px.line(t, x='Week_Label', y='qty', title="Weekly Dimsum Plates",
                       markers=True, color_discrete_sequence=['#8b5cf6'])
        fig1.update_xaxes(title="Week Starting")
        fig1.update_yaxes(tickformat=',d')
        c1.plotly_chart(fig1, use_container_width=True)
        fig2 = px.line(t, x='Week_Label', y='revenue', title="Weekly Dimsum Revenue (₹)",
                       markers=True, color_discrete_sequence=['#6d28d9'])
        fig2.update_xaxes(title="Week Starting")
        fig2.update_yaxes(tickformat=',d')
        c2.plotly_chart(fig2, use_container_width=True)

    elif time_view == "Monthly":
        t = dimsum_df.groupby('YearMonth').agg(qty=('qty','sum'), revenue=('final_total','sum')).reset_index()
        c1, c2 = str_visuals.columns(2)
        fig1 = px.bar(t, x='YearMonth', y='qty', title="Monthly Dimsum Plates",
                      color_discrete_sequence=['#8b5cf6'])
        fig1.update_yaxes(tickformat=',d')
        c1.plotly_chart(fig1, use_container_width=True)
        fig2 = px.bar(t, x='YearMonth', y='revenue', title="Monthly Dimsum Revenue (₹)",
                      color_discrete_sequence=['#6d28d9'])
        fig2.update_yaxes(tickformat=',d')
        c2.plotly_chart(fig2, use_container_width=True)

    str_visuals.markdown("---")

    # ── C: PER-ITEM DRILLDOWN ──
    str_visuals.subheader("🔍 Per-Item Dimsum Drilldown")
    selected_dimsum = str_visuals.selectbox("Select Dimsum Item", sorted(dimsum_df['item_name'].unique()))
    item_df = dimsum_df[dimsum_df['item_name'] == selected_dimsum]

    ia, ib = str_visuals.columns(2)
    ia.metric("Item Total Revenue", fmt_inr(item_df['final_total'].sum()))
    ib.metric("Item Total Plates",  f"{int(item_df['qty'].sum()):,}")

    item_view = str_visuals.radio("Breakdown", ["Weekly", "Monthly"], horizontal=True, key="dimsum_item")

    if item_view == "Weekly":
        it = item_df.groupby('Week_Label').agg(qty=('qty','sum'), revenue=('final_total','sum')).reset_index()
        week_map = item_df[['Week_Label','Week_Start']].drop_duplicates().set_index('Week_Label')['Week_Start']
        it = it.sort_values('Week_Label', key=lambda s: s.map(week_map))
        c1, c2 = str_visuals.columns(2)
        fig1 = px.bar(it, x='Week_Label', y='qty', title=f"Weekly Plates — {selected_dimsum}",
                      color_discrete_sequence=['#8b5cf6'])
        fig1.update_xaxes(title="Week Starting"); fig1.update_yaxes(tickformat=',d')
        c1.plotly_chart(fig1, use_container_width=True)
        fig2 = px.bar(it, x='Week_Label', y='revenue', title=f"Weekly Revenue — {selected_dimsum}",
                      color_discrete_sequence=['#6d28d9'])
        fig2.update_xaxes(title="Week Starting"); fig2.update_yaxes(tickformat=',d')
        c2.plotly_chart(fig2, use_container_width=True)
    else:
        it = item_df.groupby('YearMonth').agg(qty=('qty','sum'), revenue=('final_total','sum')).reset_index()
        c1, c2 = str_visuals.columns(2)
        fig1 = px.bar(it, x='YearMonth', y='qty', title=f"Monthly Plates — {selected_dimsum}",
                      color_discrete_sequence=['#8b5cf6'])
        fig1.update_yaxes(tickformat=',d')
        c1.plotly_chart(fig1, use_container_width=True)
        fig2 = px.bar(it, x='YearMonth', y='revenue', title=f"Monthly Revenue — {selected_dimsum}",
                      color_discrete_sequence=['#6d28d9'])
        fig2.update_yaxes(tickformat=',d')
        c2.plotly_chart(fig2, use_container_width=True)

# ─── SECTION 4: SUSHI SEGMENT HUB ─────────────────────────────────────────────
elif dashboard_tab == "🍣 Sushi Segment Hub":
    str_visuals.title("🍣 Sushi Segment Hub")

    sushi_df = data_frame[data_frame['category'].str.lower().str.strip() == 'sushi'].copy()

    if sushi_df.empty:
        str_visuals.warning("No Sushi data found.")
        str_visuals.stop()

    s_rev  = int(sushi_df['final_total'].sum())
    s_qty  = int(sushi_df['qty'].sum())
    s_items = sushi_df['item_name'].nunique()
    s_groups = sushi_df['item_base'].nunique()
    champion = sushi_df.groupby('item_base')['qty'].sum().idxmax()

    k1, k2, k3, k4 = str_visuals.columns(4)
    k1.metric("Total Sushi Revenue",  fmt_inr(s_rev))
    k2.metric("Total Plates Sold",    f"{s_qty:,}")
    k3.metric("Exact SKUs",           str(s_items))
    k4.metric("🏆 Champion (Group)",  champion)

    str_visuals.markdown("---")

    view_mode = str_visuals.radio("View Mode", ["Grouped (e.g. California Veg)", "Exact SKU (4pc / 8pc separate)"],
                                   horizontal=True, key="sushi_mode")

    if view_mode == "Grouped (e.g. California Veg)":
        s_agg = sushi_df.groupby('item_base').agg(
            qty=('qty','sum'), revenue=('final_total','sum')
        ).reset_index().sort_values('qty', ascending=False)
        name_col = 'item_base'
        title_suffix = "(Grouped)"
    else:
        s_agg = sushi_df.groupby('item_name').agg(
            qty=('qty','sum'), revenue=('final_total','sum')
        ).reset_index().sort_values('qty', ascending=False)
        name_col = 'item_name'
        title_suffix = "(Exact SKU)"

    ca, cb = str_visuals.columns(2)
    with ca:
        fig = px.bar(s_agg, x='qty', y=name_col, orientation='h',
                     title=f"Plates Sold per Sushi {title_suffix}",
                     color='qty', color_continuous_scale='Pinkyl',
                     labels={name_col: 'Item', 'qty': 'Plates'})
        fig.update_layout(yaxis={'categoryorder': 'total ascending'})
        str_visuals.plotly_chart(fig, use_container_width=True)
    with cb:
        fig = px.bar(s_agg.sort_values('revenue', ascending=False),
                     x='revenue', y=name_col, orientation='h',
                     title=f"Revenue per Sushi {title_suffix} (₹)",
                     color='revenue', color_continuous_scale='RdPu',
                     labels={name_col: 'Item', 'revenue': '₹'})
        fig.update_layout(yaxis={'categoryorder': 'total ascending'})
        fig.update_xaxes(tickformat=',d')
        str_visuals.plotly_chart(fig, use_container_width=True)

    str_visuals.markdown("---")

    # Time trend
    str_visuals.subheader("📈 Sushi Category Trend Over Time")
    time_view = str_visuals.radio("Time Horizon", ["Daily", "Weekly", "Monthly"],
                                   horizontal=True, key="sushi_trend")

    if time_view == "Daily":
        t = sushi_df.groupby('sale_date').agg(qty=('qty','sum'), revenue=('final_total','sum')).reset_index()
        c1, c2 = str_visuals.columns(2)
        fig1 = px.area(t, x='sale_date', y='qty', title="Daily Sushi Plates",
                       color_discrete_sequence=['#ec4899'])
        fig1.update_yaxes(tickformat=',d')
        c1.plotly_chart(fig1, use_container_width=True)
        fig2 = px.area(t, x='sale_date', y='revenue', title="Daily Sushi Revenue (₹)",
                       color_discrete_sequence=['#be185d'])
        fig2.update_yaxes(tickformat=',d')
        c2.plotly_chart(fig2, use_container_width=True)

    elif time_view == "Weekly":
        t = sushi_df.groupby('Week_Label').agg(qty=('qty','sum'), revenue=('final_total','sum')).reset_index()
        week_map = sushi_df[['Week_Label','Week_Start']].drop_duplicates().set_index('Week_Label')['Week_Start']
        t = t.sort_values('Week_Label', key=lambda s: s.map(week_map))
        c1, c2 = str_visuals.columns(2)
        fig1 = px.line(t, x='Week_Label', y='qty', title="Weekly Sushi Plates",
                       markers=True, color_discrete_sequence=['#ec4899'])
        fig1.update_xaxes(title="Week Starting"); fig1.update_yaxes(tickformat=',d')
        c1.plotly_chart(fig1, use_container_width=True)
        fig2 = px.line(t, x='Week_Label', y='revenue', title="Weekly Sushi Revenue (₹)",
                       markers=True, color_discrete_sequence=['#be185d'])
        fig2.update_xaxes(title="Week Starting"); fig2.update_yaxes(tickformat=',d')
        c2.plotly_chart(fig2, use_container_width=True)

    elif time_view == "Monthly":
        t = sushi_df.groupby('YearMonth').agg(qty=('qty','sum'), revenue=('final_total','sum')).reset_index()
        c1, c2 = str_visuals.columns(2)
        fig1 = px.bar(t, x='YearMonth', y='qty', title="Monthly Sushi Plates",
                      color_discrete_sequence=['#ec4899'])
        fig1.update_yaxes(tickformat=',d')
        c1.plotly_chart(fig1, use_container_width=True)
        fig2 = px.bar(t, x='YearMonth', y='revenue', title="Monthly Sushi Revenue (₹)",
                      color_discrete_sequence=['#be185d'])
        fig2.update_yaxes(tickformat=',d')
        c2.plotly_chart(fig2, use_container_width=True)

    str_visuals.markdown("---")

    # Per-item drilldown
    str_visuals.subheader("🔍 Per-Item Sushi Drilldown")
    drill_mode = str_visuals.radio("Drill by", ["Grouped", "Exact SKU"], horizontal=True, key="sushi_drill_mode")

    if drill_mode == "Grouped":
        item_list = sorted(sushi_df['item_base'].unique())
        selected = str_visuals.selectbox("Select Sushi Group", item_list, key="sushi_drill_sel")
        item_df = sushi_df[sushi_df['item_base'] == selected]
    else:
        item_list = sorted(sushi_df['item_name'].unique())
        selected = str_visuals.selectbox("Select Exact Sushi SKU", item_list, key="sushi_drill_sel2")
        item_df = sushi_df[sushi_df['item_name'] == selected]

    ia, ib = str_visuals.columns(2)
    ia.metric("Item Total Revenue", fmt_inr(item_df['final_total'].sum()))
    ib.metric("Item Total Plates",  f"{int(item_df['qty'].sum()):,}")

    item_view = str_visuals.radio("Breakdown", ["Weekly", "Monthly"], horizontal=True, key="sushi_item")

    if item_view == "Weekly":
        it = item_df.groupby('Week_Label').agg(qty=('qty','sum'), revenue=('final_total','sum')).reset_index()
        week_map = item_df[['Week_Label','Week_Start']].drop_duplicates().set_index('Week_Label')['Week_Start']
        it = it.sort_values('Week_Label', key=lambda s: s.map(week_map))
        c1, c2 = str_visuals.columns(2)
        fig1 = px.bar(it, x='Week_Label', y='qty', title=f"Weekly Plates — {selected}",
                      color_discrete_sequence=['#ec4899'])
        fig1.update_xaxes(title="Week Starting"); fig1.update_yaxes(tickformat=',d')
        c1.plotly_chart(fig1, use_container_width=True)
        fig2 = px.bar(it, x='Week_Label', y='revenue', title=f"Weekly Revenue — {selected}",
                      color_discrete_sequence=['#be185d'])
        fig2.update_xaxes(title="Week Starting"); fig2.update_yaxes(tickformat=',d')
        c2.plotly_chart(fig2, use_container_width=True)
    else:
        it = item_df.groupby('YearMonth').agg(qty=('qty','sum'), revenue=('final_total','sum')).reset_index()
        c1, c2 = str_visuals.columns(2)
        fig1 = px.bar(it, x='YearMonth', y='qty', title=f"Monthly Plates — {selected}",
                      color_discrete_sequence=['#ec4899'])
        fig1.update_yaxes(tickformat=',d')
        c1.plotly_chart(fig1, use_container_width=True)
        fig2 = px.bar(it, x='YearMonth', y='revenue', title=f"Monthly Revenue — {selected}",
                      color_discrete_sequence=['#be185d'])
        fig2.update_yaxes(tickformat=',d')
        c2.plotly_chart(fig2, use_container_width=True)

# ─── SECTION 5: GRANULAR ITEM EXPLORER ────────────────────────────────────────
elif dashboard_tab == "🔍 Granular Item Explorer":
    str_visuals.title("🔍 Menu SKU Micro-Trends Analyzer")

    categories = ['All'] + sorted(data_frame['category'].unique())
    sel_cat = str_visuals.selectbox("Filter by Category", categories)

    if sel_cat == 'All':
        pool = data_frame
    else:
        pool = data_frame[data_frame['category'] == sel_cat]

    selected_item = str_visuals.selectbox("Select Menu Item", sorted(pool['item_name'].unique()))
    item_df = data_frame[data_frame['item_name'] == selected_item]

    sc1, sc2 = str_visuals.columns(2)
    sc1.metric("Total Revenue", fmt_inr(item_df['final_total'].sum()))
    sc2.metric("Total Plates",  f"{int(item_df['qty'].sum()):,}")

    str_visuals.markdown("---")
    view_tier = str_visuals.radio("Time Horizon", ["Daily", "Weekly", "Monthly"], horizontal=True)

    if view_tier == "Daily":
        agg = item_df.groupby('sale_date').agg(qty=('qty','sum'), revenue=('final_total','sum')).reset_index()
        c1, c2 = str_visuals.columns(2)
        fig1 = px.line(agg, x='sale_date', y='qty', title=f"Daily Plates — {selected_item}",
                       markers=True, color_discrete_sequence=['#f59e0b'])
        fig1.update_yaxes(tickformat=',d')
        c1.plotly_chart(fig1, use_container_width=True)
        fig2 = px.line(agg, x='sale_date', y='revenue', title=f"Daily Revenue — {selected_item}",
                       markers=True, color_discrete_sequence=['#d97706'])
        fig2.update_yaxes(tickformat=',d')
        c2.plotly_chart(fig2, use_container_width=True)

    elif view_tier == "Weekly":
        agg = item_df.groupby('Week_Label').agg(qty=('qty','sum'), revenue=('final_total','sum')).reset_index()
        week_map = item_df[['Week_Label','Week_Start']].drop_duplicates().set_index('Week_Label')['Week_Start']
        agg = agg.sort_values('Week_Label', key=lambda s: s.map(week_map))
        c1, c2 = str_visuals.columns(2)
        fig1 = px.bar(agg, x='Week_Label', y='qty', title=f"Weekly Plates — {selected_item}",
                      color_discrete_sequence=['#f59e0b'])
        fig1.update_xaxes(title="Week Starting"); fig1.update_yaxes(tickformat=',d')
        c1.plotly_chart(fig1, use_container_width=True)
        fig2 = px.bar(agg, x='Week_Label', y='revenue', title=f"Weekly Revenue — {selected_item}",
                      color_discrete_sequence=['#d97706'])
        fig2.update_xaxes(title="Week Starting"); fig2.update_yaxes(tickformat=',d')
        c2.plotly_chart(fig2, use_container_width=True)

    elif view_tier == "Monthly":
        agg = item_df.groupby('YearMonth').agg(qty=('qty','sum'), revenue=('final_total','sum')).reset_index()
        c1, c2 = str_visuals.columns(2)
        fig1 = px.bar(agg, x='YearMonth', y='qty', title=f"Monthly Plates — {selected_item}",
                      color_discrete_sequence=['#f59e0b'])
        fig1.update_yaxes(tickformat=',d')
        c1.plotly_chart(fig1, use_container_width=True)
        fig2 = px.bar(agg, x='YearMonth', y='revenue', title=f"Monthly Revenue — {selected_item}",
                      color_discrete_sequence=['#d97706'])
        fig2.update_yaxes(tickformat=',d')
        c2.plotly_chart(fig2, use_container_width=True)

# ─── SECTION 6: CENTRAL KITCHEN PRODUCTION PLANNER ────────────────────────────
elif dashboard_tab == "📦 Central Kitchen Production Planner":
    str_visuals.title("📦 Central Kitchen Production Planner")
    str_visuals.write("Based on historical sales, how many units should the kitchen prep on each day of the week?")

    # Filter by category for focus
    categories = ['All'] + sorted(data_frame['category'].unique())
    sel_cat = str_visuals.selectbox("Filter by Category", categories, key="kitchen_cat")

    if sel_cat == 'All':
        pool = data_frame
    else:
        pool = data_frame[data_frame['category'] == sel_cat]

    # Adjustable buffer
    buffer_pct = str_visuals.slider("Safety Buffer (%)", min_value=0, max_value=50, value=25, step=5)

    str_visuals.markdown("---")

    # ── A: Day-of-Week profile for selected item ──
    str_visuals.subheader("🗓️ Day-of-Week Profile — Per Item")

    selected_item = str_visuals.selectbox("Select Item", sorted(pool['item_name'].unique()), key="kitchen_item")
    sku_df = pool[pool['item_name'] == selected_item]

    # For each (day_of_week, date) pair — sum qty that day, then average across all occurrences of that weekday
    dow_daily = sku_df.groupby(['Day_of_Week', 'sale_date'])['qty'].sum().reset_index()
    dow_avg   = dow_daily.groupby('Day_of_Week')['qty'].mean().reindex(DOW_ORDER).reset_index()
    dow_avg.columns = ['Day of Week', 'Avg Units Sold']
    dow_avg['Avg Units Sold'] = dow_avg['Avg Units Sold'].fillna(0)
    dow_avg['Recommended Prep'] = (dow_avg['Avg Units Sold'] * (1 + buffer_pct / 100)).round(0).astype(int)

    fig = px.bar(dow_avg, x='Day of Week', y='Recommended Prep',
                 title=f"Recommended Daily Prep — {selected_item} (with {buffer_pct}% buffer)",
                 color='Recommended Prep', color_continuous_scale='Viridis',
                 text='Recommended Prep')
    fig.update_traces(textposition='outside')
    fig.update_yaxes(tickformat=',d')
    str_visuals.plotly_chart(fig, use_container_width=True)

    str_visuals.dataframe(
        dow_avg.rename(columns={'Avg Units Sold': 'Avg Historic Sales / Day'}),
        use_container_width=True, hide_index=True
    )

    str_visuals.markdown("---")

    # ── B: Full Production Table — all items in selected category ──
    str_visuals.subheader(f"📋 Full Production Schedule — All Items ({sel_cat})")

    total_days_per_dow = {}
    for d in DOW_ORDER:
        days_with_data = pool[pool['Day_of_Week'] == d]['sale_date'].nunique()
        total_days_per_dow[d] = max(days_with_data, 1)

    # Build pivot: rows = items, cols = days
    kitchen_rows = []
    for item, grp in pool.groupby('item_name'):
        row = {'Item': item}
        item_total = 0
        for d in DOW_ORDER:
            day_grp = grp[grp['Day_of_Week'] == d]
            # sum per date, then average
            if day_grp.empty:
                avg = 0.0
            else:
                avg = day_grp.groupby('sale_date')['qty'].sum().mean()
            rec = round(avg * (1 + buffer_pct / 100))
            row[d] = int(rec)
            item_total += rec
        row['Weekly Total'] = int(item_total)
        kitchen_rows.append(row)

    kitchen_table = pd.DataFrame(kitchen_rows).sort_values('Weekly Total', ascending=False)
    str_visuals.dataframe(kitchen_table, use_container_width=True, hide_index=True)
