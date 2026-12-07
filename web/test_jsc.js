// test_jsc.js - run the builder core outside a browser (macOS JavaScriptCore):
//   jsc web/wb_core.js web/test_jsc.js -- <XDJ700.UPD> <XDJ1KMK2.UPD> <payload.bin> [final app.bin for the pack-only test]
var a = arguments, t0 = Date.now();
function rd(p) { return new Uint8Array(read(p, 'binary')); }
function log(m) { print(((Date.now() - t0) / 1000).toFixed(1) + 's ' + m); }
var u7 = rd(a[0]), um = rd(a[1]);
if (a[3]) {               // pack-only: the known final app -> the UPD
  var app = rd(a[3]);
  log('app ' + WB.sha256(app));
  var out = WB.packUpd(u7, app);
  log('UPD ' + out.length + ' ' + WB.sha256(out) + ' verify: ' + (WB.verifyUpd(out, app) || 'OK'));
} else {
  try { var upd = WB.build(u7, um, rd(a[2]), log); log('RESULT OK ' + WB.sha256(upd)); }
  catch (e) { log('RESULT REFUSED: ' + e.message); }
}
