"""Read only PMX header/bone metadata (no model or texture export).

Format fields follow the upstream MMD Tools PMX reader's Header, Vertex,
Material, Bone and IKLink loaders. Bounds and count checks reject malformed
input before reading bulk arrays. Only the skeleton is returned.
"""
from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path


class PMXError(ValueError):
    pass


class Reader:
    def __init__(self, data: bytes):
        self.data = data
        self.pos = 0
        self.encoding = "utf-16-le"
        self.extra_uv = 0
        self.vertex_size = 0
        self.texture_size = 0
        self.material_size = 0
        self.bone_size = 0

    def take(self, size: int) -> bytes:
        if size < 0 or self.pos + size > len(self.data):
            raise PMXError(f"truncated PMX at {self.pos} (need {size} bytes)")
        result = self.data[self.pos : self.pos + size]
        self.pos += size
        return result

    def skip(self, size: int) -> None:
        self.take(size)

    def number(self, fmt: str):
        return struct.unpack("<" + fmt, self.take(struct.calcsize("<" + fmt)))[0]

    def count(self, limit: int = 2_000_000) -> int:
        result = self.number("i")
        if result < 0 or result > limit:
            raise PMXError(f"invalid count {result} at byte {self.pos - 4}")
        return result

    def text(self) -> str:
        size = self.count(16_000_000)
        return self.take(size).decode(self.encoding, errors="replace")

    def vec(self, size: int = 3) -> tuple[float, ...]:
        return struct.unpack("<" + "f" * size, self.take(4 * size))

    def index(self, size: int) -> int:
        return {1: self.number, 2: self.number, 4: self.number}[size](
            {1: "b", 2: "h", 4: "i"}[size]
        )

    def parse(self) -> dict:
        if self.take(4) != b"PMX ":
            raise PMXError("not a PMX file")
        version = self.number("f")
        if not 1.99 <= version <= 2.11:
            raise PMXError(f"unsupported PMX version {version}")
        header_size = self.number("B")
        if header_size < 8 or header_size > 64:
            raise PMXError(f"invalid header size {header_size}")
        options = self.take(header_size)
        encoding, self.extra_uv, self.vertex_size, self.texture_size, \
            self.material_size, self.bone_size, morph_size, rigid_size = options[:8]
        if encoding not in (0, 1) or self.extra_uv > 4 or any(
            size not in (1, 2, 4) for size in
            (self.vertex_size, self.texture_size, self.material_size,
             self.bone_size, morph_size, rigid_size)
        ):
            raise PMXError("unsupported PMX header options")
        self.encoding = "utf-16-le" if encoding == 0 else "utf-8"
        name = self.text()
        name_en = self.text()
        self.text()  # Model comment, not needed for rig analysis.
        self.text()

        vertex_count = self.count()
        for _ in range(vertex_count):
            self.skip(32 + 16 * self.extra_uv)  # xyz, normal, uv, extra UVs
            kind = self.number("B")
            if kind == 0:  # BDEF1
                self.skip(self.bone_size)
            elif kind == 1:  # BDEF2
                self.skip(2 * self.bone_size + 4)
            elif kind in (2, 4):  # BDEF4 / QDEF
                self.skip(4 * self.bone_size + 16)
            elif kind == 3:  # SDEF
                self.skip(2 * self.bone_size + 4 + 36)
            else:
                raise PMXError(f"unknown vertex weight type {kind}")
            self.skip(4)  # Edge size.
        self.skip(self.count() * self.vertex_size)  # Surface triangle indices.
        for _ in range(self.count()):
            self.text()  # Texture path.
        material_count = self.count(100_000)
        for _ in range(material_count):
            self.text()
            self.text()
            self.skip(16 + 12 + 4 + 12 + 1 + 16 + 4)
            self.skip(self.texture_size * 2 + 1)
            shared_toon = self.number("B")
            if shared_toon == 1:
                self.skip(1)
            elif shared_toon == 0:
                self.skip(self.texture_size)
            else:
                raise PMXError("invalid toon texture selector")
            self.text()
            self.skip(4)

        bones = []
        for bone_id in range(self.count(100_000)):
            bone = {
                "id": bone_id,
                "name": self.text(),
                "english_name": self.text(),
                "position": self.vec(),
                "parent": self.index(self.bone_size),
                "layer": self.number("i"),
            }
            flags = self.number("H")
            bone["flags"] = flags
            if flags & 0x0001:
                bone["tail_bone"] = self.index(self.bone_size)
            else:
                bone["tail_offset"] = self.vec()
            if flags & 0x0300:
                bone["inherit"] = [self.index(self.bone_size), self.number("f")]
            if flags & 0x0400:
                bone["fixed_axis"] = self.vec()
            if flags & 0x0800:
                bone["local_axes"] = [self.vec(), self.vec()]
            if flags & 0x2000:
                self.skip(4)
            if flags & 0x0020:
                ik = {
                    "effector": self.index(self.bone_size),
                    "iterations": self.count(1_000_000),
                    "angle_limit": self.number("f"),
                    "links": [],
                }
                for _ in range(self.count(100_000)):
                    link = {"bone": self.index(self.bone_size)}
                    has_limits = self.number("B")
                    if has_limits == 1:
                        link["min"] = self.vec()
                        link["max"] = self.vec()
                    elif has_limits != 0:
                        raise PMXError("invalid IK link flag")
                    ik["links"].append(link)
                bone["ik"] = ik
            bones.append(bone)
        for bone in bones:
            if bone["parent"] >= len(bones):
                raise PMXError(f"invalid parent for bone {bone['name']}")
        return {
            "version": round(version, 1),
            "model_name": name,
            "model_name_en": name_en,
            "vertex_count": vertex_count,
            "material_count": material_count,
            "bone_count": len(bones),
            "bones": bones,
        }


def read_pmx_skeleton(path: Path) -> dict:
    return Reader(Path(path).read_bytes()).parse()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("pmx", type=Path)
    cli.add_argument("--out", type=Path, help="Optional JSON metadata output, no mesh or textures")
    args = cli.parse_args()
    result = read_pmx_skeleton(args.pmx)
    print(f"{result['model_name']} | {result['bone_count']} bones | {result['vertex_count']} vertices")
    if args.out:
        args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
