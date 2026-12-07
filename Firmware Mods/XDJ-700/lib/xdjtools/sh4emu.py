"""Tiny SH-4 interpreter for verifying the mod's patch routines (xdjtools: the one copy for all projects).

Covers the instruction subset emitted by sh4asm.py (plus a few extras).
Memory: the decompressed app image mapped at 0x08000000 (P0/P1/P2 mirrors),
plus a sparse dict for any other address. Calls/jumps into addresses listed in
`stubs` are intercepted and handled by Python callbacks.

The project copies this module replaced behaved in five ways. Each project's behaviour is kept EXACTLY, as a profile
class (profile(name); each project's src/sh4emu.py shim takes its own):

  profile    RESET_STEPS RESET_TRACE CACHE_OPS SR_MODEL  users
  tweaks          1           1        'nop'     None    Tweaks (+ Combined check_combined / check_settings, cpudec
                                                         verify_cpudec)
  routeb          1           1        'log'     'sr'    8 hot cues, DSP mod mk2core (routeb.py at BUILD time, verify_*),
                                                         brick_guard, failsafe / verify_failsafe
  beatjump        1           0        'log'     None    Beat Jump
  colour          0           0        None      'srx'   Colored Waveforms
  ui              0           0        'log'     None    Filter, Key Shift, Shortcut Screen

  RESET_STEPS / RESET_TRACE  call() starts steps / trace at 0 / [] (0: they keep counting across calls)
  CACHE_OPS  None: ocbi / ocbp / ocbwb / synco are not implemented ("unimplemented opcode" EmuError); 'nop': executed,
             nothing logged, no `cacheops` attribute; 'log': executed and appended to self.cacheops (created in
             __init__ only in this state)
  SR_MODEL   None: no stc sr / ldc sr; 'sr': stc reads getattr(self, 'sr', 0x50000000), ldc writes self.sr (a delay
             slot allowed); 'srx': stc reads getattr(self, 'srx', 0x40000000), ldc writes self.srx and self.imask and
             raises "ldc sr in a delay slot"
  sr / srx / imask / mach / gbr / Q / M stay lazy (no attribute before its first write), as in every project copy before: the
  verifiers' getattr(c, 'sr', SR0) probes depend on it. call(pr=) works in every profile (a keyword with the old default).
A flag that is off falls through to the same final "unimplemented opcode" EmuError as a copy without that feature. The
flags are read only inside their rare branches and once per call(): step() and the hot path are unchanged. One
behaviour for all profiles is open work (xdjtools/README.md). The former copies: lib/tests/oracle/.
"""

MASK = 0xffffffff
RET_SENTINEL = 0x0ffffff0


def s32(v):
    v &= MASK
    return v - (1 << 32) if v & 0x80000000 else v


class EmuError(Exception):
    pass


