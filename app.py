import streamlit as str_visuals
import pandas as pd
import plotly.express as px

# 1. PAGE SETUP (Premium Dark Theme Configuration matching Stripe & Linear dashboards)
str_visuals.set_page_config(
    page_title="Steamio Analytics Hub",
    layout="wide",
    initial_sidebar_state="expanded"
)

# 2. CONNECT DIRECTLY TO YOUR SECURE SUPABASE VAULT
try:
    # Streamlit automatically fetches the secret URI password you saved in the setup settings
    db_connection = str_visuals.connection("postgresql", type="sql")
    
    @str_visuals.cache_data(ttl=120) # Auto-refresh cache every 2 minutes for real-time manual updates
    def fetch_vault_data():
        # Pull records directly from your clean database table matching new exact column names
        df = db_connection.query("SELECT id, sale_date, timestamp, invoice_no, item_name, price, qty, final_total, category FROM steamio_historical_sales;", ttl="2m")
        
        # Safe format converting to prevent structural chart failures
        df['sale_date'] = pd.to_datetime(df['sale_date'])
        df['final_total'] = pd.to_numeric(df['final_total']).fillna(0)
        df['qty'] = pd.to_numeric(df['qty']).fillna(0)
        return df

    data_frame = fetch_vault_data()
except Exception as e:
    str_visuals.error(f"Database sync failed. Verify your Streamlit Secrets configuration credentials. Details: {e}")
    str_visuals.stop()

# 3. SIDEBAR NAVIGATION CONTROLS
str_visuals.sidebar.title("🍱 Steamio Engine")
str_visuals.sidebar.write("HSR Layout, Bangalore | Pure Veg Gourmet Asian")
dashboard_tab = str_visuals.sidebar.radio(
    "Select Performance Dashboard",
    ["Executive Overview", "Dimsum Analytics", "Sushi Analytics", "Noodles Analytics", "Inventory Planning"]
)

# Safe fallback layout protection if data hasn't finished importing into Supabase yet
if data_frame.empty:
    str_visuals.info("Your cloud vault connection is secure, but the database table is empty. Please upload your historical CSV file into Supabase to bring your charts to life!")
    str_visuals.stop()

# 4. TAB 1: EXECUTIVE OVERVIEW DIAGNOSTICS
if dashboard_tab == "Executive Overview":
    str_visuals.title("📈 Executive Overview Hub")
    
    # Live Calculations using your new explicit field names
    total_sales = data_frame['final_total'].sum()
    total_orders = data_frame['invoice_no'].nunique()
    avg_order_val = total_sales / total_orders if total_orders > 0 else 0
    
    # Premium metric performance visual layout
    col1, col2, col3 = str_visuals.columns(3)
    col1.metric("Gross Revenue", f"₹{total_sales:,.2f}")
    col2.metric("Total Order Volume", f"{total_orders:,}")
    col3.metric("Average Order Value (AOV)", f"₹{avg_order_val:,.2f}")
    
    # Real-time continuous timeline area trend
    str_visuals.subheader("Operational Revenue Progression Line")
    timeline = data_frame.groupby('sale_date')['final_total'].sum().reset_index()
    fig_time = px.area(timeline, x='sale_date', y='final_total', title="Daily Revenue Timeline Velocity")
    fig_time.update_traces(line_color='#10b981') # Premium Emerald Accent Palette
    str_visuals.plotly_chart(fig_time, use_container_width=True)
    
    # Top Product Rankings Mix Panels
    col_left, col_right = str_visuals.columns(2)
    with col_left:
        str_visuals.subheader("🔥 Top Fast-Moving Items")
        fast_items = data_frame.groupby('item_name')['qty'].sum().reset_index()
        fast_items = fast_items.sort_values(by='qty', ascending=False).head(10)
        fast_items.columns = ['Menu Item Name', 'Total Units Sold']
        str_visuals.dataframe(fast_items, use_container_width=True, hide_index=True)
        
    with col_right:
        str_visuals.subheader("📊 Category Sales Breakdown Share")
        cat_mix = data_frame.groupby('category')['final_total'].sum().reset_index()
        fig_pie = px.pie(cat_mix, values='final_total', names='category', hole=0.4)
        str_visuals.plotly_chart(fig_pie, use_container_width=True)

# 5. CATEGORY EXPLORATION ENGINE MODULES (Dimsum, Sushi, Noodles)
elif dashboard_tab in ["Dimsum Analytics", "Sushi Analytics", "Noodles Analytics"]:
    target_category = dashboard_tab.split()[0] # Automatically pulls 'Dimsum', 'Sushi', or 'Noodles'
    str_visuals.title(f"🥟 {target_category} Performance Segment Diagnostics")
    
    # Clean text-matching parsing filters
    filtered_df = data_frame[data_frame['category'].str.lower().str.strip() == target_category.lower()]
    
    if filtered_df.empty:
        str_visuals.warning(f"No active data entries found inside your database matching the specific tag classification: '{target_category}'")
    else:
        str_visuals.subheader(f"Top Earning {target_category} Menu SKUs")
        sku_performance = filtered_df.groupby('item_name')['final_total'].sum().reset_index().sort_values(by='final_total', ascending=False).head(15)
        fig_bar = px.bar(sku_performance, x='final_total', y='item_name', orientation='h', labels={'final_total': 'Total Revenue Generated (₹)', 'item_name': 'Menu SKU'})
        fig_bar.update_layout(yaxis={'categoryorder':'total ascending'})
        str_visuals.plotly_chart(fig_bar, use_container_width=True)

# 6. TAB 5: PREDICTIVE INVENTORY RUNWAY TARGETS
elif dashboard_tab == "Inventory Planning":
    str_visuals.title("📦 Central Kitchen Runways & Production Planning")
    str_visuals.write("Predictive batch recommendations matching trailing restaurant operations sales velocity data inputs.")
    
    str_visuals.subheader("Next 24h Recommended Kitchen Production Batch Targets")
    prep_forecast = data_frame.groupby('item_name')['qty'].sum().reset_index()
    
    # Algorithmic calculation finding average units per day scaled up by a 30% safety surge padding cushion
    days_span = (data_frame['sale_date'].max() - data_frame['sale_date'].min()).days
    if days_span <= 0: days_span = 1
    
    prep_forecast['Rec_Daily_Units'] = (prep_forecast['qty'] / days_span * 1.30).round(0).astype(int)
    
    output_forecast = prep_forecast[['item_name', 'Rec_Daily_Units']].sort_values(by='Rec_Daily_Units', ascending=False)
    output_forecast.columns = ['Menu Item Name', 'Recommended Next-Day Preparation (Units)']
    
    str_visuals.dataframe(output_forecast, use_container_width=True, hide_index=True)
