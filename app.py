import sqlite3
import os
from flask import Flask, render_template, request, redirect, url_for, session, flash, g
from functools import wraps
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__, static_folder="static", template_folder="templates")
app.secret_key = "supersecretkey"

# --- DATABASE CONFIGURATION ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, 'pharmacy.db')

def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(DATABASE)
        db.row_factory = sqlite3.Row
        # Enable Foreign Key support
        db.execute("PRAGMA foreign_keys = ON;")
    return db

@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()

# --- UNIFIED DATABASE INITIALIZATION ---
def init_db():
    """Builds all tables and ensures the schema matches the current requirements."""
    with app.app_context():
        db = get_db()
        
        # 1. USERS TABLE (Now with phone, location, and profile_pic)
        db.execute('''CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT, 
            email TEXT UNIQUE, 
            username TEXT UNIQUE, 
            password TEXT, 
            role TEXT,
            phone TEXT, 
            location TEXT,
            profile_pic TEXT DEFAULT 'default.png')''')
        
        # 2. SUPPLIERS TABLE
        db.execute('''CREATE TABLE IF NOT EXISTS suppliers (
            id INTEGER PRIMARY KEY AUTOINCREMENT, 
            name TEXT, 
            contact TEXT, 
            email TEXT)''')

        # 2. PROCUREMENT TABLE
        db.execute('''CREATE TABLE IF NOT EXISTS procurement (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            medicine_name TEXT NOT NULL,
            quantity INTEGER NOT NULL,
            status TEXT DEFAULT 'Pending',
            requested_on DATE DEFAULT CURRENT_DATE,
            supplier TEXT)''')

        # 3. STOCK TABLE
        db.execute('''CREATE TABLE IF NOT EXISTS stock (
            id INTEGER PRIMARY KEY AUTOINCREMENT, 
            name TEXT, 
            supplier_name TEXT, 
            quantity INTEGER, 
            reorder_level INTEGER DEFAULT 5, 
            buy_price REAL, 
            sell_price REAL, 
            expiry_date TEXT, 
            mfg_date TEXT)''')

        # 4. SALES TABLE
        db.execute('''CREATE TABLE IF NOT EXISTS sales (
            id INTEGER PRIMARY KEY AUTOINCREMENT, 
            stock_id INTEGER, 
            quantity INTEGER, 
            total_price REAL, 
            date TEXT, 
            cashier_id INTEGER,
            FOREIGN KEY (stock_id) REFERENCES stock(id))''')

        # 5. DEFAULT ADMIN CREATION
        admin_check = db.execute("SELECT * FROM users WHERE username=?", ("admin",)).fetchone()
        if not admin_check:
            db.execute('''
                INSERT INTO users (name, email, username, password, role, phone, location) 
                VALUES (?,?,?,?,?,?,?)''',
                ("Admin User", "admin@pharmacy.com", "admin", 
                 generate_password_hash("admin123"), "admin", "N/A", "Main Office")
            )
        
        db.commit()

# Call this immediately after the function definition
init_db()

# --- LOGIN DECORATOR ---
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash("Please log in to access this page.", "warning")
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def init_db():
    with app.app_context():
        db = get_db()
        
        # 1. USERS TABLE (Now with phone, location, and profile_pic)
        db.execute('''CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT, 
            email TEXT UNIQUE, 
            username TEXT UNIQUE, 
            password TEXT, 
            role TEXT,
            phone TEXT, 
            location TEXT,
            profile_pic TEXT DEFAULT 'default.png'
        )''')

        # 2. SUPPLIERS TABLE
        db.execute('''CREATE TABLE IF NOT EXISTS suppliers (
            id INTEGER PRIMARY KEY AUTOINCREMENT, 
            name TEXT, 
            contact TEXT, 
            email TEXT)''')

        # 3. STOCK TABLE
        db.execute('''CREATE TABLE IF NOT EXISTS stock (
            id INTEGER PRIMARY KEY AUTOINCREMENT, 
            name TEXT, 
            supplier_name TEXT, 
            quantity INTEGER, 
            reorder_level INTEGER DEFAULT 5, 
            buy_price REAL, 
            sell_price REAL, 
            expiry_date TEXT, 
            mfg_date TEXT)''')

        # 4. SALES TABLE
        db.execute('''CREATE TABLE IF NOT EXISTS sales (
            id INTEGER PRIMARY KEY AUTOINCREMENT, 
            stock_id INTEGER, 
            quantity INTEGER, 
            total_price REAL, 
            date TEXT, 
            cashier_id INTEGER,
            FOREIGN KEY (stock_id) REFERENCES stock(id))''')

        # 5. REORDERS TABLE
        db.execute('''CREATE TABLE IF NOT EXISTS reorders (
            id INTEGER PRIMARY KEY AUTOINCREMENT, 
            stock_id INTEGER, 
            quantity INTEGER, 
            status TEXT DEFAULT 'Pending', 
            date TEXT,
            FOREIGN KEY (stock_id) REFERENCES stock(id))''')

        # 6. CREATE DEFAULT ADMIN
        # Note: Updated to match the new columns (using 'N/A' for phone/location)
        admin_check = db.execute("SELECT * FROM users WHERE username=?", ("admin",)).fetchone()
        if not admin_check:
            db.execute('''
                INSERT INTO users (name, email, username, password, role, phone, location) 
                VALUES (?,?,?,?,?,?,?)''',
                ("Admin", "admin@pharmacy.com", "admin", 
                 generate_password_hash("admin123"), "admin", "N/A", "Main Branch")
            )
            
        db.commit()

