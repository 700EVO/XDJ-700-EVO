#!/usr/bin/env python3
"""web/make_html.py <payload.bin> <out .html> : the one-file offline builder = wb_core.js + the payload (base64) + a small
page. Make the payload from a finished build with make_payload.py (its docstring has the format); check it first with
apply_payload.py and with jsc (test_jsc.js).
The page looks like a deck: a player screen with a moving 3-band waveform (drawn from a fixed pseudo-random 'track', no
audio, no external files), file slots with status LEDs, a Build and a Download button. Only the glue at the end of the
page talks to WB.build; the core and the payload are unchanged by the look."""
import base64, os, sys
# the PDF user manual: GitHub redirects /releases/latest/download/<name> to that asset of the newest release, so every
# release must carry the manual under exactly this file name (the link needs internet; the page itself stays offline)
MANUAL_URL = 'https://github.com/700EVO/XDJ-700-EVO/releases/latest/download/XDJ-700_2.0_EVO_Firmware_User_Manual.pdf'
VERSION = '1.0.2'   # the release this page builds: title bar 'Ver ...', the manual button and the footer
HERE = os.path.dirname(os.path.abspath(__file__))
core = open(os.path.join(HERE, 'wb_core.js')).read()
unzip = open(os.path.join(HERE, 'unzip.js')).read()   # takes the .UPD out of the official .zip
pay = base64.b64encode(open(sys.argv[1], 'rb').read()).decode()
assert '</script' not in core
# the feature showcase at the top: a list of the features (the summary) + one panel per feature with a cutout of the
# release screenshots (web/feat/*.webp from make_feat.py, inlined as data: URLs - the page stays one offline file) and details
FEATURES = [
    ('hotcues', '8 instant hot cues', 'A&ndash;H on 2 banks, preloaded on the DSP, colors, gated cues', [
        'Hot cues A&ndash;H on 2 banks of 4 pads, with the XDJ-1000MK2 workflow: one DELETE/CALL button (tap for DELETE, hold for CALL)',
        'All 8 hot cues preloaded on the DSP, for instant jumps',
        'rekordbox hot cue colors on the pads and waveforms, MK2-style hot cue flags on the overview waveform',
        'GATE CUE: a gated hot cue plays only while you hold its pad']),
    ('waveforms', 'Waveform colors', 'MONO, RGB and 3Band, playhead LEFT or CENTER', [
        'The three waveform color modes of the XDJ-1000MK2 and the CDJ-3000',
        'MONO in a color of your choice, or the background color of the USB stick',
        'Playhead position LEFT or CENTER',
        'Loaded from the rekordbox USB stick (DEVSETTING.DAT) and over PRO DJ LINK']),
    ('beatjump', 'Beat Jump', '1-beat arrows, 1&ndash;32 beat pads in PERFORM', [
        '1 BEAT jump arrows beside the phase meter on the main playback screen',
        'BEAT JUMP pads in the PERFORM screen, on two pages: 1, 2 and 4 beats or 8, 16 and 32 beats']),
    ('keyshift', 'Key Shift', 'semitone steps, the key shown in the title bar', [
        'Shift the key up or down in semitones from the PERFORM screen',
        'Works independently of MASTER TEMPO; hold MASTER TEMPO to open Key Shift directly',
        'The title bar of the main playback screen shows the current key, including the shift']),
    ('filter', 'TRACK FILTER', 'filter edit and MY TAG screens, FILTER button', [
        'The TRACK FILTER edit screen: BPM, KEY, rating and color',
        'The MY TAG screen: filter on your rekordbox My Tags',
        'A FILTER button in the top menu bar: short press to switch the filter on or off, long press to edit it']),
    ('shortcut', 'SHORTCUT screen', 'quick settings on a long press of the rekordbox button', [
        'Long press the rekordbox source button to open it',
        'PHASE METER type, HOT CUE AUTO LOAD and the QUANTIZE beat value',
        'MY SETTINGS load / save, waveform color and playhead position',
        'TRACK, PLAYLIST, SEARCH and MATCHING one tap away']),
    ('flac', 'FLAC playback', 'decoded by the main CPU, played as 16&#8209;bit audio', [
        'FLAC files are decoded by the main CPU and fed to the DSP as a regular 16-bit stream (24-bit files are dithered to 16 bit)',
        'Audio has the highest priority; the extra load can make the screen&rsquo;s frame rate dip a little',
        'ALAC is not supported']),
    ('tweaks', 'Tweaks', 'Two-decimal BPM, Instant Doubles, MK2 font and more', [
        'BPM with two decimals (tap the BPM box), with finer tempo fader steps while it is on',
        'PHASE METER TYPE 2 and the QUANTIZE beat value (1/8, 1/4, 1/2 or 1 beat)',
        'Needle countdown on the overview waveform, adjustable vinyl brake length',
        'Instant doubles (long press SYNC) and a MATCHING browse category',
        'The XDJ-1000MK2&rsquo;s anti-aliased font throughout and screen refresh rate raised to 30 fps']),
]


