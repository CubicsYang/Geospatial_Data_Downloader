"""Download and merge Google satellite tiles. Needs: pip install "geodl[imagery]" """
import geodl

print(geodl.download('google-tiles', (14.35, 50, 14.6, 50.1), zoom=12))
