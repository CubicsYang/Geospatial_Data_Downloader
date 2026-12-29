import os
import zipfile

def unzip_file(zip_file, output_dir, create_dir=True):
    """Extract a zip archive

    Args:
        zip_file (str): path to the zip file
        output_dir (str): directory to extract into
        create_dir (bool): extract into a subfolder of output_dir named after the zip file

    Returns:
        str: the directory the files were extracted to
    """
    if create_dir:
        zip_name = os.path.splitext(os.path.basename(zip_file))[0]
        output_dir = os.path.join(output_dir, zip_name)
    os.makedirs(output_dir, exist_ok=True)
    with zipfile.ZipFile(zip_file) as archive:
        archive.extractall(output_dir)
    return output_dir
