import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys

destination = Path(sys.argv[1])
assets = ('plastic_monobloc_chair_01','stationery_supplies')
curl = 'curl.exe' if sys.platform == 'win32' else 'curl'
options = ('-fsSL','--retry','4','--retry-all-errors','--connect-timeout','10','--max-time','160')

def asset_data(asset):
    url = 'https://api.polyhaven.com/files/' + asset
    info = json.loads(subprocess.check_output([curl,*options,url]))
    data = info['blend']['1k']['blend']
    return [(destination/asset/(asset+'_1k.blend'),data),
            *((destination/asset/name,value) for name,value in data['include'].items())]

textures = {'rough_linen': ('Diffuse','nor_gl','Rough','Displacement'),
            'natural_walnut_veneer': ('Diffuse','nor_gl','Rough')}
resolution = {'natural_walnut_veneer': '4k'}

def texture_data(asset):
    url = 'https://api.polyhaven.com/files/' + asset
    info = json.loads(subprocess.check_output([curl,*options,url]))
    return [(destination/asset/'textures'/info[m][resolution.get(asset,'2k')]['jpg']['url'].rsplit('/',1)[-1],
             info[m][resolution.get(asset,'2k')]['jpg']) for m in textures[asset]]

def download(item):
    path, info = item
    if path.exists() and hashlib.md5(path.read_bytes()).hexdigest() == info['md5']:
        return
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp = path.with_suffix(path.suffix+'.partial')
    subprocess.run([curl,*options,'-o',str(tmp),info['url']],check=True)
    if hashlib.md5(tmp.read_bytes()).hexdigest() != info['md5']:
        raise RuntimeError(f'File verification failed: {path}')
    tmp.replace(path)

with ThreadPoolExecutor(max_workers=8) as pool:
    paths = [item for manifest in pool.map(asset_data,assets) for item in manifest]
    paths += [item for manifest in pool.map(texture_data,textures) for item in manifest]
    list(pool.map(download,paths))
print(f'Verified {len(paths)} asset files.')


