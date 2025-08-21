from flask import Flask, request, render_template, redirect, url_for, flash, send_file
import pandas as pd
import mysql.connector
from mysql.connector import Error
import os
from werkzeug.utils import secure_filename
from datetime import datetime
from dotenv import load_dotenv

app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key-here'
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size

load_dotenv()

# Database configuration - Update these with your actual database credentials
DB_CONFIG = {
    'host': os.getenv("db_host"),
    'database': os.getenv("database"),
    'user': os.getenv("user"),
    'password': os.getenv("password"),
    'port': 3306
}

# Ensure upload directory exists
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

def cleanup_uploads_folder():
    """Clean up old files in the uploads folder on server restart"""
    try:
        upload_folder = app.config['UPLOAD_FOLDER']
        if not os.path.exists(upload_folder):
            os.makedirs(upload_folder, exist_ok=True)
            print("📁 Created uploads folder")
            return
        
        # Get list of all files in uploads folder
        files = os.listdir(upload_folder)
        
        if not files:
            print("🧹 Uploads folder is already clean")
            return
        
        deleted_count = 0
        failed_count = 0
        
        print(f"🧹 Cleaning uploads folder: found {len(files)} files...")
        
        for filename in files:
            file_path = os.path.join(upload_folder, filename)
            try:
                if os.path.isfile(file_path):
                    # Force release of any file handles
                    import gc
                    gc.collect()
                    
                    os.remove(file_path)
                    deleted_count += 1
                    print(f"   🗑️ Deleted: {filename}")
                elif os.path.isdir(file_path):
                    # Handle subdirectories if any exist
                    import shutil
                    shutil.rmtree(file_path)
                    deleted_count += 1
                    print(f"   🗑️ Deleted directory: {filename}")
            except PermissionError:
                failed_count += 1
                print(f"   ⚠️ Permission denied: {filename} (file may be in use)")
            except Exception as e:
                failed_count += 1
                print(f"   ⚠️ Could not delete {filename}: {e}")
        
        print(f"✅ Cleanup complete: {deleted_count} items deleted")
        if failed_count > 0:
            print(f"⚠️ {failed_count} items could not be deleted (will be cleaned on next restart)")
        
    except Exception as e:
        print(f"❌ Error during uploads cleanup: {e}")

# Cache for database lookups to avoid repeated queries
lookup_cache = {
    'account': {},
    'dc': {},
    'area': {},
    'cluster': {}
}

def get_db_connection():
    """Create and return a database connection"""
    try:
        connection = mysql.connector.connect(**DB_CONFIG)
        return connection
    except Error as e:
        print(f"Error connecting to MySQL database: {e}")
        return None

def test_database_connection():
    """Test database connection and verify table structure on startup"""
    print("=" * 60)
    print("🔍 Testing database connection...")
    print(f"📡 Connecting to: {DB_CONFIG['host']}:{DB_CONFIG['port']}")
    print(f"🗄️ Database: {DB_CONFIG['database']}")
    print(f"👤 User: {DB_CONFIG['user']}")
    print("=" * 60)
    
    connection = get_db_connection()
    if not connection:
        print("❌ FAILED: Could not connect to database!")
        print("🔧 Please check your database configuration in app.py")
        print("=" * 60)
        return False
    
    try:
        cursor = connection.cursor(buffered=True)  # Use buffered cursor
        
        # Test basic connection
        cursor.execute("SELECT 1")
        result = cursor.fetchone()
        cursor.fetchall()  # Consume any remaining results
        print("✅ Database connection successful!")
        
        # Check if store table exists
        cursor.execute("SHOW TABLES LIKE 'store'")
        table_exists = cursor.fetchone()
        cursor.fetchall()  # Consume any remaining results
        
        if table_exists:
            print("✅ 'store' table found!")
            
            # Get table structure
            cursor.execute("DESCRIBE store")
            columns = cursor.fetchall()
            print("📋 Table structure:")
            for column in columns:
                col_name = column[0]
                col_type = column[1]
                is_null = "NULL" if column[2] == "YES" else "NOT NULL"
                print(f"   • {col_name} ({col_type}) - {is_null}")
            
            # Check if store_code column exists
            store_code_exists = any(col[0].lower() == 'store_code' for col in columns)
            if store_code_exists:
                print("✅ 'store_code' column found!")
                
                # Get sample store codes count
                cursor.execute("SELECT COUNT(*) FROM store")
                count = cursor.fetchone()[0]
                cursor.fetchall()  # Consume any remaining results
                print(f"📊 Total records in store table: {count}")

                if count > 0:
                    # Show first few store codes as examples
                    cursor.execute("SELECT store_code FROM store LIMIT 5")
                    samples = cursor.fetchall()
                    cursor.fetchall()  # Consume any remaining results
                    print("🔍 Sample store codes:")
                    for sample in samples:
                        print(f"   • {sample[0]}")
                else:
                    print("⚠️ WARNING: store table is empty!")
                    
            else:
                print("❌ ERROR: 'store_code' column not found in store table!")
                print("🔧 Please ensure your store table has a 'store_code' column")
                return False
        else:
            print("❌ ERROR: 'store' table not found!")
            print("🔧 Please create a 'store' table with a 'store_code' column")
            print("📝 Example SQL:")
            print("   CREATE TABLE store (")
            print("       id INT AUTO_INCREMENT PRIMARY KEY,")
            print("       store_code VARCHAR(50) UNIQUE NOT NULL,")
            print("       store_name VARCHAR(255)")
            print("   );")
            return False
            
        print("=" * 60)
        print("🎉 Database setup is ready for store code validation!")
        print("🌐 Starting Flask server...")
        print("=" * 60)
        return True
        
    except Error as e:
        print(f"❌ Database error: {e}")
        return False
    finally:
        if connection.is_connected():
            cursor.close()
            connection.close()

