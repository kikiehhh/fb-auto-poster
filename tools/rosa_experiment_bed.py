"""Original Beneran Bisa? underscore, no external samples. Python 3 standard library."""
import array
import math
import sys
import wave

RATE = 24000
BEAT = 60 / 104
NOTES = ((57, 60, 64, 67), (53, 57, 60, 64), (48, 55, 60, 64), (55, 59, 62, 65))


def pluck(t, note, decay, color=0.18):
    f = 440 * 2 ** ((note - 69) / 12)
    ph = 2 * math.pi * f * t
    return (math.sin(ph) + color * math.sin(2 * ph) + .035 * math.sin(4.02 * ph)) * min(1, t / .012) * math.exp(-decay * t)


def make(out, seconds=45):
    outbuf = array.array("h")
    for i in range(int(RATE * seconds)):
        t = i / RATE
        j = int(t / (BEAT / 2))
        bar = (j // 8) % len(NOTES)
        chord = NOTES[bar]
        eighth = j % 8
        dt = t - j * BEAT / 2
        pick = (1, 2, 0, 3, 2, 0, 1, 2)[eighth]
        x = .15 * pluck(dt, chord[pick] + 7, 14, .24)
        dtbar = t % (BEAT * 4)
        for delay in (0, 2.5 * BEAT):
            if dtbar >= delay:
                x += .23 * pluck(dtbar - delay, chord[0] - 12, 6, .12)
        if eighth % 2 == 0:
            x += .055 * pluck(dt, 39 if eighth in (0, 4) else 87, 34, .06)
        if bar == 3 and eighth == 6:
            x += .05 * pluck(dt, chord[2] + 12, 11, .1)
        gain = min(1, t / .12, (seconds - t) / .40)
        outbuf.append(round(max(-1, min(1, x * gain)) * 32767))
    if sys.byteorder != "little":
        outbuf.byteswap()
    with wave.open(out, "wb") as handle:
        handle.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
        handle.writeframes(outbuf.tobytes())


if __name__ == "__main__":
    make(sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 45)
