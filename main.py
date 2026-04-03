"""
Rhythm Boundary Explorer
Interactive audio+visual tool for exploring perceptual boundaries in ABA rhythm sequences.
Based on Anstis & Saida (1985) and related literature.
"""

import pygame
import numpy as np
import math
import collections
import sys

# ── Constants ────────────────────────────────────────────────────────────────
WINDOW_W, WINDOW_H = 900, 700
PANEL_W = 360
PHASE_SIZE = 500
PHASE_X = PANEL_W + (WINDOW_W - PANEL_W - PHASE_SIZE) // 2
PHASE_Y = (WINDOW_H - PHASE_SIZE) // 2

SAMPLE_RATE = 44100
TONE_DURATION = 0.020  # 20ms

ALPHA_MIN, ALPHA_MAX = 0.10, 0.90
BPM_MIN, BPM_MAX = 60, 200

FPS = 60

# Colors
BG_COLOR        = (26,  26,  46)
PANEL_BG        = (22,  22,  40)
PHASE_BG        = (22,  33,  62)
COL_STREAMING   = (0,   180, 216, 32)
COL_GALLOPING   = (247, 127,   0, 32)
COL_ISOCHRONOUS = (6,   214, 160, 32)
COL_TAPPING     = (155,  93, 229, 32)
COL_BOUNDARY    = (255, 255, 255, 128)
COL_DOT         = (255, 214,  10)
COL_DOT_GLOW    = (255, 214,  10, 60)
COL_TRACE       = (255, 214,  10)
COL_TEXT        = (220, 220, 235)
COL_DIM         = (120, 120, 140)

ZONE_COLORS_SOLID = {
    "STREAMING":   (0,   180, 216),
    "GALLOPING":   (247, 127,   0),
    "ISOCHRONOUS": (6,   214, 160),
    "TAPPING":     (155,  93, 229),
}

ZONE_DESC = {
    "STREAMING":   ("A和B流分离", "你正在听两条独立的旋律"),
    "GALLOPING":   ("Long-Short-Long", "像马蹄声的奔腾节奏"),
    "ISOCHRONOUS": ("均匀等时", "感觉是规律的节拍"),
    "TAPPING":     ("Short-Long-Short", "点击感节奏"),
}


# ── Audio synthesis ──────────────────────────────────────────────────────────

