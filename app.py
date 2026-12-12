from flask import Flask, render_template, request, redirect, url_for, flash, abort, send_from_directory
from database import init_db, get_db, seed_demo_data
from datetime import datetime
from pathlib import Path
import qrcode
import os
import secrets

BASE_DIR = Path(__file__).resolve().parent
QR_DIR = BASE_DIR / "static" / "qrcodes"
QR_DIR.mkdir(parents=True, exist_ok=True)

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "dev-only-change-this-secret-key")

STATUSES = ["Manufactured", "Quality Checked", "Shipped", "Delivered", "In Use",
            "Under Repair", "Refurbished", "Reused", "Recycled"]
CATEGORIES = ["Electronics", "Clothing", "Reusable Bottle", "Home & Living", "Other"]

def get_product_or_404(product_id):
    db = get_db()
    product = db.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    db.close()
    if product is None:
        abort(404)
    return product

def make_qr(product):
    # Local-demo URL. If deployed, set PUBLIC_BASE_URL to the deployed base URL.
    base_url = os.environ.get("PUBLIC_BASE_URL", "").rstrip("/")
    if base_url:
        target = f"{base_url}{url_for('public_passport', product_id=product['id'])}"
    else:
        target = url_for("public_passport", product_id=product["id"], _external=True)
    filename = f"product_{product['id']}.png"
    qrcode.make(target).save(QR_DIR / filename)
    return filename

@app.context_processor
def inject_globals():
    return {"current_year": datetime.now().year}

@app.route("/")
def dashboard():
    db = get_db()
    total = db.execute("SELECT COUNT(*) FROM products").fetchone()[0]
    in_use = db.execute("SELECT COUNT(*) FROM products WHERE status = 'In Use'").fetchone()[0]
    repair = db.execute("SELECT COUNT(*) FROM products WHERE status = 'Under Repair'").fetchone()[0]
    recycled = db.execute("SELECT COUNT(*) FROM products WHERE status = 'Recycled'").fetchone()[0]
    avg_recycled = db.execute("SELECT COALESCE(ROUND(AVG(recycled_percent), 1), 0) FROM products").fetchone()[0]
    recent = db.execute("SELECT * FROM products ORDER BY created_at DESC LIMIT 5").fetchall()
    events = db.execute("""SELECT e.*, p.name AS product_name, p.product_code
                           FROM lifecycle_events e JOIN products p ON p.id=e.product_id
                           ORDER BY e.event_date DESC, e.id DESC LIMIT 6""").fetchall()
    status_rows = db.execute("SELECT status, COUNT(*) AS count FROM products GROUP BY status").fetchall()
    db.close()
    status_counts = {row["status"]: row["count"] for row in status_rows}
    return render_template("dashboard.html", total=total, in_use=in_use, repair=repair,
                           recycled=recycled, avg_recycled=avg_recycled, recent=recent,
                           events=events, status_counts=status_counts, statuses=STATUSES)

@app.route("/products")
def products():
    q = request.args.get("q", "").strip()
    category = request.args.get("category", "").strip()
    status = request.args.get("status", "").strip()
    db = get_db()
    sql = "SELECT * FROM products WHERE 1=1"
    params = []
    if q:
        sql += " AND (name LIKE ? OR product_code LIKE ? OR manufacturer LIKE ?)"
        term = f"%{q}%"
        params.extend([term, term, term])
    if category:
        sql += " AND category = ?"
        params.append(category)
    if status:
        sql += " AND status = ?"
        params.append(status)
    sql += " ORDER BY created_at DESC"
    rows = db.execute(sql, params).fetchall()
    db.close()
    return render_template("products.html", products=rows, q=q, selected_category=category,
                           selected_status=status, categories=CATEGORIES, statuses=STATUSES)

