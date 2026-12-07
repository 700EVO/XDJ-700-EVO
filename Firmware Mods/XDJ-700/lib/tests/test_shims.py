"""The shims and the drift guard, in a scratch tree (a temp folder: <tmp>/XDJ-700/lib -> this lib, a project with
the real shims copied in):
1. the guard passes the real XDJ-700 tree and the scratch tree;
2. a real copy dropped back into a project (sh4emu / sh4asm / img_lz), a sh4emu shim naming no known profile and a
   binary lzss_enc with other bytes each fail the guard;
3. a shim imports by name (python -I, its folder on sys.path) and by spec_from_file_location, one level deeper too (the
   upward lib search), re-exporting the lib's objects; outside any tree with a lib/ it raises a clear ImportError;
4. every project shim / forwarder under XDJ-700 imports (sh4emu: its profile class, the table's).
usage: python -I test_shims.py"""
import os, re, shutil, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tlib  # noqa: E402

R = tlib.Report('test_shims')
PY = sys.executable
GUARD = os.path.join(tlib.TESTS, 'check_no_copies.py')
TOOLS = ('sh4asm', 'sh4emu', 'img_lz', 'c6x', 'nav_art', 'pack_upd', 'verify_upd')
SKIP = ('build', 'history', 'evidence', '__pycache__')


def real_shims():
    out = {}
    for dp, dns, fns in os.walk(tlib.XDJ):
        dns[:] = [d for d in dns if d not in SKIP and not d.startswith(('previous', '.')) and d != 'lib']
        for fn in fns:
            if fn.endswith('.py') and fn[:-3] in TOOLS:
                p = os.path.join(dp, fn)
                if 'xdjtools shim' in open(p, errors='replace').read(300):
                    out[os.path.relpath(p, tlib.XDJ)] = p
    return out


def guard(root):
    r = subprocess.run([PY, '-I', GUARD, root], capture_output=True, text=True)
    return r.returncode, r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-200:]


shims = real_shims()
rc, last = guard(tlib.XDJ)
R.check(rc == 0, f"the guard passes the XDJ-700 tree ({last})")
emu_shim = next((p for r, p in sorted(shims.items()) if r.endswith('sh4emu.py')), None)
if emu_shim is None:
    print('  (no sh4emu shim in the tree yet: the scratch-tree cases are skipped)')
    R.done()
