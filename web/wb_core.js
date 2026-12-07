// wb_core.js - the XDJ-700 2.0 EVO Firmware offline builder's core (no DOM, no network). Inlined into the HTML by make_html.py and
// run as-is by test_jsc.js. Ports of: tools/extract.py (UPD -> MAIN app), tools/lzss.py (decode), lib/bin/lzss_enc.c
// (Okumura binary-tree LZSS, byte-exact), lib/xdjtools/img_lz.py encode, lib/xdjtools/pack_upd.py (main-only UPD) and
// web/apply_payload.py (the recipe). Nothing here or in the payload is Pioneer firmware: the user supplies it.
'use strict';
var WB = (function () {
  var EXPECT = {
    upd700: '73edec9802da51672257c2599efc04209dc92478fcbaa1a0425b3b122e33f99c',
    updMk2: '6fd2a5002b297b86fb8a5931d3debf1b607ff6abaf9d49cd737d3a530002dbcd',
    app700: '1875381b56d065a2b0a97a63b64ead5ce71397c521b7a62713c5bb4a0e055939',
    appMk2: '46aaaed98179157c523cd2797ecd3223862387a8baec21c9d4dffba87a1237df',
    app: 'd62e15c5ce55b9f2908ca6df28d36d2f7a88283fdd0e1273fb077dfb58b93d9d',
    upd: '6262bcf1d3729a88c6d1c9413d83a1fa2ea79fc9bb526e305ccd37aab75caa58'
  };

  // ---- SHA-256 (FIPS 180-4)
  var K256 = new Uint32Array([
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5, 0xd807aa98, 0x12835b01,
    0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc,
    0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da, 0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147,
    0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
    0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070, 0x19a4c116, 0x1e376c08,
    0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3, 0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208,
    0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2]);
  function sha256(data) {
    var h = new Uint32Array([0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19]);
    var w = new Uint32Array(64), n = data.length, full = n - (n % 64);
    var tail = new Uint8Array(((n % 64) + 9 > 64) ? 128 : 64);
    tail.set(data.subarray(full)); tail[n % 64] = 0x80;
    var bits = n * 8, tl = tail.length;
    tail[tl - 1] = bits & 0xff; tail[tl - 2] = (bits >>> 8) & 0xff; tail[tl - 3] = (bits >>> 16) & 0xff;
    tail[tl - 4] = (bits >>> 24) & 0xff; var hi = Math.floor(bits / 4294967296);
    tail[tl - 5] = hi & 0xff; tail[tl - 6] = (hi >>> 8) & 0xff; tail[tl - 7] = (hi >>> 16) & 0xff; tail[tl - 8] = (hi >>> 24) & 0xff;
    function block(b, o) {
      var i, a, bb, c, d, e, f, g, hh, t1, t2, x, y;
      for (i = 0; i < 16; i++) w[i] = (b[o + 4 * i] << 24) | (b[o + 4 * i + 1] << 16) | (b[o + 4 * i + 2] << 8) | b[o + 4 * i + 3];
      for (i = 16; i < 64; i++) {
        x = w[i - 15]; y = w[i - 2];
        w[i] = (((x >>> 7) | (x << 25)) ^ ((x >>> 18) | (x << 14)) ^ (x >>> 3)) + w[i - 16] +
               (((y >>> 17) | (y << 15)) ^ ((y >>> 19) | (y << 13)) ^ (y >>> 10)) + w[i - 7];
      }
      a = h[0]; bb = h[1]; c = h[2]; d = h[3]; e = h[4]; f = h[5]; g = h[6]; hh = h[7];
      for (i = 0; i < 64; i++) {
        t1 = (hh + (((e >>> 6) | (e << 26)) ^ ((e >>> 11) | (e << 21)) ^ ((e >>> 25) | (e << 7))) + ((e & f) ^ (~e & g)) + K256[i] + w[i]) | 0;
        t2 = ((((a >>> 2) | (a << 30)) ^ ((a >>> 13) | (a << 19)) ^ ((a >>> 22) | (a << 10))) + ((a & bb) ^ (a & c) ^ (bb & c))) | 0;
        hh = g; g = f; f = e; e = (d + t1) | 0; d = c; c = bb; bb = a; a = (t1 + t2) | 0;
      }
      h[0] += a; h[1] += bb; h[2] += c; h[3] += d; h[4] += e; h[5] += f; h[6] += g; h[7] += hh;
    }
    for (var o = 0; o < full; o += 64) block(data, o);
    for (o = 0; o < tail.length; o += 64) block(tail, o);
    var s = '';
    for (var i = 0; i < 8; i++) s += ('00000000' + h[i].toString(16)).slice(-8);
    return s;
  }

  // ---- UPD parsing
  function sections(upd) {
    var pos = 0, sizes = [];
    for (;;) {
      var nl = pos; while (!(upd[nl] === 13 && upd[nl + 1] === 10)) nl++;
      var tok = upd.subarray(pos, nl), dig = tok.length > 0;
      for (var i = 0; i < tok.length; i++) if (tok[i] < 48 || tok[i] > 57) dig = false;
      if (!dig) break;
      var v = 0; for (i = 0; i < tok.length; i++) v = v * 10 + tok[i] - 48;
      sizes.push(v); pos = nl + 2;
    }
    var secs = [];
    for (i = 0; i < sizes.length; i++) { secs.push(upd.subarray(pos, pos + sizes[i])); pos += sizes[i]; }
    return { secs: secs, end: pos };
  }
  function lines(buf, from, to) {      // [start, end) of each CRLF-terminated line
    var out = [], s = from;
    for (var i = from; i + 1 < to; i++) if (buf[i] === 13 && buf[i + 1] === 10) { out.push([s, i]); s = i + 2; i++; }
    if (s < to) out.push([s, to]);
    return out;
  }
  function hexv(c) { return c <= 57 ? c - 48 : (c | 32) - 87; }
  function srecFlash(sec, from, to) {   // S1/S2/S3 records -> flash image; checks every record checksum
    var ls = lines(sec, from, to), flash = new Uint8Array(0x800000), top = 0;
    for (var k = 0; k < ls.length; k++) {
      var s = ls[k][0], e = ls[k][1];
      if (e - s < 4 || sec[s] !== 83) continue;
      var t = sec[s + 1], al = t === 49 ? 2 : t === 50 ? 3 : t === 51 ? 4 : 0;
      if (!al) continue;
      var nb = (e - s - 2) >> 1, rec = new Uint8Array(nb), sum = 0;
      for (var i = 0; i < nb; i++) { rec[i] = (hexv(sec[s + 2 + 2 * i]) << 4) | hexv(sec[s + 3 + 2 * i]); }
      for (i = 0; i < nb - 1; i++) sum += rec[i];
      if (((sum + rec[nb - 1]) & 0xff) !== 0xff) throw new Error('S-record checksum');
      var addr = 0; for (i = 1; i <= al; i++) addr = addr * 256 + rec[i];
      if (addr + nb > flash.length) { var f2 = new Uint8Array(Math.max(flash.length * 2, addr + nb)); f2.set(flash); flash = f2; }
      flash.set(rec.subarray(1 + al, nb - 1), addr); top = Math.max(top, addr + nb - 2 - al);
    }
    return flash.subarray(0, top);
  }
  function lzssDecode(src, outLen) {
    var N = 4096, F = 18, TH = 2, ring = new Uint8Array(N).fill(0x20), r = N - F;
    var out = new Uint8Array(outLen || src.length * 4), p = 0, i = 0, flags = 0, n = src.length;
    function put(c) { if (p >= out.length) { var o2 = new Uint8Array(out.length * 2); o2.set(out); out = o2; } out[p++] = c; }
    while (i < n) {
      flags >>>= 1;
      if (!(flags & 0x100)) { flags = src[i++] | 0xff00; if (i >= n) break; }
      if (flags & 1) { var c = src[i++]; put(c); ring[r] = c; r = (r + 1) & (N - 1); }
      else {
        if (i + 1 >= n) break;
        var lo = src[i], hi = src[i + 1]; i += 2;
        var pos = lo | ((hi & 0xf0) << 4), ln = (hi & 0x0f) + TH + 1;
        for (var k = 0; k < ln; k++) { c = ring[(pos + k) & (N - 1)]; put(c); ring[r] = c; r = (r + 1) & (N - 1); }
      }
    }
    return out.subarray(0, p);
  }
  function u32le(b, o) { return (b[o] | (b[o + 1] << 8) | (b[o + 2] << 16) | (b[o + 3] << 24)) >>> 0; }
  function mainApp(upd) {
    var sec = sections(upd).secs[0];
    var name = String.fromCharCode.apply(null, sec.subarray(0, 32));
    if (name.indexOf('MAINVer') < 0) throw new Error('section 0 is not MAIN');
    var flash = srecFlash(sec, 32, sec.length);
    var clen = u32le(flash, 0x40000);
    return lzssDecode(flash.subarray(0x40004, 0x40004 + clen));
  }

  // ---- img_lz encode (lib/xdjtools/img_lz.py encode, base None)
  function imgLzEncode(px) {
    var n = px.length, out = [], lit = [], heads = new Map(), prev = new Int32Array(n).fill(-1), MAX = 0x7fff;
    function key(i) { return px[i] * 4294967296 + px[i + 1] * 65536 + px[i + 2]; }
    function flush() { while (lit.length) { var k = Math.min(lit.length, MAX); out.push(k); for (var q = 0; q < k; q++) out.push(lit[q]); lit = lit.slice(k); } }
    function insert(i) { if (i + 2 < n) { var kk = key(i), h = heads.get(kk); prev[i] = h === undefined ? -1 : h; heads.set(kk, i); } }
    var i = 0;
    while (i < n) {
      var bl = 0, bd = 0;
      if (i + 2 < n) {
        var j = heads.get(key(i)); if (j === undefined) j = -1;
        var tries = 0;
        while (j >= 0 && tries < 256 && i - j <= 0xffff) {
          var m = 0;
          while (i + m < n && m < MAX && px[j + m] === px[i + m]) m++;
          if (m > bl) { bl = m; bd = i - j; }
          j = prev[j]; tries++;
        }
      }
      if (bl >= 3) {
        flush(); out.push(0x8000 | bl, bd);
        for (var k2 = i; k2 < i + bl; k2++) insert(k2);
        i += bl;
      } else { lit.push(px[i]); insert(i); i++; }
    }
    flush(); out.push(0);
    var b = new Uint8Array(out.length * 2);
    for (i = 0; i < out.length; i++) { b[2 * i] = out[i] & 0xff; b[2 * i + 1] = out[i] >>> 8; }
    return b;
  }

  // ---- the recipe (web/apply_payload.py)
  function Grow(n) { this.b = new Uint8Array(n || 1024); this.n = 0; }
  Grow.prototype.room = function (k) { if (this.n + k > this.b.length) { var b2 = new Uint8Array(Math.max(this.b.length * 2, this.n + k)); b2.set(this.b.subarray(0, this.n)); this.b = b2; } };
  Grow.prototype.add = function (src) { this.room(src.length); this.b.set(src, this.n); this.n += src.length; };
  function applyPayload(P, A, M) {
    if (String.fromCharCode.apply(null, P.subarray(0, 6)) !== 'XDJWB1') throw new Error('not a builder payload');
    var at = 10, total = u32le(P, 6);
    function num() { var v = 0, mul = 1, b; do { b = P[at++]; v += (b & 0x7f) * mul; mul *= 128; } while (b & 0x80); return v; }
    function run(top) {
      var o = new Grow(top ? total : 4096);
      for (;;) {
        var op = P[at++], s, n, k;
        if (op === 0) return o.b.subarray(0, o.n);
        if (op === 1) { n = num(); o.add(A.subarray(o.n, o.n + n)); }
        else if (op === 2 || op === 3) { s = num(); n = num(); var R = op === 2 ? A : M; if (s + n > R.length) throw new Error('reference past the app'); o.add(R.subarray(s, s + n)); }
        else if (op === 4) { var bv = P[at++]; n = num(); o.room(n); o.b.fill(bv, o.n, o.n + n); o.n += n; }
        else if (op === 5) { n = num(); o.add(P.subarray(at, at + n)); at += n; }
        else if (op === 6) {
          var pxb = run(false), px = new Uint16Array(pxb.length >> 1);
          for (k = 0; k < px.length; k++) px[k] = pxb[2 * k] | (pxb[2 * k + 1] << 8);
          o.add(imgLzEncode(px));
        }
        else if (op === 7) { s = num(); n = num(); o.room(n); for (k = 0; k < n; k++) o.b[o.n + k] = o.b[s + k]; o.n += n; }
        else throw new Error('bad op ' + op);
      }
    }
    var app = run(true);
    if (at !== P.length || app.length !== total) throw new Error('payload length mismatch');
    return app;
  }

  // ---- Okumura LZSS encoder (lib/bin/lzss_enc.c, byte for byte)
  function lzssEncode(inp) {
    var N = 4096, F = 18, TH = 2, NIL = N;
    var text = new Uint8Array(N + F - 1), lson = new Int32Array(N + 1), rson = new Int32Array(N + 257), dad = new Int32Array(N + 1);
    var mpos = 0, mlen = 0, ip = 0, il = inp.length;
    var out = new Uint8Array(Math.ceil(il * 9 / 8) + 64), op = 0;
    for (var i = N + 1; i <= N + 256; i++) rson[i] = NIL;
    for (i = 0; i < N; i++) dad[i] = NIL;
    function insert(r) {
      var i, p, cmp = 1;
      p = N + 1 + text[r]; rson[r] = lson[r] = NIL; mlen = 0;
      for (;;) {
        if (cmp >= 0) { if (rson[p] !== NIL) p = rson[p]; else { rson[p] = r; dad[r] = p; return; } }
        else { if (lson[p] !== NIL) p = lson[p]; else { lson[p] = r; dad[r] = p; return; } }
        for (i = 1; i < F; i++) if ((cmp = text[r + i] - text[p + i]) !== 0) break;
        if (i > mlen) { mpos = p; if ((mlen = i) >= F) break; }
      }
      dad[r] = dad[p]; lson[r] = lson[p]; rson[r] = rson[p];
      dad[lson[p]] = r; dad[rson[p]] = r;
      if (rson[dad[p]] === p) rson[dad[p]] = r; else lson[dad[p]] = r;
      dad[p] = NIL;
    }
    function del(p) {
      var q; if (dad[p] === NIL) return;
      if (rson[p] === NIL) q = lson[p]; else if (lson[p] === NIL) q = rson[p];
      else {
        q = lson[p];
        if (rson[q] !== NIL) { do { q = rson[q]; } while (rson[q] !== NIL); rson[dad[q]] = lson[q]; dad[lson[q]] = dad[q]; lson[q] = lson[p]; dad[lson[p]] = q; }
        rson[q] = rson[p]; dad[rson[p]] = q;
      }
      dad[q] = dad[p]; if (rson[dad[p]] === p) rson[dad[p]] = q; else lson[dad[p]] = q; dad[p] = NIL;
    }
    var code = new Uint8Array(17), cp = 1, mask = 1, s = 0, r = N - F, len, c, last;
    for (i = s; i < r; i++) text[i] = 0x20;
    for (len = 0; len < F && ip < il; len++) text[r + len] = inp[ip++];
    if (len === 0) return out.subarray(0, 0);
    for (i = 1; i <= F; i++) insert(r - i);
    insert(r);
    do {
      if (mlen > len) mlen = len;
      if (mlen <= TH) { mlen = 1; code[0] |= mask; code[cp++] = text[r]; }
      else { code[cp++] = mpos & 0xff; code[cp++] = (((mpos >> 4) & 0xf0) | (mlen - (TH + 1))) & 0xff; }
      mask = (mask << 1) & 0xff;
      if (mask === 0) { out.set(code.subarray(0, cp), op); op += cp; code[0] = 0; cp = mask = 1; }
      last = mlen;
      for (i = 0; i < last && ip < il; i++) {
        c = inp[ip++];
        del(s); text[s] = c; if (s < F - 1) text[s + N] = c;
        s = (s + 1) & (N - 1); r = (r + 1) & (N - 1); insert(r);
      }
      while (i++ < last) { del(s); s = (s + 1) & (N - 1); r = (r + 1) & (N - 1); if (--len) insert(r); }
    } while (len > 0);
    if (cp > 1) { out.set(code.subarray(0, cp), op); op += cp; }
    return out.subarray(0, op);
  }

  // ---- pack_upd (main-only XDJ700M.UPD)
  function crc16x(b, n) {
    var crc = 0;
    for (var i = 0; i < n; i++) { crc ^= b[i] << 8; for (var k = 0; k < 8; k++) crc = (crc & 0x8000) ? ((crc << 1) ^ 0x1021) & 0xffff : (crc << 1) & 0xffff; }
    return crc;
  }
  var HX = '0123456789ABCDEF';
  function packUpd(orig, app) {
    var sec0 = sections(orig).secs[0], ls = lines(sec0, 32, sec0.length - 2), head = [], tail = [];
    for (var k = 0; k < ls.length; k++) {
      var s = ls[k][0], e = ls[k][1];
      var isS2 = sec0[s] === 83 && sec0[s + 1] === 50, t = sec0[s + 1];
      if (isS2) { var a = 0; for (var q = 4; q < 10; q++) a = a * 16 + hexv(sec0[s + q]); if (a >= 0x40000) continue; }
      (sec0[s] === 83 && (t === 55 || t === 56 || t === 57) ? tail : head).push(sec0.subarray(s, e));
    }
    var stream = lzssEncode(app), bl = 4 + stream.length + 2;
    var blob = new Uint8Array(bl + ((32 - bl % 32) % 32)).fill(0xff);
    blob[0] = stream.length & 0xff; blob[1] = (stream.length >>> 8) & 0xff; blob[2] = (stream.length >>> 16) & 0xff; blob[3] = (stream.length >>> 24) & 0xff;
    blob.set(stream, 4);
    var sum = 0; for (k = 0; k < 4 + stream.length; k++) sum += blob[k];
    blob[4 + stream.length] = sum & 0xff; blob[5 + stream.length] = (sum >>> 8) & 0xff;
    var nrec = blob.length / 32, size = 32;
    for (k = 0; k < head.length; k++) size += head[k].length + 2;
    for (k = 0; k < tail.length; k++) size += tail[k].length + 2;
    size += nrec * (2 + 2 * (1 + 3 + 32 + 1) + 2);
    var out = new Uint8Array(size + 2), p = 0;
    out.set(sec0.subarray(0, 32), 0); p = 32;
    function putLine(l) { out.set(l, p); p += l.length; out[p++] = 13; out[p++] = 10; }
    for (k = 0; k < head.length; k++) putLine(head[k]);
    var rec = new Uint8Array(37);
    for (var r = 0; r < nrec; r++) {
      var addr = 0x40000 + 32 * r; rec[0] = 36; rec[1] = (addr >>> 16) & 0xff; rec[2] = (addr >>> 8) & 0xff; rec[3] = addr & 0xff;
      rec.set(blob.subarray(32 * r, 32 * r + 32), 4);
      var cs = 0; for (q = 0; q < 36; q++) cs += rec[q]; rec[36] = (~cs) & 0xff;
      out[p++] = 83; out[p++] = 50;
      for (q = 0; q < 37; q++) { out[p++] = HX.charCodeAt(rec[q] >> 4); out[p++] = HX.charCodeAt(rec[q] & 15); }
      out[p++] = 13; out[p++] = 10;
    }
    for (k = 0; k < tail.length; k++) putLine(tail[k]);
    var crc = crc16x(out, p); out[p++] = crc & 0xff; out[p++] = crc >>> 8;
    if (p !== out.length) throw new Error('pack size');
    var nm = String.fromCharCode.apply(null, out.subarray(0, 16));
    if (nm !== 'XDJ-700     MAIN') throw new Error('not the MAIN section');
    return out;
  }
  // re-parse a produced XDJ700M.UPD: one MAIN section, CRC, record checksums, the blob's byte sum, LZSS back to the app
  function verifyUpd(upd, app) {
    var nm = String.fromCharCode.apply(null, upd.subarray(0, 16));
    if (nm !== 'XDJ-700     MAIN') return 'does not start with the MAIN section';
    for (var i = 0; i + 16 <= upd.length; i++) if (upd[i] === 80 && upd[i + 1] === 65 && upd[i + 2] === 78 && upd[i + 3] === 76) {
      var s = String.fromCharCode.apply(null, upd.subarray(Math.max(0, i - 12), i + 4)); if (s.indexOf('XDJ-700') >= 0) return 'contains a PANL section';
    }
    var n = upd.length - 2, crc = crc16x(upd, n);
    if ((upd[n] | (upd[n + 1] << 8)) !== crc) return 'CRC';
    var flash;
    try { flash = srecFlash(upd, 32, n); } catch (e) { return e.message; }
    var clen = u32le(flash, 0x40000), sum = 0;
    for (i = 0x40000; i < 0x40004 + clen; i++) sum += flash[i];
    if ((flash[0x40004 + clen] | (flash[0x40005 + clen] << 8)) !== (sum & 0xffff)) return 'blob byte sum';
    if (0x40006 + clen > 0x7e0000) return 'blob past 0x7E0000';
    var back = lzssDecode(flash.subarray(0x40004, 0x40004 + clen), app.length);
    if (back.length !== app.length) return 'decoded length';
    for (i = 0; i < app.length; i++) if (back[i] !== app[i]) return 'decoded app differs at ' + i;
    return null;
  }

  // ---- the whole build: returns {upd} or throws with a clear reason; log(msg) reports progress
  function build(upd700, updMk2, payload, log) {
    log = log || function () {};
    var h;
    if ((h = sha256(upd700)) !== EXPECT.upd700) throw new Error('XDJ700.UPD is not the official XDJ-700 1.15 update (sha256 ' + h.slice(0, 16) + '..)');
    if ((h = sha256(updMk2)) !== EXPECT.updMk2) throw new Error('XDJ1KMK2.UPD is not the official XDJ-1000MK2 1.45 update (sha256 ' + h.slice(0, 16) + '..)');
    log('inputs OK; decoding the MAIN apps');
    var A = mainApp(upd700); if ((h = sha256(A)) !== EXPECT.app700) throw new Error('decoded XDJ-700 app differs (' + h.slice(0, 16) + '..)');
    var M = mainApp(updMk2); if ((h = sha256(M)) !== EXPECT.appMk2) throw new Error('decoded XDJ-1000MK2 app differs (' + h.slice(0, 16) + '..)');
    log('apps OK; applying the recipe');
    var app = applyPayload(payload, A, M);
    if ((h = sha256(app)) !== EXPECT.app) throw new Error('the rebuilt app does not have the expected checksum (' + h.slice(0, 16) + '..): nothing produced');
    log('app OK (' + h.slice(0, 16) + '..); compressing + packing (this takes a while)');
    var out = packUpd(upd700, app);
    var bad = verifyUpd(out, app);
    if (bad) throw new Error('the packed update failed its re-check (' + bad + '): nothing produced');
    if ((h = sha256(out)) !== EXPECT.upd) throw new Error('the packed update does not have the expected checksum (' + h.slice(0, 16) + '..): nothing produced');
    log('XDJ700M.UPD OK: ' + h);
    return out;
  }
  return { EXPECT: EXPECT, sha256: sha256, mainApp: mainApp, applyPayload: applyPayload, imgLzEncode: imgLzEncode,
           lzssEncode: lzssEncode, lzssDecode: lzssDecode, packUpd: packUpd, verifyUpd: verifyUpd, build: build };
})();
if (typeof module !== 'undefined') module.exports = WB;
