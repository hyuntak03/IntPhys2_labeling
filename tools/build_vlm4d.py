"""VLM4D 카메라 움직임 확인 페이지 (vlm4d.html) 의 영상 · 목록을 만든다.  python tools/build_vlm4d.py --items items.json --videos ROOT --tracks DIR [--workers 8] [--limit N]
영상 하나에 왼쪽 원본 | 오른쪽 CoTracker3 를 붙인다 (따로 재생하면 어긋날 수 있어서). 초록 = 함께 움직인 점 (배경으로 봄), 빨강 = 따로 움직인 점."""
import argparse, json, os
from concurrent.futures import ProcessPoolExecutor
import av, cv2, decord, numpy as np
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); W = 480
def run(x):
    a, it = x; out = os.path.join(HERE, "vlm4d", "clips", it["f"])
    if os.path.exists(out): return os.path.getsize(out)
    cv2.setNumThreads(1); d = np.load(os.path.join(a.tracks, it["video"][:-4] + ".npz")); tr, vi, t = d["tracks"], d["vis"], d["t"]; w, h = d["size"]
    vr = decord.VideoReader(os.path.join(a.videos, it["video"]), num_threads=1); fps = vr.get_avg_fps(); st = 2 if fps > 20 else 1
    ins = vi & (tr[..., 0] >= 0) & (tr[..., 0] < w) & (tr[..., 1] >= 0) & (tr[..., 1] < h); ok = np.ones(ins.shape, bool)
    for k in range(len(tr) - 1):                                  # eval/camera_motion/direction.py 와 같은 RANSAC
        g = np.where(ins[k] & ins[k + 1])[0]
        if len(g) < 12: continue
        cv2.setRNGSeed(0); M, I = cv2.estimateAffinePartial2D(tr[k, g], tr[k + 1, g], method=cv2.RANSAC, ransacReprojThreshold=1.0)
        if M is not None: ok[k + 1, g] = I.ravel() > 0
    H = int(round(h * W / w / 2)) * 2; s = np.array([W / w, H / h]); P = tr * s; F = np.arange(0, min(len(vr), t[-1] + 1), st); tmp = out + ".tmp.mp4"
    with av.open(tmp, "w", options={"movflags": "faststart"}) as c:
        o = c.add_stream("libx264", rate=round(fps / st), options={"crf": str(a.crf), "preset": "slow", "threads": "1"}); o.width, o.height, o.pix_fmt = 2 * W, H, "yuv420p"
        for i in F:
            L = cv2.resize(vr[int(i)].asnumpy(), (W, H), interpolation=cv2.INTER_AREA); r = L.copy()
            k = min(int(np.searchsorted(t, i, "right")) - 1, len(t) - 1); n = min(k + 1, len(t) - 1); u = 0 if n == k else (i - t[k]) / (t[n] - t[k])
            for j in np.where(ins[k] & ins[n])[0][::2]:
                q = P[k, j] * (1 - u) + P[n, j] * u; col = (40, 235, 70) if ok[n, j] and ok[k, j] else (255, 50, 50); b = [P[m, j] for m in range(max(0, k - 3), k + 1) if ins[m, j]] + [q]
                cv2.polylines(r, [np.round(np.array(b) * 8).astype(np.int32)], False, col, 1, cv2.LINE_AA, 3); cv2.circle(r, tuple(int(round(z)) for z in q), 2, col, -1, cv2.LINE_AA)
            for p in o.encode(av.VideoFrame.from_ndarray(np.hstack([L, r]), format="rgb24")): c.mux(p)
        for p in o.encode(): c.mux(p)
    os.replace(tmp, out); return os.path.getsize(out)
if __name__ == "__main__":
    p = argparse.ArgumentParser(); [p.add_argument("--" + k, required=True) for k in ("items", "videos", "tracks")]
    p.add_argument("--workers", type=int, default=8); p.add_argument("--limit", type=int); p.add_argument("--crf", type=int, default=30); a = p.parse_args()
    I = json.load(open(a.items)); os.makedirs(os.path.join(HERE, "vlm4d", "clips"), exist_ok=True)
    with ProcessPoolExecutor(a.workers) as ex: S = list(ex.map(run, [(a, x) for x in I[:a.limit]]))
    open(os.path.join(HERE, "data", "manifest_vlm4d.js"), "w").write("// tools/build_vlm4d.py 가 만든 파일. 직접 고치지 말 것.\nwindow.VLM4D = " + json.dumps([{k: v for k, v in x.items() if k != "video"} for x in I], ensure_ascii=False, separators=(",", ":")) + ";\n")
    print(len(S), "편", round(sum(S) / 1e6, 1), "MB")