class CPU:
    RESET_STEPS = 0           # the profile flags (module docstring); all off here, set by the profile classes below
    RESET_TRACE = 0
    CACHE_OPS = None
    SR_MODEL = None

    def __init__(self, image, base=0x08000000):
        self.img = image          # bytearray, mutable
        self.base = base
        self.ram = {}             # byte-addressed sparse memory (phys addr -> byte)
        self.r = [0] * 16
        self.pc = 0
        self.pr = 0
        self.T = 0
        self.macl = 0
        self.fpscr = 0x00040001
        self.stubs = {}
        self.trace = []
        self.steps = 0
        self.writes = []          # (addr, size, value) log
        if self.CACHE_OPS == 'log':
            self.cacheops = []    # (ocbi / ocbp / ocbwb / synco, phys addr, len(writes) then) log; no cache modelled

    # ------------------------------------------------------------ memory
    def phys(self, a):
        return a & 0x1fffffff

    def rb(self, a):
        p = self.phys(a)
        o = p - self.base
        if 0 <= o < len(self.img):
            return self.img[o]
        return self.ram.get(p, 0)

    def wb(self, a, v):
        p = self.phys(a)
        o = p - self.base
        if 0 <= o < len(self.img):
            self.img[o] = v & 0xff
        else:
            self.ram[p] = v & 0xff

    def read(self, a, n):
        if a % n:
            raise EmuError(f"unaligned read{n*8} at {a:#x} pc={self.pc:#x}")
        return int.from_bytes(bytes(self.rb(a + i) for i in range(n)), 'little')

    def write(self, a, n, v):
        if a % n:
            raise EmuError(f"unaligned write{n*8} at {a:#x} pc={self.pc:#x}")
        self.writes.append((self.phys(a), n, v & ((1 << (8 * n)) - 1)))
        for i in range(n):
            self.wb(a + i, (v >> (8 * i)) & 0xff)

    def poke32(self, a, v):
        for i in range(4):
            self.wb(a + i, (v >> (8 * i)) & 0xff)

    def peek32(self, a):
        return int.from_bytes(bytes(self.rb(a + i) for i in range(4)), 'little')

    # ------------------------------------------------------------ execution
    def call(self, entry, args=(), max_steps=20000, pr=None):
        for i, v in enumerate(args):
            self.r[4 + i] = v & MASK
        if self.r[15] == 0:
            self.r[15] = 0x0fff0000
        done = RET_SENTINEL if pr is None else pr          # pr= lets a test pretend to be a particular call site
        self.pr = done
        self.pc = entry
        if self.RESET_STEPS:
            self.steps = 0            # max_steps is per call
        if self.RESET_TRACE:
            self.trace = []
        sp0 = self.r[15]
        while self.pc != done:
            self.step()
            if self.steps > max_steps:
                raise EmuError("step limit exceeded")
        if self.r[15] != sp0:
            raise EmuError(f"stack imbalance: {self.r[15]:#x} != {sp0:#x}")
        return self.r[0]

    def fetch(self, a):
        return self.read(a, 2)

    def step(self):
        pc = self.pc
        if self.phys(pc) in self.stubs:
            raise EmuError(f"fell into stub {pc:#x}")
        op = self.fetch(pc)
        self.steps += 1
        self.trace.append(pc)
        nxt, delayed = self.exec(op, pc)
        if delayed is not None:
            # execute delay slot
            dop = self.fetch(pc + 2)
            # the SH-4 raises a slot illegal instruction (EXPEVT 0x1a0) for a PC-relative load in a
            # delay slot (mov.w / mov.l @(disp,PC), mova) as for a branch there; the emulator (qemu) does the same
            if dop >> 12 in (0x9, 0xD) or dop >> 8 == 0xC7:
                raise EmuError(f"PC-relative load in a delay slot at {pc+2:#x} (SH-4 slot illegal instruction)")
            self.steps += 1
            self.trace.append(pc + 2)
            dn, dd = self.exec(dop, pc + 2, in_delay=True)
            if dd is not None:
                raise EmuError(f"branch in delay slot at {pc+2:#x}")
            target, kind = delayed
            if self.phys(target) in self.stubs and kind in ('jsr', 'jmp', 'bsr'):
                ret = (pc + 4) if kind in ('jsr', 'bsr') else self.pr
                self.stubs[self.phys(target)](self)
                self.pc = ret
                if kind in ('jsr', 'bsr'):
                    pass
                return
            if kind in ('jsr', 'bsr'):
                self.pr = pc + 4
            self.pc = target
            return
        self.pc = nxt

    def exec(self, op, pc, in_delay=False):
        r = self.r
        n = (op >> 8) & 15
        m = (op >> 4) & 15
        hi = op >> 12
        lo4 = op & 15
        imm = op & 0xff
        simm = imm - 256 if imm & 0x80 else imm
        nxt = pc + 2

        def setr(i, v):
            r[i] = v & MASK

        if op == 0x0009:
            return nxt, None
        if hi == 0x0 and (op & 0xff) in (0x93, 0xA3, 0xB3) and self.CACHE_OPS:  # ocbi / ocbp / ocbwb @Rn (no cache modelled)
            if self.CACHE_OPS == 'log':
                self.cacheops.append(({0x93: 'ocbi', 0xA3: 'ocbp', 0xB3: 'ocbwb'}[op & 0xff], self.phys(r[n]),
                                      len(self.writes)))
            return nxt, None
        if op == 0x00AB and self.CACHE_OPS:  # synco
            if self.CACHE_OPS == 'log':
                self.cacheops.append(('synco', 0, len(self.writes)))
            return nxt, None
        if op == 0x000B:  # rts
            return nxt, (self.pr, 'rts')
        if op == 0x0008:  # clrt
            self.T = 0; return nxt, None
        if op == 0x0018:  # sett
            self.T = 1; return nxt, None
        if op == 0x0019:  # div0u
            self.M = self.Q = 0; self.T = 0; return nxt, None
        if hi == 0x0 and (op & 0xff) == 0x23:  # braf Rn
            return nxt, ((pc + 4 + r[n]) & MASK, 'bra')
        if hi == 0x0 and (op & 0xff) == 0x03:  # bsrf Rn
            return nxt, ((pc + 4 + r[n]) & MASK, 'bsr')
        if hi == 0x0 and (op & 0xff) == 0x0A:  # sts mach,Rn
            setr(n, getattr(self, 'mach', 0)); return nxt, None
        if hi == 0x0 and (op & 0xff) == 0x12:  # stc gbr,Rn
            setr(n, getattr(self, 'gbr', 0)); return nxt, None
        if hi == 0x0 and (op & 0xff) == 0x02 and self.SR_MODEL:  # stc sr,Rn (T kept in self.T, the rest in sr / srx)
            if self.SR_MODEL == 'srx':
                setr(n, (getattr(self, 'srx', 0x40000000) & ~1) | self.T); return nxt, None
            setr(n, (getattr(self, 'sr', 0x50000000) & ~1) | self.T); return nxt, None
        if hi == 0x4 and (op & 0xff) == 0x0E and self.SR_MODEL:  # ldc Rm,sr
            if self.SR_MODEL == 'srx':      # (T from bit 0; IMASK = bits 4..7, self.imask for tests)
                if in_delay:
                    raise EmuError(f"ldc sr in a delay slot at {pc:#x}")
                self.srx = r[n] & ~1; self.T = r[n] & 1; self.imask = (r[n] >> 4) & 15; return nxt, None
            self.sr = r[n] & ~1; self.T = r[n] & 1; return nxt, None
        if hi == 0x4 and (op & 0xff) in (0x0A, 0x1A, 0x2A, 0x1E):  # lds Rm,mach/macl/pr ; ldc Rm,gbr
            k = op & 0xff
            if k == 0x0A: self.mach = r[n]
            elif k == 0x1A: self.macl = r[n]
            elif k == 0x2A: self.pr = r[n]
            else: self.gbr = r[n]
            return nxt, None
        if hi == 0x6 and lo4 in (7, 8, 9, 0xB, 0xA):
            if lo4 == 7: setr(n, ~r[m]); return nxt, None
            if lo4 == 8: v = r[m]; setr(n, (v & 0xffff0000) | ((v & 0xff) << 8) | ((v >> 8) & 0xff)); return nxt, None
            if lo4 == 9: v = r[m]; setr(n, ((v & 0xffff) << 16) | (v >> 16)); return nxt, None
            if lo4 == 0xB: setr(n, -r[m]); return nxt, None
            if lo4 == 0xA:
                t = (-r[m] - self.T) & ((1 << 33) - 1); setr(n, t); self.T = int((0 - r[m] - self.T) < 0); return nxt, None
        if hi == 0x2 and lo4 == 7:  # div0s Rm,Rn
            self.Q = r[n] >> 31; self.M = r[m] >> 31; self.T = int(self.Q != self.M); return nxt, None
        if hi == 0x2 and lo4 in (0xC, 0xD, 0xE, 0xF):
            a, b = r[n], r[m]
            if lo4 == 0xC:
                x = a ^ b
                self.T = int(any(((x >> s) & 0xff) == 0 for s in (0, 8, 16, 24))); return nxt, None
            if lo4 == 0xD: setr(n, ((b & 0xffff) << 16) | (a >> 16)); return nxt, None
            if lo4 == 0xE: self.macl = ((a & 0xffff) * (b & 0xffff)) & MASK; return nxt, None
            if lo4 == 0xF:
                sa = (a & 0xffff) - 0x10000 if a & 0x8000 else a & 0xffff
                sb = (b & 0xffff) - 0x10000 if b & 0x8000 else b & 0xffff
                self.macl = (sa * sb) & MASK; return nxt, None
        if hi == 0x3 and lo4 in (5, 0xD, 0xE, 0xA, 4):
            a, b = r[n], r[m]
            if lo4 == 5:
                p = a * b; self.macl = p & MASK; self.mach = (p >> 32) & MASK; return nxt, None
            if lo4 == 0xD:
                p = s32(a) * s32(b); self.macl = p & MASK; self.mach = (p >> 32) & MASK; return nxt, None
            if lo4 == 0xE:
                t = a + b + self.T; setr(n, t); self.T = int(t > MASK); return nxt, None
            if lo4 == 0xA:
                t = a - b - self.T; setr(n, t); self.T = int(t < 0); return nxt, None
            if lo4 == 4:  # div1, as the SH-4 manual's reference C code
                old_q, M = self.Q, self.M
                q = a >> 31
                rn = ((a << 1) | self.T) & MASK
                if old_q == M:
                    t = (rn - b) & MASK; c = int(t > rn)
                else:
                    t = (rn + b) & MASK; c = int(t < rn)
                if old_q == 0 and M == 0 or old_q == 1 and M == 0:
                    self.Q = c if q == 0 else int(c == 0)
                else:
                    self.Q = int(c == 0) if q == 0 else c
                setr(n, t); self.T = int(self.Q == self.M); return nxt, None
        if hi == 0x4 and lo4 in (0xC, 0xD):  # shad / shld
            sh = r[m]
            if lo4 == 0xC:
                if s32(sh) >= 0: setr(n, r[n] << (sh & 31))
                elif (sh & 31) == 0: setr(n, 0xffffffff if r[n] & 0x80000000 else 0)
                else: setr(n, s32(r[n]) >> ((~sh & 31) + 1))
            else:
                if s32(sh) >= 0: setr(n, r[n] << (sh & 31))
                elif (sh & 31) == 0: setr(n, 0)
                else: setr(n, r[n] >> ((~sh & 31) + 1))
            return nxt, None
        if hi == 0x4 and (op & 0xff) in (0x20, 0x21, 0x04, 0x05, 0x24, 0x25):
            k = op & 0xff; v = r[n]
            if k == 0x20: self.T = v >> 31; setr(n, v << 1)
            elif k == 0x21: self.T = v & 1; setr(n, s32(v) >> 1)
            elif k == 0x04: self.T = v >> 31; setr(n, (v << 1) | (v >> 31))
            elif k == 0x05: self.T = v & 1; setr(n, (v >> 1) | ((v & 1) << 31))
            elif k == 0x24: t = v >> 31; setr(n, (v << 1) | self.T); self.T = t
            elif k == 0x25: t = v & 1; setr(n, (v >> 1) | (self.T << 31)); self.T = t
            return nxt, None
        if hi == 0xE:  # mov #imm,Rn
            setr(n, simm)
            return nxt, None
        if hi == 0x7:  # add #imm,Rn
            setr(n, r[n] + simm)
            return nxt, None
        if hi == 0xD:  # mov.l @(disp,pc),Rn
            setr(n, self.read((pc & ~3) + 4 + imm * 4, 4))
            return nxt, None
        if hi == 0x9:  # mov.w @(disp,pc),Rn
            v = self.read(pc + 4 + imm * 2, 2)
            setr(n, v - 0x10000 if v & 0x8000 else v)
            return nxt, None
        if op >> 8 == 0xC7:  # mova
            setr(0, (pc & ~3) + 4 + imm * 4)
            return nxt, None
        if hi == 0x6:
            if lo4 in (0, 1, 2):
                sz = 1 << lo4
                v = self.read(r[m], sz)
                if sz == 1 and v & 0x80: v -= 0x100
                if sz == 2 and v & 0x8000: v -= 0x10000
                setr(n, v)
                return nxt, None
            if lo4 == 3:
                setr(n, r[m]); return nxt, None
            if lo4 in (4, 5, 6):
                sz = 1 << (lo4 - 4)
                v = self.read(r[m], sz)
                if sz == 1 and v & 0x80: v -= 0x100
                if sz == 2 and v & 0x8000: v -= 0x10000
                if n != m:
                    setr(m, r[m] + sz)
                setr(n, v)
                return nxt, None
            if lo4 == 0xC: setr(n, r[m] & 0xff); return nxt, None
            if lo4 == 0xD: setr(n, r[m] & 0xffff); return nxt, None
            if lo4 == 0xE:
                v = r[m] & 0xff; setr(n, v - 0x100 if v & 0x80 else v); return nxt, None
            if lo4 == 0xF:
                v = r[m] & 0xffff; setr(n, v - 0x10000 if v & 0x8000 else v); return nxt, None
        if hi == 0x2:
            if lo4 in (0, 1, 2):
                sz = 1 << lo4
                self.write(r[n], sz, r[m]); return nxt, None
            if lo4 in (4, 5, 6):
                sz = 1 << (lo4 - 4)
                setr(n, r[n] - sz)
                self.write(r[n], sz, r[m]); return nxt, None
            if lo4 == 8: self.T = int((r[n] & r[m]) == 0); return nxt, None
            if lo4 == 9: setr(n, r[n] & r[m]); return nxt, None
            if lo4 == 0xA: setr(n, r[n] ^ r[m]); return nxt, None
            if lo4 == 0xB: setr(n, r[n] | r[m]); return nxt, None
        if hi == 0x5:
            setr(n, self.read(r[m] + lo4 * 4, 4)); return nxt, None
        if hi == 0x1:
            self.write(r[n] + lo4 * 4, 4, r[m]); return nxt, None
        if hi == 0x0:
            if lo4 in (0xC, 0xD, 0xE):
                sz = 1 << (lo4 - 0xC)
                v = self.read(r[0] + r[m], sz)
                if sz == 1 and v & 0x80: v -= 0x100
                if sz == 2 and v & 0x8000: v -= 0x10000
                setr(n, v); return nxt, None
            if lo4 in (4, 5, 6):
                sz = 1 << (lo4 - 4)
                self.write(r[0] + r[n], sz, r[m]); return nxt, None
            if lo4 == 7:
                self.macl = (s32(r[n]) * s32(r[m])) & MASK; return nxt, None
            low8 = op & 0xff
            if low8 == 0x1A: setr(n, self.macl); return nxt, None
            if low8 == 0x2A: setr(n, self.pr); return nxt, None
            if low8 == 0x6A: setr(n, self.fpscr); return nxt, None
            if low8 == 0x29: setr(n, self.T); return nxt, None
        if hi == 0x3:
            a, b = r[n], r[m]
            if lo4 == 0: self.T = int(a == b); return nxt, None
            if lo4 == 2: self.T = int(a >= b); return nxt, None
            if lo4 == 3: self.T = int(s32(a) >= s32(b)); return nxt, None
            if lo4 == 6: self.T = int(a > b); return nxt, None
            if lo4 == 7: self.T = int(s32(a) > s32(b)); return nxt, None
            if lo4 == 8: setr(n, a - b); return nxt, None
            if lo4 == 0xC: setr(n, a + b); return nxt, None
        if hi == 0x4:
            low8 = op & 0xff
            if low8 == 0x0B:  # jsr
                return nxt, (r[n], 'jsr')
            if low8 == 0x2B:  # jmp
                return nxt, (r[n], 'jmp')
            if low8 == 0x22:  # sts.l pr,@-Rn
                setr(n, r[n] - 4); self.write(r[n], 4, self.pr); return nxt, None
            if low8 == 0x26:  # lds.l @Rm+,pr
                self.pr = self.read(r[n], 4); setr(n, r[n] + 4); return nxt, None
            if low8 == 0x12:
                setr(n, r[n] - 4); self.write(r[n], 4, self.macl); return nxt, None
            if low8 == 0x16:
                self.macl = self.read(r[n], 4); setr(n, r[n] + 4); return nxt, None
            if low8 == 0x02:  # sts.l mach,@-Rn
                setr(n, r[n] - 4); self.write(r[n], 4, getattr(self, 'mach', 0)); return nxt, None
            if low8 == 0x06:  # lds.l @Rm+,mach
                self.mach = self.read(r[n], 4); setr(n, r[n] + 4); return nxt, None
            if low8 == 0x6A: self.fpscr = r[n]; return nxt, None
            if low8 == 0x11: self.T = int(s32(r[n]) >= 0); return nxt, None
            if low8 == 0x15: self.T = int(s32(r[n]) > 0); return nxt, None
            if low8 == 0x10: setr(n, r[n] - 1); self.T = int(r[n] == 0); return nxt, None
            if low8 == 0x00: self.T = r[n] >> 31; setr(n, r[n] << 1); return nxt, None
            if low8 == 0x01: self.T = r[n] & 1; setr(n, r[n] >> 1); return nxt, None
            if low8 == 0x08: setr(n, r[n] << 2); return nxt, None
            if low8 == 0x09: setr(n, r[n] >> 2); return nxt, None
            if low8 == 0x18: setr(n, r[n] << 8); return nxt, None
            if low8 == 0x19: setr(n, r[n] >> 8); return nxt, None
            if low8 == 0x28: setr(n, r[n] << 16); return nxt, None
            if low8 == 0x29: setr(n, r[n] >> 16); return nxt, None
        if hi == 0x8:
            sub = (op >> 8) & 15
            if sub == 0x8: self.T = int(s32(r[0]) == simm); return nxt, None
            if sub == 0x4:
                v = self.read(r[m] + lo4, 1); setr(0, v - 0x100 if v & 0x80 else v); return nxt, None
            if sub == 0x0:
                self.write(r[m] + lo4, 1, r[0]); return nxt, None
            if sub == 0x5:
                v = self.read(r[m] + lo4 * 2, 2); setr(0, v - 0x10000 if v & 0x8000 else v); return nxt, None
            if sub == 0x1:
                self.write(r[m] + lo4 * 2, 2, r[0]); return nxt, None
            if sub in (0x9, 0xB, 0xD, 0xF):
                if in_delay:
                    raise EmuError("conditional branch in delay slot")
                take = self.T == 1 if sub in (0x9, 0xD) else self.T == 0
                tgt = pc + 4 + simm * 2
                if sub in (0x9, 0xB):
                    return (tgt if take else nxt), None
                # delayed versions
                if take:
                    return nxt, (tgt, 'bra')
                return nxt, (nxt + 2, 'fall')
        if hi == 0xC:
            sub = (op >> 8) & 15
            if sub == 0x8: self.T = int((r[0] & imm) == 0); return nxt, None
            if sub == 0x9: setr(0, r[0] & imm); return nxt, None
            if sub == 0xA: setr(0, r[0] ^ imm); return nxt, None
            if sub == 0xB: setr(0, r[0] | imm); return nxt, None
        if hi == 0xA or hi == 0xB:
            d = op & 0xfff
            if d & 0x800: d -= 0x1000
            return nxt, (pc + 4 + d * 2, 'bra' if hi == 0xA else 'bsr')
        raise EmuError(f"unimplemented opcode {op:04x} at {pc:#x}")


