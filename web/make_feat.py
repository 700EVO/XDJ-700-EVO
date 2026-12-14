#!/usr/bin/env python3
"""web/make_feat.py <docs/screenshots dir> <out dir> : the feature cutouts of the builder page (web/feat/*.webp), cut from
the release screenshots (800 x 480, emulator); every crop keeps whole UI elements only and stays inside the purple
PERFORM frame. Needs Pillow; the .webp files are kept in the repository, so make_web.sh /
make_html.py do not need Pillow. Rerun only when a screenshot or a crop below changes."""
import os, sys
from PIL import Image, ImageDraw, ImageFont

SRC, OUT = sys.argv[1], sys.argv[2]
os.makedirs(OUT, exist_ok=True)
PERFORM = (12, 58, 637, 305)        # PERFORM: waveform + pads (rows 64..294, pads to x 632); no purple PERFORM frame (x 9-10 / 789-790,
                                    # y 4-5 / 310-311), no CALL arrows (x 642..) and no cut-off top strip (rows ..52)
PLAYERBOX = (0, 0, 96, 67)           # the PLAYER number box (to row 64) above REV: cut by PERFORM's top, so blacked out
WAVE = (98, 196, 634, 286)           # detail waveform band, 90 rows centred on the waveform centre line (rows 240 | 241),
                                    # playhead (365..367) centred, no beat tick rows (170..184 / 297..311) cut


def shot(name, box, masks=()):
    """crop box (screen pixels); masks = screen rectangles blacked out first (cut-off elements at the edges)"""
    im = Image.open(os.path.join(SRC, name)).convert('RGB')
    for m in masks:
        ImageDraw.Draw(im).rectangle((m[0], m[1], m[2] - 1, m[3] - 1), fill=(0, 0, 0))
    return im.crop(box)


def save(im, name):
    p = os.path.join(OUT, name + '.webp')
    im.save(p, 'WEBP', quality=86, method=6)
    print(p, im.size, os.path.getsize(p), 'B')


save(shot('12_perform_hot_cues_A-D.png', PERFORM, [PLAYERBOX]), 'hotcues')
save(shot('14_beat_jump_page1.png', PERFORM, [PLAYERBOX]), 'beatjump')
save(shot('17_key_shift.png', PERFORM, [PLAYERBOX]), 'keyshift')
save(shot('27_track_filter_bpm_key.png', (0, 0, 800, 302)), 'filter')
save(shot('11_shortcut_screen.png', (0, 0, 800, 302)), 'shortcut')
save(shot('33_bpm_two_decimals.png', (95, 166, 800, 462), [(636, 100, 800, 230)]), 'tweaks')   # detail waveform .. overview:
                                    # BPM 120.14 (two decimals), QUANTIZE : 1, SYNC - INST.D.; CUE/LOOP CALL arrows (cut by the top) out

# waveform colours: MONO / RGB / 3BAND bands stacked, each with its name
FEAT_SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'feat_src')


def mono4(box):
    """the MONO band in 4 vertical sections over the same waveform columns (a passage without hot cue or beat jump
    flags): stock blue | yellow (screenshot 34) | purple | green; the blue / purple / green captures are in web/feat_src"""
    cap = lambda c: Image.open(os.path.join(FEAT_SRC, 'mono_' + c + '.png')).convert('RGB').crop(box)
    srcs = [cap('blue'), shot('34_mono_waveform_yellow.png', box), cap('purple'), cap('green')]
    out = srcs[0].copy()
    for i in range(1, 4):
        x0 = round(i * out.width / 4)
        out.paste(srcs[i].crop((x0, 0, out.width, out.height)), (x0, 0))
    return out


f = ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial Bold.ttf', 15)
bands = [(mono4, 'MONO'), ('07_waveform_rgb.png', 'RGB'), ('08_waveform_3band.png', '3BAND')]
w, h = WAVE[2] - WAVE[0], WAVE[3] - WAVE[1]
im = Image.new('RGB', (w, 3 * h + 4), (0, 0, 0))
d = ImageDraw.Draw(im)
for i, (n, label) in enumerate(bands):
    im.paste(n(WAVE) if callable(n) else shot(n, WAVE), (0, i * (h + 2)))
    tw = d.textlength(label, font=f)
    d.rounded_rectangle((6, i * (h + 2) + 6, 18 + tw, i * (h + 2) + 28), 4, fill=(0, 0, 0))
    d.text((12, i * (h + 2) + 8), label, font=f, fill=(235, 235, 235))
save(im, 'waveforms')
