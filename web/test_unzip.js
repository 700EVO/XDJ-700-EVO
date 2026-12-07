// test_unzip.js - run unzip.js's own inflate in JavaScriptCore:
//   jsc unzip.js test_unzip.js -- <want name> <original .UPD> <zip> [<zip> ...]
// Each zip must give back exactly the original file. A zip whose name contains "bad" must be refused instead.
var a = arguments, want = a[0], orig = new Uint8Array(read(a[1], 'binary')), fails = 0;
for (var i = 2; i < a.length; i++) {
  var z = new Uint8Array(read(a[i], 'binary')), t0 = Date.now(), msg;
  try {
    var r = UNZIP.openSync(z, want), same = r.data.length === orig.length;
    for (var k = 0; same && k < orig.length; k++) if (r.data[k] !== orig[k]) same = false;
    msg = (same ? 'same' : 'DIFFERENT') + '  ' + r.name;
    if (!same || /bad/.test(a[i])) fails++;
  } catch (e) { msg = 'refused: ' + e.message; if (!/bad/.test(a[i])) fails++; }
  print(a[i].replace(/^.*\//, '') + '  ' + (Date.now() - t0) + ' ms  ' + msg);
}
print(fails ? 'RESULT FAIL ' + fails : 'RESULT OK');
