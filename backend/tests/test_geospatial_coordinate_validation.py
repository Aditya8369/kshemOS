import pytest

from app.services.geofence import haversine_distance


@pytest.mark.parametrize(
    "coordinates",
    [
        (91, 0, 0, 0),
        (-91, 0, 0, 0),
        (0, 181, 0, 0),
        (0, -181, 0, 0),
        (float("nan"), 0, 0, 0),
        (0, float("inf"), 0, 0),
    ],
)
def test_haversine_rejects_invalid_coordinates(coordinates):
    with pytest.raises(ValueError, match="Invalid geographical coordinates"):
        haversine_distance(*coordinates)


def test_haversine_same_location_returns_zero():
    assert haversine_distance(28.6139, 77.2090, 28.6139, 77.2090) == 0
