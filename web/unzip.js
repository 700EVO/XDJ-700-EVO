// unzip.js - take the official update file out of the .zip Pioneer DJ / AlphaTheta ships it in.
// Only what a firmware zip needs: stored or deflated entries, the central directory, CRC-32, one level of zip in zip.
// The page uses UNZIP.open (native DecompressionStream when the browser has it, else the small inflate below);
// test_unzip.js runs UNZIP.openSync (the inflate below) in JavaScriptCore.
var UNZIP = (function () {
  'use strict';
  function u16(b, o) { return b[o] | b[o + 1] << 8; }
  function u32(b, o) { return (b[o] | b[o + 1] << 8 | b[o + 2] << 16 | b[o + 3] << 24) >>> 0; }
  function isZip(b) { return b.length >= 4 && b[0] === 0x50 && b[1] === 0x4b && b[2] === 3 && b[3] === 4; }

  var CRC = (function () {
    var t = new Uint32Array(256);
    for (var n = 0; n < 256; n++) { var c = n; for (var k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; t[n] = c >>> 0; }
    return t;
  })();
  function crc32(b) { var c = 0xffffffff; for (var i = 0; i < b.length; i++) c = CRC[(c ^ b[i]) & 0xff] ^ (c >>> 8); return (c ^ 0xffffffff) >>> 0; }

  // ---- inflate (RFC 1951), after zlib's puff.c
  var LBASE = [3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43, 51, 59, 67, 83, 99, 115, 131, 163, 195, 227, 258];
  var LEXT = [0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0];
  var DBASE = [1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193, 257, 385, 513, 769, 1025, 1537, 2049, 3073,
    4097, 6145, 8193, 12289, 16385, 24577];
  var DEXT = [0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8, 9, 9, 10, 10, 11, 11, 12, 12, 13, 13];
  var ORDER = [16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15];
  function table(lens, n) {
    var cnt = new Uint16Array(16), sym = new Uint16Array(n), off = new Uint16Array(16), i;
    for (i = 0; i < n; i++) cnt[lens[i]]++;
    cnt[0] = 0;
    for (i = 1; i < 16; i++) off[i] = off[i - 1] + cnt[i - 1];
    for (i = 0; i < n; i++) if (lens[i]) sym[off[lens[i]]++] = i;
    return { cnt: cnt, sym: sym };
  }
  function inflate(src, size) {
    var out = new Uint8Array(size), op = 0, bp = 0, bb = 0, bc = 0;
    function bits(n) {
      while (bc < n) { if (bp >= src.length) throw new Error('the zip entry is cut short'); bb |= src[bp++] << bc; bc += 8; }
      var v = bb & ((1 << n) - 1); bb >>>= n; bc -= n; return v;
    }
    function decode(h) {
      var code = 0, first = 0, index = 0;
      for (var len = 1; len < 16; len++) {
        code |= bits(1);
        var c = h.cnt[len];
        if (code - c < first) return h.sym[index + (code - first)];
        index += c; first += c; first <<= 1; code <<= 1;
      }
      throw new Error('the zip entry is damaged');
    }
    var fl = null, fd = null, last;
    do {
      last = bits(1);
      var type = bits(2), lt, dt;
      if (type === 0) {
        bb = 0; bc = 0;                                  // to the byte boundary
        if (bp + 4 > src.length) throw new Error('the zip entry is cut short');
        var n = u16(src, bp); bp += 4;
        if (bp + n > src.length || op + n > size) throw new Error('the zip entry is damaged');
        out.set(src.subarray(bp, bp + n), op); bp += n; op += n;
        continue;
      }
      if (type === 1) {
        if (!fl) {
          var l = new Uint8Array(288), i;
          for (i = 0; i < 144; i++) l[i] = 8;
          for (; i < 256; i++) l[i] = 9;
          for (; i < 280; i++) l[i] = 7;
          for (; i < 288; i++) l[i] = 8;
          fl = table(l, 288);
          var d = new Uint8Array(30); for (i = 0; i < 30; i++) d[i] = 5;
          fd = table(d, 30);
        }
        lt = fl; dt = fd;
      } else if (type === 2) {
        var nl = bits(5) + 257, nd = bits(5) + 1, nc = bits(4) + 4, cl = new Uint8Array(19), k;
        for (k = 0; k < nc; k++) cl[ORDER[k]] = bits(3);
        var ct = table(cl, 19), ls = new Uint8Array(nl + nd);
        for (k = 0; k < nl + nd;) {
          var s = decode(ct), rep, val = 0;
          if (s < 16) { ls[k++] = s; continue; }
          if (s === 16) { if (!k) throw new Error('the zip entry is damaged'); val = ls[k - 1]; rep = 3 + bits(2); }
          else if (s === 17) rep = 3 + bits(3);
          else rep = 11 + bits(7);
          if (k + rep > nl + nd) throw new Error('the zip entry is damaged');
          while (rep--) ls[k++] = val;
        }
        lt = table(ls.subarray(0, nl), nl); dt = table(ls.subarray(nl), nd);
      } else throw new Error('the zip entry is damaged');
      for (;;) {
        var sy = decode(lt);
        if (sy < 256) { if (op >= size) throw new Error('the zip entry is damaged'); out[op++] = sy; continue; }
        if (sy === 256) break;
        sy -= 257; if (sy >= 29) throw new Error('the zip entry is damaged');
        var len = LBASE[sy] + bits(LEXT[sy]), ds = decode(dt);
        if (ds >= 30) throw new Error('the zip entry is damaged');
        var dist = DBASE[ds] + bits(DEXT[ds]);
        if (dist > op || op + len > size) throw new Error('the zip entry is damaged');
        for (var j = 0; j < len; j++, op++) out[op] = out[op - dist];
      }
    } while (!last);
    if (op !== size) throw new Error('the zip entry has the wrong size');
    return out;
  }

  // ---- the zip directory
  function entries(b) {
    for (var e = b.length - 22, stop = Math.max(0, b.length - 65557); e >= stop; e--) if (u32(b, e) === 0x06054b50) break;
    if (e < stop) throw new Error('this .zip file is damaged (no directory)');
    var n = u16(b, e + 10), p = u32(b, e + 16), list = [];
    for (var i = 0; i < n; i++) {
      if (p + 46 > b.length || u32(b, p) !== 0x02014b50) throw new Error('this .zip file is damaged (directory)');
      var nl = u16(b, p + 28), name = '';
      for (var k = 0; k < nl; k++) name += String.fromCharCode(b[p + 46 + k]);
      list.push({ name: name, flags: u16(b, p + 8), method: u16(b, p + 10), crc: u32(b, p + 16),
        csize: u32(b, p + 20), size: u32(b, p + 24), local: u32(b, p + 42) });
      p += 46 + nl + u16(b, p + 30) + u16(b, p + 32);
    }
    return list;
  }
  function base(n) { return n.slice(n.lastIndexOf('/') + 1); }
  function real(e) { return !/(^|\/)__MACOSX\//.test(e.name) && !/\/$/.test(e.name) && base(e.name).charAt(0) !== '.'; }
  // the entry to take: the wanted name (any folder, any case), else the only .UPD, else the only inner .zip
  function pick(list, want) {
    var ok = list.filter(real), w = want.toUpperCase();
    var hit = ok.filter(function (e) { return base(e.name).toUpperCase() === w; });
    if (hit.length) return hit[0];
    var upd = ok.filter(function (e) { return /\.UPD$/i.test(e.name); });
    if (upd.length === 1) return upd[0];
    if (upd.length > 1) throw new Error('this .zip holds ' + upd.map(function (e) { return base(e.name); }).join(', ') + ', not ' + want);
    var zip = ok.filter(function (e) { return /\.zip$/i.test(e.name); });
    if (zip.length === 1) return zip[0];
    throw new Error('this .zip holds no ' + want);
  }
  function raw(b, e) {
    if (e.flags & 1) throw new Error('this .zip file is password protected');
    if (e.method !== 0 && e.method !== 8) throw new Error('this .zip file uses an unknown compression (' + e.method + ')');
    if (e.local + 30 > b.length || u32(b, e.local) !== 0x04034b50) throw new Error('this .zip file is damaged (entry)');
    var s = e.local + 30 + u16(b, e.local + 26) + u16(b, e.local + 28);
    if (s + e.csize > b.length) throw new Error('this .zip file is cut short');
    return b.subarray(s, s + e.csize);
  }
  function check(e, out) {
    if (out.length !== e.size || crc32(out) !== e.crc) throw new Error('the zip entry ' + base(e.name) + ' is damaged (CRC)');
    return out;
  }
  // sync: own inflate. Returns {data, name} with name = 'outer.zip > folder/XDJ700.UPD'
  function openSync(b, want, depth) {
    var e = pick(entries(b), want), r = raw(b, e);
    var out = check(e, e.method === 0 ? r.slice() : inflate(r, e.size));
    if (isZip(out)) {
      if (depth) throw new Error('this .zip holds another .zip inside a .zip');
      var inner = openSync(out, want, 1); return { data: inner.data, name: e.name + ' > ' + inner.name };
    }
    return { data: out, name: e.name };
  }
  function native(r) {
    var ds = new DecompressionStream('deflate-raw');          // throws in browsers without 'deflate-raw'
    return new Response(new Blob([r]).stream().pipeThrough(ds)).arrayBuffer().then(function (a) { return new Uint8Array(a); });
  }
  // async: the browser's own inflate when it has one (fast), else the one above
  function open(b, want, depth) {
    return Promise.resolve().then(function () {
      var e = pick(entries(b), want), r = raw(b, e), p;
      if (e.method === 0) p = Promise.resolve(r.slice());
      else {
        try { p = native(r).catch(function () { return inflate(r, e.size); }); }
        catch (x) { p = Promise.resolve().then(function () { return inflate(r, e.size); }); }
      }
      return p.then(function (out) {
        check(e, out);
        if (isZip(out)) {
          if (depth) throw new Error('this .zip holds another .zip inside a .zip');
          return open(out, want, 1).then(function (inner) { return { data: inner.data, name: e.name + ' > ' + inner.name }; });
        }
        return { data: out, name: e.name };
      });
    });
  }
  return { isZip: isZip, open: open, openSync: openSync, inflate: inflate, crc32: crc32 };
})();