def get_next_store_id():
    """Get the next available store_id"""
    connection = get_db_connection()
    if not connection:
        return 1
    
    try:
        cursor = connection.cursor(buffered=True)  # Use buffered cursor
        cursor.execute("SELECT MAX(store_id) FROM store")
        result = cursor.fetchone()
        cursor.fetchall()  # Consume any remaining results
        max_id = result[0] if result[0] is not None else 0
        return max_id + 1
    except Error as e:
        print(f"Error getting max store_id: {e}")
        return 1
    finally:
        if connection.is_connected():
            cursor.close()
            connection.close()

def find_similar_account_id(account_name):
    """Find account_id by similarity matching account_name"""
    if not account_name or pd.isna(account_name):
        return None
    
    account_name = str(account_name).strip().upper()
    
    # Check cache first
    if account_name in lookup_cache['account']:
        return lookup_cache['account'][account_name]
        
    connection = get_db_connection()
    if not connection:
        return None
    
    try:
        cursor = connection.cursor(buffered=True)
        
        # First try exact match
        cursor.execute("SELECT account_id FROM store_account WHERE UPPER(TRIM(account_name)) = %s", (account_name,))
        result = cursor.fetchone()
        if result:
            cursor.fetchall()
            lookup_cache['account'][account_name] = result[0]
            return result[0]
        
        # Try LIKE queries for partial matches (much faster than fetching all records)
        like_patterns = [
            f"%{account_name}%",  # Contains the search term
            f"{account_name}%",   # Starts with the search term
            f"%{account_name}"    # Ends with the search term
        ]
        
        for pattern in like_patterns:
            cursor.execute("SELECT account_id, account_name FROM store_account WHERE UPPER(TRIM(account_name)) LIKE %s LIMIT 1", (pattern,))
            result = cursor.fetchone()
            if result:
                cursor.fetchall()
                print(f"📊 Account match: '{account_name}' matched with '{result[1]}' (ID: {result[0]})")
                lookup_cache['account'][account_name] = result[0]
                return result[0]
        
        # If no direct match, try reverse search (database name contains search term)
        cursor.execute("""
            SELECT account_id, account_name FROM store_account 
            WHERE UPPER(TRIM(%s)) LIKE CONCAT('%', UPPER(TRIM(account_name)), '%') 
            LIMIT 1
        """, (account_name,))
        result = cursor.fetchone()
        if result:
            cursor.fetchall()
            print(f"📊 Account reverse match: '{account_name}' matched with '{result[1]}' (ID: {result[0]})")
            lookup_cache['account'][account_name] = result[0]
            return result[0]
        
        print(f"⚠️ No account match found for: '{account_name}'")
        lookup_cache['account'][account_name] = None
        return None
        
    except Error as e:
        print(f"Error finding account_id: {e}")
        return None
    finally:
        if connection.is_connected():
            cursor.close()
            connection.close()

