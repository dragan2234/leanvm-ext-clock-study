#!/usr/bin/env python3
"""Check the EXT selectors present in the pinned leanDA ELF's executable segments."""
from pathlib import Path
import struct
import sys

elf = Path(sys.argv[1]).read_bytes()
assert elf[:6] == b"\x7fELF\x02\x01"
ph_offset = struct.unpack_from("<Q", elf, 32)[0]
ph_size, ph_count = struct.unpack_from("<HH", elf, 54)
extensions = []
for i in range(ph_count):
    kind, flags, start, addr, _, size, _, _ = struct.unpack_from(
        "<IIQQQQQQ", elf, ph_offset + i * ph_size
    )
    if kind != 1 or not flags & 1:
        continue
    assert size % 4 == 0 and start + size <= len(elf)
    for offset in range(0, size, 4):
        word, = struct.unpack_from("<I", elf, start + offset)
        if word & 0x7f == 0x2b:
            extensions.append((addr + offset, word, (word >> 12) & 7, word >> 25))
assert extensions == [(0x10000190, 0xd635ab, 3, 0)]
for pc, word, selector, funct7 in extensions:
    print(f"EXT at {pc:#x}, word {word:#010x}, selector {selector}, funct7 {funct7}")
