
import streamlit as st
import pandas as pd
import os

# --- Property Data Loading ---
@st.cache_data
def load_property_data():
    all_properties = []
    properties_dir = "properties"
    
    if not os.path.exists(properties_dir):
        st.error(f"Directory '{properties_dir}' not found. Please ensure your property CSVs are in a folder named 'properties'.")
        return pd.DataFrame()
        
    csv_files = [f for f in os.listdir(properties_dir) if f.endswith('.csv') and not f.startswith('facets')]
    
    if not csv_files:
        st.warning(f"No CSV files found in the '{properties_dir}' directory. Please add your property data CSVs.")
        return pd.DataFrame()

    # Define relevant columns to load from CSVs
    # 'location' is assumed to be the address column, and 'CITY' is for city name.
    # Adjust these column names if your CSVs have different headers.
    relevant_cols = [
        'CITY', 'PROP_NAME', 'DESCRIPTION', 'PRICE', 'location',
        'BEDROOM_NUM', 'PROPERTY_TYPE', 'FURNISH', 'AREA', 'MIN_AREA_SQFT', 'MAX_AREA_SQFT', 'FEATURES'
    ]

    for csv_file in csv_files:
        file_path = os.path.join(properties_dir, csv_file)
        try:
            df = pd.read_csv(file_path, usecols=lambda column: column in relevant_cols)
            all_properties.append(df)
        except Exception as e:
            st.error(f"Error reading {csv_file}: {e}")

    if all_properties:
        combined_df = pd.concat(all_properties, ignore_index=True)
        # Clean up 'location' column: fill NaNs with empty strings for consistent searching
        combined_df['location'] = combined_df['location'].fillna('')
        return combined_df
    return pd.DataFrame()

property_data_df = load_property_data()

# For debugging: Print unique cities and sample locations from the loaded data
if not property_data_df.empty:
    st.sidebar.subheader("Debug Info (Loaded Data)")
    if 'CITY' in property_data_df.columns:
        unique_cities = property_data_df['CITY'].dropna().unique()
        st.sidebar.write(f"Unique Cities in Data: {unique_cities.tolist()[:5]}...") # Show first 5
    if 'location' in property_data_df.columns:
        sample_locations = property_data_df['location'].dropna().sample(min(5, len(property_data_df))).tolist()
        st.sidebar.write(f"Sample Locations: {sample_locations}")


# --- AI Agent Functions ---

