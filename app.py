import streamlit as str_visuals
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

# 1. PREMIUM DASHBOARD PAGE CONFIGURATION
str_visuals.set_page_config(
    page_title="Steamio Executive Intelligence Hub",
    layout="wide",
    initial_sidebar_state="expanded"
)

# 2. SECURE CLOUD VAULT CONNECTION RETRIEVAL
try:
    db_connection = str_visuals.connection("postgresql", type="sql")
    
    @str_visuals.cache_data(ttl=120)
    def fetch_analytics_vault():
        # Retrieve all explicit transaction fields
        df = db_connection.query("SELECT id, sale_date, timestamp, invoice_no, item_name, price, qty, final_total, category FROM steamio_historical_sales;", ttl="2m")
        
        # Hard structural standard formatting
        df['sale_date'] = pd.to_datetime(df['sale_date'])
        df['final_total'] = pd.to_numeric(df['final_total']).fillna(0)
        df['qty'] = pd.to_numeric(df['qty']).fillna(0)
        
        # Extra time dimensions for macro trend aggregation
        df['YearMonth'] = df['sale_date'].dt.to_period('M').astype(str)
        df['Week_Number'] = df['sale_date'].dt.isocalendar().week
        df['Day_of_Week'] = df['sale_date'].dt.day_name()
        return df

    data_frame = fetch_analytics_vault()
except Exception as e:
    str_visuals.error(f"Database extraction failed. Ensure secrets are configured. Details: {e}")
    str_visuals.stop()

# Protection banner for unpopulated tables
if data_frame.empty:
    str_visuals.info("Cloud Vault Connected. Please proceed with importing your clean historical sales CSV via the Supabase Table Editor panel.")
    str_visuals.stop()

# 3. SIDEBAR NAVIGATION CONTROLS
str_visuals.sidebar.title("🍱 Steamio Engine v2.0")
str_visuals.sidebar.write("HSR Layout, Bangalore | Pure Veg Gourmet Asian")
str_visuals.sidebar.markdown("---")

dashboard_tab = str_visuals.sidebar.radio(
    "Select Intelligence Dashboard Node",
    [
        "🏆 Executive Command Center",
        "📊 Menu Mix & Category Share",
        "🥟 Dimsum Segment Hub",
        "🍣 Sushi Segment Hub",
        "🔍 Granular Item Explorer",
        "📦 Central Kitchen Production Planner"
    ]
)

# --- SECTION 1: EXECUTIVE COMMAND CENTER ---
if dashboard_tab == "🏆 Executive Command Center":
    str_visuals.title("📈 Executive Command Center")
    
    # Core Financial KPIs
    total_revenue = data_frame['final_total'].sum()
    total_bills = data_frame['invoice_no'].nunique()
    aov_metric = total_revenue / total_bills if total_bills > 0 else 0
    total_units = data_frame['qty'].sum()
    
    kpi_col1, kpi_col2, kpi_col3, kpi_col4 = str_visuals.columns(4)
    kpi_col1.metric("Gross Revenue", f"₹{total_revenue:,.2f}")
    kpi_col2.metric("Total Order Volume (Distinct Bills)", f"{total_bills:,}")
    kpi_col3.metric("Average Order Value (AOV)", f"₹{aov_metric:,.2f}")
    kpi_col4.metric("Total Food Units Plates Sold", f"{total_units:,}")
    
    str_visuals.markdown("---")
    str_visuals.subheader("📈 Time-Series Performance Matrices")
    
    trend_type = str_visuals.radio("Toggle Horizon Dimension View", ["Daily Trends", "Weekly Growth Trends", "Monthly Performance Trends"], horizontal=True)
    
    if trend_type == "Daily Trends":
        daily_rev = data_frame.groupby('sale_date')['final_total'].sum().reset_index()
        daily_ord = data_frame.groupby('sale_date')['invoice_no'].nunique().reset_index()
        
        c1, c2 = str_visuals.columns(2)
        c1.plotly_chart(px.area(daily_rev, x='sale_date', y='final_total', title="Daily Revenue Velocity Line (₹)", color_discrete_sequence=['#10b981']), use_container_width=True)
        c2.plotly_chart(px.bar(daily_ord, x='sale_date', y='invoice_no', title="Daily Distinct Bills Ordered (Footfall)", color_discrete_sequence=['#3b82f6']), use_container_width=True)
        
    elif trend_type == "Weekly Growth Trends":
        weekly_rev = data_frame.groupby('Week_Number')['final_total'].sum().reset_index()
        weekly_ord = data_frame.groupby('Week_Number')['invoice_no'].nunique().reset_index()
        
        c1, c2 = str_visuals.columns(2)
        c1.plotly_chart(px.line(weekly_rev, x='Week_Number', y='final_total', title="Weekly Net Revenue Momentum (₹)", markers=True, color_discrete_sequence=['#10b981']), use_container_width=True)
        c2.plotly_chart(px.bar(weekly_ord, x='Week_Number', y='invoice_no', title="Weekly Consolidated Order Volume Density", color_discrete_sequence=['#3b82f6']), use_container_width=True)
        
    elif trend_type == "Monthly Performance Trends":
        monthly_rev = data_frame.groupby('YearMonth')['final_total'].sum().reset_index()
        monthly_ord = data_frame.groupby('YearMonth')['invoice_no'].nunique().reset_index()
        
        c1, c2 = str_visuals.columns(2)
        c1.plotly_chart(px.bar(monthly_rev, x='YearMonth', y='final_total', title="Monthly Financial Intake Runway (₹)", color_discrete_sequence=['#10b981']), use_container_width=True)
        c2.plotly_chart(px.line(monthly_ord, x='YearMonth', y='invoice_no', title="Monthly Base Guest Transactions Count", markers=True, color_discrete_sequence=['#3b82f6']), use_container_width=True)

