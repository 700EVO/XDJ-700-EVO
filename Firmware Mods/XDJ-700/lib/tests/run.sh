#!/bin/zsh
# lib/tests/run.sh [--fast] : the xdjtools tests. --fast = the per-build self-test Combined make.sh runs (< 15 s):
# the drift guard, the assembler grid on 3 copies, the interpreter on the SR / cache-op opcodes + every 17th, img_lz,
# the packers on a small app. Without --fast (each lib change): every opcode, every copy, the mutations, the shim tree,
# the Combined dspcpu app packed again.
set -e
set -o pipefail
HERE=${0:A:h}
PY=${PY:-python3}
[ -x "$PY" ] || PY=python3
F=()
[ "$1" = --fast ] && F=(--fast)
"$PY" -I "$HERE/check_no_copies.py"
for t in test_sh4asm test_sh4asm_expr test_sh4emu test_img_lz test_tools; do
  "$PY" -I "$HERE/$t.py" $F | grep -E '^  FAIL|^RESULT'
done
[ "$1" = --fast ] || "$PY" -I "$HERE/test_shims.py" | grep -E '^  FAIL|^RESULT'
echo "lib self-test${F:+ (fast)}: OK"
