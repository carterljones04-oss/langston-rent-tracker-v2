import os
import re
import requests
from bs4 import BeautifulSoup
from statistics import mean

GOOGLE_SCRIPT_URL = os.environ["GOOGLE_SCRIPT_URL"]

PROPERTY_ID = "1888891"
BASE_URL = "https://livethelangston.securecafe.com"
FLOORPLANS_PAGE = f"{BASE_URL}/onlineleasing/langston0/floorplans.aspx"


KNOWN_FLOORPLANS = {
    "5473866": "A1",
    "5473870": "A2",
    "5475000": "A3",
    "5473890": "A4",
    "5473891": "A5.a",
    "5473932": "B1",
    "5474983": "C1",
    "5474987": "C3",
    "5474989": "C5",
    "5474990": "C6",
}


def get_html(url):
    response = requests.get(url, timeout=30)
    response.raise_for_status()
    return response.text


def discover_floorplans():
    html = get_html(FLOORPLANS_PAGE)

    ids = set(re.findall(r"floorPlans=(\d+)", html))
    ids.update(re.findall(r"floorPlanId[\"'=:\s]+(\d+)", html, flags=re.IGNORECASE))
    ids.update(re.findall(r"FloorPlanId[\"'=:\s]+(\d+)", html))

    floorplans = []

    for floorplan_id in sorted(ids):
        floorplan_name = KNOWN_FLOORPLANS.get(floorplan_id, f"UNKNOWN_{floorplan_id}")

        url = (
            f"{BASE_URL}/onlineleasing/langston0/availableunits.aspx"
            f"?myOlePropertyId={PROPERTY_ID}&floorPlans={floorplan_id}"
        )

        floorplans.append({
            "floorplan": floorplan_name,
            "floorplan_id": floorplan_id,
            "url": url
        })

    # Fallback: use known floor plans if the main page does not expose IDs
    if not floorplans:
        for floorplan_id, floorplan_name in KNOWN_FLOORPLANS.items():
            url = (
                f"{BASE_URL}/onlineleasing/langston0/availableunits.aspx"
                f"?myOlePropertyId={PROPERTY_ID}&floorPlans={floorplan_id}"
            )

            floorplans.append({
                "floorplan": floorplan_name,
                "floorplan_id": floorplan_id,
                "url": url
            })

    return floorplans


def scrape_available_units(floorplan):
    html = get_html(floorplan["url"])
    soup = BeautifulSoup(html, "html.parser")
    text = soup.get_text(" ", strip=True)

    # Looks for patterns like: #00606 732 $2,960
    pattern = r"#?(\d{3,5})\s+(\d{3,4})\s*\$([\d,]+)"
    matches = re.findall(pattern, text)

    rows = []

    for unit, sqft, rent in matches:
        sqft = int(sqft)
        rent = int(rent.replace(",", ""))

        rows.append({
            "floorplan": floorplan["floorplan"],
            "floorplan_id": floorplan["floorplan_id"],
            "unit": unit,
            "sqft": sqft,
            "rent": rent,
            "rent_per_sqft": round(rent / sqft, 2),
            "url": floorplan["url"]
        })

    return rows


def summarize_floorplan(floorplan, rows):
    if not rows:
        return {
            "floorplan": floorplan["floorplan"],
            "floorplan_id": floorplan["floorplan_id"],
            "available_units": 0,
            "avg_rent": "",
            "avg_sqft": "",
            "avg_rent_per_sqft": "",
            "min_rent": "",
            "max_rent": ""
        }

    rents = [row["rent"] for row in rows]
    sqfts = [row["sqft"] for row in rows]
    rent_per_sqfts = [row["rent_per_sqft"] for row in rows]

    return {
        "floorplan": floorplan["floorplan"],
        "floorplan_id": floorplan["floorplan_id"],
        "available_units": len(rows),
        "avg_rent": round(mean(rents), 2),
        "avg_sqft": round(mean(sqfts), 2),
        "avg_rent_per_sqft": round(mean(rent_per_sqfts), 2),
        "min_rent": min(rents),
        "max_rent": max(rents)
    }


def summarize_building(all_units):
    if not all_units:
        return {
            "total_available_units": 0,
            "avg_rent": "",
            "avg_rent_per_sqft": "",
            "lowest_rent": "",
            "highest_rent": ""
        }

    rents = [row["rent"] for row in all_units]
    rent_per_sqfts = [row["rent_per_sqft"] for row in all_units]

    return {
        "total_available_units": len(all_units),
        "avg_rent": round(mean(rents), 2),
        "avg_rent_per_sqft": round(mean(rent_per_sqfts), 2),
        "lowest_rent": min(rents),
        "highest_rent": max(rents)
    }


def main():
    floorplans = discover_floorplans()

    all_units = []
    daily_summary = []

    for floorplan in floorplans:
        rows = scrape_available_units(floorplan)
        all_units.extend(rows)
        daily_summary.append(summarize_floorplan(floorplan, rows))

        print(f"{floorplan['floorplan']} ({floorplan['floorplan_id']}): {len(rows)} units")

    payload = {
        "floorplans": floorplans,
        "units": all_units,
        "daily_summary": daily_summary,
        "building_summary": summarize_building(all_units)
    }

    response = requests.post(GOOGLE_SCRIPT_URL, json=payload, timeout=30)
    response.raise_for_status()
    print(response.text)


if __name__ == "__main__":
    main()