def find_similar_dc_id(dc_name):
    """Find dc_id by similarity matching dc_name"""
    if not dc_name or pd.isna(dc_name):
        return None
    
    dc_name = str(dc_name).strip().upper()
    
    # Check cache first
    if dc_name in lookup_cache['dc']:
        return lookup_cache['dc'][dc_name]
        
    connection = get_db_connection()
    if not connection:
        return None
    
    try:
        cursor = connection.cursor(buffered=True)
        
        # First try exact match
        cursor.execute("SELECT dc_id FROM store_dc WHERE UPPER(TRIM(dc_name)) = %s", (dc_name,))
        result = cursor.fetchone()
        if result:
            cursor.fetchall()
            lookup_cache['dc'][dc_name] = result[0]
            return result[0]
        
        # Try LIKE queries for partial matches
        like_patterns = [
            f"%{dc_name}%",  # Contains the search term
            f"{dc_name}%",   # Starts with the search term
            f"%{dc_name}"    # Ends with the search term
        ]
        
        for pattern in like_patterns:
            cursor.execute("SELECT dc_id, dc_name FROM store_dc WHERE UPPER(TRIM(dc_name)) LIKE %s LIMIT 1", (pattern,))
            result = cursor.fetchone()
            if result:
                cursor.fetchall()
                print(f"📊 DC match: '{dc_name}' matched with '{result[1]}' (ID: {result[0]})")
                lookup_cache['dc'][dc_name] = result[0]
                return result[0]
        
        # If no direct match, try reverse search
        cursor.execute("""
            SELECT dc_id, dc_name FROM store_dc 
            WHERE UPPER(TRIM(%s)) LIKE CONCAT('%', UPPER(TRIM(dc_name)), '%') 
            LIMIT 1
        """, (dc_name,))
        result = cursor.fetchone()
        if result:
            cursor.fetchall()
            print(f"📊 DC reverse match: '{dc_name}' matched with '{result[1]}' (ID: {result[0]})")
            lookup_cache['dc'][dc_name] = result[0]
            return result[0]
        
        print(f"⚠️ No DC match found for: '{dc_name}'")
        lookup_cache['dc'][dc_name] = None
        return None
        
    except Error as e:
        print(f"Error finding dc_id: {e}")
        return None
    finally:
        if connection.is_connected():
            cursor.close()
            connection.close()

def find_similar_area_id(area_name):
    """Find area_id by similarity matching area_name"""
    if not area_name or pd.isna(area_name):
        return None
    
    area_name = str(area_name).strip().upper()
    
    # Check cache first
    if area_name in lookup_cache['area']:
        return lookup_cache['area'][area_name]
        
    connection = get_db_connection()
    if not connection:
        return None
    
    try:
        cursor = connection.cursor(buffered=True)
        
        # First try exact match
        cursor.execute("SELECT area_id FROM store_area WHERE UPPER(TRIM(area_name)) = %s", (area_name,))
        result = cursor.fetchone()
        if result:
            cursor.fetchall()
            lookup_cache['area'][area_name] = result[0]
            return result[0]
        
        # Try LIKE queries for partial matches
        like_patterns = [
            f"%{area_name}%",  # Contains the search term
            f"{area_name}%",   # Starts with the search term
            f"%{area_name}"    # Ends with the search term
        ]
        
        for pattern in like_patterns:
            cursor.execute("SELECT area_id, area_name FROM store_area WHERE UPPER(TRIM(area_name)) LIKE %s LIMIT 1", (pattern,))
            result = cursor.fetchone()
            if result:
                cursor.fetchall()
                print(f"📊 Area match: '{area_name}' matched with '{result[1]}' (ID: {result[0]})")
                lookup_cache['area'][area_name] = result[0]
                return result[0]
        
        # If no direct match, try reverse search
        cursor.execute("""
            SELECT area_id, area_name FROM store_area 
            WHERE UPPER(TRIM(%s)) LIKE CONCAT('%', UPPER(TRIM(area_name)), '%') 
            LIMIT 1
        """, (area_name,))
        result = cursor.fetchone()
        if result:
            cursor.fetchall()
            print(f"📊 Area reverse match: '{area_name}' matched with '{result[1]}' (ID: {result[0]})")
            lookup_cache['area'][area_name] = result[0]
            return result[0]
        
        print(f"⚠️ No area match found for: '{area_name}'")
        lookup_cache['area'][area_name] = None
        return None
        
    except Error as e:
        print(f"Error finding area_id: {e}")
        return None
    finally:
        if connection.is_connected():
            cursor.close()
            connection.close()

