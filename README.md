# Store Code Validator Web Application

A Flask-based web application that validates Excel files containing store data against an existing MySQL database with **multi-sheet processing capability**.

## Features

- **Multi-sheet Excel Processing** - Automatically processes all sheets in Excel files
- Upload Excel files (.xlsx/.xls) with store information
- Validate store codes against MySQL database
- Generate complete store data records for database import
- Smart ID matching for accounts, DCs, areas, and clusters
- Sequential store ID assignment
- Detailed processing logs with sheet-by-sheet breakdown
- Simple and intuitive web interface
- Secure file handling with size limits

## Requirements

- Python 3.7+
- MySQL database with existing store data
- Required Python packages (see requirements.txt)

## Installation

1. **Clone or download this project to your desired directory**

2. **Install Python dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

3. **Database Setup:**
   - Ensure you have a MySQL database with a table containing store codes
   - The application expects a table named `stores` with at least a `store_code` column
   - Example table structure:
   ```sql
   CREATE TABLE stores (
       id INT AUTO_INCREMENT PRIMARY KEY,
       store_code VARCHAR(50) UNIQUE NOT NULL,
       store_name VARCHAR(255),
       -- Add other columns as needed
   );
   ```

4. **Configure Database Connection:**
   - Copy `config_template.py` to `config.py`
   - Update the `DB_CONFIG` dictionary in `app.py` with your actual database credentials:
   ```python
   DB_CONFIG = {
       'host': 'your-database-host',
       'database': 'your-database-name',
       'user': 'your-username',
       'password': 'your-password',
       'port': 3306
   }
   ```

5. **Update Secret Key:**
   - Change the `SECRET_KEY` in `app.py` to a secure random string

## Usage

1. **Start the application:**
   ```bash
   python app.py
   ```

2. **Access the web interface:**
   - Open your browser and go to `http://localhost:5000`

3. **Upload Excel file:**
   - Click "Choose File" and select your Excel file
   - The system will automatically process ALL sheets in the file
   - Each sheet should contain columns: Store Code, Store Name, Account Name, Channel, DC Name, Area, Cluster, Cover By, Remarks
   - Click "Validate Store Codes"

4. **Review results:**
   - If all store codes are valid across all sheets, you'll see a success message
   - If invalid store codes are found, you can download a complete store data file ready for database import
   - The generated file includes a `source_sheet` column to track which sheet each record came from

## Excel File Format

Your Excel file can contain multiple sheets. Each sheet should have the following columns:
- **Store Code** (required) - Unique identifier for validation
- **Store Name** - Name of the store
- **Account Name** - Associated account name (matched to `store_account` table)
- **Channel** - Distribution channel
- **DC Name** - Distribution center name (matched to `store_dc` table)
- **Area** - Geographic area (matched to `store_area` table)
- **Cluster** - Store cluster (matched to `cluster` table)
- **Cover By** - Coverage information
- **Remarks** - Additional notes

**Multi-Sheet Processing:**
- All sheets in the Excel file are processed automatically
- Each sheet is validated independently
- Results are combined into a single output file
- A `source_sheet` column is added to track data origin

**Generated Output:**
- Complete store table structure with all 25+ columns
- Auto-assigned sequential store IDs
- Smart matching of related table IDs (account, DC, area, cluster)
- Proper default values and timestamps
- Ready for direct database import

## File Size Limits

- Maximum file size: 16MB
- Supported formats: .xlsx, .xls

## Security Considerations

- Files are temporarily stored and automatically cleaned up
- Secure filename handling prevents directory traversal
- File type validation ensures only Excel files are processed
- Database connections use parameterized queries to prevent SQL injection

## Troubleshooting

### Common Issues:

1. **Database Connection Error:**
   - Verify database credentials in `app.py`
   - Ensure MySQL server is running
   - Check firewall settings

2. **"Store Code column not found" Error:**
   - Ensure your Excel file has a column named "Store Code" (case-insensitive)
   - Check for typos in column headers

3. **File Upload Issues:**
   - Ensure file size is under 16MB
   - Use only .xlsx or .xls files
   - Check that the uploads directory exists and is writable

### Database Table Requirements:

The application queries a table named `stores` with a `store_code` column. If your table structure is different, update the SQL query in the `validate_store_codes()` function:

```python
query = f"SELECT DISTINCT store_code FROM your_table_name WHERE store_code IN ({placeholders})"
```

## Development

To run in development mode:
```bash
python app.py
```

The application will run with debug mode enabled on `http://0.0.0.0:5000`

## Production Deployment

For production deployment:
1. Set `debug=False` in the `app.run()` call
2. Use a proper WSGI server like Gunicorn
3. Configure proper logging
4. Set up SSL/HTTPS
5. Use environment variables for sensitive configuration

## License

This project is provided as-is for educational and development purposes.
