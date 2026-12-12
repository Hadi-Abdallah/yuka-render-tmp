# The clip's sound, as the filming phone's own microphones would have it: a quiet room, the laptop's
# fan, the hand on the phone (from the camera's own motion) and, when the notification lights the phone
# on its stand, its vibration buzzing against the stand. Everything is synthesised here (seeded, so the
# same every run); nothing is sampled from anywhere.
#   python3 make_sound.py [out.wav]      (default sound.wav; reads tex/camera-frames.json)
# Mux:  ffmpeg -i video.mp4 -i sound.wav -c:v copy -c:a aac -b:a 160k -shortest out.mp4
import json, os, sys, wave
import numpy as np

SR = 48000
FPS = 24
D = os.path.dirname(os.path.abspath(__file__))
WAKE_S = 20.8                       # filmed_look.py: the phone lights up here
LAPTOP = np.array([0.0, 1.485, 1.2]); PHONE = np.array([0.808, -2.284, 0.77])   # scene units (10 cm)
rng = np.random.default_rng(20261211)

cam = json.load(open(os.path.join(D, 'tex/camera-frames.json')))
frames = sorted(int(k) for k in cam['pose'])
if 'phone' in cam:
    PHONE = np.array(cam['phone'])
pose = np.array([cam['pose'][str(f)] for f in frames])          # x y z, euler x y z
N = int(round((frames[-1]+1)/FPS*SR)); t = np.arange(N)/SR

def at_audio(v):
    """per-frame values -> per-sample (frame f is shown at t = f/FPS)"""
    return np.interp(t, np.array(frames)/FPS, v)

def shaped(n, fn):
    """noise with the spectrum |fn(freq)|"""
    X = np.fft.rfft(rng.standard_normal(n)); f = np.fft.rfftfreq(n, 1/SR)
    y = np.fft.irfft(X*fn(np.maximum(f, 1.0)), n)
    return y/np.sqrt(np.mean(y**2))

def band(x, lo, hi):
    X = np.fft.rfft(x); f = np.fft.rfftfreq(len(x), 1/SR)
    w = 1/np.sqrt(1+(lo/np.maximum(f, 1))**4)/np.sqrt(1+(f/hi)**4)
    return np.fft.irfft(X*w, len(x))

def db(v): return 10**(v/20)

def smooth(x, sec):
    k = max(1, int(sec*FPS)); w = np.hanning(2*k+1); w /= w.sum()
    return np.convolve(np.pad(x, k, mode='edge'), w, 'valid')

# ---- room tone: soft broadband air, more of it low down; each mic hears it a little differently
common = shaped(N, lambda f: 1/np.sqrt(f)*(1+(90/f)**1.5)**0.5*1/(1+(f/9000)**2))
room = [0.8*common+0.6*shaped(N, lambda f: 1/np.sqrt(f)/(1+(f/9000)**2)) for _ in range(2)]
room = [r*db(-53)/np.sqrt(np.mean(r**2)) for r in room]

# a car passing far outside, once
car = band(shaped(N, lambda f: 1/f), 60, 900)
env = np.exp(-((t-31.5)/3.2)**2)
car = car/np.sqrt(np.mean(car**2))*env*db(-60)

# ---- laptop fan: a soft whoosh with a faint blade tone that drifts, louder near the laptop
dist_l = np.linalg.norm(pose[:, :3]-LAPTOP, axis=1)*0.1          # metres
g_fan = at_audio(np.clip(0.55/dist_l, 0.05, 1.0))
drift = 1+0.006*np.sin(2*np.pi*t/7.3)+0.003*np.sin(2*np.pi*t/2.9)
ph = 2*np.pi*np.cumsum(212*drift)/SR
fan = band(shaped(N, lambda f: 1/np.sqrt(f)), 300, 3500)*db(-63)
fan += (0.25*np.sin(ph)+0.12*np.sin(2*ph+0.7))*db(-63)
fan *= g_fan*(1+0.08*np.sin(2*np.pi*t/4.1))