def find_similar_cluster_id(cluster_name):
    """Find cluster_id by similarity matching cluster_name"""
    if not cluster_name or pd.isna(cluster_name):
        return None
    
    cluster_name = str(cluster_name).strip().upper()
    
    # Check cache first
    if cluster_name in lookup_cache['cluster']:
        cached_result = lookup_cache['cluster'][cluster_name]
        if cached_result is not None:
            return cached_result
        # If cached result is None (no match found previously), return None immediately
        return None
        
    connection = get_db_connection()
    if not connection:
        return None
    
    try:
        cursor = connection.cursor(buffered=True)
        
        # First try exact match
        cursor.execute("SELECT cluster_id FROM cluster WHERE UPPER(TRIM(cluster_name)) = %s", (cluster_name,))
        result = cursor.fetchone()
        if result:
            cursor.fetchall()
            lookup_cache['cluster'][cluster_name] = result[0]
            return result[0]
        
        # Try LIKE queries for partial matches
        like_patterns = [
            f"%{cluster_name}%",  # Contains the search term
            f"{cluster_name}%",   # Starts with the search term
            f"%{cluster_name}"    # Ends with the search term
        ]
        
        for pattern in like_patterns:
            cursor.execute("SELECT cluster_id, cluster_name FROM cluster WHERE UPPER(TRIM(cluster_name)) LIKE %s LIMIT 1", (pattern,))
            result = cursor.fetchone()
            if result:
                cursor.fetchall()
                print(f"📊 Cluster match: '{cluster_name}' matched with '{result[1]}' (ID: {result[0]})")
                lookup_cache['cluster'][cluster_name] = result[0]
                return result[0]
        
        # If no direct match, try reverse search
        cursor.execute("""
            SELECT cluster_id, cluster_name FROM cluster 
            WHERE UPPER(TRIM(%s)) LIKE CONCAT('%', UPPER(TRIM(cluster_name)), '%') 
            LIMIT 1
        """, (cluster_name,))
        result = cursor.fetchone()
        if result:
            cursor.fetchall()
            print(f"📊 Cluster reverse match: '{cluster_name}' matched with '{result[1]}' (ID: {result[0]})")
            lookup_cache['cluster'][cluster_name] = result[0]
            return result[0]
        
        print(f"⚠️ No cluster match found for: '{cluster_name}'")
        lookup_cache['cluster'][cluster_name] = None
        return None
        
    except Error as e:
        print(f"Error finding cluster_id: {e}")
        return None
    finally:
        if connection.is_connected():
            cursor.close()
            connection.close()