def feat_html():
    lst, pan = [], []
    for i, (key, title, short, det) in enumerate(FEATURES):
        sel = 'true' if i == 0 else 'false'
        lst.append(f' <button role="tab" id="ft{i}" aria-selected="{sel}" aria-controls="fp{i}" data-i="{i}"><b>{title}</b>{short}</button>')
        p = os.path.join(HERE, 'feat', key + '.webp')
        if os.path.exists(p):
            src = 'data:image/webp;base64,' + base64.b64encode(open(p, 'rb').read()).decode()
            fig = f'<figure><img src="{src}" alt="{title} on the XDJ-700" loading="lazy"></figure>'
        else:                                   # FLAC: no screen of its own - the decode path as chips
            fig = ('<figure><div class="flac"><span class="f">.flac</span><i>&rarr;</i><span>main CPU</span><i>&rarr;</i>'
                   '<span>16-bit stream</span><i>&rarr;</i><span>DSP</span></div></figure>')
        items = ''.join(f'<li>{d}</li>' for d in det)
        pan.append(f' <div class="fv{" on" if i == 0 else ""}" role="tabpanel" id="fp{i}" aria-labelledby="ft{i}">{fig}<ul>{items}</ul></div>')
    return ('<div class="show">\n<div class="flist" role="tablist" aria-label="Features">\n' + '\n'.join(lst) + '\n</div>\n'
            + '<div class="fstage">\n' + '\n'.join(pan) + '\n</div>\n</div>')