def get_property_info(location_query, min_bedrooms=None, max_bedrooms=None, property_type_query=None, min_price=None, max_price=None, min_area=None, max_area=None, keywords=None):
    """Fetches property rates and suggestions using the local dataset."""
    if property_data_df.empty:
        return "No property data loaded.", ["Please check the 'properties' folder and CSV files."], []

    filtered_properties = property_data_df.copy()

    # Apply location filter
    if location_query:
        location_query_lower = location_query.lower()
        filtered_properties = filtered_properties[
            (filtered_properties['CITY'].str.lower() == location_query_lower) |
            (filtered_properties['PROP_NAME'].str.lower().str.contains(location_query_lower, na=False)) |
            (filtered_properties['DESCRIPTION'].str.lower().str.contains(location_query_lower, na=False)) |
            (filtered_properties['location'].str.lower().str.contains(location_query_lower, na=False))
        ]

    # Apply bedrooms filter
    if min_bedrooms is not None:
        filtered_properties = filtered_properties[pd.to_numeric(filtered_properties['BEDROOM_NUM'], errors='coerce') >= min_bedrooms]
    if max_bedrooms is not None:
        filtered_properties = filtered_properties[pd.to_numeric(filtered_properties['BEDROOM_NUM'], errors='coerce') <= max_bedrooms]

    # Apply property type filter
    if property_type_query:
        property_type_query_lower = property_type_query.lower()
        filtered_properties = filtered_properties[filtered_properties['PROPERTY_TYPE'].str.lower().str.contains(property_type_query_lower, na=False)]

    # Apply price filter
    if min_price is not None:
        filtered_properties = filtered_properties[pd.to_numeric(filtered_properties['PRICE'], errors='coerce') >= min_price]
    if max_price is not None:
        filtered_properties = filtered_properties[pd.to_numeric(filtered_properties['PRICE'], errors='coerce') <= max_price]

    # Apply area filter
    # Prioritize 'AREA', then 'MIN_AREA_SQFT' / 'MAX_AREA_SQFT'
    if min_area is not None:
        # Check 'AREA' first, then 'MIN_AREA_SQFT'
        area_col = 'AREA' if 'AREA' in filtered_properties.columns else ('MIN_AREA_SQFT' if 'MIN_AREA_SQFT' in filtered_properties.columns else None)
        if area_col:
            filtered_properties = filtered_properties[pd.to_numeric(filtered_properties[area_col], errors='coerce') >= min_area]

    if max_area is not None:
        # Check 'AREA' first, then 'MAX_AREA_SQFT'
        area_col = 'AREA' if 'AREA' in filtered_properties.columns else ('MAX_AREA_SQFT' if 'MAX_AREA_SQFT' in filtered_properties.columns else None)
        if area_col:
            filtered_properties = filtered_properties[pd.to_numeric(filtered_properties[area_col], errors='coerce') <= max_area]

    # Apply keywords filter (for hall/kitchen)
    if keywords:
        keywords_lower = keywords.lower().split(' ') # Split multiple keywords
        for keyword in keywords_lower:
            filtered_properties = filtered_properties[
                (filtered_properties['DESCRIPTION'].str.lower().str.contains(keyword, na=False)) |
                (filtered_properties['FEATURES'].str.lower().str.contains(keyword, na=False)) # Assuming 'FEATURES' might also contain relevant info
            ]
    
    if not filtered_properties.empty:
        # Display top 3 or all if less than 3
        num_suggestions = min(3, len(filtered_properties))
        suggestions = []
        addresses = []
        
        for i in range(num_suggestions):
            prop = filtered_properties.iloc[i]
            are_info = f", Area: {prop.get('AREA', prop.get('MIN_AREA_SQFT', 'N/A'))} sqft" if ('AREA' in prop and pd.notna(prop['AREA'])) or ('MIN_AREA_SQFT' in prop and pd.notna(prop['MIN_AREA_SQFT'])) else ""
            rate_info = f"Price: {prop.get('PRICE', 'N/A')}, Bedrooms: {prop.get('BEDROOM_NUM', 'N/A')}, Type: {prop.get('PROPERTY_TYPE', 'N/A')}, Furnishing: {prop.get('FURNISH', 'N/A')}{are_info}"
            suggestions.append(f"{prop.get('PROP_NAME', 'N/A')} - {prop.get('DESCRIPTION', 'N/A')[:100]}... ({rate_info})")
            addresses.append(prop.get('location', 'Address Not Available'))
            
        # Calculate average rate for the found properties (if PRICE is numeric)
        valid_prices = pd.to_numeric(filtered_properties['PRICE'], errors='coerce').dropna()
        avg_rate = f"Average Price: {valid_prices.mean():,.2f}" if not valid_prices.empty else "N/A"
        
        return f"Found {len(filtered_properties)} properties. {avg_rate}", suggestions, addresses
    else:
        return "No properties found for this location and criteria in the dataset.", ["Try different filters or a broader search term."], []


def send_email(recipient_email, subject, body):
    """Placeholder: Simulates sending an email. In a real application, this would use an email sending library like smtplib or a dedicated email service."""
    # In a real application, this would use an email sending library like smtplib.
    print(f"Simulating email send to {recipient_email} with subject '{subject}' and body: {body}")
    return True

def set_google_calendar_alarm(date, time, event_name, description):
    """Placeholder: Simulates setting a Google Calendar alarm. In a real application, this would use the Google Calendar API."""
    # In a real application, this would use the Google Calendar API.
    print(f"Simulating Google Calendar alarm set for {date} at {time} for event '{event_name}'")
    return True

