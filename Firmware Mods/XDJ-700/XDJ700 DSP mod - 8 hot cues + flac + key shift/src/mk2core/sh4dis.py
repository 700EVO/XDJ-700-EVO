"""sh4dis.py <700|mk2> <addr> [count] : SH-4 disassembly (capstone) of the app, literal loads annotated with their value.
Also importable: lines(fw, addr, count)."""
import os, sys, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fw import FW, B

try:
    import capstone
    _md = capstone.Cs(capstone.CS_ARCH_SH, capstone.CS_MODE_SH4 | capstone.CS_MODE_SHFPU)
except Exception:
    _md = None


def lines(fw, a, n):
    out = []
    for _ in range(n):
        op = fw.u16(a)
        ins = list(_md.disasm(fw.d[a - B:a - B + 2], a)) if _md else []
        txt = f"{ins[0].mnemonic} {ins[0].op_str}" if ins else f".word 0x{op:04x}"
        note = ''
        if op >> 12 == 0xd:
            t = (a & ~3) + 4 + (op & 0xff) * 4
            note = f"   ; [{t:#x}] = {fw.u32(t):#x}"
        elif op >> 12 == 0x9:
            t = a + 4 + (op & 0xff) * 2
            note = f"   ; [{t:#x}] = {struct.unpack_from('<h', fw.d, t - B)[0]:#x}"
        elif op >> 8 == 0xc7:
            t = (a & ~3) + 4 + (op & 0xff) * 4
            note = f"   ; -> {t:#x}"
        out.append(f"{a:08x}  {op:04x}  {txt}{note}")
        a += 2
    return out


if __name__ == '__main__':
    fw = FW(sys.argv[1])
    a = int(sys.argv[2], 16)
    n = int(sys.argv[3]) if len(sys.argv) > 3 else (fw.fn[a]['n'] // 2 if a in fw.fn else 16)
    print('\n'.join(lines(fw, a, n)))