# --- SECTION 2: MENU MIX & CATEGORY SHARE ---
elif dashboard_tab == "📊 Menu Mix & Category Share":
    str_visuals.title("📊 Strategic Menu Mix Diagnostics")
    
    col_left, col_right = str_visuals.columns(2)
    
    with col_left:
        str_visuals.subheader("Total Revenue Contribution by Share")
        cat_rev = data_frame.groupby('category')['final_total'].sum().reset_index()
        str_visuals.plotly_chart(px.pie(cat_rev, values='final_total', names='category', hole=0.4, color_discrete_sequence=px.colors.qualitative.Pastel), use_container_width=True)
        
    with col_right:
        str_visuals.subheader("Plates Volume Movement by Category")
        cat_qty = data_frame.groupby('category')['qty'].sum().reset_index().sort_values(by='qty', ascending=False)
        str_visuals.plotly_chart(px.bar(cat_qty, x='qty', y='category', orientation='h', color='category', color_discrete_sequence=px.colors.qualitative.Safe), use_container_width=True)

    str_visuals.markdown("---")
    str_visuals.subheader("🏆 Absolute Top Best-Selling Items across Whole Menu")
    top_overall = data_frame.groupby(['item_name', 'category'])['qty'].sum().reset_index().sort_values(by='qty', ascending=False).head(15)
    top_overall.columns = ['Menu Item Name', 'Core Category Block', 'Total Units Dispatched']
    str_visuals.dataframe(top_overall, use_container_width=True, hide_index=True)