def validate_store_codes(store_codes):
    """
    Validate store codes against the database
    Excludes store codes containing 'dummy' (case-insensitive)
    Returns a list of store codes that don't exist in the database
    """
    connection = get_db_connection()
    if not connection:
        raise Exception("Could not connect to database")
    
    try:
        cursor = connection.cursor(buffered=True)  # Use buffered cursor
        
        # Clean and convert store codes to strings, remove whitespace
        cleaned_store_codes = []
        dummy_codes = []
        
        for code in store_codes:
            if pd.isna(code) or code is None:
                continue
            # Convert to string and strip whitespace
            cleaned_code = str(code).strip()
            if cleaned_code:  # Only add non-empty codes
                # Check if code contains 'dummy' (case-insensitive)
                if 'dummy' in cleaned_code.lower():
                    dummy_codes.append(cleaned_code)
                else:
                    cleaned_store_codes.append(cleaned_code)
        
        # Report excluded dummy codes
        if dummy_codes:
            print(f"🚫 Excluded {len(dummy_codes)} dummy store codes:")
            for code in dummy_codes[:5]:  # Show first 5
                print(f"   • {code}")
            if len(dummy_codes) > 5:
                print(f"   • ... and {len(dummy_codes) - 5} more")
        
        if not cleaned_store_codes:
            print("⚠️ No valid store codes to validate after excluding dummy codes")
            return []
        
        print(f"🔍 Validating {len(cleaned_store_codes)} store codes (after excluding dummy codes)...")
        print(f"📝 Sample codes from Excel: {cleaned_store_codes[:5]}")
        
        # Prepare placeholders for the IN clause
        placeholders = ','.join(['%s'] * len(cleaned_store_codes))
        query = f"SELECT DISTINCT TRIM(store_code) as store_code FROM store WHERE TRIM(store_code) IN ({placeholders})"
        
        cursor.execute(query, cleaned_store_codes)
        existing_codes = {str(row[0]).strip() for row in cursor.fetchall()}
        cursor.fetchall()  # Ensure all results are consumed
        
        print(f"✅ Found {len(existing_codes)} matching codes in database")
        print(f"📝 Sample codes from DB: {list(existing_codes)[:5]}")
        
        # Find store codes that don't exist in the database
        invalid_codes = []
        for code in cleaned_store_codes:
            if code not in existing_codes:
                invalid_codes.append(code)
        
        if invalid_codes:
            print(f"❌ Invalid codes found: {len(invalid_codes)}")
            print(f"📝 First few invalid codes: {invalid_codes[:5]}")
            
            # Debug: Check if codes exist with different casing or formatting
            print("🔍 Debugging first invalid code...")
            test_code = invalid_codes[0]
            cursor.execute("SELECT store_code FROM store WHERE store_code LIKE %s", (f"%{test_code}%",))
            similar_codes = cursor.fetchall()
            cursor.fetchall()  # Ensure all results are consumed
            if similar_codes:
                print(f"   Similar codes in DB: {[row[0] for row in similar_codes[:3]]}")
            else:
                print(f"   No similar codes found for: '{test_code}'")
        
        return invalid_codes
        
    except Error as e:
        print(f"Database error: {e}")
        raise Exception(f"Database validation error: {e}")
    finally:
        if connection.is_connected():
            cursor.close()
            connection.close()

def print_cache_stats():
    """Print cache statistics to show performance improvements"""
    total_cached = sum(len(cache) for cache in lookup_cache.values())
    if total_cached > 0:
        print("📊 Cache Statistics:")
        for cache_type, cache in lookup_cache.items():
            if cache:
                successful_hits = sum(1 for v in cache.values() if v is not None)
                failed_hits = sum(1 for v in cache.values() if v is None)
                print(f"   • {cache_type.title()}: {len(cache)} lookups ({successful_hits} found, {failed_hits} not found)")
        print(f"🚀 Total cached lookups: {total_cached} (avoided database queries)")

