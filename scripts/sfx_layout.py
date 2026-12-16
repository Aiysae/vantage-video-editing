#!/usr/bin/env python3
# /// script
# dependencies = ["numpy", "soundfile"]
# ///
"""按 storyboard.json 的 sfx 列表，从指定素材或 sound/library 排布 sfx.wav（48k/24bit 立体声）。
storyboard: {"scenes":[{"sfx":[{"t":12.34,"cat":"pop","pan":-0.15,"gain":null}, ...]}, ...]}
  t = 成片时间（视觉峰值帧）；gain = 相对人声的 dB（null 用 sfx-map 默认）
  file = 选中的 WAV，相对 storyboard 所在目录或绝对路径；offset = 起音相对视觉峰值的秒数
用法: uv run sfx_layout.py storyboard.json <library_dir> <duration_s> out.wav --voice vo.wav
  --voice: 对齐成片的独立人声轨。与口播重叠的音效按当地较轻人声定标，gain 至多 -18 dB；
  叠加后复核 400ms 窗口，必要时整体下调音效轨。电平检查不代替成片听审。"""
import argparse, json, random
from pathlib import Path
import numpy as np, soundfile as sf
ap = argparse.ArgumentParser(); ap.add_argument("sb"); ap.add_argument("lib"); ap.add_argument("dur", type=float); ap.add_argument("out"); ap.add_argument("--voice", required=True)
a = ap.parse_args(); lib = Path(a.lib); sb_dir = Path(a.sb).resolve().parent
cfg = json.load(open(Path(__file__).resolve().parent.parent / "sound/sfx-map.json"))["categories"]
SR = 48000
def rms_db(x): return 20*np.log10(np.sqrt((x**2).mean())+1e-12)
v, vsr = sf.read(a.voice, always_2d=True); vm = v.mean(1); h = int(vsr*0.4)
voice_windows = [(i/vsr, min(i+h, len(vm))/vsr, rms_db(vm[i:i+h])) for i in range(0, len(vm), h)]
if not voice_windows or max(w[2] for w in voice_windows) < -100:
    raise ValueError("--voice 需要有声且与成片时间线对齐的独立口播轨")
voice_floor = max(w[2] for w in voice_windows) - 25
voice_windows = [w for w in voice_windows if w[2] > voice_floor]
vref = float(np.median([w[2] for w in voice_windows])); print(f"voice reference RMS {vref:.1f} dBFS")
mix = np.zeros((int(a.dur*SR)+SR, 2), np.float32); rng = random.Random(7); last = {}; missing = set()
cues = []
for c in [c for s in json.load(open(a.sb))["scenes"] for c in s.get("sfx", [])]:
    if c["cat"] == "tick_roll":  # 连续计数：按 dur 展开成渐快渐弱的 tick 串
        d = c.get("dur", 1.2); t = 0.0; k = 0
        while t < d:
            g = (c.get("gain") if c.get("gain") is not None else cfg["tick_roll"]["gain"]) - 6*t/d
            cues.append({**c, "t": c["t"]+t, "gain": g}); k += 1; t += max(0.045, 0.11 - 0.008*k)
    else: cues.append(c)
def folder(cat): return cfg[cat]["files"].split("/")[1] if cat in cfg else cat
for c in sorted(cues, key=lambda c: c["t"]):
    cat = c["cat"]
    if c.get("file"):
        f = (sb_dir / c["file"]).resolve()
        if not f.is_file(): raise FileNotFoundError(f"指定音效文件不存在: {f}")
    else:
        files = sorted((lib/folder(cat)).glob("*.wav"))
        if not files: missing.add(cat); continue
        pool = [f for f in files if f != last.get(cat)] or files; f = rng.choice(pool); last[cat] = f
    x, sr = sf.read(f, always_2d=True, dtype="float32")
    if sr != SR:
        idx = np.arange(0, len(x), sr/SR); x = np.stack([np.interp(idx, np.arange(len(x)), x[:, k]) for k in range(x.shape[1])], 1)
    if x.shape[1] == 1: x = np.repeat(x, 2, 1)
    if cat == "tick_roll":  # 计数 tick 只取起音 60ms，避免长样本叠成噪声墙
        x = x[:int(0.06*SR)].copy(); fade = min(len(x), int(0.02*SR))
        if fade: x[-fade:] *= np.linspace(1, 0, fade)[:, None]
    if not len(x) or not np.any(x): raise ValueError(f"音效文件为空或静音: {f}")
    env = np.abs(x).mean(1); act = x[env > env.max()*0.1]
    gain = c.get("gain") if c.get("gain") is not None else cfg[cat]["gain"]
    off = c.get("offset")
    if off is None: off = cfg[cat]["offset"] if isinstance(cfg[cat]["offset"], (int, float)) else -len(x)/SR
    start = int(round((c["t"]+off)*SR))
    local_voice = [db for begin, end, db in voice_windows if begin < (start+len(x))/SR and end > max(0, start/SR)]
    ref = vref
    if local_voice:
        ref = min(vref, min(local_voice)); gain = min(gain, -18)
    x = x * 10**((ref + gain - rms_db(act)) / 20)
    pan = c.get("pan", 0); x = x * np.array([1-max(pan, 0), 1+min(pan, 0)], np.float32)
    p = max(0, start); src = max(0, -start); count = min(len(x)-src, len(mix)-p)
    if count > 0:
        mix[p:p+count] += x[src:src+count]
        print(f"{c['t']:.3f}s {cat}: {f.name}, gain {gain:.1f} dB, reference {ref:.1f} dBFS" + (" [voice protected]" if local_voice else ""))
# 同时出现的音效相加也要留出人声空间；整轨降增益避免窗口边界抽吸或爆音。
bus_gain = 0.0
for begin, end, db in voice_windows:
    segment = mix[int(begin*SR):min(int(end*SR), int(a.dur*SR))]
    if len(segment): bus_gain = min(bus_gain, db - 18 - rms_db(segment))
if bus_gain < 0:
    mix *= 10**(bus_gain/20); print(f"voice protection: sfx bus {bus_gain:.1f} dB")
peak = np.abs(mix).max()
if peak > 0.89: mix *= 0.89/peak; print("warning: sfx bus limited")
sf.write(a.out, mix[:int(a.dur*SR)], SR, subtype="PCM_24")
print(f"{len(cues)} cues -> {a.out}" + (f"  缺少素材类别: {sorted(missing)}" if missing else ""))