# --- SECTION 3: DIMSUM SEGMENT HUB ---
elif dashboard_tab == "🥟 Dimsum Segment Hub":
    str_visuals.title("🥟 Dimsum Vertical Segmentation Hub")
    
    dimsum_df = data_frame[data_frame['category'].str.lower().str.strip() == 'dimsum']
    
    if dimsum_df.empty:
        str_visuals.warning("No rows categorized as 'Dimsum' detected in database tables.")
    else:
        top_dimsum = dimsum_df.groupby('item_name')['qty'].sum().reset_index().sort_values(by='qty', ascending=False).iloc[0]['item_name']
        str_visuals.info(f"🏆 Current Dimsum Champion Item: **{top_dimsum}**")
        
        str_visuals.subheader("Dimsum Category Velocity Over Time")
        sub_tab = str_visuals.radio("Dimsum Metric Target Filter", ["Daily Plate Volume", "Weekly Plate Volume", "Monthly Plate Volume"], horizontal=True)
        
        if sub_tab == "Daily Plate Volume":
            metric_df = dimsum_df.groupby('sale_date')['qty'].sum().reset_index()
            str_visuals.plotly_chart(px.area(metric_df, x='sale_date', y='qty', title="Daily Dimsum Plates Sold", color_discrete_sequence=['#8b5cf6']), use_container_width=True)
        elif sub_tab == "Weekly Plate Volume":
            metric_df = dimsum_df.groupby('Week_Number')['qty'].sum().reset_index()
            str_visuals.plotly_chart(px.line(metric_df, x='Week_Number', y='qty', title="Weekly Aggregated Dimsum Volume Run", markers=True, color_discrete_sequence=['#8b5cf6']), use_container_width=True)
        elif sub_tab == "Monthly Plate Volume":
            metric_df = dimsum_df.groupby('YearMonth')['qty'].sum().reset_index()
            str_visuals.plotly_chart(px.bar(metric_df, x='YearMonth', y='qty', title="Monthly Total Consolidated Dimsum Dispatches", color_discrete_sequence=['#8b5cf6']), use_container_width=True)

# --- SECTION 4: SUSHI SEGMENT HUB ---
elif dashboard_tab == "🍣 Sushi Segment Hub":
    str_visuals.title("🍣 Sushi Vertical Segmentation Hub")
    
    sushi_df = data_frame[data_frame['category'].str.lower().str.strip() == 'sushi']
    
    if sushi_df.empty:
        str_visuals.warning("No rows categorized as 'Sushi' detected in database tables.")
    else:
        top_sushi = sushi_df.groupby('item_name')['qty'].sum().reset_index().sort_values(by='qty', ascending=False).iloc[0]['item_name']
        str_visuals.info(f"🏆 Current Sushi Champion Item: **{top_sushi}**")
        
        str_visuals.subheader("Sushi Category Velocity Over Time")
        sub_tab_s = str_visuals.radio("Sushi Metric Target Filter", ["Daily Roll Volume", "Weekly Roll Volume", "Monthly Roll Volume"], horizontal=True)
        
        if sub_tab_s == "Daily Roll Volume":
            metric_df = sushi_df.groupby('sale_date')['qty'].sum().reset_index()
            str_visuals.plotly_chart(px.area(metric_df, x='sale_date', y='qty', title="Daily Sushi Plates Sold", color_discrete_sequence=['#ec4899']), use_container_width=True)
        elif sub_tab_s == "Weekly Roll Volume":
            metric_df = sushi_df.groupby('Week_Number')['qty'].sum().reset_index()
            str_visuals.plotly_chart(px.line(metric_df, x='Week_Number', y='qty', title="Weekly Aggregated Sushi Volume Run", markers=True, color_discrete_sequence=['#ec4899']), use_container_width=True)
        elif sub_tab_s == "Monthly Roll Volume":
            metric_df = sushi_df.groupby('YearMonth')['qty'].sum().reset_index()
            str_visuals.plotly_chart(px.bar(metric_df, x='YearMonth', y='qty', title="Monthly Total Consolidated Sushi Dispatches", color_discrete_sequence=['#ec4899']), use_container_width=True)