def main():
    st.title("Property Finder AI Agent")
    st.write("Welcome! Find your perfect property by location and other criteria.")

    # Input fields for property search
    st.subheader("Search Criteria")
    location = st.text_input("Enter a location (City or Locality):")
    
    col1, col2 = st.columns(2)
    with col1:
        min_bedrooms = st.number_input("Minimum Bedrooms", min_value=0, value=0, step=1)
    with col2:
        max_bedrooms = st.number_input("Maximum Bedrooms", min_value=0, value=10, step=1)
        if max_bedrooms < min_bedrooms:
            st.error("Maximum bedrooms cannot be less than minimum bedrooms.")
            max_bedrooms = min_bedrooms # Correct the value if invalid

    property_types = property_data_df['PROPERTY_TYPE'].dropna().unique().tolist() if 'PROPERTY_TYPE' in property_data_df.columns else []
    property_types.insert(0, "Any")
    selected_property_type = st.selectbox("Property Type", options=property_types)
    property_type_filter = None if selected_property_type == "Any" else selected_property_type

    col3, col4 = st.columns(2)
    with col3:
        min_price = st.number_input("Minimum Price", min_value=0, value=0, step=100000)
    with col4:
        max_price = st.number_input("Maximum Price", min_value=0, value=1000000000, step=100000)
        if max_price < min_price:
            st.error("Maximum price cannot be less than minimum price.")
            max_price = min_price # Correct the value if invalid
            
    col5, col6 = st.columns(2)
    with col5:
        min_area = st.number_input("Minimum Area (sqft)", min_value=0, value=0, step=100)
    with col6:
        max_area = st.number_input("Maximum Area (sqft)", min_value=0, value=100000, step=100)
        if max_area < min_area:
            st.error("Maximum area cannot be less than minimum area.")
            max_area = min_area # Correct the value if invalid

    keywords = st.text_input("Keywords (e.g., 'hall', 'kitchen'):")

    rate = "N/A"
    suggestions = []
    addresses = []

    if st.button("Get Property Info"):
        if location:
            st.write(f"Fetching property information for {location} with applied filters...")
            rate, suggestions, addresses = get_property_info(
                location_query=location,
                min_bedrooms=min_bedrooms if min_bedrooms > 0 else None,
                max_bedrooms=max_bedrooms if max_bedrooms < 10 else None, # Assuming 10 is the default upper limit for bedrooms if not specified
                property_type_query=property_type_filter,
                min_price=min_price if min_price > 0 else None,
                max_price=max_price if max_price < 1000000000 else None, # Assuming 10^9 is the default upper limit for price if not specified
                min_area=min_area if min_area > 0 else None,
                max_area=max_area if max_area < 100000 else None, # Assuming 10^5 is the default upper limit for area if not specified
                keywords=keywords if keywords else None
            )
            st.success(rate)
            st.subheader("Top Property Suggestions:")
            for suggestion in suggestions:
                st.write(f"- {suggestion}")
            if not addresses:
                st.info("No addresses available for the found properties.")
        else:
            st.warning("Please enter a location.")

    st.sidebar.title("Additional Services")
    email = st.sidebar.text_input("Your Email (for reports):")
    schedule_date = st.sidebar.date_input("Schedule a Date:")
    schedule_time = st.sidebar.time_input("Set Alarm Time:")

    if st.sidebar.button("Send Report & Set Alarm"):
        if email and schedule_date and schedule_time:
            st.sidebar.write(f"Sending report to {email} and setting alarm for {schedule_date} at {schedule_time}...")
            
            # Simulate sending email
            report_subject = "Property Report for " + location if location else "Property Report"
            report_body = f"Here is your property report for {location}.\n\nRate: {rate}\nSuggestions: {', '.join(suggestions)}\n\nProperty Addresses:\n" + "\n".join(addresses)
            send_email_success = send_email(email, report_subject, report_body)

            # Simulate setting Google Calendar alarm
            event_name = "Property Agent Follow-up"
            event_description = f"Follow-up for property search in {location}"
            set_alarm_success = set_google_calendar_alarm(schedule_date, schedule_time, event_name, event_description)

            if send_email_success and set_alarm_success:
                st.sidebar.success("Report sent and alarm set successfully!")
            else:
                st.sidebar.error("Failed to send report or set alarm.")
        else:
            st.sidebar.warning("Please fill in all fields for additional services.")

if __name__ == "__main__":
    main()
