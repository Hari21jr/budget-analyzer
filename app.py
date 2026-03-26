from flask import Flask, render_template, request, redirect, url_for
import pandas as pd
import os
from datetime import datetime

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size

# Headers mapping - maps common variants to normalized names
HEADER_MAPPING = {
    'transaction date': 'date',
    'posted date': 'date',
    'date': 'date',
    'merchant': 'description',
    'details': 'description',
    'description': 'description',
    'transaction amount': 'amount',
    'amount': 'amount',
}

def normalize_headers(df):
    """Normalize column headers to lowercase and map variants."""
    df.columns = df.columns.str.lower().str.strip()
    
    new_columns = {}
    for col in df.columns:
        for variant, standard in HEADER_MAPPING.items():
            if variant in col:
                new_columns[col] = standard
                break
    
    df.rename(columns=new_columns, inplace=True)
    return df

def clean_amount(amount):
    """Convert amount string to float."""
    if pd.isna(amount):
        return None
    amount = str(amount).strip().replace('$', '').replace(',', '')
    try:
        return float(amount)
    except:
        return None

def parse_date(date_str):
    """Parse date string into datetime object."""
    if pd.isna(date_str):
        return None
    formats = ['%m/%d/%Y', '%m-%d-%Y', '%Y-%m-%d', '%d/%m/%Y', '%d-%m-%Y']
    for fmt in formats:
        try:
            return pd.to_datetime(date_str, format=fmt)
        except:
            continue
    try:
        return pd.to_datetime(date_str)
    except:
        return None

def categorize_transaction(description, amount):
    """Categorize a transaction based on description and amount."""
    # Income for positive amounts
    if amount > 0:
        return 'Income'
    
    description_lower = str(description).lower()
    
    # Define keyword patterns for each category
    categories = {
        'Groceries': ['grocery', 'groceries', 'safeway', 'trader joe', 'whole foods', 'kroger', 
                     'publix', 'walmart', 'costco', 'wegmans', 'stop & shop', 'food market',
                     'super market', 'supermarket'],
        'Restaurants/Fast Food': ['restaurant', 'cafe', 'coffee', 'pizza', 'burger', 'taco', 
                                  'chipotle', 'starbucks', "mcdonald's", 'mcdonalds', 'wendys', 
                                  'subway', 'jamba juice', 'panera', 'diner', 'bistro', 'grill',
                                  'eatery', 'food court', 'udub', 'eats', 'dining'],
        'Transport': ['uber', 'lyft', 'gas station', 'chevron', 'shell', 'exxon', 'bp gas',
                     'parking', 'toll', 'metro', 'transit', 'taxi', 'car rental', 'hertz',
                     'fuel', 'pump', 'train', 'bus', 'airline', 'amtrak'],
        'Bills': ['utility', 'electric', 'water', 'internet', 'phone', 'cable', 'subscription',
                 'electric co', 'gas company', 'verizon', 'at&t', 'comcast', 'spectrum', 'cox',
                 'tmobile', 't-mobile', 'electricity', 'power'],
        'Shopping': ['target', 'amazon', 'store', 'mall', 'shop', 'retail', 'clothing', 'apparel',
                    'nordstrom', 'macy', 'gap', 'zara', 'uniqlo', 'h&m', 'best buy', 'ebay'],
        'Entertainment': ['movie', 'cinema', 'concert', 'game', 'theatre', 'theater', 'bar', 'club',
                         'netflix', 'spotify', 'hulu', 'disney', 'steam', 'playstation', 'arcade',
                         'ticket', 'museum', 'sports'],
        'Health': ['pharmacy', 'doctor', 'clinic', 'hospital', 'medical', 'dental', 'cvs', 'walgreens',
                  'fitness', 'gym', 'yoga', 'peloton', 'health', 'veterinary', 'vet', 'therapist',
                  'dr ', 'md', 'dds'],
        'Rent': ['rent', 'landlord', 'property', 'apartment', 'lease', 'housing'],
    }
    
    # Check each category for keyword matches
    for category, keywords in categories.items():
        for keyword in keywords:
            if keyword in description_lower:
                return category
    
    # Default to 'Other' if no match found
    return 'Other'

def detect_recurring_transactions(df):
    """
    Detect recurring/subscription transactions by analyzing transaction patterns.
    
    Returns a list of recurring transactions with:
    - merchant: normalized merchant name
    - count: number of occurrences
    - avg_amount: average transaction amount (as positive)
    - frequency: detected frequency ('weekly', 'monthly', or 'unknown')
    - estimated_monthly_cost: estimated monthly cost
    """
    # Only analyze negative amounts (expenses)
    expenses = df[df['amount'] < 0].copy()
    
    # Normalize descriptions for grouping
    expenses['normalized_desc'] = expenses['description'].apply(
        lambda x: ' '.join(str(x).lower().split()) if pd.notna(x) else ''
    )
    
    recurring = []
    
    # Group by normalized description
    for merchant, group in expenses.groupby('normalized_desc'):
        # Filter out very small amounts (< $2)
        group = group[group['amount'].abs() >= 2.0]
        
        if len(group) < 2:
            continue
        
        # Sort by date
        group = group.sort_values('date')
        amounts = group['amount'].abs().values
        dates = group['date'].values
        
        # Calculate average amount
        avg_amount = amounts.mean()
        
        # Determine frequency based on gap between earliest and latest charge
        # Only use 2 transactions for frequency detection (earliest and latest)
        earliest_date = pd.Timestamp(dates[0])
        latest_date = pd.Timestamp(dates[-1])
        total_gap = (latest_date - earliest_date).days
        
        frequency = 'unknown'
        monthly_multiplier = 1
        
        # Classify frequency based on total gap
        if 20 <= total_gap <= 40:
            frequency = 'monthly'
            monthly_multiplier = 1
        elif 5 <= total_gap <= 12:
            frequency = 'weekly'
            monthly_multiplier = 4.33
        # Otherwise stays as 'unknown'
        
        # Include all recurring merchants (even unknown frequency)
        estimated_monthly = avg_amount * monthly_multiplier
        recurring.append({
            'merchant': merchant.title() if merchant else 'Unknown',
            'count': len(group),
            'avg_amount': avg_amount,
            'frequency': frequency,
            'estimated_monthly': estimated_monthly,
        })
    
    # Sort by estimated monthly cost descending
    recurring.sort(key=lambda x: x['estimated_monthly'], reverse=True)
    
    return recurring