# --- SECTION 5: GRANULAR ITEM EXPLORER ---
elif dashboard_tab == "🔍 Granular Item Explorer":
    str_visuals.title("🔍 Menu SKU Micro-Trends Analyzer")
    str_visuals.write("Isolate individual menu items to dissect their lifecycle trends.")
    
    unique_items_list = sorted(data_frame['item_name'].unique())
    selected_item = str_visuals.selectbox("Select Menu Item Target Focus", unique_items_list, index=0)
    
    item_isolated_df = data_frame[data_frame['item_name'] == selected_item]
    
    item_revenue = item_isolated_df['final_total'].sum()
    item_qty = item_isolated_df['qty'].sum()
    
    sc1, sc2 = str_visuals.columns(2)
    sc1.metric(f"Total Lifetime Sales Value (INR)", f"₹{item_revenue:,.2f}")
    sc2.metric(f"Total Physical Plates Handed Out", f"{item_qty:,} Units")
    
    str_visuals.markdown("---")
    str_visuals.subheader(f"📊 Lifecycle Demand Velocity Profiles for: {selected_item}")
    
    view_tier = str_visuals.radio("Time Horizon Focus", ["Daily Item Count", "Weekly Item Count", "Monthly Item Count"], horizontal=True)
    
    if view_tier == "Daily Item Count":
        agg_item = item_isolated_df.groupby('sale_date')['qty'].sum().reset_index()
        str_visuals.plotly_chart(px.line(agg_item, x='sale_date', y='qty', title=f"Daily Run Rates - {selected_item}", markers=True, color_discrete_sequence=['#f59e0b']), use_container_width=True)
    elif view_tier == "Weekly Item Count":
        agg_item = item_isolated_df.groupby('Week_Number')['qty'].sum().reset_index()
        str_visuals.plotly_chart(px.bar(agg_item, x='Week_Number', y='qty', title=f"Weekly Total Batches Moved - {selected_item}", color_discrete_sequence=['#f59e0b']), use_container_width=True)
    elif view_tier == "Monthly Item Count":
        agg_item = item_isolated_df.groupby('YearMonth')['qty'].sum().reset_index()
        str_visuals.plotly_chart(px.bar(agg_item, x='YearMonth', y='qty', title=f"Monthly Rolling Traction Performance - {selected_item}", color_discrete_sequence=['#f59e0b']), use_container_width=True)

# --- SECTION 6: CENTRAL KITCHEN PRODUCTION PLANNER ---
elif dashboard_tab == "📦 Central Kitchen Production Planner":
    str_visuals.title("📦 Predictive Central Kitchen Engine")
    str_visuals.write("Day-of-Week consistency matrix models designed to optimize kitchen batch size prep cycles.")
    
    str_visuals.markdown("### 🗓️ Day-of-Week Consistency Profile Analysis")
    
    unique_skus = sorted(data_frame['item_name'].unique())
    target_sku = str_visuals.selectbox("Choose Target Item for Day-of-Week Consistency Analysis", unique_skus, index=0)
    
    sku_block = data_frame[data_frame['item_name'] == target_sku]
    
    # Isolate individual weekday averages to look at specific days (e.g. Monday vs Monday)
    weekday_profile = sku_block.groupby(['Day_of_Week', 'sale_date'])['qty'].sum().reset_index()
    weekday_averages = weekday_profile.groupby('Day_of_Week')['qty'].mean().reindex(['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']).reset_index()
    weekday_averages.columns = ['Day of Week', 'Average Historic Unit Demand']
    
    str_visuals.plotly_chart(px.bar(weekday_averages, x='Day of Week', y='Average Historic Unit Demand', title=f"Day-Of-Week Historic Consistency Profile: {target_sku}", color='Average Historic Unit Demand', color_continuous_scale='Viridis'), use_container_width=True)
    
    str_visuals.markdown("---")
    str_visuals.subheader("🚀 Central Kitchen Next-Day Preparation Targets Builder")
    
    # Adjustable Safety Buffer Slider
    buffer_pct = str_visuals.slider("Adjust Central Kitchen Safety Buffer Padding Cushion (%)", min_value=0, max_value=50, value=25, step=5)
    
    # Algorithmic preparation projections mapping
    total_days_tracked = (data_frame['sale_date'].max() - data_frame['sale_date'].min()).days
    if total_days_tracked <= 0: total_days_tracked = 1
    
    kitchen_base = data_frame.groupby(['item_name', 'category'])['qty'].sum().reset_index()
    kitchen_base['Baseline_Daily_Average'] = kitchen_base['qty'] / total_days_tracked
    kitchen_base['Recommended_Production_Batch'] = (kitchen_base['Baseline_Daily_Average'] * (1 + (buffer_pct / 100))).round(0).astype(int)
    
    clean_planner_output = kitchen_base[['item_name', 'category', 'Recommended_Production_Batch']].sort_values(by='Recommended_Production_Batch', ascending=False)
    clean_planner_output.columns = ['Menu SKU Item Name', 'Category Pillar', f'Recommended Batch Prep Output (with {buffer_pct}% Buffer Included)']
    
    str_visuals.dataframe(clean_planner_output, use_container_width=True, hide_index=True)