PAGE = r'''<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:">
<title>XDJ-700 2.0 EVO Firmware Builder</title>
<style>
:root{--bg:#0b0c0f;--panel:#16181d;--edge:#2a2d34;--txt:#d9dbe0;--dim:#8a8f99;--cue:#ff8a00;--play:#27d35a;--red:#ff3b30;--lcd:#050607}
*{box-sizing:border-box}
html{background:radial-gradient(ellipse at top,#1b1e25 0,#0b0c0f 60%) fixed;background-color:var(--bg)}
body{font:15px/1.55 -apple-system,"Segoe UI",Roboto,sans-serif;color:var(--txt);max-width:60em;margin:0 auto;padding:1.5em 1em 3em}
a{color:#7fb2ff}code{background:#22252c;padding:0 .35em;border-radius:3px;font-size:.92em}
h1{font-size:1.7em;letter-spacing:.04em;margin:.2em 0 .1em}h1 b{color:var(--cue)}
h2{font-size:1em;letter-spacing:.12em;text-transform:uppercase;color:var(--dim);margin:2em 0 .6em}
.sub{color:var(--dim);margin:0 0 1.2em}
/* the player */
.deck{background:linear-gradient(#22252b,#15171b);border:1px solid var(--edge);border-radius:14px;padding:14px;box-shadow:0 10px 40px #000a,inset 0 1px 0 #ffffff14}
.screen{background:var(--lcd);border:2px solid #000;border-radius:6px;overflow:hidden;box-shadow:inset 0 0 0 1px #ffffff10}
.tbar{display:flex;align-items:center;gap:10px;padding:5px 8px;background:linear-gradient(#2b2e35,#1b1d22);font-size:13px;border-bottom:1px solid #000}
.pn{background:#fff;color:#000;font-weight:800;border-radius:3px;padding:0 6px;font-size:14px}
.tt{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.tt small{color:var(--dim);margin-left:.6em}
.key{color:#9ad1ff}.bpm{font:700 15px/1 ui-monospace,Menlo,monospace}.bpm small{font:10px sans-serif;color:var(--dim);margin-left:2px}
canvas{display:block;width:100%}
#wave{height:130px}#ovw{height:40px;border-top:1px solid #222}
.info{display:flex;justify-content:space-between;font:12px ui-monospace,Menlo,monospace;color:var(--dim);padding:3px 8px;background:#0c0d10}
.info b{color:var(--txt)}
/* controls */
.ctl{margin-top:16px}
.tp{display:flex;gap:10px;flex-wrap:wrap;margin-top:12px}
.btn{display:inline-flex;align-items:center;justify-content:center;min-width:11em;padding:.65em 1.4em;border-radius:8px;border:1px solid var(--edge);
 background:#262930;color:var(--txt);font:600 15px/1.2 -apple-system,"Segoe UI",Roboto,sans-serif;text-decoration:none;cursor:pointer;transition:background .15s,border-color .15s}
.btn:hover{background:#30343c}.btn:focus-visible{outline:2px solid #7fb2ff;outline-offset:2px}
.build.ready{background:var(--cue);border-color:var(--cue);color:#111}.build.ready:hover{background:#ff9d2a}
.build.on{background:#5a3510;border-color:var(--cue);color:#fff;cursor:progress}
.save.off{opacity:.45;cursor:default}.save.off:hover{background:#262930}
.save.lit{background:var(--play);border-color:var(--play);color:#08140c}.save.lit:hover{background:#3fe070}
.slots{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.slot{position:relative;display:block;background:var(--panel);border:1px solid var(--edge);border-radius:10px;padding:10px 12px 10px 34px;cursor:pointer}
.slot:hover{border-color:#3d424c}.slot input{position:absolute;inset:0;opacity:0;cursor:pointer;width:100%}
.slot .led{position:absolute;left:12px;top:15px;width:10px;height:10px;border-radius:50%;background:#333;box-shadow:inset 0 1px 2px #000}
.slot.has .led{background:var(--play);box-shadow:0 0 8px var(--play)}.slot.bad .led{background:var(--red);box-shadow:0 0 8px var(--red)}
.slot b{letter-spacing:.04em}.slot .fn{display:block;font:12px ui-monospace,Menlo,monospace;color:var(--dim);margin-top:2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#log{margin-top:12px;white-space:pre-wrap;background:var(--lcd);border:1px solid var(--edge);border-radius:8px;padding:.6em .8em;min-height:6.5em;
 font:12.5px/1.45 ui-monospace,Menlo,monospace;color:#b8c0cc;max-height:16em;overflow:auto}
#log:empty::before{content:"Pick both update files, then press Build.";color:#5d6470}
.bad{color:var(--red);font-weight:bold}.ok{color:var(--play);font-weight:bold}
#dl{min-height:1.2em;color:var(--play);margin:.6em 0 0}
ol{padding-left:1.3em}li{margin:.3em 0}.note{color:var(--dim);font-size:.93em}
.keys{display:inline-flex;gap:6px;flex-wrap:wrap;vertical-align:middle}
.keys span{border:1px solid #555;border-radius:5px;padding:0 .45em;font:600 12px/1.6 -apple-system,sans-serif;background:#1d2026}
footer{margin-top:2.5em;color:#5d6470;font-size:.85em}
.lead{font-size:1.05em;margin:.3em 0 .9em;color:#e4e6ea}
.show{margin:0 0 1.1em}
.flist{display:grid;grid-template-columns:repeat(4,1fr);gap:8px}
.flist button{display:block;width:100%;text-align:left;cursor:pointer;background:var(--panel);border:1px solid var(--edge);border-left:3px solid var(--cue);
 border-radius:8px;padding:7px 10px;font:inherit;font-size:.86em;color:#b9bec7;line-height:1.35;transition:background .12s,border-color .12s}
.flist button b{display:block;color:var(--txt);font-size:1.05em;margin-bottom:1px}
.flist button:hover{background:#1c1f25;border-color:#3d424c;border-left-color:var(--cue)}
.flist button[aria-selected=true]{background:#262016;border-color:#6a4a1c;border-left-color:var(--cue);color:#d3d6dc}
.flist button:focus-visible{outline:2px solid #7fb2ff;outline-offset:1px}
/* all panels share one grid cell, so the stage is as tall as the tallest panel and keeps that height while you switch */
.fstage{display:grid;margin-top:8px}
.fv{grid-area:1/1;visibility:hidden;display:grid;grid-template-columns:minmax(0,3fr) minmax(0,2fr);background:var(--panel);
 border:1px solid var(--edge);border-radius:10px;padding:10px;gap:14px;align-items:center}
.fv.on{visibility:visible}
.fv figure{margin:0;background:#000;border-radius:6px;aspect-ratio:8/3;display:flex;align-items:center;justify-content:center;overflow:hidden}
.fv img{display:block;max-width:100%;max-height:100%}
.fv ul{margin:0;padding-left:1.15em;color:#b9bec7;font-size:.9em;line-height:1.45}.fv li{margin:.15em 0}
.flac{display:flex;align-items:center;gap:.5em;flex-wrap:wrap;justify-content:center;font:600 14px/1 -apple-system,"Segoe UI",Roboto,sans-serif;color:#cfd3da}
.flac span{border:1px solid #3a3e47;border-radius:6px;padding:.55em .75em;background:#14161a}.flac i{font-style:normal;color:var(--cue)}
.flac span.f{border-color:var(--cue);color:#fff}
@media (max-width:900px){.flist{grid-template-columns:repeat(2,1fr)}}
@media (max-width:640px){.fv{grid-template-columns:1fr;align-content:start}}
.links{display:flex;gap:10px;flex-wrap:wrap;margin:-.4em 0 1.3em}
.pill{display:inline-flex;align-items:center;gap:.45em;padding:.35em .9em;border:1px solid var(--edge);border-radius:999px;background:#1b1e24;color:var(--txt);text-decoration:none;font-size:.9em}
.pill:hover{border-color:#4a505b;background:#23272e}.pill i{font-style:normal;color:var(--cue)}.pill.sup i{color:#ff5a7a}
.cards{display:grid;grid-template-columns:1fr 1fr;gap:14px}
.card{display:block;background:var(--panel);border:1px solid var(--edge);border-radius:12px;padding:14px 16px;color:var(--txt);text-decoration:none}
.card:hover{border-color:#4a505b;background:#1c1f25}.card b{font-size:1.05em}.card .u{display:block;color:#7fb2ff;font:13px ui-monospace,Menlo,monospace;margin:.15em 0 .5em}
.card ul{margin:0;padding-left:1.1em;color:#b9bec7;font-size:.93em}.card li{margin:.15em 0}.card p{margin:0;color:#b9bec7;font-size:.93em}
/* changelog: one expandable section (closed by default); inside, a fixed-height box with its own scrollbar */
.clog{margin:2em 0 0}
.clog>summary{display:flex;align-items:center;gap:.55em;width:fit-content;list-style:none;cursor:pointer;padding:.15em .4em .15em .2em;border-radius:6px}
.clog>summary::-webkit-details-marker{display:none}
.clog>summary::before{content:'';flex:none;width:0;height:0;border-left:.42em solid var(--cue);border-top:.3em solid transparent;
 border-bottom:.3em solid transparent;transition:transform .15s}
.clog[open]>summary::before{transform:rotate(90deg)}
.clog>summary h2{margin:0}.clog>summary:hover h2{color:var(--txt)}
.clog>summary:focus-visible{outline:2px solid #7fb2ff;outline-offset:2px}
.log{height:25em;overflow-y:auto;overscroll-behavior:contain;margin-top:.6em;background:var(--panel);border:1px solid var(--edge);
 border-radius:10px;padding:.7em 1em;scrollbar-width:thin;scrollbar-color:#3d424c transparent}
.log:focus-visible{outline:2px solid #7fb2ff;outline-offset:2px}
.log::-webkit-scrollbar{width:10px}.log::-webkit-scrollbar-track{background:transparent}
.log::-webkit-scrollbar-thumb{background:#3d424c;border-radius:5px;border:2px solid var(--panel)}
.log dl{margin:0}.log dt{font-weight:600;margin-top:.9em;padding-top:.6em;border-top:1px solid var(--edge)}
.log dt:first-child{margin-top:0;padding-top:0;border-top:0}
.log dt span{color:var(--dim);font-weight:400;font-size:.9em;margin-left:.6em}
.log dd{margin:.2em 0 0;color:#b9bec7;font-size:.93em}
.log ul{margin:.15em 0 0;padding-left:1.25em}.log li{margin:.12em 0}.log li::marker{color:var(--dim)}
.log .grp{margin:.45em 0 0;color:var(--txt);font-weight:600}.log .grp:first-child{margin-top:.2em}
/* the manual: a plain link in the deck's button row, always enabled, set apart from the Build -> Download pair */
.btn.man{margin-left:auto}.man .pdf{margin-right:.6em;padding:.3em .4em;border-radius:4px;background:var(--cue);color:#111;font:800 11px/1 -apple-system,"Segoe UI",Roboto,sans-serif;letter-spacing:.06em}
.pill:focus-visible,.card:focus-visible{outline:2px solid #7fb2ff;outline-offset:2px}
.card.sup{border-color:#5a2a35}.card.sup:hover{border-color:#ff5a7a}.card.sup b::before{content:'\2665  ';color:#ff5a7a}
@media (max-width:640px){.slots,.cards{grid-template-columns:1fr}.btn{flex:1}}
</style></head><body>
<h1>XDJ-700 <b>2.0 EVO</b> Firmware Builder</h1>
<p class="lead">XDJ-700 2.0 EVO is a custom firmware for the Pioneer DJ XDJ-700. It keeps the player's core functionality
and adds many features of its bigger brothers, plus a few extras. Everything stays compatible with other
players over PRO DJ LINK and with rekordbox.</p>
@@FEAT@@
<p class="sub">This page builds <code>XDJ700M.UPD</code> on your computer from your own copies of 2 official Pioneer DJ firmware files for the
<a href="https://support.alphatheta.com/en-US/articles/4404827627545?product=4416488404249" target="_blank" rel="noopener">XDJ-700</a>
and the <a href="https://support.alphatheta.com/en-US/articles/4404821857945?product=4416494703385" target="_blank" rel="noopener">XDJ-1000MK2</a> (the downloaded .zip files, or the .UPD files inside them). It works offline, sends nothing anywhere and contains no Pioneer code of its own.</p>
<p class="links"><a class="pill" href="https://github.com/700EVO/XDJ-700-EVO" target="_blank" rel="noopener"><i>&lt;/&gt;</i> Source, features &amp; screenshots on GitHub</a>
<a class="pill sup" href="https://ko-fi.com/700evo" target="_blank" rel="noopener"><i>&#9829;</i> Support this project</a></p>

<div class="deck">
 <div class="screen" aria-hidden="true">
  <div class="tbar"><span class="pn">1</span><span class="tt">XDJ-700 2.0 EVO Firmware<small>Ver @@VERSION@@</small></span>
   <span class="key">8A</span><span class="bpm" id="bpm">128.00<small>BPM</small></span></div>
  <canvas id="wave"></canvas>
  <canvas id="ovw"></canvas>
  <div class="info"><span>TIME <b id="tm">00:00.0</b></span><span id="st">READY</span><span>REMAIN <b id="rm">-05:00.0</b></span></div>
 </div>
 <div class="ctl">
  <div>
   <div class="slots">
    <label class="slot" id="s700"><span class="led"></span><b>XDJ-700</b> update 1.15<span class="fn" id="n700"><code>XDJ700.UPD</code> or its .zip &middot; choose file</span><input type="file" id="f700"></label>
    <label class="slot" id="smk2"><span class="led"></span><b>XDJ-1000MK2</b> update 1.45<span class="fn" id="nmk2"><code>XDJ1KMK2.UPD</code> or its .zip &middot; choose file</span><input type="file" id="fmk2"></label>
   </div>
   <div class="tp">
    <button id="go" class="btn build" type="button">Build</button>
    <a id="save" class="btn save off" role="button" aria-disabled="true">Download XDJ700M.UPD</a>
    <a id="manual" class="btn man" href="@@MANUAL@@" target="_blank" rel="noopener"><span class="pdf">PDF</span>v@@VERSION@@ User Manual (PDF)</a>
   </div>
   <div id="log"></div>
   <p id="dl"></p>
  </div>
 </div>
</div>

<h2>Install</h2>
<ol>
<li>Copy <code>XDJ700M.UPD</code> to the root of a FAT32 USB stick (keep the name).</li>
<li>With the player off, hold <span class="keys"><span>IN</span><span>RELOOP/EXIT</span><span>USB STOP</span></span> together and switch
the player on. If the stick is not in yet, the player asks for it: insert it then. With the stick already inserted, the update starts straight away.</li>
<li>Wait until the update finishes and the player restarts.</li>
</ol>
<p class="note">Why the forced update: the file carries the same version number as the official 1.15, so a normal update would skip
it. Going back to stock works the same way with Pioneer's own 1.15 file (<code>XDJ700.UPD</code>).</p>
<p class="note">The file contains the main section only and never writes the panel controller. The download is offered
only when the result has the expected checksum (sha256 <code>@@UPDSHORT@@&hellip;</code>).</p>
<h2>Source &amp; support</h2>
<div class="cards">
 <a class="card" href="https://github.com/700EVO/XDJ-700-EVO" target="_blank" rel="noopener"><b>Source code on GitHub</b>
  <span class="u">github.com/700EVO/XDJ-700-EVO</span>
  <ul>
   <li>The full feature list, with 35 screenshots</li>
   <li>The complete source of every mod (GPL-3.0)</li>
   <li>The build scripts: build the very same <code>XDJ700M.UPD</code> yourself from the 2 official updates</li>
   <li>The code of this builder page</li>
   <li>Releases and the roadmap</li>
  </ul></a>
 <a class="card sup" href="https://ko-fi.com/700evo" target="_blank" rel="noopener"><b>Support this project</b>
  <span class="u">ko-fi.com/700evo</span>
  <p>If you like what you see and want to support further development of this firmware, consider buying me a coffee
  (or some tokens).</p></a>
</div>
<details class="clog"><summary><h2>Changelog</h2></summary>
<div class="log" role="region" aria-label="Changelog entries" tabindex="0">
<dl>
 <dt>1.0.2<span>2026-12-13</span></dt>
 <dd><p class="grp">Bugfixes</p>
 <ul>
  <li>Playback engine: the player would freeze when loading a track with an Active Loop.</li>
  <li>Beat grid editing: the new grid no longer snaps back when you stop turning, and edits are saved correctly.</li>
  <li>CDJ mode pause: no more high-pitched tone while paused with MASTER TEMPO turned on.</li>
  <li>Minor PHASE METER TYPE 2 and BPM display fixes.</li>
 </ul>
 <p class="grp">Features &amp; improvements</p>
 <ul>
  <li>BEAT JUMP: the pads and the 1-beat arrows are dimmed while that jump is not possible yet, for example while
  buffering or when the jump is out of range.</li>
  <li>Small visual fix: the rekordbox / LINK / USB buttons now line up with the title bar.</li>
  <li>BPM with two decimals: tap the BPM box to switch it on or off. One-decimal mode works exactly as stock, with the
  original 0.02 %, 0.05 % and 0.5 % steps, depending on the pitch range. In two-decimal mode, the full resolution
  of the pitch fader is used.</li>
  <li>Roughly 70 % more efficient detail waveform rendering.</li>
 </ul></dd>
 <dt>1.0.1<span>2026-12-07</span></dt>
 <dd><ul>
  <li>PHASE METER TYPE 2: the master row's bar spacing now follows the master's tempo (its BPM &times; pitch, as on the
  XDJ-1000MK2). Before, a pitched master's red bar ticks ran apart from your own towards the edges of the meter.</li>
 </ul></dd>
 <dt>1.0.0<span>2026-12-07</span></dt>
 <dd><ul>
  <li>First release.</li>
 </ul></dd>
</dl>
</div>
</details>
<footer>XDJ-700 2.0 EVO Firmware @@VERSION@@ &middot; not affiliated with Pioneer DJ / AlphaTheta.</footer>
<script id="payload" type="application/octet-stream">@@PAYLOAD@@</script>
<script>
@@CORE@@
</script>
<script>
/* the deck look: a made-up track drawn as a CDJ-3000-style 3-band waveform; purely decorative */
(function () {
  var wave = document.getElementById('wave'), ovw = document.getElementById('ovw');
  var seed = 0x700e0; function rnd() { seed = (seed + 0x6D2B79F5) | 0; var t = Math.imul(seed ^ seed >>> 15, 1 | seed);
    t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }
  var CPB = 12, BEATS = 640, N = CPB * BEATS, lo = new Float32Array(N), mi = new Float32Array(N), hi = new Float32Array(N);
  function sect(b) { var bar = (b / 4) | 0; if (bar < 8 || bar >= 152) return 0.35; if (bar >= 72 && bar < 88) return 0.15; return 1; }
  for (var i = 0; i < N; i++) {
    var b = (i / CPB) | 0, ph = (i % CPB) / CPB, e = sect(b), kick = (e > 0.2 ? Math.exp(-ph * 7) : 0);
    var hat = (ph > 0.45 && ph < 0.62) ? 0.7 : 0.25;
    lo[i] = Math.min(1, 0.15 + kick * 0.8 * (0.85 + 0.15 * rnd()));
    mi[i] = (0.25 + 0.45 * rnd()) * (0.35 + 0.65 * e) + (e < 0.3 ? 0.25 * Math.sin(i / 37) ** 2 : 0);
    hi[i] = (0.1 + 0.35 * rnd()) * hat * (0.3 + 0.7 * e);
  }
  var CUES = [[0.05, 'A', '#28e214'], [0.2, 'B', '#ff1037'], [0.3, 'C', '#ff8a00'], [0.45, 'D', '#1e9bff'],
              [0.55, 'E', '#ffcc00'], [0.7, 'F', '#d000ff'], [0.8, 'G', '#00e0c0'], [0.92, 'H', '#ff5ac8']];
  var pos = 0, speed = 1, state = 'play', last = 0, dpr = Math.min(2, window.devicePixelRatio || 1);
  var calm = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  function fit(c) { var w = c.clientWidth * dpr, h = c.clientHeight * dpr; if (c.width !== w || c.height !== h) { c.width = w; c.height = h; } }
  function col(a, idx) { return idx >= 0 && idx < N ? a[idx] : 0; }
  function drawWave() {
    fit(wave); var g = wave.getContext('2d'), W = wave.width, H = wave.height, mid = H / 2, px = 2 * dpr;
    g.fillStyle = '#000'; g.fillRect(0, 0, W, H);
    var c0 = pos - (W / 2) / px;
    for (var x = 0; x < W; x += px) {
      var k = Math.floor(c0 + x / px), L = col(lo, k), M = col(mi, k), Hh = col(hi, k), s = mid * 0.92;
      g.fillStyle = '#1a3cff'; g.fillRect(x, mid - L * s, px, 2 * L * s);
      g.fillStyle = '#c26a12'; g.fillRect(x, mid - M * s * 0.75, px, 2 * M * s * 0.75);
      g.fillStyle = '#f2f2f2'; g.fillRect(x, mid - Hh * s * 0.5, px, 2 * Hh * s * 0.5);
      if (k >= 0 && k < N && k % CPB === 0) { var bar = (k / CPB) % 4 === 0; g.fillStyle = bar ? '#ff2a2a' : '#ffffff';
        g.fillRect(x, 0, dpr, 5 * dpr); g.fillRect(x, H - 5 * dpr, dpr, 5 * dpr); }
    }
    g.fillStyle = '#ff2a2a'; g.fillRect(W / 2 - dpr, 0, 2 * dpr, H);
  }
  function drawOvw() {
    fit(ovw); var g = ovw.getContext('2d'), W = ovw.width, H = ovw.height, base = H - 3 * dpr, f = pos / N;
    g.fillStyle = '#000'; g.fillRect(0, 0, W, H);
    for (var x = 0; x < W; x++) {
      var a = Math.floor(x / W * N), b2 = Math.floor((x + 1) / W * N), m = 0, l = 0;
      for (var k = a; k < b2; k += 3) { m = Math.max(m, mi[k] * 0.8 + hi[k] * 0.4); l = Math.max(l, lo[k]); }
      var h = Math.max(l * 0.8, m) * (base - 14 * dpr);
      g.fillStyle = x / W < f ? '#33405a' : '#8fa8ff'; g.fillRect(x, base - h, 1, h);
    }
    g.font = 'bold ' + (9 * dpr) + 'px -apple-system,sans-serif'; g.textBaseline = 'top';
    CUES.forEach(function (c) { var x = Math.round(c[0] * W); g.fillStyle = c[2]; g.fillRect(x, 0, 9 * dpr, 11 * dpr); g.fillRect(x, 0, dpr, base);
      g.fillStyle = '#000'; g.fillText(c[1], x + 1.5 * dpr, 1 * dpr); });
    g.fillStyle = '#fff'; g.fillRect(Math.round(f * W), 0, 2 * dpr, H);
    g.fillStyle = '#555'; g.fillRect(0, base + dpr, W, dpr);
  }
  function t2s(s) { var d = Math.max(0, Math.floor(s * 10)), m = Math.floor(d / 600), r = d % 600; return (m < 10 ? '0' : '') + m + ':' + (r < 100 ? '0' : '') + (r / 10).toFixed(1); }
  function frame(t) {
    var dt = last ? Math.min(0.1, (t - last) / 1000) : 0; last = t;
    if (!calm && state !== 'stop') { pos += dt * speed * CPB * 128 / 60; if (pos >= N) pos = 0; }
    drawWave(); drawOvw();
    var secs = pos / CPB * 60 / 128, tot = N / CPB * 60 / 128;
    document.getElementById('tm').textContent = t2s(secs); document.getElementById('rm').textContent = '-' + t2s(tot - secs);
    if (!calm) requestAnimationFrame(frame);
  }
  window.DECK = { set: function (s) { state = s; speed = s === 'scan' ? 6 : 1; document.getElementById('st').textContent =
    ({ play: 'READY', scan: 'BUILDING', stop: 'STOPPED', done: 'BUILT' })[s] || ''; if (calm) frame(0); } };
  window.addEventListener('resize', function () { if (calm) frame(0); });
  requestAnimationFrame(frame);
})();
</script>
<script>
(function () {
  var logEl = document.getElementById('log'), go = document.getElementById('go'), save = document.getElementById('save');
  var f700 = document.getElementById('f700'), fmk2 = document.getElementById('fmk2'), url = null;
  function log(m, cls) { var d = document.createElement('div'); d.textContent = m; if (cls) d.className = cls; logEl.appendChild(d); logEl.scrollTop = 1e9; }
@@UNZIP@@
  function readFile(inp, want) {
    return new Promise(function (res, rej) {
      var f = inp.files[0]; if (!f) { rej(new Error('choose both update files first')); return; }
      var r = new FileReader(); r.onload = function () { res(new Uint8Array(r.result)); }; r.onerror = function () { rej(r.error); };
      r.readAsArrayBuffer(f);
    }).then(function (b) {                       // an official .zip: take the update file out of it
      if (!UNZIP.isZip(b)) return b;
      var f = inp.files[0];
      return UNZIP.open(b, want).then(function (u) { log('unpacked ' + u.name + ' from ' + f.name); return u.data; },
        function (e) { throw new Error(f.name + ': ' + e.message); });
    });
  }
  function payload() {
    var s = atob(document.getElementById('payload').textContent.trim()), b = new Uint8Array(s.length);
    for (var i = 0; i < s.length; i++) b[i] = s.charCodeAt(i);
    return b;
  }
  function resetSave() { if (url) { URL.revokeObjectURL(url); url = null; } save.removeAttribute('href'); save.removeAttribute('download');
    save.className = 'btn save off'; save.setAttribute('aria-disabled', 'true'); document.getElementById('dl').textContent = ''; }
  function slot(inp, sid, nid) {
    inp.addEventListener('change', function () {
      var f = inp.files[0], s = document.getElementById(sid); s.className = 'slot' + (f ? ' has' : '');
      document.getElementById(nid).textContent = f ? f.name + ' · ' + (f.size / 1048576).toFixed(1) + ' MB' : 'choose file';
      resetSave(); go.className = 'btn build' + (f700.files[0] && fmk2.files[0] ? ' ready' : ''); DECK.set('play');
    });
  }
  slot(f700, 's700', 'n700'); slot(fmk2, 'smk2', 'nmk2');
  save.addEventListener('click', function (e) { if (!url) e.preventDefault(); });
  go.onclick = function () {
    logEl.textContent = ''; resetSave(); go.className = 'btn build on'; DECK.set('scan');
    Promise.all([readFile(f700, 'XDJ700.UPD'), readFile(fmk2, 'XDJ1KMK2.UPD')]).then(function (v) {
      log('working ...');
      setTimeout(function () {
        try {
          var upd = WB.build(v[0], v[1], payload(), function (m) { log(m); });
          url = URL.createObjectURL(new Blob([upd], { type: 'application/octet-stream' }));
          save.href = url; save.download = 'XDJ700M.UPD'; save.className = 'btn save lit'; save.removeAttribute('aria-disabled');
          document.getElementById('dl').textContent = 'Ready: press Download to save XDJ700M.UPD';
          log('done: the checksum matches', 'ok'); go.className = 'btn build'; DECK.set('done');
        } catch (e) { log('REFUSED: ' + e.message, 'bad'); go.className = 'btn build'; DECK.set('stop'); }
      }, 30);
    }).catch(function (e) { log('REFUSED: ' + e.message, 'bad'); go.className = 'btn build'; DECK.set('stop'); });
  };
})();
</script>
<script>
(function () {                                  // the feature showcase: click, hover or focus a feature to show its panel
  var tabs = document.querySelectorAll('.flist button'), cur = 0;
  function sel(i) {
    if (i === cur) return;
    tabs[cur].setAttribute('aria-selected', 'false'); document.getElementById('fp' + cur).className = 'fv';
    tabs[i].setAttribute('aria-selected', 'true'); document.getElementById('fp' + i).className = 'fv on'; cur = i;
  }
  var hover = window.matchMedia && window.matchMedia('(hover: hover)').matches;
  tabs.forEach(function (b, i) {
    b.addEventListener('click', function () { sel(i); });
    b.addEventListener('focus', function () { sel(i); });
    if (hover) b.addEventListener('mouseenter', function () { sel(i); });
    b.addEventListener('keydown', function (e) {
      var cols = getComputedStyle(b.parentNode).gridTemplateColumns.split(' ').length;     // 4, or 2 on narrow screens
      var d = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : e.key === 'ArrowDown' ? cols : e.key === 'ArrowUp' ? -cols : 0;
      if (d) { e.preventDefault(); tabs[(i + d + tabs.length) % tabs.length].focus(); }
    });
  });
})();
</script>
</body></html>
'''
import re
upd = re.search(r"upd: '([0-9a-f]{64})'", core).group(1)
assert PAGE.count('</script') == 5          # + the feature showcase script
open(sys.argv[2], 'w').write(PAGE.replace('@@FEAT@@', feat_html()).replace('@@UPDSHORT@@', upd[:8]).replace('@@MANUAL@@', MANUAL_URL).replace('@@VERSION@@', VERSION).replace('@@CORE@@', core).replace('@@UNZIP@@', unzip).replace('@@PAYLOAD@@', pay))
print(sys.argv[2], os.path.getsize(sys.argv[2]), 'bytes')
