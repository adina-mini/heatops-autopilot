"""Ready-made sample payloads so the notebooks run out of the box."""

MANHATTAN_POLYGON = {
    "type": "FeatureCollection",
    "features": [
        {
            "type": "Feature",
            "properties": {},
            "geometry": {
                "type": "Polygon",
                "coordinates": [
                    [
                        [-74.0170, 40.7050],
                        [-74.0030, 40.7050],
                        [-74.0030, 40.7180],
                        [-74.0170, 40.7180],
                        [-74.0170, 40.7050],
                    ]
                ],
            },
        }
    ],
}

SAN_JOSE_POLYGON = {
    "type": "FeatureCollection",
    "features": [
        {
            "type": "Feature",
            "properties": {},
            "geometry": {
                "type": "Polygon",
                "coordinates": [
                    [
                        [-121.9430, 37.2930],
                        [-121.8280, 37.2930],
                        [-121.8280, 37.3850],
                        [-121.9430, 37.3850],
                        [-121.9430, 37.2930],
                    ]
                ],
            },
        }
    ],
}

CHICAGO_POINT = {"latitude": 41.8781, "longitude": -87.6298}

FILTER_TYPES = {
    "single_hour": 1,
    "range_of_hours": 2,
    "single_day": 3,
    "range_of_days": 4,
}

HEAT_INTEL_ANALYSES = (
    "geographic",
    "environmental",
    "urban",
    "events",
    "anthropogenic",
)