@app.route('/')
@login_required
def index():
    if session.get('role') == 'admin':
        return redirect(url_for('admin_dashboard'))
    return redirect(url_for('cashier_dashboard'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        # Match the lowercase logic from your registration process
        username = request.form.get('username').lower() 
        password = request.form.get('password')
        
        db = get_db()
        user = db.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()

        if user and check_password_hash(user['password'], password):
            # Clear old session data for security
            session.clear()
            
            # Store essential user data in the session
            session['user_id'] = user['id']
            session['role'] = user['role']
            session['name'] = user['name']

            # --- ROLE-BASED REDIRECTION LOGIC ---
            if user['role'] == 'admin':
                return redirect(url_for('admin_dashboard'))
            
            elif user['role'] == 'pharmacist':
                # Sends Pharmacists to the dashboard with inventory/expiry alerts
                return redirect(url_for('pharmacist_dashboard'))
            
            elif user['role'] == 'cashier':
                # Sends Cashiers to the green-themed dashboard we created
                return redirect(url_for('cashier_dashboard'))
            
            else:
                # Fallback for undefined roles
                return redirect(url_for('sell')) 

        flash("Invalid username or password", "danger")
    return render_template('login.html')
@app.route("/manage_staff", methods=["GET", "POST"])
@login_required
def manage_staff():
    # 1. Security Check
    if session.get('role') != 'admin':
        flash("Access Denied: Admins Only", "danger")
        return redirect(url_for('admin_dashboard'))

    db = get_db()

    # 2. Handling Form Submission (Adding New Staff)
    if request.method == "POST":
        name = request.form.get("name")
        username = request.form.get("username").lower()
        email = request.form.get("email")
        password = request.form.get("password")
        role = request.form.get("role").lower()
        
        # New Fields
        phone = request.form.get("phone")
        location = request.form.get("location")
        # Default profile pic for new users
        profile_pic = "default.png" 

        # Hash the password
        hashed_pw = generate_password_hash(password)
        
        try:
            # Updated INSERT to include new columns
            db.execute('''
                INSERT INTO users (name, email, username, password, role, phone, location, profile_pic) 
                VALUES (?,?,?,?,?,?,?,?)''',
                (name, email, username, hashed_pw, role, phone, location, profile_pic)
            )
            db.commit()
            flash(f"Staff {username} successfully registered!", "success")
        except sqlite3.IntegrityError:
            flash("Error: Username or Email already exists!", "danger")
        except Exception as e:
            flash(f"An unexpected error occurred: {e}", "danger")

    # 3. Fetching Staff Data
    # Added phone, location, and profile_pic to the SELECT statement
    staff_members = db.execute("""
        SELECT id, name, username, email, role, phone, location, profile_pic 
        FROM users 
        WHERE role != 'admin'
    """).fetchall()

    return render_template("manage_staff.html", staff=staff_members)

@app.route("/delete_staff/<int:id>")
@login_required
def delete_staff(id):
    # 1. SECURITY: Only Admins can delete staff
    if session.get('role') != 'admin':
        flash("Unauthorized! You do not have permission to delete staff.", "danger")
        return redirect(url_for('admin_dashboard'))

    # 2. SELF-DELETION PROTECTION: Prevent the current user from deleting themselves
    if id == session.get('user_id'):
        flash("Action Denied: You cannot delete your own account while logged in.", "warning")
        return redirect(url_for('manage_staff'))

    db = get_db()
    
    try:
        # 3. VERIFY EXISTENCE: Check if the user exists before deleting
        user = db.execute("SELECT name, role FROM users WHERE id = ?", (id,)).fetchone()
        
        if not user:
            flash("Error: Staff member not found.", "danger")
            return redirect(url_for('manage_staff'))

        # 4. EXECUTION
        db.execute("DELETE FROM users WHERE id = ?", (id,))
        db.commit()
        
        flash(f"Staff member '{user['name']}' has been successfully removed.", "success")

    except sqlite3.Error as e:
        print(f"Database Error: {e}")
        db.rollback()
        flash("An error occurred while trying to delete the staff member.", "danger")
        
    except Exception as e:
        print(f"Unexpected Error: {e}")
        flash("An unexpected system error occurred.", "danger")

    return redirect(url_for('manage_staff'))
@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for('login'))
def get_counters():
    db = get_db()
    today = datetime.now().strftime("%Y-%m-%d")

    sales_res = db.execute("SELECT COUNT(*) FROM sales WHERE date=?", (today,)).fetchone()
    sales_today = sales_res[0] if sales_res else 0

    low_res = db.execute("SELECT COUNT(*) FROM stock WHERE quantity <= reorder_level").fetchone()
    low_stock = low_res[0] if low_res else 0

    sup_res = db.execute("SELECT COUNT(*) FROM suppliers").fetchone()
    suppliers_count = sup_res[0] if sup_res else 0

    exp_res = db.execute("SELECT COUNT(*) FROM stock WHERE expiry_date <= ?", (today,)).fetchone()
    expired = exp_res[0] if exp_res else 0

    return [sales_today, low_stock, suppliers_count, expired]

@app.route('/admin_dashboard')
@login_required
def admin_dashboard():
    # 1. Security Check
    if session.get('role') != 'admin':
        flash("Unauthorized access! Admin privileges required.", "danger")
        return redirect(url_for('login'))

    db = get_db()
    
    try:
        # --- COUNTER LOGIC (Top Cards) ---
        
        # Today's Revenue
        rev_res = db.execute("SELECT SUM(total_price) FROM sales WHERE date = DATE('now')").fetchone()
        revenue = rev_res[0] if rev_res and rev_res[0] else 0
        
        # Low Stock
        low_stock_res = db.execute("SELECT COUNT(*) FROM stock WHERE quantity <= reorder_level").fetchone()
        low_stock = low_stock_res[0] if low_stock_res else 0
        
        # Total Suppliers
        try:
            sup_res = db.execute("SELECT COUNT(*) FROM suppliers").fetchone()
            total_suppliers = sup_res[0] if sup_res else 0
        except sqlite3.OperationalError:
            total_suppliers = 0 # Fallback if table doesn't exist yet
            
        # Expired Items
        exp_res = db.execute("SELECT COUNT(*) FROM stock WHERE expiry_date < DATE('now')").fetchone()
        expired_items = exp_res[0] if exp_res else 0

        # --- CHART LOGIC (Sales Performance Trend) ---
        
        # This query gets total sales for each of the last 7 days
        sales_trend = db.execute("""
            SELECT date, SUM(total_price) as daily_total 
            FROM sales 
            WHERE date >= DATE('now', '-7 days')
            GROUP BY date 
            ORDER BY date ASC
        """).fetchall()

        # Format data for the JavaScript Chart
        # We use .get() or index access depending on your row_factory
        chart_labels = [row['date'] for row in sales_trend]
        chart_data = [row['daily_total'] for row in sales_trend]

    except Exception as e:
        # Catch-all for any other database errors
        print(f"Dashboard Error: {e}")
        flash("Error loading some dashboard data.", "warning")
        revenue, low_stock, total_suppliers, expired_items = 0, 0, 0, 0
        chart_labels, chart_data = [], []

    counters = [revenue, low_stock, total_suppliers, expired_items]
    
    return render_template('admin_dashboard.html', 
                           counters=counters, 
                           labels=chart_labels, 
                           values=chart_data)
@app.route('/cashier_dashboard')
@login_required
def cashier_dashboard():
    # 1. SECURITY: Role Check
    if session.get('role') not in ['cashier', 'admin', 'pharmacist']:
        flash("Unauthorized access!", "danger")
        return redirect(url_for('login'))

    db = get_db()
    user_id = session.get("user_id")
    
    # Initialize safe defaults
    name = "Cashier"
    today_sales = 0
    total_stock = 0
    expired_count = 0

    try:
        # 2. Get Cashier Name
        user = db.execute("SELECT username FROM users WHERE id = ?", (user_id,)).fetchone()
        if user:
            name = user['username']

        # 3. Calculate "Sales Today" (Specifically for THIS cashier)
        try:
            res = db.execute("""
                SELECT SUM(total_price) FROM sales 
                WHERE cashier_id = ? AND date = DATE('now')
            """, (user_id,)).fetchone()
            today_sales = res[0] if res and res[0] else 0
        except sqlite3.Error as e:
            print(f"Sales Query Error: {e}")

        # 4. Calculate "Available Stock"
        try:
            res = db.execute("SELECT SUM(quantity) FROM stock").fetchone()
            total_stock = res[0] if res and res[0] else 0
        except sqlite3.Error as e:
            print(f"Stock Query Error: {e}")

        # 5. Calculate "Expired Alert"
        try:
            res = db.execute("""
                SELECT COUNT(*) FROM stock 
                WHERE expiry_date <= DATE('now')
            """,).fetchone()
            expired_count = res[0] if res else 0
        except sqlite3.Error as e:
            print(f"Expiry Query Error: {e}")

        # 6. Fetch Recent Sales for the Table
        try:
            recent_sales = db.execute("""
                SELECT s.id, st.name as med_name, s.quantity, s.total_price 
                FROM sales s
                JOIN stock st ON s.stock_id = st.id
                WHERE s.cashier_id = ?
                ORDER BY s.id DESC LIMIT 5
            """, (user_id,)).fetchall()
        except sqlite3.Error as e:
            print(f"Recent Sales Query Error: {e}")
            recent_sales = []

    except Exception as e:
        print(f"General Dashboard Error: {e}")
        flash("Error loading dashboard data.", "warning")
        recent_sales = []

    # Pack counters to match your HTML indices: [Sales, Stock, (unused), Expired]
    counters = [today_sales, total_stock, 0, expired_count]

    return render_template('cashier_dashboard.html', 
                           name=name, 
                           counters=counters, 
                           recent_sales=recent_sales)

@app.route("/view_invoice/<int:id>")
@login_required
def view_invoice(id):
    db = get_db()
    try:
        # Fetch the sale record
        sale = db.execute("""
            SELECT s.*, u.username as cashier_name 
            FROM sales s 
            LEFT JOIN users u ON s.cashier_id = u.id 
            WHERE s.id = ?
        """, (id,)).fetchone()

        if not sale:
            flash("Invoice not found.", "warning")
            return redirect(url_for('cashier_dashboard'))

        # Check your 'stock' table column names. 
        # If it's not 'price', change 'price' below to 'selling_price' or 'unit_price'
        medicine = db.execute("SELECT name FROM stock WHERE id = ?", (sale['stock_id'],)).fetchone()
        
        # Calculate unit price from the sale if database column is missing
        unit_price = sale['total_price'] / sale['quantity'] if sale['quantity'] > 0 else 0

        invoice_data = {
            'id': sale['id'],
            'cashier': sale['cashier_name'] if sale['cashier_name'] else "Staff",
            'date': sale['date'],
            'total': sale['total_price'],
            'products': [{
                'name': medicine['name'] if medicine else "Medicine Item",
                'quantity': sale['quantity'],
                'price': unit_price, # We use the calculated price here to avoid 'no such column' error
                'total': sale['total_price']
            }]
        }

        return render_template("invoice.html", invoice=invoice_data)

    except Exception as e:
        print(f"CRITICAL ERROR: {e}")
        flash("System error generating invoice. Contact Admin.", "danger")
        return redirect(url_for('cashier_dashboard'))
@app.route('/suppliers')
@login_required
def suppliers():
    # 1. SECURITY: Only Admins and Pharmacists usually manage vendor relations
    if session.get('role') not in ['admin', 'pharmacist']:
        flash("Access Denied! You do not have permission to view vendor records.", "danger")
        return redirect(url_for('admin_dashboard'))

    db = get_db()
    
    try:
        # 2. FETCH DATA: Get all suppliers ordered alphabetically
        all_suppliers = db.execute("SELECT * FROM suppliers ORDER BY name ASC").fetchall()
        
        # 3. EMPTY STATE CHECK
        if not all_suppliers:
            flash("No suppliers found in the database. Please add your first vendor.", "info")

    except sqlite3.OperationalError as e:
        # This handles the case where the 'suppliers' table hasn't been created yet
        print(f"Database Error: {e}")
        flash("The Supplier database table is missing. Please contact the system developer.", "danger")
        all_suppliers = []
        
    except Exception as e:
        # Catch-all for unexpected connection issues
        print(f"Unexpected Dashboard Error: {e}")
        flash("An unexpected error occurred while loading the supplier list.", "warning")
        all_suppliers = []

    # 4. RENDER
    return render_template('suppliers.html', suppliers=all_suppliers)
@app.route("/delete_supplier/<int:id>")
@login_required
def delete_supplier(id):
    db = get_db()
    
    # 1. Fetch the supplier name first (to show in the success message)
    supplier = db.execute("SELECT name FROM suppliers WHERE id = ?", (id,)).fetchone()
    
    if supplier:
        supplier_name = supplier[0]
        
        # 2. Perform the deletion
        db.execute("DELETE FROM suppliers WHERE id = ?", (id,))
        db.commit()
        
        flash(f"Supplier '{supplier_name}' has been successfully removed.", "success")
    else:
        # If the ID doesn't exist in the database
        flash("Error: Supplier not found.", "danger")
        
    # 3. Redirect back to the supplier management page
    return redirect(url_for('suppliers'))

@app.route("/add_supplier", methods=["GET", "POST"])
@login_required
def add_supplier():
    # 1. SECURITY: Only Admins should manage the vendor list
    if session.get('role') != 'admin':
        flash("Unauthorized! Only administrators can register new suppliers.", "danger")
        return redirect(url_for('admin_dashboard'))

    if request.method == "POST":
        db = get_db()
        
        # 2. DATA RETRIEVAL
        name = request.form.get("name")
        contact = request.form.get("contact")
        email = request.form.get("email")

        # 3. BASIC VALIDATION: Ensure fields aren't empty
        if not name or not contact or not email:
            flash("All fields (Name, Contact, Email) are required.", "warning")
            return render_template("add_supplier.html")

        try:
            # 4. EXECUTION
            db.execute("""
                INSERT INTO suppliers (name, contact, email) 
                VALUES (?, ?, ?)
            """, (name, contact, email))
            db.commit()
            
            flash(f"Supplier '{name}' has been added successfully!", "success")
            return redirect(url_for("suppliers"))

        except sqlite3.IntegrityError:
            # 5. DUPLICATE PREVENTION: Triggers if email or name is UNIQUE
            db.rollback()
            flash("Error: A supplier with this email already exists.", "danger")
        except Exception as e:
            db.rollback()
            print(f"Add Supplier Error: {e}")
            flash("An unexpected error occurred. Please try again.", "danger")

    return render_template("add_supplier.html")
@app.route("/delete_stock/<int:id>")
@login_required
def delete_stock(id):
    # 1. SECURITY: Only Admins or Pharmacists should be able to delete stock
    if session.get('role') not in ['admin', 'pharmacist']:
        flash("Unauthorized! You do not have permission to delete inventory items.", "danger")
        return redirect(url_for('manage_stock'))

    db = get_db()
    
    try:
        # 2. VERIFY EXISTENCE: Check if the item exists before attempting deletion
        item = db.execute("SELECT name FROM stock WHERE id = ?", (id,)).fetchone()
        
        if not item:
            flash("Error: The medicine you are trying to delete was not found.", "warning")
            return redirect(url_for('manage_stock'))

        # 3. EXECUTION: Attempt to remove the record
        db.execute("DELETE FROM stock WHERE id = ?", (id,))
        db.commit()
        flash(f"Medicine '{item['name']}' removed from inventory successfully.", "success")

    except sqlite3.IntegrityError:
        # 4. RELATIONSHIP PROTECTION: Triggers if the item is linked to sales
        db.rollback() 
        flash(f"Cannot delete '{item['name']}'! It is linked to existing sales records. Professionally, you should set its quantity to 0 or 'Archive' it instead.", "danger")
        
    except Exception as e:
        # 5. GENERAL ERROR CATCH
        db.rollback()
        print(f"Delete Stock Error: {e}")
        flash("An unexpected error occurred while trying to delete the item.", "danger")
    
    return redirect(url_for('manage_stock'))
@app.route("/edit_stock/<int:id>", methods=["GET", "POST"])
@login_required
def edit_stock(id):
    db = get_db()
    
    if request.method == "POST":
        # 1. Debugging: This will show in your VSCode/CMD terminal
        print("FORM DATA RECEIVED:", request.form) 

        name = request.form.get("name")
        qty = request.form.get("quantity", 0)
        reorder = request.form.get("reorder_level", 5)
        mfg = request.form.get("mfg_date")
        expiry = request.form.get("expiry_date")
        
        # 2. Use a more aggressive way to grab the numbers
        try:
            # We strip() to remove any accidental spaces
            buy_p = float(str(request.form.get("buy_price")).replace(',', '').strip())
            sell_p = float(str(request.form.get("sell_price")).replace(',', '').strip())
        except (ValueError, TypeError) as e:
            print(f"Error converting price: {e}")
            buy_p = 0.0
            sell_p = 0.0

        # 3. Explicitly name the columns in the SQL
        db.execute('''
            UPDATE stock 
            SET name = ?, 
                quantity = ?, 
                reorder_level = ?, 
                mfg_date = ?, 
                expiry_date = ?, 
                buy_price = ?, 
                sell_price = ? 
            WHERE id = ?
        ''', (name, qty, reorder, mfg, expiry, buy_p, sell_p, id))
        
        db.commit()
        flash(f"Update Success! Retail is now TSH {sell_p}", "success")
        return redirect(url_for('manage_stock'))

    item = db.execute("SELECT * FROM stock WHERE id = ?", (id,)).fetchone()
    return render_template("edit_stock.html", item=item)

@app.route("/edit_supplier/<int:id>", methods=["GET", "POST"])
@login_required
def edit_supplier(id):
    # 1. SECURITY: Only allow Admins to edit supplier data
    if session.get('role') != 'admin':
        flash("Unauthorized! Only administrators can edit supplier records.", "danger")
        return redirect(url_for("admin_dashboard"))

    db = get_db()
    
    if request.method == "POST":
        # 2. INPUT RETRIEVAL
        name = request.form.get("name")
        contact = request.form.get("contact")
        email = request.form.get("email")

        # 3. BASIC VALIDATION
        if not name or not contact:
            flash("Name and Contact fields are required.", "warning")
            return redirect(url_for("edit_supplier", id=id))

        try:
            # 4. EXECUTION
            db.execute("""
                UPDATE suppliers 
                SET name=?, contact=?, email=? 
                WHERE id=?
            """, (name, contact, email, id))
            db.commit()
            flash(f"Supplier '{name}' updated successfully.", "success")
            return redirect(url_for("suppliers"))

        except sqlite3.IntegrityError:
            flash("Error: This email address is already assigned to another supplier.", "danger")
        except Exception as e:
            print(f"Update Error: {e}")
            flash("An unexpected error occurred while updating the record.", "danger")

    # 5. FETCH DATA FOR THE FORM (GET Request)
    supplier = db.execute("SELECT * FROM suppliers WHERE id=?", (id,)).fetchone()
    
    if not supplier:
        flash("Supplier not found.", "warning")
        return redirect(url_for("suppliers"))

    return render_template("edit_supplier.html", supplier=supplier)
@app.route("/manage_stock")
@login_required
def manage_stock():
    # SECURITY: Both Admins and Pharmacists usually need access to this
    if session.get('role') not in ['admin', 'pharmacist']:
        flash("Access denied! You do not have permission to view inventory.", "danger")
        return redirect(url_for('admin_dashboard'))

    db = get_db()
    
    try:
        # 1. Fetching stock items
        # We use a JOIN or a subquery if we want to include supplier details
        items = db.execute("SELECT * FROM stock ORDER BY name ASC").fetchall()
        
        # 2. Check if the table is empty to give a friendly hint
        if not items:
            flash("Inventory is currently empty. Start by adding new stock!", "info")

    except sqlite3.OperationalError as e:
        # This triggers if the 'stock' table is missing or corrupt
        print(f"Database Error: {e}")
        flash("Could not access inventory data. Please contact the administrator.", "danger")
        items = []
        
    except Exception as e:
        print(f"Unexpected Error: {e}")
        flash("An unexpected error occurred while loading stock.", "danger")
        items = []

    return render_template("manage_stock.html", items=items)
@app.route("/add_stock", methods=["GET", "POST"])
@login_required
def add_stock():
    db = get_db()
    if request.method == "POST":
        try:
            name = request.form["name"].strip()
            supplier = request.form["supplier_name"]
            qty = int(request.form["quantity"])
            reorder = int(request.form["reorder_level"])
            buy = float(request.form["buy_price"])
            sell = float(request.form["sell_price"])
            exp_str = request.form["expiry_date"]
            mfg_str = request.form["mfg_date"]

            # --- NUMERICAL VALIDATIONS ---
            if qty < 0 or reorder < 0:
                return render_template("add_stock.html", suppliers=db.execute("SELECT name FROM suppliers").fetchall(), error="Quantity and Reorder Level cannot be negative!")
            if buy <= 0 or sell <= 0:
                return render_template("add_stock.html", suppliers=db.execute("SELECT name FROM suppliers").fetchall(), error="Prices must be greater than zero!")
            if sell < buy:
                flash("Warning: Selling price is lower than buying price (Loss detected).")

            # --- DATE VALIDATIONS ---
            mfg_date = datetime.strptime(mfg_str, '%Y-%m-%d')
            exp_date = datetime.strptime(exp_str, '%Y-%m-%d')
            if exp_date <= mfg_date:
                return render_template("add_stock.html", suppliers=db.execute("SELECT name FROM suppliers").fetchall(), error="Expiry date must be after the Manufacture date!")
            if exp_date <= datetime.now():
                flash("Warning: You are adding expired stock.")

            # --- DUPLICATE CHECK ---
            if db.execute("SELECT id FROM stock WHERE name = ?", (name,)).fetchone():
                return render_template("add_stock.html", suppliers=db.execute("SELECT name FROM suppliers").fetchall(), error=f"'{name}' already exists.")

            db.execute('''INSERT INTO stock (name, supplier_name, quantity, reorder_level, buy_price, sell_price, expiry_date, mfg_date) 
                         VALUES (?,?,?,?,?,?,?,?)''', (name, supplier, qty, reorder, buy, sell, exp_str, mfg_str))
            db.commit()
            return redirect(url_for("manage_stock"))
        except ValueError:
            return render_template("add_stock.html", suppliers=db.execute("SELECT name FROM suppliers").fetchall(), error="Invalid input format!")
    
    suppliers_list = db.execute("SELECT name FROM suppliers").fetchall()
    return render_template("add_stock.html", suppliers=suppliers_list)

@app.route("/sell", methods=["GET", "POST"])
@login_required
def sell():
    db = get_db()
    if request.method == "POST":
        stock_id = request.form.get("stock_id")
        qty_val = request.form.get("quantity")

        if not stock_id or not qty_val or qty_val.strip() == "":
            flash("Error: Please select a medicine and enter a quantity!", "danger")
            return redirect(url_for('sell'))

        try:
            qty = int(qty_val)
            item = db.execute("SELECT * FROM stock WHERE id=?", (stock_id,)).fetchone()

            if item:
                if item['quantity'] < qty:
                    flash(f"Insufficient stock! Only {item['quantity']} left.", "warning")
                    return redirect(url_for('sell'))

                total_price = qty * item['sell_price']
                
                # Update stock
                db.execute("UPDATE stock SET quantity = quantity - ? WHERE id=?", (qty, stock_id))
                
                # REVERTED: Using 'date' column to match your database
                db.execute('''INSERT INTO sales (stock_id, quantity, total_price, date, cashier_id) 
                             VALUES (?, ?, ?, ?, ?)''', 
                           (stock_id, qty, total_price, datetime.now().strftime("%Y-%m-%d"), session.get("user_id")))
                
                db.commit()
                flash(f"Sales Completed! Total Amount: TSH {total_price}", "success")
                return redirect(url_for("sell"))

        except ValueError:
            flash("Invalid quantity entered.", "danger")
            return redirect(url_for('sell'))

    items = db.execute("SELECT id, name, quantity, sell_price FROM stock WHERE quantity > 0").fetchall()
    return render_template("sell.html", stock_items=items)

@app.route('/reorder', methods=['GET', 'POST'])
@login_required
def reorder():
    # 1. SECURITY: Only Pharmacists and Admins should manage procurement
    if session.get('role') not in ['admin', 'pharmacist']:
        flash("Unauthorized! You do not have permission to place orders.", "danger")
        return redirect(url_for('admin_dashboard'))

    db = get_db()

    if request.method == 'POST':
        # 2. DATA RETRIEVAL & TYPE CONVERSION
        med_name = request.form.get('medicine_name')
        qty_raw = request.form.get('quantity')
        supplier = request.form.get('supplier_name')

        # 3. INPUT VALIDATION
        if not med_name or not qty_raw or not supplier:
            flash("All fields are required to place an order.", "warning")
            return redirect(url_for('reorder'))

        try:
            qty = int(qty_raw) # Ensure it's a valid number
            if qty <= 0:
                flash("Quantity must be greater than zero.", "warning")
                return redirect(url_for('reorder'))

            # 4. DATABASE EXECUTION
            db.execute("""
                INSERT INTO procurement (medicine_name, quantity, supplier, status, requested_on) 
                VALUES (?, ?, ?, 'Pending', DATE('now'))
            """, (med_name, qty, supplier))
            db.commit()
            
            flash(f"Order for {med_name} ({qty} units) placed successfully!", "success")
            return redirect(url_for('order_history'))

        except ValueError:
            flash("Invalid quantity format. Please enter a whole number.", "danger")
        except sqlite3.Error as e:
            print(f"Procurement Error: {e}")
            flash("Failed to save the order to the database.", "danger")
            db.rollback() # Undo any partial changes

    # 5. GET REQUEST LOGIC (Fetching data for the form)
    try:
        # Pre-select items that are actually low for the dropdown
        low_items = db.execute("SELECT * FROM stock WHERE quantity <= reorder_level").fetchall()
        # Fetch suppliers list for the dropdown
        suppliers = db.execute("SELECT name FROM suppliers ORDER BY name ASC").fetchall()
    except sqlite3.OperationalError:
        low_items, suppliers = [], []
        flash("System Error: Inventory tables appear to be missing.", "danger")

    return render_template('reorder.html', low_items=low_items, suppliers=suppliers)
@app.route("/complete_reorder/<int:order_id>")
def complete_reorder(order_id):
    db = get_db()
    # 1. Fetch the order
    order = db.execute("SELECT * FROM procurement WHERE id = ?", (order_id,)).fetchone()
    
    if not order:
        print(f"DEBUG FAIL: Order #{order_id} not found in {DATABASE}")
        flash(f"Order #{order_id} not found in database.", "danger")
        return redirect(url_for('order_history'))

    med_name = order['medicine_name']
    qty = order['quantity']

    # 2. Update Stock (Matches name regardless of CAPS or spaces)
    cursor = db.execute("""
        UPDATE stock 
        SET quantity = quantity + ? 
        WHERE LOWER(TRIM(name)) = LOWER(TRIM(?))
    """, (qty, med_name))

    if cursor.rowcount == 0:
        print(f"DEBUG FAIL: '{med_name}' does not exist in stock table.")
        flash(f"Error: '{med_name}' is not in your Stock list. Add it first!", "warning")
    else:
        # 3. Finalize status
        db.execute("UPDATE procurement SET status = 'Stocked' WHERE id = ?", (order_id,))
        db.commit()
        print(f"DEBUG SUCCESS: Order #{order_id} received.")
        flash(f"Success! Added {qty} units of {med_name}.", "success")
        
    return redirect(url_for('order_history'))

@app.route("/check_db")
def check_db():
    db = get_db()
    # Check procurement table
    proc = db.execute("SELECT * FROM procurement").fetchall()
    # Check stock table
    stk = db.execute("SELECT * FROM stock").fetchall()
    
    return {
        "procurement_rows": [dict(row) for row in proc],
        "stock_rows": [dict(row) for row in stk]
    }
@app.route('/inventory_view')
@login_required
def inventory_view():
    db = get_db()
    items = db.execute("SELECT name, quantity, sell_price, expiry_date FROM stock").fetchall()
    return render_template('inventory_view.html', items=items)

@app.route('/pharmacist_dashboard')
@login_required
def pharmacist_dashboard():
    db = get_db()
    
    # 1. Get Cashier Name from session
    user_id = session.get("user_id")
    user = db.execute("SELECT username FROM users WHERE id = ?", (user_id,)).fetchone()
    name = user['username'] if user else "pharmacist"

    # 2. Total Sales Today (TSH)
    sales_today = db.execute("""
        SELECT SUM(total_price) FROM sales 
        WHERE date = date('now')
    """).fetchone()[0] or 0

    # 3. Total Stock Items (Distinct products)
    stock_count = db.execute("SELECT COUNT(*) FROM stock").fetchone()[0] or 0

    # 4. Total Suppliers
    # This assumes you have a table named 'suppliers'
    try:
        supplier_count = db.execute("SELECT COUNT(*) FROM suppliers").fetchone()[0] or 0
    except:
        supplier_count = 0  # Fallback if table doesn't exist yet

    # 5. Expired Items
    expired_count = db.execute("""
        SELECT COUNT(*) FROM stock 
        WHERE expiry_date <= date('now')
    """).fetchone()[0] or 0

    now = datetime.now()

    # Match the HTML order: 
    # [0]=Sales, [1]=Stock, [2]=Suppliers, [3]=Expired
    counters = [
        f"TSH {sales_today:,.0f}", 
        stock_count, 
        supplier_count, 
        expired_count
    ]

    return render_template('pharmacist_dashboard.html', name=name, counters=counters, current_time=now)

@app.route('/recent_sales')
@login_required
def recent_sales():
    db = get_db()
    
    raw_sales = db.execute("""
        SELECT s.id, st.name, s.quantity, st.sell_price as price, 
               s.total_price as item_total, s.date, u.username as cashier
        FROM sales s
        JOIN stock st ON s.stock_id = st.id
        JOIN users u ON s.cashier_id = u.id
        ORDER BY s.id DESC
        LIMIT 1
    """).fetchone()

    if not raw_sales:
        return "No sales found to generate invoice."

    invoice_data = {
        "id": raw_sales['id'],
        "cashier": raw_sales['cashier'],
        "date": raw_sales['date'],
        "total": raw_sales['item_total'],
        "products": [  # Changed 'items' to 'products'
            {
                "name": raw_sales['name'],
                "quantity": raw_sales['quantity'],
                "price": raw_sales['price'],
                "total": raw_sales['item_total']
            }
        ]
    }

    return render_template('invoice.html', invoice=invoice_data)

@app.route('/order_history')
@login_required
def order_history():
    db = get_db()
    # Fetch all records
    orders = db.execute("SELECT * FROM procurement ORDER BY id DESC").fetchall()
    
    # CHANGE THIS LINE: Match your actual filename 'reorder_list.html'
    return render_template('reorder_list.html', orders=orders)

@app.route('/expiry')
@login_required
def expiry():
    db = get_db()
    db.row_factory = sqlite3.Row  # This is the important line!
    
    # Calculate days_left in SQL
    query = """
        SELECT *, 
        (strftime('%s', expiry_date) - strftime('%s', 'now')) / 86400 AS days_left
        FROM stock 
        WHERE days_left <= 90
        ORDER BY days_left ASC
    """
    expired_items = db.execute(query).fetchall()
    return render_template('expiry.html', expired_items=expired_items)

@app.route('/forgot_password', methods=['GET', 'POST'])
def forgot_password():
    if request.method == 'POST':
        email = request.form.get('email')
        new_pw = request.form.get('password')
        db = get_db()
        if db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone():
            db.execute("UPDATE users SET password=? WHERE email=?", (generate_password_hash(new_pw), email))
            db.commit()
            flash("Password updated successfully!")
            return redirect(url_for('login'))
        flash("Email not found!")
    return render_template('forgot_password.html')

@app.route('/reports')
@login_required
def reports():
    db = get_db()
    
    try:
        # 1. Fetch Inventory Data for Table and Bar Chart
        stock_data = db.execute("SELECT name, quantity, reorder_level FROM stock").fetchall()
        
        stock_items_labels = [row['name'] for row in stock_data]
        stock_items_values = [row['quantity'] for row in stock_data]
        reorder_levels = [row['reorder_level'] for row in stock_data]

        # 2. Fetch Sales Data for the Line Chart (Last 7 Days)
        # Note: We use 'date' here because that is the column name in your database
        sales_query = db.execute("""
            SELECT date as day, SUM(total_price) as daily_revenue 
            FROM sales 
            WHERE date >= date('now', '-7 days')
            GROUP BY day 
            ORDER BY day ASC
        """).fetchall()
        
        sales_dates = [row['day'] for row in sales_query]
        sales_amounts = [row['daily_revenue'] for row in sales_query]

        # Fallback if no sales exist yet to prevent the frontend from crashing
        if not sales_amounts:
            sales_dates = ["No Sales"]
            sales_amounts = [0]

    except Exception as e:
        # This will print the exact error to your terminal if something fails
        print(f"Database Error: {e}")
        stock_items_labels, stock_items_values, reorder_levels = [], [], []
        sales_dates, sales_amounts = ["Error"], [0]

    return render_template('reports.html', 
                           stock_items_labels=stock_items_labels, 
                           stock_items_values=stock_items_values, 
                           reorder_levels=reorder_levels,
                           sales_dates=sales_dates,
                           sales_amounts=sales_amounts)

if __name__ == "__main__":
    app.run(debug=True)