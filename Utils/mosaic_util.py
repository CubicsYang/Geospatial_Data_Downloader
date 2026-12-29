import rasterio as rio
from rasterio.merge import merge

def mosaic_dems(input_files, output_path):
    """Mosaic DEMs into one single-band raster covering all inputs

    All inputs must share the same CRS. Where they overlap, the first file wins.

    Args:
        input_files (list): list of DEM files
        output_path (str): output path
    """
    try:
        # Read metadata of first file
        with rio.open(input_files[0]) as src0:
            meta = src0.meta.copy()
        data, transform = merge(input_files, indexes=[1])
        meta.update(driver='GTiff', count=1, height=data.shape[1], width=data.shape[2], transform=transform)
        with rio.open(output_path, 'w', **meta) as dst:
            dst.write(data)
        print(f"Mosaiced DEMs to {output_path}")
    except Exception as e:
        print(f"Failed to mosaic DEMs: {e}")