prof = re.search(r"_m\.profile\('(\w+)'\)", open(emu_shim).read()).group(1)
tmp = tempfile.mkdtemp(prefix='t4_2_shims_')
try:
    T = os.path.join(tmp, 'XDJ-700')
    os.makedirs(os.path.join(T, 'P', 'src', 'deeper'))
    os.symlink(tlib.LIB, os.path.join(T, 'lib'))
    for r, p in shims.items():                                        # one of each tool's shims
        tool = os.path.basename(r)
        if not os.path.exists(os.path.join(T, 'P', 'src', tool)):
            shutil.copy(p, os.path.join(T, 'P', 'src', tool))
    shutil.copy(emu_shim, os.path.join(T, 'P', 'src', 'sh4emu.py'))
    shutil.copy(emu_shim, os.path.join(T, 'P', 'src', 'deeper', 'sh4emu.py'))
    rc, last = guard(T)
    R.check(rc == 0, f"the guard passes a scratch tree with {len(os.listdir(os.path.join(T, 'P', 'src'))) - 1} shims ({last})")
    for name, src in (('sh4emu', 'sh4emu__ui.py'), ('sh4asm', 'sh4asm__tweaks.py'), ('img_lz', 'img_lz__small.py')):
        dst = os.path.join(T, 'P', 'src', 'deeper', name + '.py')
        keep = open(dst).read() if os.path.exists(dst) else None
        shutil.copy(os.path.join(tlib.ORACLE, src), dst)
        rc, last = guard(T)
        R.check(rc == 1, f"a real {name}.py dropped back into a project fails the guard ({last})")
        if keep is None:
            os.unlink(dst)
        else:
            open(dst, 'w').write(keep)
    dst = os.path.join(T, 'P', 'src', 'deeper', 'sh4emu.py')
    open(dst, 'w').write(open(emu_shim).read().replace("_m.profile('%s')" % prof, "_m.profile('nosuch')"))
    rc, last = guard(T)
    R.check(rc == 1, f"a sh4emu shim naming no profile of the table fails the guard ({last})")
    shutil.copy(emu_shim, dst)
    os.makedirs(os.path.join(T, 'P', 'tools'))
    open(os.path.join(T, 'P', 'tools', 'lzss_enc'), 'wb').write(b'not the encoder')
    rc, last = guard(T)
    R.check(rc == 1, f"an lzss_enc with other bytes than lib/bin's fails the guard ({last})")
    os.unlink(os.path.join(T, 'P', 'tools', 'lzss_enc'))
    code = ('import sys, importlib.util; sys.path.insert(0, sys.argv[1]); import sh4emu, xdjtools.sh4emu as L\n'
            's = importlib.util.spec_from_file_location("other_name", sys.argv[1] + "/sh4emu.py"); m = importlib.util.module_from_spec(s)\n'
            's.loader.exec_module(m)\n'
            'print(sh4emu.CPU.__qualname__, m.CPU is sh4emu.CPU, sh4emu.EmuError is L.EmuError, sh4emu.RET_SENTINEL == L.RET_SENTINEL,\n'
            '      sys.path.count(sys.argv[2]))')
    for d in ('src', os.path.join('src', 'deeper')):
        r = subprocess.run([PY, '-I', '-c', code, os.path.join(T, 'P', d), os.path.join(T, 'lib')], capture_output=True, text=True)
        R.check(r.stdout.split() == ['CPU_' + prof, 'True', 'True', 'True', '1'],
                f"a shim in P/{d} imports by name and by spec (profile {prof}, the lib's EmuError, lib on sys.path once) "
                f"{r.stdout.strip() or r.stderr[-150:]}")
    out = os.path.join(tmp, 'outside')
    os.makedirs(out)
    shutil.copy(emu_shim, os.path.join(out, 'sh4emu.py'))
    r = subprocess.run([PY, '-I', '-c', 'import sys; sys.path.insert(0, sys.argv[1]); import sh4emu', out], capture_output=True, text=True)
    R.check(r.returncode == 1 and 'ImportError: xdjtools shim' in r.stderr and 'no lib/xdjtools in any parent folder' in r.stderr,
            "a shim copied outside any tree with lib/ raises a clear ImportError")
finally:
    shutil.rmtree(tmp)

# 4. every project shim imports
bad = []
for r, p in sorted(shims.items()):
    tool = os.path.basename(p)[:-3]
    if tool in ('pack_upd', 'verify_upd'):
        txt = open(p).read()
        if "_runpy.run_path(_os.path.join(_d, 'lib', 'xdjtools', '%s.py'), run_name='__main__')" % tool not in txt:
            bad.append(r)
        continue
    c = ('import sys; sys.path.insert(0, sys.argv[1]); import %s as s, xdjtools.%s as L; '
         'print(all(getattr(s, k) is v for k, v in vars(L).items() if not k.startswith("__") and k != "CPU"), '
         'getattr(s, "CPU", None) is (L.profile(sys.argv[2]) if sys.argv[2] != "-" else getattr(L, "CPU", None)))' % (tool, tool))
    pm = re.search(r"_m\.profile\('(\w+)'\)", open(p).read())
    rr = subprocess.run([PY, '-I', '-c', c, os.path.dirname(p), pm.group(1) if pm else '-'], capture_output=True, text=True)
    if rr.stdout.split() != ['True', 'True']:
        bad.append((r, rr.stdout.strip() or rr.stderr[-120:]))
R.check(not bad, f"all {len(shims)} project shims / forwarders import and re-export the lib's objects {bad[:3]}")
R.done()