def generate_store_data(invalid_df):
    """
    Generate complete store data structure for invalid store codes
    Returns a DataFrame with all required store table columns
    """
    print("🏗️ Generating complete store data structure...")
    
    # Get starting store_id
    next_store_id = get_next_store_id()
    print(f"📊 Starting store_id from: {next_store_id}")
    
    # Create new DataFrame with store table structure
    store_data = []
    current_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    
    # Find column mappings (case-insensitive)
    col_mapping = {}
    for col in invalid_df.columns:
        col_lower = col.lower().strip()
        if 'store' in col_lower and 'code' in col_lower:
            col_mapping['store_code'] = col
        elif 'store' in col_lower and 'name' in col_lower:
            col_mapping['store_name'] = col
        elif 'account' in col_lower and 'name' in col_lower:
            col_mapping['account_name'] = col
        elif 'dc' in col_lower and 'name' in col_lower:
            col_mapping['dc_name'] = col
        elif 'area' in col_lower:
            col_mapping['area'] = col
        elif 'cluster' in col_lower:
            col_mapping['cluster'] = col
    
    print(f"📋 Column mapping: {col_mapping}")
    
    # Group by sheet if source_sheet column exists
    if 'source_sheet' in invalid_df.columns:
        sheets = invalid_df['source_sheet'].unique()
        print(f"📚 Processing data from {len(sheets)} sheets: {list(sheets)}")
    
    for idx, row in invalid_df.iterrows():
        # Get values from Excel columns
        store_code = str(row.get(col_mapping.get('store_code', ''), '')).strip()
        store_name = str(row.get(col_mapping.get('store_name', ''), '')).strip()
        account_name = str(row.get(col_mapping.get('account_name', ''), '')).strip()
        dc_name = str(row.get(col_mapping.get('dc_name', ''), '')).strip()
        area = str(row.get(col_mapping.get('area', ''), '')).strip()
        cluster = str(row.get(col_mapping.get('cluster', ''), '')).strip()
        source_sheet = str(row.get('source_sheet', 'Unknown')).strip()
        
        # Find related IDs from database
        account_id = find_similar_account_id(account_name)
        dc_id = find_similar_dc_id(dc_name)
        area_id = find_similar_area_id(area)
        cluster_id = find_similar_cluster_id(cluster)
        
        store_row = {
            'store_id': next_store_id,
            'store_code': store_code,
            'store_name': store_name if store_name and store_name != 'nan' else f'Store {store_code}',
            'address': cluster if cluster and cluster != 'nan' else 'Address not specified',  # Using cluster as address
            'account_id': account_id if account_id else 1,  # Default to 1 if not found
            'dc_id': dc_id if dc_id else 1,  # Default to 1 if not found
            'area_id': area_id if area_id else 1,  # Default to 1 if not found
            'cluster_id': cluster_id if cluster_id else 1,  # Default to 1 if not found
            'is_non_store': None,
            'latitude': None,
            'longitude': None,
            'photo_path': None,
            'is_active': 1,
            'created': current_time,
            'modified': current_time,
            'last_visited_by': None,
            'last_visited': None,
            'last_visited_utc': None,
            'last_visit_id': None,
            'covered_by': None,
            'is_photo_allowed': 1,
            'is_dummy': 0,
            'sos_lock': 0,
            'sos_competitor': 0,
            'is_event': 0,
            'source_sheet': source_sheet  # Keep track of which sheet the data came from
        }
        
        store_data.append(store_row)
        next_store_id += 1
    
    result_df = pd.DataFrame(store_data)
    print(f"✅ Generated {len(result_df)} store records from multiple sheets")
    
    # Show summary by sheet
    if 'source_sheet' in result_df.columns:
        sheet_summary = result_df.groupby('source_sheet').size()
        print("📊 Records per sheet:")
        for sheet, count in sheet_summary.items():
            print(f"   • {sheet}: {count} records")
    
    # Show cache statistics
    print_cache_stats()
    
    return result_df

def process_single_sheet(df, sheet_name):
    """
    Process a single sheet from the Excel file
    Returns tuple of (invalid_df, invalid_count) for the sheet
    """
    print(f"📊 Processing sheet '{sheet_name}': {len(df)} rows, {len(df.columns)} columns")
    print(f"📋 Column names: {list(df.columns)}")
    
    # Find the store code column (case-insensitive)
    store_code_col = None
    for col in df.columns:
        if col.lower().strip() == 'store code':
            store_code_col = col
            break
    
    if not store_code_col:
        # Try alternative column names
        for col in df.columns:
            col_lower = col.lower().strip()
            if 'store' in col_lower and 'code' in col_lower:
                store_code_col = col
                print(f"✅ Using column '{col}' as store code column in sheet '{sheet_name}'")
                break
    
    if not store_code_col:
        print(f"⚠️ No store code column found in sheet '{sheet_name}', skipping...")
        return None, 0
    
    # Clean and process store codes
    print(f"📝 Processing store codes from column: '{store_code_col}' in sheet '{sheet_name}'")
    
    # Remove NaN values and convert to strings
    valid_rows = df[df[store_code_col].notna()].copy()
    
    if len(valid_rows) == 0:
        print(f"⚠️ No valid store codes found in sheet '{sheet_name}'")
        return None, 0
    
    # Convert store codes to strings and strip whitespace
    valid_rows[store_code_col] = valid_rows[store_code_col].astype(str).str.strip()
    
    # Remove empty store codes
    valid_rows = valid_rows[valid_rows[store_code_col] != ''].copy()
    
    # Filter out dummy store codes (case-insensitive)
    dummy_mask = valid_rows[store_code_col].str.contains('dummy', case=False, na=False)
    dummy_rows = valid_rows[dummy_mask]
    valid_rows = valid_rows[~dummy_mask].copy()
    
    if len(dummy_rows) > 0:
        print(f"🚫 Excluded {len(dummy_rows)} dummy store codes from sheet '{sheet_name}':")
        dummy_codes = dummy_rows[store_code_col].unique()[:5]
        for code in dummy_codes:
            print(f"   • {code}")
        if len(dummy_rows) > 5:
            print(f"   • ... and {len(dummy_rows) - 5} more")
    
    if len(valid_rows) == 0:
        print(f"⚠️ No non-dummy store codes found in sheet '{sheet_name}'")
        return None, 0
    
    # Add sheet name to the dataframe for tracking
    valid_rows['source_sheet'] = sheet_name
    
    # Get unique store codes for validation
    store_codes = valid_rows[store_code_col].unique().tolist()
    
    print(f"📊 Found {len(store_codes)} unique store codes in sheet '{sheet_name}'")
    print(f"📝 Sample store codes: {store_codes[:5]}")
    
    # Validate store codes against database
    invalid_codes = validate_store_codes(store_codes)
    
    if invalid_codes:
        # Filter the dataframe to include only rows with invalid store codes
        invalid_df = valid_rows[valid_rows[store_code_col].isin(invalid_codes)].copy()
        print(f"📊 Found {len(invalid_df)} rows with invalid store codes in sheet '{sheet_name}'")
        return invalid_df, len(invalid_codes)
    
    return None, 0

