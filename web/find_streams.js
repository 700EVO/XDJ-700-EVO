// find_streams.js - the img_lz streams of a final app for make_payload.py (fast: JavaScriptCore JIT):
//   jsc web/wb_core.js web/find_streams.js -- <final app> <stock 700 app>  -> one "offset length" line per stream that
// decodes and re-encodes (WB.imgLzEncode) to exactly its bytes. Candidates: targets of 4-aligned pointer words into F
// that are not unchanged stock bytes.
var F = new Uint8Array(read(arguments[0], 'binary')), A = new Uint8Array(read(arguments[1], 'binary')), B = 0x08000000;
var cand = new Set();
for (var o = 0; o + 3 < F.length; o += 4) {
  var v = (F[o] | (F[o + 1] << 8) | (F[o + 2] << 16) | (F[o + 3] << 24)) >>> 0;
  if (v >= B && v < B + F.length && !(v & 1)) {
    var t = v - B, same = t + 64 <= A.length;
    if (same) for (var k = 0; k < 64; k++) if (F[t + k] !== A[t + k]) { same = false; break; }
    if (!same) cand.add(t);
  }
}
function w16(i) { return F[2 * i] | (F[2 * i + 1] << 8); }
function decode(t) {     // walk + decode at once, bailing out at the first word a stream cannot have
  var i = t >> 1, lim = Math.min(F.length, t + (1 << 21)) >> 1, out = [], p = 0;
  for (;;) {
    if (i >= lim) return null;
    var w = w16(i++);
    if (w === 0) break;
    if (w < 0x8000) { if (i + w > lim) return null; for (var q = 0; q < w; q++) out[p++] = w16(i++); }
    else { var m = w & 0x7fff, d = w16(i++); if (d < 1 || d > p || m < 1) return null; for (q = 0; q < m; q++) { out[p] = out[p - d]; p++; } }
    if (p > 4000000) return null;
  }
  return { px: out, L: 2 * i - t };
}
print('# candidates ' + cand.size);
var ts = Array.from(cand).sort(function (a, b) { return a - b; }), end = -1, n = 0;
for (var j = 0; j < ts.length; j++) {
  var t = ts[j]; if (t < end) continue;
  var r = decode(t); if (!r || r.px.length < 16 || r.L < 16) continue;
  var px = r.px, L = r.L;
  var enc = WB.imgLzEncode(px); if (enc.length !== L) continue;
  var ok = true; for (k = 0; k < L; k++) if (enc[k] !== F[t + k]) { ok = false; break; }
  if (!ok) continue;
  print(t + ' ' + L); end = t + L; n++;
}