def index():
    return render_template('index.html')

@app.route('/upload', methods=['POST'])
def upload_file():
    # Check if file is present
    if 'file' not in request.files:
        return render_template('index.html', error='No file selected')
    
    file = request.files['file']
    
    if file.filename == '':
        return render_template('index.html', error='No file selected')
    
    if not file.filename.lower().endswith('.csv'):
        return render_template('index.html', error='Please upload a CSV file')
    
    try:
        # Save file
        filename = os.path.join(app.config['UPLOAD_FOLDER'], file.filename)
        file.save(filename)
        
        # Read and process CSV
        df = pd.read_csv(filename)
        
        # Normalize headers
        df = normalize_headers(df)
        
        # Validate required columns
        required_cols = {'date', 'description', 'amount'}
        if not required_cols.issubset(set(df.columns)):
            missing = required_cols - set(df.columns)
            return render_template('index.html', 
                error=f'CSV missing required columns: {", ".join(missing)}. Please include: date, description, amount (or their variants)')
        
        # Clean data
        df['date'] = df['date'].apply(parse_date)
        df['amount'] = df['amount'].apply(clean_amount)
        
        # Remove rows with invalid data
        df = df.dropna(subset=['date', 'amount'])
        
        if df.empty:
            return render_template('index.html', error='No valid transactions found in CSV after parsing')
        
        # Apply categorization
        df['category'] = df.apply(lambda row: categorize_transaction(row['description'], row['amount']), axis=1)
        
        # Sort by date descending (latest first)
        df = df.sort_values('date', ascending=False)
        
        # Calculate statistics
        total_spend = df[df['amount'] < 0]['amount'].abs().sum()
        total_income = df[df['amount'] > 0]['amount'].sum()
        transaction_count = len(df)
        
        # Calculate spending by category (expenses only)
        category_spending = df[df['amount'] < 0].groupby('category')['amount'].apply(lambda x: abs(x.sum())).sort_values(ascending=False)
        category_data = [{'category': cat, 'amount': f'${amt:.2f}'} for cat, amt in category_spending.items()]
        
        # Prepare chart data for category spending (bar chart)
        import json
        chart_category_labels = json.dumps(list(category_spending.index))
        chart_category_values = json.dumps([float(f'{amt:.2f}') for amt in category_spending.values])
        
        # Calculate daily expenses for line chart
        daily_expenses = df[df['amount'] < 0].copy()
        daily_expenses['date_only'] = daily_expenses['date'].dt.date
        daily_totals = daily_expenses.groupby('date_only')['amount'].apply(lambda x: abs(x.sum())).sort_index()
        chart_daily_labels = json.dumps([str(date) for date in daily_totals.index])
        chart_daily_values = json.dumps([float(f'{amt:.2f}') for amt in daily_totals.values])
        
        # Detect recurring transactions
        recurring_list = detect_recurring_transactions(df)
        total_recurring_monthly = sum(item['estimated_monthly'] for item in recurring_list)
        recurring_data = [
            {
                'merchant': item['merchant'],
                'count': item['count'],
                'avg_amount': f'${item["avg_amount"]:.2f}',
                'frequency': item['frequency'].capitalize(),
                'estimated_monthly': f'${item["estimated_monthly"]:.2f}'
            } for item in recurring_list
        ]
        
        # Get latest 50 transactions
        latest_transactions = df.head(50).copy()
        latest_transactions['date'] = latest_transactions['date'].dt.strftime('%Y-%m-%d')
        
        return render_template('dashboard.html',
            total_spend=f'${total_spend:.2f}',
            total_income=f'${total_income:.2f}',
            transaction_count=transaction_count,
            transactions=latest_transactions.to_dict('records'),
            category_spending=category_data,
            recurring_subscriptions=recurring_data,
            total_recurring_monthly=f'${total_recurring_monthly:.2f}',
            chart_category_labels=chart_category_labels,
            chart_category_values=chart_category_values,
            chart_daily_labels=chart_daily_labels,
            chart_daily_values=chart_daily_values)
    
    except Exception as e:
        return render_template('index.html', error=f'Error processing file: {str(e)}')

if __name__ == '__main__':
    if not os.path.exists(app.config['UPLOAD_FOLDER']):
        os.makedirs(app.config['UPLOAD_FOLDER'])
    app.run(debug=True)
