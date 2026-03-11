"""
Freight Transit Time Estimator - Flask Web Application
=======================================================
A simple tool for freight forwarding operators to estimate
remaining transit time and delivery dates for import shipments.

FLASK STRUCTURE OVERVIEW:
--------------------------
Flask apps are organized around "routes" - URL paths that
trigger Python functions. Each function either:
  1. Renders an HTML template (shows a page)
  2. Returns data after processing a form

This app has two routes:
  /         → The input form (GET request)
  /results  → Calculates and shows results (POST request)
"""

from flask import Flask, render_template, request
from datetime import datetime, timedelta

# Create the Flask application instance
# __name__ tells Flask where to find templates and static files
app = Flask(__name__)


# ─────────────────────────────────────────────
# HELPER: Parse a date string safely
# ─────────────────────────────────────────────
def parse_date(date_str):
    """
    Convert a date string like '2024-01-15' into a Python date object.
    Returns None if the string is empty or invalid.
    """
    if not date_str or date_str.strip() == "":
        return None
    try:
        return datetime.strptime(date_str.strip(), "%Y-%m-%d").date()
    except ValueError:
        return None


# ─────────────────────────────────────────────
# CORE LOGIC: Calculate shipment status
# ─────────────────────────────────────────────
def calculate_transit(form_data):
    """
    Main calculation function. Takes form data and returns a dict with:
      - stage:          Current shipment milestone stage
      - stage_detail:   Human-readable description of the stage
      - est_delivery:   Estimated delivery date
      - remaining_days: Days remaining until delivery (from today)
      - timeline:       List of all milestones with dates and status
      - today:          Today's date for display

    SHIPMENT FLOWS:
    ---------------
    FCL (Full Container Load):
      Vessel ETA → Vessel ATA → Discharge → Truck Delivery

    LCL (Less than Container Load):
      Vessel ETA → Vessel ATA → Discharge → CFS Available → LTL Pickup → Delivery

    Rail:
      Vessel ETA → Vessel ATA → Discharge → Rail Departure → Rail Arrival → Delivery
    """
    today = datetime.today().date()

    # ── Pull dates from the form ──────────────────────────────────────
    shipment_type = form_data.get("shipment_type", "FCL")
    inland_mode   = form_data.get("inland_mode", "Truck")

    vessel_eta  = parse_date(form_data.get("vessel_eta"))
    vessel_ata  = parse_date(form_data.get("vessel_ata"))
    discharge   = parse_date(form_data.get("discharge_date"))

    cfs_avail   = parse_date(form_data.get("cfs_available"))
    ltl_pickup  = parse_date(form_data.get("ltl_pickup"))

    rail_dep    = parse_date(form_data.get("rail_departure"))
    rail_arr    = parse_date(form_data.get("rail_arrival"))

    # ── Apply operational assumptions for missing dates ───────────────
    # These are default lead times used in freight forwarding operations.

    if discharge:
        if shipment_type == "LCL":
            # LCL: CFS typically available 2 days after discharge
            if not cfs_avail:
                cfs_avail = discharge + timedelta(days=2)
            # LTL pickup scheduled 1 day after CFS is available
            if not ltl_pickup:
                ltl_pickup = cfs_avail + timedelta(days=1)

        if inland_mode == "Rail":
            # Rail departs ~2 days after discharge (dray to ramp)
            if not rail_dep:
                rail_dep = discharge + timedelta(days=2)
            # Standard rail transit is ~4 days
            if not rail_arr:
                rail_arr = rail_dep + timedelta(days=4)

    # ── Estimate delivery date based on shipment type ─────────────────
    est_delivery = None

    if shipment_type == "LCL":
        # Delivery is 1 day after LTL pickup
        if ltl_pickup:
            est_delivery = ltl_pickup + timedelta(days=1)
        elif cfs_avail:
            est_delivery = cfs_avail + timedelta(days=2)

    elif inland_mode == "Rail":
        # Delivery is 1-2 days after rail arrival (use 2 as conservative estimate)
        if rail_arr:
            est_delivery = rail_arr + timedelta(days=2)
        elif rail_dep:
            est_delivery = rail_dep + timedelta(days=6)

    else:
        # FCL Truck: typically 1-2 days after discharge
        if discharge:
            est_delivery = discharge + timedelta(days=2)
        elif vessel_ata:
            est_delivery = vessel_ata + timedelta(days=3)
        elif vessel_eta:
            est_delivery = vessel_eta + timedelta(days=4)

    # ── Determine current stage ───────────────────────────────────────
    stage = "Pending Vessel Arrival"
    stage_detail = "Waiting for the vessel to arrive at port."
    progress = 10

    if vessel_ata:
        stage = "Vessel Arrived – Awaiting Discharge"
        stage_detail = "Vessel has arrived. Container is awaiting discharge from vessel."
        progress = 25

    if discharge:
        if shipment_type == "LCL":
            if ltl_pickup and ltl_pickup <= today:
                stage = "LTL In Transit"
                stage_detail = "LTL carrier has picked up and is delivering your freight."
                progress = 85
            elif cfs_avail and cfs_avail <= today:
                stage = "Available at CFS – Awaiting LTL Pickup"
                stage_detail = "Freight is at the Container Freight Station, awaiting LTL pickup."
                progress = 65
            else:
                stage = "Discharged – In Transit to CFS"
                stage_detail = "Container discharged. Freight is moving to the CFS warehouse."
                progress = 45

        elif inland_mode == "Rail":
            if rail_arr and rail_arr <= today:
                stage = "Rail Arrived – Final Delivery Pending"
                stage_detail = "Shipment has arrived at the destination rail ramp. Final dray to delivery."
                progress = 85
            elif rail_dep and rail_dep <= today:
                stage = "On Rail – In Transit"
                stage_detail = "Container is loaded and moving by rail to destination ramp."
                progress = 65
            else:
                stage = "Discharged – Awaiting Rail Departure"
                stage_detail = "Container discharged. Awaiting dray to rail ramp and departure."
                progress = 45

        else:  # FCL Truck
            stage = "Discharged – Truck Delivery Pending"
            stage_detail = "Container discharged. Truck delivery is being arranged."
            progress = 70

    if est_delivery and today >= est_delivery:
        stage = "Delivered"
        stage_detail = "Shipment has reached its estimated delivery date."
        progress = 100

    # ── Calculate remaining days ──────────────────────────────────────
    remaining_days = None
    if est_delivery:
        delta = (est_delivery - today).days
        remaining_days = max(delta, 0)  # Don't show negative days

    # ── Build timeline for display ────────────────────────────────────
    # Each entry: (label, date, is_completed)
    timeline = []

    def add_milestone(label, date):
        completed = date is not None and date <= today
        timeline.append({
            "label": label,
            "date": date,
            "completed": completed,
            "estimated": date is not None and date > today
        })

    add_milestone("Vessel ETA", vessel_eta)
    add_milestone("Vessel ATA (Arrived)", vessel_ata)
    add_milestone("Container Discharged", discharge)

    if shipment_type == "LCL":
        add_milestone("CFS Available", cfs_avail)
        add_milestone("LTL Pickup", ltl_pickup)

    elif inland_mode == "Rail":
        add_milestone("Rail Departure", rail_dep)
        add_milestone("Rail Arrival", rail_arr)

    add_milestone("Estimated Delivery", est_delivery)

    return {
        "stage":          stage,
        "stage_detail":   stage_detail,
        "progress":       progress,
        "est_delivery":   est_delivery,
        "remaining_days": remaining_days,
        "timeline":       timeline,
        "today":          today,
        "shipment_type":  shipment_type,
        "inland_mode":    inland_mode,
    }


# ─────────────────────────────────────────────
# ROUTE 1: Input Form  (GET /  )
# ─────────────────────────────────────────────
@app.route("/", methods=["GET"])
def index():
    """
    Renders the shipment input form.

    A GET request means the user just navigated to the page.
    We simply render the HTML template — no data processing yet.
    render_template() finds the file in the /templates folder.
    """
    return render_template("index.html")


# ─────────────────────────────────────────────
# ROUTE 2: Results Page  (POST /results)
# ─────────────────────────────────────────────
@app.route("/results", methods=["POST"])
def results():
    """
    Handles the form submission and shows results.

    A POST request means the user submitted the form.
    request.form contains all the form field values as a dict.
    We pass that to our calculation function, then render results.
    """
    form_data = request.form  # All submitted form fields

    # Run the core calculation logic
    result = calculate_transit(form_data)

    # Pass the result dict to the template for display
    return render_template("results.html", **result)


# ─────────────────────────────────────────────
# RUN THE APP
# ─────────────────────────────────────────────
if __name__ == "__main__":
    # debug=True enables auto-reload on code changes
    # and shows detailed error pages during development
    app.run(debug=True)
