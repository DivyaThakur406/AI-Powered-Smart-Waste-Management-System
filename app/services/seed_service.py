from app.models import db, WasteCategory, Zone, Bin


REFERENCE_CATEGORIES = [
    {
        "slug": "plastic",
        "display_name": "Plastic",
        "bin_color": "Blue Bin (Recyclable)",
        "examples": "PET water bottles, milk jugs, shampoo bottles, clean food tubs",
        "segregation_instructions": "Empty liquids, rinse food residue, and flatten bottles before placing in the Blue Bin.",
        "disposal_recommendations": "Send to municipal dry-waste recycling MRF. Keep caps attached if accepted locally.",
        "environmental_impact": "Recycling 1 ton of plastic saves ~5,774 kWh of energy and prevents microplastic pollution.",
        "provenance": "PUBLIC_SOURCE",
    },
    {
        "slug": "paper",
        "display_name": "Paper",
        "bin_color": "Blue Bin (Recyclable)",
        "examples": "Newspapers, office sheets, magazines, envelopes, paper bags",
        "segregation_instructions": "Keep dry and clean. Exclude grease-soaked paper or thermal receipts.",
        "disposal_recommendations": "Bundle dry paper for curbside recycling or paper recovery drop-off.",
        "environmental_impact": "Recycling 1 ton of paper saves ~17 mature trees and ~7,000 gallons of water.",
        "provenance": "PUBLIC_SOURCE",
    },
    {
        "slug": "cardboard",
        "display_name": "Cardboard",
        "bin_color": "Blue Bin (Recyclable)",
        "examples": "Corrugated shipping boxes, cereal cartons, clean pizza box lids",
        "segregation_instructions": "Remove packing tape/liners and flatten boxes to save bin volume.",
        "disposal_recommendations": "Place flattened cardboard in Blue Recyclable receptacles or schedule bulk pickup.",
        "environmental_impact": "Recycling cardboard cuts landfill methane and saves 24% energy vs virgin pulp.",
        "provenance": "PUBLIC_SOURCE",
    },
    {
        "slug": "glass",
        "display_name": "Glass",
        "bin_color": "Blue Bin (Recyclable)",
        "examples": "Beverage bottles, sauce jars, cosmetic glass containers",
        "segregation_instructions": "Rinse jars and separate metal lids. Do not mix broken window panes or ceramics.",
        "disposal_recommendations": "Deposit intact bottles/jars in designated glass-safe recycling receptacles.",
        "environmental_impact": "Glass is 100% endlessly recyclable without purity loss, reducing furnace energy by ~30%.",
        "provenance": "PUBLIC_SOURCE",
    },
    {
        "slug": "metal",
        "display_name": "Metal",
        "bin_color": "Blue Bin (Recyclable)",
        "examples": "Aluminum soda cans, steel tin cans, clean foil trays",
        "segregation_instructions": "Rinse food tins and crush aluminum cans if safe.",
        "disposal_recommendations": "Place clean cans in Blue Recyclable bins for magnetic and eddy-current recovery.",
        "environmental_impact": "Recycling aluminum uses 95% less energy than smelting primary bauxite ore.",
        "provenance": "PUBLIC_SOURCE",
    },
    {
        "slug": "organic",
        "display_name": "Organic Waste",
        "bin_color": "Green Bin (Organic)",
        "examples": "Fruit peels, vegetable scraps, coffee grounds, tea leaves, garden clippings",
        "segregation_instructions": "Keep strictly free of plastic bags, foil, and glass contaminants.",
        "disposal_recommendations": "Deposit in Green Composting bins or home composters for municipal bio-composting.",
        "environmental_impact": "Composting organics prevents anaerobic landfill methane and produces nutrient-rich soil.",
        "provenance": "PUBLIC_SOURCE",
    },
    {
        "slug": "general",
        "display_name": "General Waste",
        "bin_color": "Gray Bin (General)",
        "examples": "Multi-layer chip wrappers, styrofoam, sanitary wipes, broken ceramics",
        "segregation_instructions": "Bag securely to prevent litter and keep separate from recyclables.",
        "disposal_recommendations": "Use Gray General Waste bins when material cannot be composted or recycled.",
        "environmental_impact": "Minimizing general waste reduces landfill footprint and extends municipal site lifespan.",
        "provenance": "PUBLIC_SOURCE",
    },
    {
        "slug": "hazardous",
        "display_name": "Hazardous / E-Waste",
        "bin_color": "Red Bin (Hazardous)",
        "examples": "Lithium batteries, CFL bulbs, circuit boards, paint cans, aerosol sprays",
        "segregation_instructions": "Never crush batteries or mix with household trash; tape battery terminals.",
        "disposal_recommendations": "Drop at Red Hazardous/E-Waste kiosks or schedule a dedicated hazardous pickup.",
        "environmental_impact": "Proper containment prevents heavy-metal (lead, mercury, cadmium) groundwater leaching.",
        "provenance": "PUBLIC_SOURCE",
    },
]


def ensure_reference_data_seeded(seed_demo_infra: bool = False) -> None:
    """Idempotently populate public waste category guidance (and optional DEMO zones/bins when empty).
    Never creates fake users or overwrites existing records."""
    if WasteCategory.query.count() == 0:
        for cat in REFERENCE_CATEGORIES:
            db.session.add(WasteCategory(**cat))
        db.session.commit()

    if seed_demo_infra and Zone.query.count() == 0:
        demo_zone = Zone(
            name="Central Demo District",
            code="ZONE-DEMO-01",
            description="Clearly labelled DEMO municipal zone for initial system walkthrough.",
            city="Demo City",
            center_lat=12.9716,
            center_lng=77.5946,
            provenance="DEMO",
        )
        db.session.add(demo_zone)
        db.session.flush()

        if Bin.query.count() == 0:
            demo_bins = [
                Bin(
                    bin_code="BIN-DEMO-001",
                    zone_id=demo_zone.id,
                    name="Demo Central Plaza (Recyclable)",
                    waste_type="recyclable",
                    capacity_liters=240.0,
                    current_fill_level=38.0,
                    battery_level=96.0,
                    latitude=12.9718,
                    longitude=77.5948,
                    address="Demo Plaza North Entrance",
                    status="active",
                    provenance="DEMO",
                ),
                Bin(
                    bin_code="BIN-DEMO-002",
                    zone_id=demo_zone.id,
                    name="Demo Market Compost (Organic)",
                    waste_type="organic",
                    capacity_liters=240.0,
                    current_fill_level=74.0,
                    battery_level=88.0,
                    latitude=12.9725,
                    longitude=77.5955,
                    address="Demo Farmers Market Gate",
                    status="near_full",
                    provenance="DEMO",
                ),
            ]
            db.session.add_all(demo_bins)
        db.session.commit()