@app.route("/products/new", methods=["GET", "POST"])
def add_product():
    if request.method == "POST":
        form = request.form
        required = ["name", "product_code", "category", "manufacturer", "origin", "manufacturing_date"]
        if any(not form.get(key, "").strip() for key in required):
            flash("Please fill in all required fields.", "error")
            return render_template("product_form.html", product=form, categories=CATEGORIES, statuses=STATUSES, mode="Add")
        try:
            recycled_percent = float(form.get("recycled_percent") or 0)
            carbon = float(form.get("carbon_footprint") or 0)
            if not 0 <= recycled_percent <= 100 or carbon < 0:
                raise ValueError
        except ValueError:
            flash("Recycled content must be 0–100% and carbon footprint cannot be negative.", "error")
            return render_template("product_form.html", product=form, categories=CATEGORIES, statuses=STATUSES, mode="Add")
        db = get_db()
        try:
            cursor = db.execute("""INSERT INTO products
                (name, product_code, category, manufacturer, origin, manufacturing_date, materials,
                 recycled_percent, carbon_footprint, warranty, description, status)
                 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (form["name"].strip(), form["product_code"].strip().upper(), form["category"],
                 form["manufacturer"].strip(), form["origin"].strip(), form["manufacturing_date"],
                 form.get("materials", "").strip(), recycled_percent, carbon, form.get("warranty", "").strip(),
                 form.get("description", "").strip(), form.get("status", "Manufactured")))
            product_id = cursor.lastrowid
            db.execute("INSERT INTO lifecycle_events (product_id, event_type, event_date, location, notes) VALUES (?, ?, ?, ?, ?)",
                       (product_id, form.get("status", "Manufactured"), form["manufacturing_date"], form["origin"].strip(), "Initial product registration"))
            db.commit()
            product = db.execute("SELECT * FROM products WHERE id=?", (product_id,)).fetchone()
            make_qr(product)
            flash("Product registered successfully.", "success")
            return redirect(url_for("product_detail", product_id=product_id))
        except Exception as exc:
            db.rollback()
            if "UNIQUE" in str(exc).upper():
                flash("That product ID already exists. Please use a unique ID.", "error")
            else:
                flash("Could not save the product. Please check the entered values.", "error")
        finally:
            db.close()
        return render_template("product_form.html", product=form, categories=CATEGORIES, statuses=STATUSES, mode="Add")
    return render_template("product_form.html", product={}, categories=CATEGORIES, statuses=STATUSES, mode="Add")

@app.route("/products/<int:product_id>")
def product_detail(product_id):
    product = get_product_or_404(product_id)
    db = get_db()
    events = db.execute("SELECT * FROM lifecycle_events WHERE product_id=? ORDER BY event_date ASC, id ASC", (product_id,)).fetchall()
    db.close()
    qr_file = make_qr(product)
    return render_template("product_detail.html", product=product, events=events, qr_file=qr_file, statuses=STATUSES)

@app.route("/products/<int:product_id>/edit", methods=["GET", "POST"])
def edit_product(product_id):
    product = dict(get_product_or_404(product_id))
    if request.method == "POST":
        form = request.form
        try:
            recycled_percent = float(form.get("recycled_percent") or 0)
            carbon = float(form.get("carbon_footprint") or 0)
            if not 0 <= recycled_percent <= 100 or carbon < 0:
                raise ValueError
        except ValueError:
            flash("Recycled content must be 0–100% and carbon footprint cannot be negative.", "error")
            return render_template("product_form.html", product=form, categories=CATEGORIES, statuses=STATUSES, mode="Edit")
        db = get_db()
        try:
            db.execute("""UPDATE products SET name=?, category=?, manufacturer=?, origin=?, manufacturing_date=?,
                materials=?, recycled_percent=?, carbon_footprint=?, warranty=?, description=?, status=? WHERE id=?""",
                (form["name"].strip(), form["category"], form["manufacturer"].strip(), form["origin"].strip(),
                 form["manufacturing_date"], form.get("materials", "").strip(), recycled_percent, carbon,
                 form.get("warranty", "").strip(), form.get("description", "").strip(),
                 form.get("status", product["status"]), product_id))
            db.commit()
            flash("Product details updated.", "success")
            return redirect(url_for("product_detail", product_id=product_id))
        except Exception:
            db.rollback()
            flash("Could not update product.", "error")
        finally:
            db.close()
    return render_template("product_form.html", product=product, categories=CATEGORIES, statuses=STATUSES, mode="Edit")

@app.route("/products/<int:product_id>/delete", methods=["POST"])
def delete_product(product_id):
    product = get_product_or_404(product_id)
    db = get_db()
    db.execute("DELETE FROM lifecycle_events WHERE product_id=?", (product_id,))
    db.execute("DELETE FROM products WHERE id=?", (product_id,))
    db.commit()
    db.close()
    qr_path = QR_DIR / f"product_{product_id}.png"
    if qr_path.exists():
        qr_path.unlink()
    flash(f"{product['name']} was deleted.", "success")
    return redirect(url_for("products"))

@app.route("/products/<int:product_id>/events", methods=["POST"])
def add_event(product_id):
    product = get_product_or_404(product_id)
    form = request.form
    event_type = form.get("event_type", "")
    event_date = form.get("event_date", "")
    if event_type not in STATUSES or not event_date:
        flash("Choose a valid event and date.", "error")
        return redirect(url_for("product_detail", product_id=product_id))
    db = get_db()
    db.execute("INSERT INTO lifecycle_events (product_id, event_type, event_date, location, notes) VALUES (?, ?, ?, ?, ?)",
               (product_id, event_type, event_date, form.get("location", "").strip(), form.get("notes", "").strip()))
    db.execute("UPDATE products SET status=? WHERE id=?", (event_type, product_id))
    db.commit()
    db.close()
    flash("Lifecycle event added and product status updated.", "success")
    return redirect(url_for("product_detail", product_id=product_id))

@app.route("/passport/<int:product_id>")
def public_passport(product_id):
    product = get_product_or_404(product_id)
    db = get_db()
    events = db.execute("SELECT * FROM lifecycle_events WHERE product_id=? ORDER BY event_date ASC, id ASC", (product_id,)).fetchall()
    db.close()
    return render_template("public_passport.html", product=product, events=events)

@app.route("/sustainability")
def sustainability():
    db = get_db()
    total = db.execute("SELECT COUNT(*) FROM products").fetchone()[0]
    recycled = db.execute("SELECT COUNT(*) FROM products WHERE status='Recycled'").fetchone()[0]
    avg_recycled = db.execute("SELECT COALESCE(ROUND(AVG(recycled_percent),1),0) FROM products").fetchone()[0]
    avg_carbon = db.execute("SELECT COALESCE(ROUND(AVG(carbon_footprint),2),0) FROM products").fetchone()[0]
    categories = db.execute("SELECT category, COUNT(*) AS count FROM products GROUP BY category").fetchall()
    db.close()
    return render_template("sustainability.html", total=total, recycled=recycled,
                           avg_recycled=avg_recycled, avg_carbon=avg_carbon, categories=categories)

@app.route("/reset-demo", methods=["POST"])
def reset_demo():
    init_db(reset=True)
    seed_demo_data()
    flash("Demo data has been reset.", "success")
    return redirect(url_for("dashboard"))

@app.errorhandler(404)
def not_found(error):
    return render_template("404.html"), 404

if __name__ == "__main__":
    init_db()
    seed_demo_data()
    app.run(debug=True)