def clear_lookup_cache():
    """Clear the lookup cache to ensure fresh lookups for new files"""
    global lookup_cache
    lookup_cache = {
        'account': {},
        'dc': {},
        'area': {},
        'cluster': {}
    }
    print("🧹 Cleared lookup cache for fresh processing")

def process_xlsx_file(file_path):
    """
    Process the uploaded XLSX file (all sheets) and validate store codes
    Returns the complete store data for invalid codes
    """
    excel_file = None
    try:
        # Clear cache for fresh processing
        clear_lookup_cache()
        
        # First, get all sheet names
        excel_file = pd.ExcelFile(file_path)
        sheet_names = excel_file.sheet_names
        
        print(f"📚 Excel file contains {len(sheet_names)} sheet(s): {sheet_names}")
        
        all_invalid_data = []
        total_invalid_count = 0
        
        # Process each sheet
        for sheet_name in sheet_names:
            print(f"\n" + "="*50)
            print(f"🔍 Processing sheet: '{sheet_name}'")
            print("="*50)
            
            try:
                # Read the current sheet
                df = pd.read_excel(excel_file, sheet_name=sheet_name, dtype=str)
                
                # Process the sheet
                invalid_df, invalid_count = process_single_sheet(df, sheet_name)
                
                if invalid_df is not None and invalid_count > 0:
                    all_invalid_data.append(invalid_df)
                    total_invalid_count += invalid_count
                    print(f"✅ Sheet '{sheet_name}': Found {invalid_count} invalid store codes")
                else:
                    print(f"✅ Sheet '{sheet_name}': All store codes are valid")
                    
            except Exception as e:
                print(f"⚠️ Error processing sheet '{sheet_name}': {e}")
                continue
        
        print(f"\n" + "="*50)
        print(f"📊 SUMMARY: Total invalid store codes found: {total_invalid_count}")
        print("="*50)
        
        if all_invalid_data:
            # Combine all invalid data from all sheets
            combined_invalid_df = pd.concat(all_invalid_data, ignore_index=True)
            print(f"📊 Combined data: {len(combined_invalid_df)} total rows with invalid store codes")
            
            # Generate complete store data structure
            complete_store_data = generate_store_data(combined_invalid_df)
            
            return complete_store_data, total_invalid_count
        
        return None, 0
        
    except Exception as e:
        print(f"Error in process_xlsx_file: {e}")
        raise Exception(f"Error processing Excel file: {e}")
    finally:
        # Ensure Excel file is properly closed
        if excel_file is not None:
            try:
                excel_file.close()
                print("📁 Excel file closed properly")
            except:
                pass

@app.route('/')
def index():
    """Main page with file upload form"""
    return render_template('index.html')

