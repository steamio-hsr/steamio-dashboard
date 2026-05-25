import streamlit as str_visuals
import pandas as pd
import plotly.express as px

# 1. PAGE SETUP (Premium Dark Theme Configuration)
str_visuals.set_page_config(
    page_title="Steamio Analytics Hub",
    layout="wide",
    initial_sidebar_state="expanded"
)

# 2. SECURE LIVE DATA CONNECTION
# Replace the link below with your modified Google Sheet CSV Export link
SHEET_URL = "https://docs.google.com/spreadsheets/d/1OQr1dk1kkhpfe_4Jc0QABODDDwn-0YsFg-YmNu1lJnI/export?format=csv"

@str_visuals.cache_data(ttl=300) # Auto-refreshes data every 5 minutes
def fetch_live_data():
    # Reads the sheet directly into a clean digital table
    df = pd.read_csv(SHEET_URL)
    df['Date'] = pd.to_datetime(df['Date'])
    df['Final_Total'] = pd.to_numeric(df['Final_Total'], errors='coerce').fillna(0)
    df['Qty'] = pd.to_numeric(df['Qty'], errors='coerce').fillna(0)
    return df

try:
    data_frame = fetch_live_data()
except Exception as e:
    str_visuals.error("Could not connect to Google Sheets. Verify your link formatting.")
    str_visuals.stop()

# 3. SIDEBAR NAVIGATION CONTROLS
str_visuals.sidebar.title("🍱 Steamio Engine")
str_visuals.sidebar.write("HSR Layout, Bangalore | Pure Veg Gourmet Asian")
dashboard_tab = str_visuals.sidebar.radio(
    "Select Performance Dashboard",
    ["Executive Overview", "Dimsum Analytics", "Sushi Analytics", "Noodles Analytics", "Inventory Planning"]
)

# 4. TAB 1: EXECUTIVE OVERVIEW DIAGNOSTICS
if dashboard_tab == "Executive Overview":
    str_visuals.title("📈 Executive Overview Hub")
    
    # Calculate high-level summary boxes
    total_sales = data_frame['Final_Total'].sum()
    total_orders = data_frame['Invoice_No'].nunique() if 'Invoice_No' in data_frame.columns else len(data_frame)
    avg_order_val = total_sales / total_orders if total_orders > 0 else 0
    
    # Draw premium metric layout cards
    col1, col2, col3 = str_visuals.columns(3)
    col1.metric("Gross Revenue", f"₹{total_sales:,.2f}")
    col2.metric("Total Order Volume", f"{total_orders:,}")
    col3.metric("Average Order Value (AOV)", f"₹{avg_order_val:,.2f}")
    
    # Main continuous timeline graph
    str_visuals.subheader("30-Day Velocity Runway")
    timeline = data_frame.groupby('Date')['Final_Total'].sum().reset_index()
    fig_time = px.area(timeline, x='Date', y='Final_Total', title="Daily Revenue Progression")
    fig_time.update_traces(line_color='#10b981') # Premium Emerald Accent Color
    str_visuals.plotly_chart(fig_time, use_container_width=True)
    
    # Top Product Rankings Tables
    col_left, col_right = str_visuals.columns(2)
    with col_left:
        str_visuals.subheader("🔥 Top Fast-Moving Items")
        fast_items = data_frame.groupby('Item_Name')['Qty'].sum().reset_index()
        fast_items = fast_items.sort_values(by='Qty', ascending=False).head(5)
        str_visuals.dataframe(fast_items, use_container_width=True, hide_index=True)
        
    with col_right:
        str_visuals.subheader("📊 Category Sales Breakdown")
        cat_mix = data_frame.groupby('Category')['Final_Total'].sum().reset_index()
        fig_pie = px.pie(cat_mix, values='Final_Total', names='Category', hole=0.4)
        str_visuals.plotly_chart(fig_pie, use_container_width=True)

# 5. GENERIC CATEGORY EXPLORATION ENGINE (Dimsum, Sushi, Noodles)
elif dashboard_tab in ["Dimsum Analytics", "Sushi Analytics", "Noodles Analytics"]:
    target_category = dashboard_tab.split()[0] # Extracts 'Dimsum', 'Sushi', or 'Noodles'
    str_visuals.title(f"🥟 {target_category} Performance Segment")
    
    # Filter the giant table to only show the chosen food type
    filtered_df = data_frame[data_frame['Category'].str.lower() == target_category.lower()]
    
    if filtered_df.empty:
        str_visuals.warning(f"No active data rows found matching the category text: '{target_category}'")
    else:
        # Show category items sorted by popularity
        str_visuals.subheader(f"Top Earning {target_category} SKUs")
        sku_performance = filtered_df.groupby('Item_Name')['Final_Total'].sum().reset_index().sort_values(by='Final_Total', ascending=False)
        fig_bar = px.bar(sku_performance, x='Final_Total', y='Item_Name', orientation='h')
        str_visuals.plotly_chart(fig_bar, use_container_width=True)

# 6. TAB 5: PREDICTIVE INVENTORY RUNWAY TARGETS
elif dashboard_tab == "Inventory Planning":
    str_visuals.title("📦 Central Kitchen & Production Planning")
    str_visuals.write("Dynamic recipe ingredient recommendations based on trailing item sales velocity.")
    
    # Generate simple inventory projections
    str_visuals.subheader("Next 24h Recommended Production Batch Targets")
    prep_forecast = data_frame.groupby('Item_Name')['Qty'].sum().reset_index()
    # Simple algorithm: average daily demand plus a 25% safety stock buffer
    prep_forecast['Recommended_Daily_Prep_Units'] = (prep_forecast['Qty'] / 7 * 1.25).round(0).astype(int)
    
    str_visuals.dataframe(
        prep_forecast[['Item_Name', 'Recommended_Daily_Prep_Units']].sort_values(by='Recommended_Daily_Prep_Units', ascending=False), 
        use_container_width=True, 
        hide_index=True
    )