# ---- the hand: low thumps when the phone is moved, a little skin/case rub while it pans
p = pose.copy(); p[:, 3:] = np.unwrap(p[:, 3:], axis=0)
vel = np.gradient(p, axis=0)*FPS
acc = np.gradient(vel, axis=0)*FPS
ang_acc = np.linalg.norm(acc[:, 3:], axis=1); lin_acc = np.linalg.norm(acc[:, :3], axis=1)*0.1
ang_vel = np.linalg.norm(vel[:, 3:], axis=1)
jolt = smooth(ang_acc/np.percentile(ang_acc, 95)+lin_acc/np.percentile(lin_acc, 95)+1e-6, 0.12)
rumble = band(rng.standard_normal(N), 25, 180)
rumble = rumble/np.sqrt(np.mean(rumble**2))*at_audio(np.clip(jolt, 0, 3))*db(-58)
rub = band(rng.standard_normal(N), 1200, 6000)
rub = rub/np.sqrt(np.mean(rub**2))*at_audio(np.clip(smooth(ang_vel/np.percentile(ang_vel, 98), 0.3), 0, 1.2)**2)*db(-66)
sc = band(rng.standard_normal(N), 2, 12); rub *= np.clip(1+0.8*sc/sc.std(), 0, None)   # little scuffs
rub = np.clip(rub, -db(-50), db(-50))

# ---- the notification: the phone's motor buzzing, and the phone chattering on its stand
def buzz(t0):
    out = np.zeros(N); i0 = int(t0*SR)
    for s, d in ((0.0, 0.34), (0.50, 0.30)):                    # two pulses
        n = int((d+0.08)*SR); tt = np.arange(n)/SR
        e = np.clip(tt/0.012, 0, 1)*np.clip((d-tt)/0.045+1, 0, 1)**2
        f0 = 171+4*np.exp(-tt/0.05)                               # spins up a touch high
        ph = 2*np.pi*np.cumsum(f0)/SR
        x = np.sin(ph)                                            # displacement of the phone
        tone = (x+0.45*np.sin(2*ph+0.4)+0.22*np.sin(3*ph+1.1)+0.10*np.sin(5*ph))*e
        hit = np.maximum(x*e-0.55, 0)**1.5                        # the stand's contact: it slaps at every peak
        chatter = band(hit*rng.uniform(0.6, 1.4, n), 900, 7000)*15
        k = i0+int(s*SR)
        out[k:k+n] += tone+chatter[:min(n, N-k)]
    # the desk carries a little of it too
    return out+0.6*band(out, 60, 400)

dist_p = np.linalg.norm(pose[:, :3]-PHONE, axis=1)*0.1
g_ph = np.clip(0.35/dist_p[int(WAKE_S*FPS)], 0.1, 1.0)
vib = buzz(WAKE_S-0.03)*db(-25)*g_ph

# ---- the two microphones (bottom and top of the filming phone): a few cm apart, so the buzz and the
# fan arrive a few samples apart; room noise is already partly independent per mic
def delay(x, s):
    s = int(s); return np.concatenate([np.zeros(s), x[:len(x)-s]]) if s > 0 else x
mix = []
for ch, (dv, dfn) in enumerate(((0, 3), (5, 0))):
    y = room[ch]+car+delay(vib, dv)+delay(fan, dfn)+rumble*(1.0 if ch == 0 else 0.8)+rub*(0.7 if ch == 0 else 1.0)
    mix.append(y)
mix = np.stack(mix, 1)

# phone recording: low cut, a gentle presence lift, slow AGC, a soft limiter
X = np.fft.rfft(mix, axis=0); f = np.fft.rfftfreq(N, 1/SR)[:, None]
X *= (f/80)**2/(1+(f/80)**2)                                     # 2nd-order high-pass ~80 Hz
X *= 1+0.25/(1+((f-3500)/1800)**2)
X *= 1/(1+(f/16000)**4)
mix = np.fft.irfft(X, N, axis=0)
blk = SR//FPS; e2 = np.mean(mix**2, 1); e2 = np.pad(e2, (0, -len(e2) % blk)).reshape(-1, blk).mean(1)
lvl = np.sqrt(smooth(e2[:len(frames)], 0.8))
agc = at_audio(np.clip(db(-47)/np.maximum(lvl, 1e-9), 0.7, 1.6)**0.5)
mix *= agc[:, None]*db(8)                                         # phone mic gain on a quiet room
pk = db(-6); mix = pk*np.tanh(mix/pk)
fade = np.clip(t/0.04, 0, 1)*np.clip((t[-1]-t)/0.04, 0, 1)
mix *= fade[:, None]
mix += rng.uniform(-0.5, 0.5, mix.shape)/32768+rng.uniform(-0.5, 0.5, mix.shape)/32768   # TPDF dither

out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(D, 'sound.wav')
with wave.open(out, 'wb') as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes(np.clip(np.round(mix*32767), -32768, 32767).astype('<i2').tobytes())
r = 20*np.log10(np.sqrt(np.mean(mix**2))+1e-12); p_ = 20*np.log10(np.abs(mix).max())
print(f'{out}: {N/SR:.2f} s, rms {r:.1f} dBFS, peak {p_:.1f} dBFS')
