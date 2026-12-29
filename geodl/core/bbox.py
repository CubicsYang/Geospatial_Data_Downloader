import math
from dataclasses import dataclass


def degree_cells(west, south, east, north):
    """List the (lon, lat) south-west corners of the 1-degree cells covering an extent

    A cell that only touches the east or north edge of the extent is not included.
    An extent with no width or height still yields the cell containing it.
    """
    if west > east or south > north:
        raise ValueError(f"west/south must not be greater than east/north: {west}, {south}, {east}, {north}")
    first_lon, first_lat = math.floor(west), math.floor(south)
    lons = range(first_lon, max(math.ceil(east), first_lon + 1))
    lats = range(first_lat, max(math.ceil(north), first_lat + 1))
    return [(lon, lat) for lon in lons for lat in lats]


@dataclass(frozen=True)
class BBox:
    """Bounding box in degrees (EPSG:4326). Boxes crossing the 180th meridian have to be split."""
    west: float
    south: float
    east: float
    north: float

    def __post_init__(self):
        if not (-180 <= self.west < self.east <= 180 and -90 <= self.south < self.north <= 90):
            raise ValueError(f"Invalid bounding box: west={self.west}, south={self.south}, "
                             f"east={self.east}, north={self.north}")

    @classmethod
    def of(cls, value):
        """Accept a BBox or any (west, south, east, north) sequence"""
        return value if isinstance(value, cls) else cls(*value)

    def cells(self):
        return degree_cells(self.west, self.south, self.east, self.north)