def make_tone(freq: float, duration: float = TONE_DURATION,
              sample_rate: int = SAMPLE_RATE) -> pygame.mixer.Sound:
    n = int(sample_rate * duration)
    t = np.linspace(0, duration, n, endpoint=False)
    wave = np.sin(2 * np.pi * freq * t)
    # Fast exponential decay envelope
    decay = np.exp(-t / (duration * 0.3))
    wave = wave * decay
    # Fade out last 10% to avoid click
    fade_len = max(1, n // 10)
    wave[-fade_len:] *= np.linspace(1, 0, fade_len)
    # Scale to int16
    wave = (wave * 28000).astype(np.int16)
    # pygame mono sound needs shape (n,) → need stereo for some systems
    # Use make_sound with a 2D array (n, channels)
    stereo = np.column_stack([wave, wave])
    sound = pygame.sndarray.make_sound(stereo)
    return sound


# ── Perceptual zone logic ─────────────────────────────────────────────────────

def streaming_threshold(bpm: float) -> float:
    return 0.25 + 0.08 * math.exp(-(bpm - 80) / 60)


def get_perceptual_zone(alpha: float, bpm: float):
    thr = streaming_threshold(bpm)
    if alpha < thr and bpm > 110:
        return "STREAMING"
    elif alpha < 0.38:
        return "GALLOPING"
    elif alpha < 0.62:
        return "ISOCHRONOUS"
    else:
        return "TAPPING"


# ── Coordinate mapping ────────────────────────────────────────────────────────

def alpha_to_px(alpha: float) -> int:
    t = (alpha - ALPHA_MIN) / (ALPHA_MAX - ALPHA_MIN)
    return PHASE_X + int(t * PHASE_SIZE)


def bpm_to_py(bpm: float) -> int:
    t = (bpm - BPM_MIN) / (BPM_MAX - BPM_MIN)
    return PHASE_Y + PHASE_SIZE - int(t * PHASE_SIZE)


def px_to_alpha(px: int) -> float:
    t = (px - PHASE_X) / PHASE_SIZE
    return ALPHA_MIN + t * (ALPHA_MAX - ALPHA_MIN)


def py_to_bpm(py: int) -> float:
    t = (PHASE_Y + PHASE_SIZE - py) / PHASE_SIZE
    return BPM_MIN + t * (BPM_MAX - BPM_MIN)


# ── Progress bar ─────────────────────────────────────────────────────────────

def draw_bar(surf, x, y, w, h, value, vmin, vmax, color):
    pygame.draw.rect(surf, (50, 50, 70), (x, y, w, h), border_radius=3)
    fill = int((value - vmin) / (vmax - vmin) * w)
    if fill > 0:
        pygame.draw.rect(surf, color, (x, y, fill, h), border_radius=3)
    pygame.draw.rect(surf, (80, 80, 100), (x, y, w, h), 1, border_radius=3)


# ── Main application ──────────────────────────────────────────────────────────

class App:
    def __init__(self):
        pygame.init()
        pygame.mixer.init(frequency=SAMPLE_RATE, size=-16, channels=2, buffer=512)

        self.screen = pygame.display.set_mode((WINDOW_W, WINDOW_H))
        pygame.display.set_caption("Rhythm Boundary Explorer")
        self.clock = pygame.time.Clock()

        # Fonts
        self.font_title  = pygame.font.SysFont("monospace", 20, bold=True)
        self.font_zone   = pygame.font.SysFont("monospace", 28, bold=True)
        self.font_label  = pygame.font.SysFont("monospace", 15)
        self.font_small  = pygame.font.SysFont("monospace", 13)
        self.font_key    = pygame.font.SysFont("monospace", 12)

        # State
        self.alpha   = 0.50
        self.bpm     = 120.0
        self.paused  = False
        self.show_trace = True

        self.zone = get_perceptual_zone(self.alpha, self.bpm)
        self.prev_zone = self.zone

        # Rhythm engine
        self.next_beat_ms = pygame.time.get_ticks() + 200
        self.beat_is_A    = True          # True = next sound is A
        # Pending parameter changes (applied after current cycle ends)
        self.pending_alpha = self.alpha
        self.pending_bpm   = self.bpm
        self._cycle_start_ms = self.next_beat_ms

        # Sounds
        self.sound_A = make_tone(440)
        self.sound_B = make_tone(528)

        # Trace
        self.trace: collections.deque = collections.deque(maxlen=50)

        # Boundary flash
        self.flash_msg   = ""
        self.flash_until = 0          # ticks
        self.flash_color = (255, 255, 255)
        self.border_flash_until = 0

        # Pre-render phase diagram surfaces
        self._phase_bg_surf = self._render_phase_bg()

    # ── Phase background (static, rendered once) ─────────────────────────────

    def _render_phase_bg(self) -> pygame.Surface:
        surf = pygame.Surface((PHASE_SIZE, PHASE_SIZE), pygame.SRCALPHA)
        surf.fill(PHASE_BG)

        # Draw filled region surfaces with per-pixel alpha
        region_surf = pygame.Surface((PHASE_SIZE, PHASE_SIZE), pygame.SRCALPHA)

        for py_row in range(PHASE_SIZE):
            bpm_val = BPM_MIN + (PHASE_SIZE - py_row) / PHASE_SIZE * (BPM_MAX - BPM_MIN)
            thr = streaming_threshold(bpm_val)
            for px_col in range(PHASE_SIZE):
                a_val = ALPHA_MIN + px_col / PHASE_SIZE * (ALPHA_MAX - ALPHA_MIN)
                z = get_perceptual_zone(a_val, bpm_val)
                if z == "STREAMING":
                    region_surf.set_at((px_col, py_row), COL_STREAMING)
                elif z == "GALLOPING":
                    region_surf.set_at((px_col, py_row), COL_GALLOPING)
                elif z == "ISOCHRONOUS":
                    region_surf.set_at((px_col, py_row), COL_ISOCHRONOUS)
                else:
                    region_surf.set_at((px_col, py_row), COL_TAPPING)

        surf.blit(region_surf, (0, 0))

        # Threshold curves (dashed white lines)
        # 1. Galloping→Streaming boundary (curved)
        pts_gs = []
        for bpm_v in range(60, 201, 2):
            a_thr = streaming_threshold(bpm_v)
            if ALPHA_MIN <= a_thr <= ALPHA_MAX:
                px = int((a_thr - ALPHA_MIN) / (ALPHA_MAX - ALPHA_MIN) * PHASE_SIZE)
                py = PHASE_SIZE - int((bpm_v - BPM_MIN) / (BPM_MAX - BPM_MIN) * PHASE_SIZE)
                pts_gs.append((px, py))

        # Draw dashed
        dash_len = 8
        for i in range(0, len(pts_gs) - 1, 2):
            pygame.draw.line(surf, (255, 255, 255, 140),
                             pts_gs[i], pts_gs[min(i + 1, len(pts_gs) - 1)], 2)

        # 2. Galloping→Isochronous: α = 0.38 vertical line
        px38 = int((0.38 - ALPHA_MIN) / (ALPHA_MAX - ALPHA_MIN) * PHASE_SIZE)
        for y in range(0, PHASE_SIZE, dash_len * 2):
            y2 = min(y + dash_len, PHASE_SIZE)
            pygame.draw.line(surf, (255, 255, 255, 140), (px38, y), (px38, y2), 2)

        # 3. Isochronous→Tapping: α = 0.62 vertical line
        px62 = int((0.62 - ALPHA_MIN) / (ALPHA_MAX - ALPHA_MIN) * PHASE_SIZE)
        for y in range(0, PHASE_SIZE, dash_len * 2):
            y2 = min(y + dash_len, PHASE_SIZE)
            pygame.draw.line(surf, (255, 255, 255, 140), (px62, y), (px62, y2), 2)

        # Axis labels
        font = pygame.font.SysFont("monospace", 11)
        # X axis: α values
        for a_tick in [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]:
            px = int((a_tick - ALPHA_MIN) / (ALPHA_MAX - ALPHA_MIN) * PHASE_SIZE)
            pygame.draw.line(surf, (100, 100, 120), (px, PHASE_SIZE - 6), (px, PHASE_SIZE), 1)
            lbl = font.render(f"{a_tick:.1f}", True, (120, 120, 140))
            surf.blit(lbl, (px - lbl.get_width() // 2, PHASE_SIZE - 16))

        # Y axis: BPM values
        for bpm_tick in [60, 80, 100, 120, 140, 160, 180, 200]:
            py = PHASE_SIZE - int((bpm_tick - BPM_MIN) / (BPM_MAX - BPM_MIN) * PHASE_SIZE)
            pygame.draw.line(surf, (100, 100, 120), (0, py), (6, py), 1)
            lbl = font.render(str(bpm_tick), True, (120, 120, 140))
            surf.blit(lbl, (8, py - lbl.get_height() // 2))

        # Axis titles
        xtitle = font.render("α (IOI ratio)", True, (160, 160, 180))
        surf.blit(xtitle, (PHASE_SIZE // 2 - xtitle.get_width() // 2, PHASE_SIZE - 30))

        return surf

    # ── Rhythm engine ─────────────────────────────────────────────────────────

    def _period_ms(self, bpm: float) -> float:
        return 60000.0 / bpm

    def _schedule_next(self, now_ms: int):
        T = self._period_ms(self.alpha)
        if self.beat_is_A:
            interval = self.alpha * T           # short: A→B
        else:
            interval = (1 - self.alpha) * T     # long:  B→A
            # End of cycle — apply pending params
            self.alpha = self.pending_alpha
            self.bpm   = self.pending_bpm

        self.next_beat_ms = now_ms + int(interval)
        self.beat_is_A = not self.beat_is_A

    def _tick_rhythm(self, now_ms: int):
        if self.paused:
            # Push beat forward while paused
            self.next_beat_ms = now_ms + 100
            return
        if now_ms >= self.next_beat_ms:
            if self.beat_is_A:
                self.sound_A.play()
            else:
                self.sound_B.play()
            self._schedule_next(now_ms)

    # ── Drawing ───────────────────────────────────────────────────────────────

    def _draw_panel(self, now_ms: int):
        # Panel background
        pygame.draw.rect(self.screen, PANEL_BG, (0, 0, PANEL_W, WINDOW_H))
        pygame.draw.line(self.screen, (60, 60, 80), (PANEL_W, 0), (PANEL_W, WINDOW_H), 1)

        x0, y = 24, 30

        # Title
        title = self.font_title.render("🎵 Rhythm Boundary Explorer", True, COL_TEXT)
        self.screen.blit(title, (x0, y))
        y += 36

        pygame.draw.line(self.screen, (60, 60, 80), (x0, y), (PANEL_W - x0, y), 1)
        y += 16

        # Zone name
        zone_color = ZONE_COLORS_SOLID.get(self.zone, (200, 200, 200))
        zone_lbl = self.font_zone.render(f"◆ {self.zone} ◆", True, zone_color)
        self.screen.blit(zone_lbl, (x0, y))
        y += 44

        # Zone description
        desc1, desc2 = ZONE_DESC[self.zone]
        d1 = self.font_small.render(desc1, True, (180, 180, 200))
        d2 = self.font_small.render(desc2, True, (150, 150, 170))
        self.screen.blit(d1, (x0, y));      y += 18
        self.screen.blit(d2, (x0, y));      y += 30

        pygame.draw.line(self.screen, (60, 60, 80), (x0, y), (PANEL_W - x0, y), 1)
        y += 20

        # α bar
        lbl = self.font_label.render(f"α (IOI ratio):  {self.alpha:.2f}", True, COL_TEXT)
        self.screen.blit(lbl, (x0, y));  y += 20
        draw_bar(self.screen, x0, y, PANEL_W - x0 * 2, 14,
                 self.alpha, ALPHA_MIN, ALPHA_MAX, COL_DOT)
        y += 28

        # BPM bar
        lbl2 = self.font_label.render(f"Tempo (BPM):  {int(self.bpm):3d}", True, COL_TEXT)
        self.screen.blit(lbl2, (x0, y));  y += 20
        draw_bar(self.screen, x0, y, PANEL_W - x0 * 2, 14,
                 self.bpm, BPM_MIN, BPM_MAX, (100, 200, 255))
        y += 36

        pygame.draw.line(self.screen, (60, 60, 80), (x0, y), (PANEL_W - x0, y), 1)
        y += 16

        # Keyboard help
        keys = [
            ("←/→",         "α  -/+ 0.01"),
            ("↑/↓",         "BPM  -/+ 5"),
            ("SHIFT+arrows", "快速调整 ×5"),
            ("SPACE",        "暂停 / 继续"),
            ("R",            "重置到中心"),
            ("T",            "轨迹开/关"),
        ]
        hdr = self.font_small.render("键盘控制：", True, COL_DIM)
        self.screen.blit(hdr, (x0, y));  y += 18
        for key, desc in keys:
            ks = self.font_key.render(f"  {key:<16} {desc}", True, (140, 140, 160))
            self.screen.blit(ks, (x0, y));  y += 16

        y += 10
        # Pause indicator
        if self.paused:
            ps = self.font_label.render("[ PAUSED ]", True, (255, 100, 100))
            self.screen.blit(ps, (x0, y)); y += 20

        # Trace toggle
        tr_col = (100, 200, 100) if self.show_trace else COL_DIM
        ts = self.font_small.render(f"轨迹: {'ON' if self.show_trace else 'OFF'}", True, tr_col)
        self.screen.blit(ts, (x0, y))

    def _draw_phase(self, now_ms: int):
        # Static background
        self.screen.blit(self._phase_bg_surf, (PHASE_X, PHASE_Y))

        # Border (flash effect)
        border_col = (255, 255, 255)
        border_w = 1
        if now_ms < self.border_flash_until:
            t = 1 - (self.border_flash_until - now_ms) / 400.0
            r = int(self.flash_color[0] * (1 - t) + 255 * t)
            g = int(self.flash_color[1] * (1 - t))
            b = int(self.flash_color[2] * (1 - t))
            border_col = (max(0,min(255,r)), max(0,min(255,g)), max(0,min(255,b)))
            border_w = 3
        pygame.draw.rect(self.screen, border_col,
                         (PHASE_X - 1, PHASE_Y - 1, PHASE_SIZE + 2, PHASE_SIZE + 2),
                         border_w)

        # Trace
        if self.show_trace and len(self.trace) > 1:
            pts = list(self.trace)
            for i in range(1, len(pts)):
                alpha_fade = int(255 * (i / len(pts)) * 0.6)
                col = (*COL_TRACE, alpha_fade)
                # draw_aaline doesn't support alpha, use surface approach
                px1, py1 = alpha_to_px(pts[i-1][0]), bpm_to_py(pts[i-1][1])
                px2, py2 = alpha_to_px(pts[i][0]),   bpm_to_py(pts[i][1])
                pygame.draw.line(self.screen, COL_TRACE, (px1, py1), (px2, py2), 1)

        # Current position dot with glow
        cx = alpha_to_px(self.alpha)
        cy = bpm_to_py(self.bpm)

        # Glow rings
        glow_surf = pygame.Surface((60, 60), pygame.SRCALPHA)
        for r, a in [(28, 15), (22, 25), (16, 40)]:
            pygame.draw.circle(glow_surf, (*COL_DOT, a), (30, 30), r)
        self.screen.blit(glow_surf, (cx - 30, cy - 30))

        # Dot
        pygame.draw.circle(self.screen, COL_DOT, (cx, cy), 12)
        pygame.draw.circle(self.screen, (255, 255, 255), (cx, cy), 12, 2)

        # Axis labels outside phase area
        ax = self.font_small.render("α →", True, COL_DIM)
        self.screen.blit(ax, (PHASE_X + PHASE_SIZE - ax.get_width() - 4,
                               PHASE_Y + PHASE_SIZE + 4))
        bpmlbl = self.font_small.render("BPM ↑", True, COL_DIM)
        # Rotated label (draw normally, position to left)
        self.screen.blit(bpmlbl, (PHASE_X - bpmlbl.get_width() - 6, PHASE_Y + 4))

    def _draw_flash(self, now_ms: int):
        if now_ms >= self.flash_until:
            return
        t = 1.0 - (self.flash_until - now_ms) / 1500.0
        alpha_val = int(255 * (1.0 - t) * 2)
        alpha_val = max(0, min(255, alpha_val if t < 0.5 else int(255 * (1.0 - t) * 2)))

        zone_color = ZONE_COLORS_SOLID.get(self.zone, (255, 255, 255))
        msg_surf = self.font_zone.render(self.flash_msg, True, zone_color)
        rect = msg_surf.get_rect(center=(WINDOW_W // 2, WINDOW_H // 2 - 20))

        bg = pygame.Surface((rect.w + 40, rect.h + 20), pygame.SRCALPHA)
        bg.fill((0, 0, 0, min(180, alpha_val)))
        self.screen.blit(bg, (rect.x - 20, rect.y - 10))
        self.screen.blit(msg_surf, rect)

    def _draw_window_bg(self):
        self.screen.fill(BG_COLOR)
        # Phase area outer glow
        glow = pygame.Surface((PHASE_SIZE + 20, PHASE_SIZE + 20), pygame.SRCALPHA)
        glow.fill((0, 0, 0, 0))
        pygame.draw.rect(glow, (50, 80, 120, 30),
                         (0, 0, PHASE_SIZE + 20, PHASE_SIZE + 20), border_radius=8)
        self.screen.blit(glow, (PHASE_X - 10, PHASE_Y - 10))

    # ── Input handling ────────────────────────────────────────────────────────

    def handle_events(self):
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return False
            if event.type == pygame.KEYDOWN:
                self._handle_key(event)
        return True

    def _handle_key(self, event):
        shift = event.mod & pygame.KMOD_SHIFT
        step_a = 0.05 if shift else 0.01
        step_b = 25.0 if shift else 5.0

        if event.key == pygame.K_LEFT:
            self.pending_alpha = max(ALPHA_MIN, self.pending_alpha - step_a)
        elif event.key == pygame.K_RIGHT:
            self.pending_alpha = min(ALPHA_MAX, self.pending_alpha + step_a)
        elif event.key == pygame.K_DOWN:
            self.pending_bpm = max(BPM_MIN, self.pending_bpm - step_b)
        elif event.key == pygame.K_UP:
            self.pending_bpm = min(BPM_MAX, self.pending_bpm + step_b)
        elif event.key == pygame.K_SPACE:
            self.paused = not self.paused
        elif event.key == pygame.K_r:
            self.pending_alpha = 0.50
            self.pending_bpm   = 120.0
        elif event.key == pygame.K_t:
            self.show_trace = not self.show_trace
            if not self.show_trace:
                self.trace.clear()

    # ── Zone change detection ─────────────────────────────────────────────────

    def _check_zone_change(self, now_ms: int):
        new_zone = get_perceptual_zone(self.alpha, self.bpm)
        if new_zone != self.zone:
            self.prev_zone = self.zone
            self.zone = new_zone
            self.flash_msg = f"→ Entering {self.zone} zone"
            self.flash_until = now_ms + 1500
            self.border_flash_until = now_ms + 400
            self.flash_color = ZONE_COLORS_SOLID[self.zone]

    # ── Main loop ─────────────────────────────────────────────────────────────

    def run(self):
        running = True
        trace_timer = 0

        while running:
            now_ms = pygame.time.get_ticks()

            running = self.handle_events()

            # Rhythm
            self._tick_rhythm(now_ms)

            # Zone check
            self._check_zone_change(now_ms)

            # Trace update (every ~100ms)
            if now_ms - trace_timer > 100:
                self.trace.append((self.alpha, self.bpm))
                trace_timer = now_ms

            # Draw
            self._draw_window_bg()
            self._draw_panel(now_ms)
            self._draw_phase(now_ms)
            self._draw_flash(now_ms)

            pygame.display.flip()
            self.clock.tick(FPS)

        pygame.quit()
        sys.exit()


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    app = App()
    app.run()
