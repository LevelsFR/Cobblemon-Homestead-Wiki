"""Render Minecraft station block models using a depth buffer. Python 3, no dependencies.

Usage: python tools/render_stations.py --assets PATH_TO_cobblemonhomestead --output docs/images
"""
import argparse
import json
import math
import struct
import zlib
from pathlib import Path


def paeth(a, b, c):
    p = a + b - c
    distances = (abs(p-a), abs(p-b), abs(p-c))
    return (a, b, c)[distances.index(min(distances))]


def read_png(path):
    data = path.read_bytes()
    pos, compressed = 8, bytearray()
    while pos < len(data):
        size = struct.unpack_from(">I", data, pos)[0]
        kind, chunk = data[pos+4:pos+8], data[pos+8:pos+8+size]
        if kind == b"IHDR":
            width, height, bits, color, _, _, interlace = struct.unpack(">IIBBBBB", chunk)
        if kind == b"IDAT":
            compressed.extend(chunk)
        pos += size + 12
    if bits != 8 or color not in (2, 6) or interlace:
        raise ValueError(f"Unsupported PNG format: {path}")
    channels = 4 if color == 6 else 3
    raw = zlib.decompress(compressed)
    stride = width * channels
    previous = bytearray(stride)
    pixels = []
    for y in range(height):
        offset = y * (stride+1)
        mode = raw[offset]
        row = bytearray(raw[offset+1:offset+1+stride])
        for x in range(stride):
            a = row[x-channels] if x >= channels else 0
            b = previous[x]
            c = previous[x-channels] if x >= channels else 0
            prediction = (0, a, b, (a+b)//2, paeth(a,b,c))[mode]
            row[x] = (row[x]+prediction) & 255
        pixels.extend(tuple(row[x:x+channels]) + (() if channels == 4 else (255,))
                      for x in range(0, stride, channels))
        previous = row
    return width, height, pixels


def write_png(path, width, height, pixels):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind+data) & 0xffffffff)
    raw = b"".join(b"\0" + bytes(v for pixel in pixels[y*width:(y+1)*width] for v in pixel)
                   for y in range(height))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


NORMALS = {"up": (0,1,0), "down": (0,-1,0), "south": (0,0,1),
           "north": (0,0,-1), "east": (1,0,0), "west": (-1,0,0)}


def rotate(point, rotation, normal=False):
    if not rotation:
        return point
    axis = "xyz".index(rotation["axis"])
    origin = (0,0,0) if normal else rotation["origin"]
    q = [point[i]-origin[i] for i in range(3)]
    j, k = (axis+1)%3, (axis+2)%3
    angle = math.radians(rotation["angle"])
    c, s = math.cos(angle), math.sin(angle)
    scale = 1/c if rotation.get("rescale") and not normal and abs(c)>0.001 else 1
    q[j], q[k] = (q[j]*c-q[k]*s)*scale, (q[j]*s+q[k]*c)*scale
    return tuple(q[i]+origin[i] for i in range(3))


def render(assets, model_path, output, size=384):
    model = json.loads(model_path.read_text(encoding="utf-8"))
    textures, triangles = {}, []
    for element in model["elements"]:
        x,y,z = element["from"]
        X,Y,Z = element["to"]
        corners = {
            "up": [(x,Y,z),(X,Y,z),(X,Y,Z),(x,Y,Z)],
            "down": [(x,y,Z),(X,y,Z),(X,y,z),(x,y,z)],
            "south": [(x,Y,Z),(X,Y,Z),(X,y,Z),(x,y,Z)],
            "north": [(X,Y,z),(x,Y,z),(x,y,z),(X,y,z)],
            "east": [(X,Y,Z),(X,Y,z),(X,y,z),(X,y,Z)],
            "west": [(x,Y,z),(x,Y,Z),(x,y,Z),(x,y,z)]}
        rotation = element.get("rotation")
        for side, face in element.get("faces", {}).items():
            normal = rotate(NORMALS[side], rotation, True)
            if sum(normal) <= 0.00001:
                continue
            texture = face.get("texture", "")
            for _ in range(10):
                if not texture.startswith("#"):
                    break
                texture = model["textures"].get(texture[1:], "")
            if not texture.startswith("cobblemonhomestead:"):
                continue
            if texture not in textures:
                textures[texture] = read_png(assets/"textures"/(texture.split(":",1)[1]+".png"))
            pts = [rotate(p, rotation) for p in corners[side]]
            projected = [((a-c)*0.8660254, (a+c)*0.5-b, a+b+c) for a,b,c in pts]
            u,v,U,V = face.get("uv", [0,0,16,16])
            uv = [(u,v),(U,v),(U,V),(u,V)]
            turns = (face.get("rotation", 0)//90)%4
            uv = uv[turns:] + uv[:turns]
            shade = max(0.55, min(1.0, 0.72 + normal[1]*0.28 + normal[2]*0.10))
            for ids in ((0,1,2),(0,2,3)):
                triangles.append(([projected[i] for i in ids], [uv[i] for i in ids], textures[texture], shade))
    all_points = [p for tri,_,_,_ in triangles for p in tri]
    left, right = min(p[0] for p in all_points), max(p[0] for p in all_points)
    top, bottom = min(p[1] for p in all_points), max(p[1] for p in all_points)
    scale = (size-24)/max(right-left, bottom-top)
    ox, oy = (size-(right-left)*scale)/2-left*scale, (size-(bottom-top)*scale)/2-top*scale
    depth = [-float("inf")] * (size*size)
    pixels = [(0,0,0,0)] * (size*size)
    for tri, uv, (tw, th, texels), shade in triangles:
        pts = [(a*scale+ox,b*scale+oy,c) for a,b,c in tri]
        (ax,ay,az),(bx,by,bz),(cx,cy,cz) = pts
        denominator = (by-cy)*(ax-cx)+(cx-bx)*(ay-cy)
        if abs(denominator)<1e-8:
            continue
        for py in range(max(0,math.floor(min(p[1] for p in pts))), min(size,math.ceil(max(p[1] for p in pts)))):
            for px in range(max(0,math.floor(min(p[0] for p in pts))), min(size,math.ceil(max(p[0] for p in pts)))):
                a = ((by-cy)*(px+0.5-cx)+(cx-bx)*(py+0.5-cy))/denominator
                b = ((cy-ay)*(px+0.5-cx)+(ax-cx)*(py+0.5-cy))/denominator
                c = 1-a-b
                if min(a,b,c)<-1e-7:
                    continue
                z = a*az+b*bz+c*cz
                index = py*size+px
                if z <= depth[index]+1e-6:
                    continue
                u = a*uv[0][0]+b*uv[1][0]+c*uv[2][0]
                v = a*uv[0][1]+b*uv[1][1]+c*uv[2][1]
                color = texels[min(th-1,max(0,int(v*th/16)))*tw+min(tw-1,max(0,int(u*tw/16)))]
                if color[3] < 128:
                    continue
                pixels[index] = tuple(min(255,round(value*shade)) for value in color[:3])+(255,)
                depth[index] = z
    write_png(output, size, size, pixels)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assets", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    for model in sorted((args.assets/"models/block").glob("*_station.json")):
        name = model.stem.removesuffix("_station")
        render(args.assets, model, args.output/(name+".png"))
        print(name)