@app.route('/upload', methods=['POST'])
def upload_file():
    """Handle file upload and validation"""
    if 'file' not in request.files:
        flash('No file selected', 'error')
        return redirect(request.url)
    
    file = request.files['file']
    if file.filename == '':
        flash('No file selected', 'error')
        return redirect(request.url)
    
    if file and file.filename.lower().endswith(('.xlsx', '.xls')):
        filename = secure_filename(file.filename)
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        unique_filename = f"{timestamp}_{filename}"
        file_path = os.path.join(app.config['UPLOAD_FOLDER'], unique_filename)
        
        try:
            # Save the uploaded file
            file.save(file_path)
            
            # Process the file
            invalid_data, invalid_count = process_xlsx_file(file_path)
            
            # Clean up the uploaded file with proper error handling
            try:
                # Force garbage collection to release any file handles
                import gc
                gc.collect()
                
                # Wait a bit to ensure file handles are released
                import time
                time.sleep(0.2)
                
                # Try to remove the file
                os.remove(file_path)
                print(f"🗑️ Uploaded file removed: {os.path.basename(file_path)}")
            except PermissionError as e:
                print(f"⚠️ Could not delete uploaded file {os.path.basename(file_path)}: File is still in use")
                # File will be cleaned up later, this is not critical
                pass
            except Exception as e:
                print(f"⚠️ Error removing uploaded file: {e}")
                pass
            
            if invalid_count == 0:
                flash('All store codes are valid! No errors found.', 'success')
                return redirect(url_for('index'))
            else:
                # Generate error report with complete store data structure
                error_filename = f"new_stores_data_{timestamp}.xlsx"
                error_file_path = os.path.join(app.config['UPLOAD_FOLDER'], error_filename)
                
                # Save the complete store data to Excel file
                invalid_data.to_excel(error_file_path, index=False)
                
                flash(f'Found {invalid_count} new stores to be added. Download the complete store data below.', 'warning')
                return render_template('results.html', 
                                     error_file=error_filename, 
                                     invalid_count=invalid_count,
                                     is_new_stores=True)
                
        except Exception as e:
            # Clean up the uploaded file if it exists with proper error handling
            if os.path.exists(file_path):
                try:
                    # Force garbage collection to release any file handles
                    import gc
                    gc.collect()
                    
                    # Wait a bit to ensure file handles are released
                    import time
                    time.sleep(0.2)
                    
                    # Try to remove the file
                    os.remove(file_path)
                    print(f"🗑️ Uploaded file removed after error: {os.path.basename(file_path)}")
                except PermissionError as pe:
                    print(f"⚠️ Could not delete uploaded file {os.path.basename(file_path)}: File is still in use")
                    # File will be cleaned up later, this is not critical
                    pass
                except Exception as cleanup_error:
                    print(f"⚠️ Error removing uploaded file: {cleanup_error}")
                    pass
            flash(f'Error processing file: {str(e)}', 'error')
            return redirect(url_for('index'))
    else:
        flash('Please upload a valid Excel file (.xlsx or .xls)', 'error')
        return redirect(url_for('index'))

@app.route('/download/<filename>')
def download_file(filename):
    """Download the error report file"""
    file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    if os.path.exists(file_path):
        try:
            # Send file and schedule cleanup
            response = send_file(file_path, as_attachment=True)
            
            # Schedule file cleanup after sending with better error handling
            def cleanup_file():
                try:
                    # Wait a bit for the download to complete
                    import time
                    time.sleep(1.0)
                    
                    # Force garbage collection to release any file handles
                    import gc
                    gc.collect()
                    
                    # Try to remove the file
                    os.remove(file_path)
                    print(f"🗑️ Downloaded file cleaned up: {os.path.basename(file_path)}")
                except PermissionError:
                    print(f"⚠️ Could not delete downloaded file {os.path.basename(file_path)}: File is still in use")
                    # File will be cleaned up later
                    pass
                except Exception as e:
                    print(f"⚠️ Error removing downloaded file: {e}")
                    pass
            
            # Schedule cleanup (in production, use a proper task queue)
            import threading
            cleanup_thread = threading.Thread(target=cleanup_file, daemon=True)
            cleanup_thread.start()
            
            return response
            
        except Exception as e:
            print(f"Error sending file: {e}")
            flash('Error downloading file', 'error')
            return redirect(url_for('index'))
    else:
        flash('File not found', 'error')
        return redirect(url_for('index'))

if __name__ == '__main__':
    # Clean up old files from uploads folder on server restart
    cleanup_uploads_folder()
    
    # Test database connection before starting the server
    if test_database_connection():
        app.run(debug=True, host='0.0.0.0', port=5000)
    else:
        print("\n💥 Server startup aborted due to database connection issues.")
        print("🔧 Please fix the database configuration and try again.")
        input("\nPress Enter to exit...")
        exit(1)
