# Rhythm Boundary Explorer

An interactive audio+visual tool for exploring **perceptual boundaries** in ABA rhythm sequences.

## What is this?

Given a repeating ABA ABA… three-note onset pattern (two alternating tones), two parameters govern the rhythmic structure:

- **α (alpha)** — IOI ratio (short interval / long interval), range 0.1–0.9
- **Tempo** — base rate in BPM, range 60–200

Depending on where you are in (α, tempo) space, the same physical pattern is perceived as four qualitatively distinct rhythms:

| Zone | α range | Description |
|------|---------|-------------|
| **Streaming** | α < threshold, BPM > 110 | A and B streams perceptually separate into two independent melodies |
| **Galloping** | α < 0.38 | Long-Short-Long — sounds like galloping hooves |
| **Isochronous** | 0.38 < α < 0.62 | Uniform beat — feels like an even metronome |
| **Tapping** | α > 0.62 | Short-Long-Short — clicky, tap-like rhythm |

The phase diagram on the right shows all four regions simultaneously. A yellow dot marks your current position. Move it with the keyboard and hear the perception shift in real time.

## Install

```bash
pip install pygame numpy
```

## Run

```bash
python main.py
```

## Controls

| Key | Action |
|-----|--------|
| `←` / `→` | Decrease / Increase α by 0.01 |
| `↑` / `↓` | Increase / Decrease BPM by 5 |
| `SHIFT` + arrows | Fast adjust (×5) |
| `SPACE` | Pause / Resume playback |
| `R` | Reset to center (α=0.5, BPM=120) |
| `T` | Toggle trajectory trail |

## Theoretical background

The perceptual zones and boundary curves are based on:

> **Anstis, S., & Saida, S. (1985).** Adaptation to auditory streaming of frequency-modulated tones. *Journal of Experimental Psychology: Human Perception and Performance, 11*(3), 257–271.

The key finding: when α deviates sufficiently from 0.5 (equal subdivision), listeners stop hearing ABA as a single rhythmic unit and begin hearing separate streams. The streaming threshold itself is tempo-dependent — faster rates push the boundary to higher α values, making streaming easier to induce. The dashed white curves in the phase diagram approximate these empirical boundaries.
