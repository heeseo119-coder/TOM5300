[README.md](https://github.com/user-attachments/files/25918397/README.md)
# FreightClock v2 – ZIP-Based Transit Estimator

A Flask web app for freight forwarding operators that estimates complete
import delivery timelines using only a Vessel ETA and two ZIP codes.

---

## Quick Start

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Run the app
python app.py

# 3. Open in your browser
http://127.0.0.1:5000
```

> **First run note:** pgeocode downloads a small US ZIP code database
> (~2 MB) on first use. This requires an internet connection once.
> After that, it's cached locally.

---

## Project Structure

```
freightclock-v2/
├── app.py                  ← Flask backend + all calculation logic
├── requirements.txt        ← Python dependencies
└── templates/
    ├── index.html          ← Input form (Vessel ETA + ZIP codes)
    └── results.html        ← Results display with timeline
```

---

## Flask Structure Explained

### Routes

| Method | URL       | Purpose                              |
|--------|-----------|--------------------------------------|
| GET    | /         | Render the input form (index.html)   |
| POST   | /results  | Process form, calculate, show results|

**GET /** — The user just loads the page. Flask renders `index.html` with
no calculation. Simple: `return render_template('index.html')`

**POST /results** — The HTML form submits here. `request.form` is a
dictionary of all submitted field values. We pass it to `calculate_shipment()`
and render `results.html` with the returned data.

### How `request.form` Works

When the user clicks "Calculate Timeline", their browser sends a POST
request. Flask captures the form field values in `request.form`:

```python
shipment_type = request.form.get('shipment_type')  # 'FCL' or 'LCL'
vessel_eta    = request.form.get('vessel_eta')      # '2024-03-15'
pod_zip       = request.form.get('pod_zip')         # '90802'
dest_zip      = request.form.get('dest_zip')        # '60601'
```

---

## Calculation Logic

### Step 1: Geocode ZIP Codes → Coordinates

```python
import pgeocode
nomi = pgeocode.Nominatim('us')
result = nomi.query_postal_code('90802')
# Returns: latitude=33.754, longitude=-118.199, place_name='Long Beach', ...
```

### Step 2: Calculate Distance

```python
from geopy.distance import geodesic
distance = geodesic((33.754, -118.199), (41.850, -87.650)).miles
# Returns: ~1745.3 miles
```

### Step 3: Apply Mileage Band → Transit Days

| Miles         | Transit Days |
|---------------|--------------|
| 0 – 100       | 1 day        |
| 101 – 300     | 2 days       |
| 301 – 700     | 3 days       |
| 701 – 1,200   | 4 days       |
| 1,201 – 1,800 | 5 days       |
| 1,800+        | 6 days       |

### Step 4: Calculate Milestone Dates

```
Operational assumptions:
  ATA          = ETA + 1 day
  Discharge    = ATA + 1 day

FCL only:
  Delivery = Discharge + transit_days

LCL only:
  CFS Avail  = Discharge + 2 days
  LTL Pickup = CFS Avail + 1 day
  Delivery   = LTL Pickup + transit_days
```

---

## Example Calculation

**Inputs:**
- Shipment Type: FCL
- Vessel ETA: March 15, 2024
- POD ZIP: 90802 (Long Beach, CA)
- Destination ZIP: 60601 (Chicago, IL)

**Computed:**
- Distance: ~1,745 miles → 5 transit days
- Est. ATA: March 16
- Est. Discharge: March 17
- Est. Delivery: **March 22, 2024**

---

## Dependencies

| Library    | Purpose                                      |
|------------|----------------------------------------------|
| `flask`    | Web framework – routing, templates, forms    |
| `pgeocode` | ZIP code → lat/lon lookup (offline database) |
| `geopy`    | Geodesic distance calculation between coords |