# ---------------------------------------------------------------------------------------------- profiles
# Static classes (stable identity / qualname for the verifiers' CPU subclasses); profile(name) returns one.
class CPU_tweaks(CPU):
    RESET_STEPS = 1; RESET_TRACE = 1; CACHE_OPS = 'nop'; SR_MODEL = None


class CPU_routeb(CPU):
    RESET_STEPS = 1; RESET_TRACE = 1; CACHE_OPS = 'log'; SR_MODEL = 'sr'


class CPU_beatjump(CPU):
    RESET_STEPS = 1; RESET_TRACE = 0; CACHE_OPS = 'log'; SR_MODEL = None


class CPU_colour(CPU):
    RESET_STEPS = 0; RESET_TRACE = 0; CACHE_OPS = None; SR_MODEL = 'srx'


class CPU_ui(CPU):
    RESET_STEPS = 0; RESET_TRACE = 0; CACHE_OPS = 'log'; SR_MODEL = None


PROFILES = {'tweaks': CPU_tweaks, 'routeb': CPU_routeb, 'beatjump': CPU_beatjump, 'colour': CPU_colour, 'ui': CPU_ui}
for _c in PROFILES.values():
    _c.__name__ = 'CPU'       # the class name every project uses, in every message Python builds from it ("'CPU' object has no
                              # attribute 'Q'", as div1 before any div0 raises); __qualname__ keeps CPU_<profile>


def profile(name):
    """the CPU class of one profile (module docstring): 'tweaks', 'routeb', 'beatjump', 'colour' or 'ui'"""
    return PROFILES[name]
