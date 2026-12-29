"""Download street view panoramas near points. Needs: pip install "geodl[svi]" """
from geodl.sources import google_svi

# (lon, lat) pairs. To read them from a CSV file with the columns lon and lat:
# points = list(pandas.read_csv('points.csv')[['lon', 'lat']].itertuples(index=False, name=None))
points = [(114.1513312, 22.2823813)]
print(google_svi.download(points, output_dir='output/panoramas', zoom=2))
