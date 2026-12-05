"""HomeFrame across the antimeridian (drone/autonomy/geo.py)."""
from drone.autonomy.geo import HomeFrame


def test_a_point_across_the_antimeridian_is_nearby_not_a_world_away():
    home = HomeFrame(0.0, 179.9)
    x, y, _ = home.to_local(0.0, -179.9)
    assert abs(x - 22264) < 1          # 0.2 degrees east, not 359.8 west
    assert abs(y) < 1e-9
    x, _, _ = HomeFrame(0.0, -179.9).to_local(0.0, 179.9)
    assert abs(x + 22264) < 1


def test_to_latlon_wraps_back_into_range():
    _, lon, _ = HomeFrame(0.0, 179.9).to_latlon(30_000, 0.0)
    assert -180 <= lon < 180
    assert abs(lon - (-179.83)) < 0.01
