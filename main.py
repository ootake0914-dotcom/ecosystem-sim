"""
Ecosystem Simulator - Pygame GUI (Rich visuals edition)
=========================================================
軽量さを保ったまま、ESP32版(ecosystem_sim.ino)寄りの見た目に近づけたバージョン。
- 加算合成のグロー(発光)レイヤー
- 個体ごとのフェードするトレイル(尻尾)
- 昼夜サイクルのグラデーション背景 + パララックスのプランクトン
- 回転する花びら状の植物
- 捕食者のレーザーサイト
- 捕食/死亡時のパーティクル演出とフラッシュ

操作:
  SPACE       : 一時停止 / 再開
  UP / DOWN   : 1フレームあたりのシミュレーションステップ数(早送り)
  T           : 軌跡表示のON/OFF
  L           : グロー/レーザー表示のON/OFF（さらに軽くしたい時用）
  G           : 統計グラフ(matplotlib)を保存
  R           : ワールドをリセット
  ESC / 閉じる: 終了
"""
import sys
import math
import random
import asyncio
from collections import deque

import pygame
import pygame.gfxdraw as gfx

import sim
from sim import World, Herbivore, Carnivore, ApexPredator, Decomposer

# ----------------------------------------------------------------------------
SCALE = 4
SIM_W, SIM_H = int(sim.WIDTH), int(sim.HEIGHT)
WIN_W, WIN_H = SIM_W * SCALE, SIM_H * SCALE
HUD_H = 28
FPS = 60
TRAIL_LEN = 12
MAX_PARTICLES = 220

# HTMLのモダンなカラーパレットを参考にした色設定
COLORS = {
    "herb": (0, 255, 255),       # Cyan
    "carn": (255, 50, 150),      # Pink
    "apex": (255, 215, 0),       # Gold
    "decomp": (150, 255, 50),    # Lime
    "plant": (150, 255, 150),    # Plant Cross
    "herb_infected": (180, 0, 255), # Toxic Purple
    "white": (255, 255, 255),
    "spore": (255, 100, 255),
    "garbage": (150, 150, 150),
}

VET_COLORS = {
    COLORS["herb"]: (50, 255, 50),     # -> Emerald Green
    COLORS["carn"]: (255, 0, 0),       # -> Blood Red
    COLORS["apex"]: (255, 255, 200),   # -> Platinum
    COLORS["decomp"]: (0, 150, 0),     # -> Deep Green
}

RADIUS = {Herbivore: 5, Carnivore: 6, ApexPredator: 8, Decomposer: 5}
TRAIL_SPECIES = (
    ("herbs", "herb"), ("carns", "carn"), ("apexs", "apex"), ("decomps", "decomp"),
)


def sx(x):
    return int(x * SCALE)


def sy(y):
    return int(y * SCALE) + HUD_H


def lerp_color(c1, c2, t):
    return (
        int(c1[0] + (c2[0] - c1[0]) * t),
        int(c1[1] + (c2[1] - c1[1]) * t),
        int(c1[2] + (c2[2] - c1[2]) * t)
    )


IS_WASM = sys.platform == "emscripten"

class GUI:
    def __init__(self):
        pygame.init()
        pygame.display.set_caption("Ecosystem Simulator")
        self.screen = pygame.display.set_mode((WIN_W, WIN_H + HUD_H))
        self.clock = pygame.time.Clock()
        self.font = pygame.font.SysFont("consolas,menlo,monospace", 14)

        # 加算合成レイヤー(グロー/レーザー/パーティクルの光)
        self.glow_layer = pygame.Surface((WIN_W, WIN_H), pygame.SRCALPHA)
        # 通常合成レイヤー(尻尾のフェード)
        self.trail_layer = pygame.Surface((WIN_W, WIN_H), pygame.SRCALPHA)
        self.vignette = self._make_vignette()

        self.world = World()
        self.trails = {}
        self.flash = {}
        self.particles = []
        self.plankton = [
            {
                "x": random.uniform(0, WIN_W),
                "y": random.uniform(0, WIN_H),
                "layer": layer,
                "vx": layer * random.uniform(0.15, 0.4),
            }
            for _ in range(40 if IS_WASM else 90)
            for layer in [random.randint(1, 3)]
        ]

        self.paused = False
        self.steps_per_frame = 1
        self.show_trails = False
        self.show_glow = not IS_WASM
        self.tick = 0

        self.hist = {k: [] for k in
                     ["plants", "herbs", "carns", "apexs", "spores",
                      "decomps", "garbages", "altruism", "immunity", "speed", "flock"]}

    # ------------------------------------------------------------------
    def _make_vignette(self):
        if IS_WASM:
            return pygame.Surface((1, 1), pygame.SRCALPHA)
        surf = pygame.Surface((WIN_W, WIN_H), pygame.SRCALPHA)
        cx, cy = WIN_W / 2, WIN_H / 2
        max_d = math.hypot(cx, cy)
        step = 6
        for r in range(int(max_d), 0, -step):
            t = r / max_d
            alpha = int(90 * max(0.0, t - 0.55) / 0.45) if t > 0.55 else 0
            if alpha > 0:
                gfx.filled_circle(surf, int(cx), int(cy), r, (0, 0, 5, alpha))
        return surf

    # ------------------------------------------------------------------
    def handle_events(self):
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.quit()
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    self.quit()
                elif event.key == pygame.K_SPACE:
                    self.paused = not self.paused
                elif event.key == pygame.K_UP:
                    self.steps_per_frame = min(self.steps_per_frame + 1, 20)
                elif event.key == pygame.K_DOWN:
                    self.steps_per_frame = max(self.steps_per_frame - 1, 1)
                elif event.key == pygame.K_t:
                    self.show_trails = not self.show_trails
                elif event.key == pygame.K_l:
                    self.show_glow = not self.show_glow
                elif event.key == pygame.K_r:
                    self.world = World()
                    self.trails.clear()
                    self.flash.clear()
                    self.particles.clear()
                    self.tick = 0
                elif event.key == pygame.K_g:
                    self.save_plot()

    def quit(self):
        pygame.quit()
        sys.exit(0)

    # ------------------------------------------------------------------
    def spawn_particles(self, x, y, color, count=8, speed=1.5):
        for _ in range(count):
            if len(self.particles) >= MAX_PARTICLES:
                self.particles.pop(0)
            ang = random.uniform(0, math.tau)
            spd = random.uniform(0.3, 1.0) * speed
            self.particles.append({
                "x": x, "y": y,
                "vx": math.cos(ang) * spd, "vy": math.sin(ang) * spd,
                "life": 1.0, "color": color,
            })

    def step_sim(self):
        for _ in range(self.steps_per_frame):
            self._one_step()

    def _one_step(self):
        w = self.world
        watch = list(w.herbs) + list(w.carns) + list(w.apexs) + list(w.decomps)
        prev_energy = {ent: ent.energy for ent in watch}

        w.step()
        self.tick += 1

        for ent in watch:
            if not ent.alive:
                color = (COLORS["herb_infected"] if isinstance(ent, Herbivore) and ent.infected
                         else COLORS["herb"] if isinstance(ent, Herbivore)
                         else COLORS["carn"] if isinstance(ent, Carnivore)
                         else COLORS["apex"] if isinstance(ent, ApexPredator)
                         else COLORS["decomp"])
                self.spawn_particles(ent.x, ent.y, color, count=10, speed=1.8)
            elif ent.energy > prev_energy[ent] + 0.4:
                self.flash[id(ent)] = 1.0
                if isinstance(ent, Herbivore):
                    self.spawn_particles(ent.x, ent.y, COLORS["plant"], count=3, speed=0.6)

        self.update_trails()
        if self.tick % 50 == 0:
            self.record_history()

    def update_trails(self):
        live_ids = set()
        for attr, _ in TRAIL_SPECIES:
            for e in getattr(self.world, attr):
                eid = id(e)
                live_ids.add(eid)
                dq = self.trails.get(eid)
                if dq is None:
                    dq = deque(maxlen=TRAIL_LEN)
                    self.trails[eid] = dq
                elif len(dq) > 0:
                    # id()が別の個体に再利用された場合（突然大きくワープした場合）は履歴をリセット
                    lx, ly = dq[-1]
                    if (e.x - lx)**2 + (e.y - ly)**2 > 400:
                        dq.clear()
                dq.append((e.x, e.y))
        # 死んだ個体の履歴は速やかに削除
        for eid in list(self.trails.keys()):
            if eid not in live_ids:
                del self.trails[eid]

    def record_history(self):
        w = self.world
        self.hist["plants"].append(len(w.plants))
        self.hist["herbs"].append(len(w.herbs))
        self.hist["carns"].append(len(w.carns))
        self.hist["apexs"].append(len(w.apexs))
        self.hist["spores"].append(len(w.spores))
        self.hist["decomps"].append(len(w.decomps))
        self.hist["garbages"].append(len(w.garbages))
        if w.herbs:
            n = len(w.herbs)
            self.hist["altruism"].append(sum(h.altruism for h in w.herbs) / n)
            self.hist["immunity"].append(sum(h.immunity for h in w.herbs) / n)
            self.hist["speed"].append(sum(h.speed_limit for h in w.herbs) / n)
            self.hist["flock"].append(sum(h.gregariousness for h in w.herbs) / n)

    def save_plot(self):
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt

            fig, ax1 = plt.subplots(figsize=(12, 6))
            ax1.plot(self.hist["plants"], label="Plants", color="green")
            ax1.plot(self.hist["herbs"], label="Herbivores", color="cyan")
            ax1.plot(self.hist["carns"], label="Carnivores", color="hotpink")
            ax1.plot(self.hist["apexs"], label="Apex", color="gold")
            ax1.plot(self.hist["decomps"], label="Decomposers", color="lime")
            ax2 = ax1.twinx()
            ax2.plot(self.hist["altruism"], label="Avg Altruism", color="blue")
            ax2.plot(self.hist["immunity"], label="Avg Immunity", color="darkblue")
            ax2.plot(self.hist["speed"], label="Avg Speed", color="orange", linestyle="--")
            ax2.plot(self.hist["flock"], label="Avg Flocking", color="violet", linestyle=":")
            ax1.set_ylabel("Population Count")
            ax2.set_ylabel("Genetics")
            ax1.legend(loc="upper left")
            ax2.legend(loc="upper right")
            ax1.grid(True, alpha=0.3)
            plt.tight_layout()
            plt.savefig("ecosystem_plot_evolution.png")
            plt.close(fig)
            print("Saved ecosystem_plot_evolution.png")
        except ImportError:
            print("Matplotlib is not installed. Plotting skipped.")

    # ------------------------------------------------------------------
    def update_particles(self):
        alive = []
        for p in self.particles:
            p["x"] += p["vx"]; p["y"] += p["vy"]
            p["vx"] *= 0.94; p["vy"] *= 0.94
            p["life"] -= 0.045
            if p["life"] > 0:
                alive.append(p)
        self.particles = alive

    # ------------------------------------------------------------------
    def draw_background(self):
        # 昼夜サイクル(tick基準なのでポーズ中は止まる)
        cycle = (math.sin(self.tick * 0.004) + 1.0) / 2.0
        top = lerp_color((3, 6, 16), (10, 20, 45), cycle)
        bot = lerp_color((1, 2, 6), (4, 10, 22), cycle)
        
        if IS_WASM:
            # WASM(ブラウザ版)はグラデーション描画が重すぎるので単色ベタ塗りで軽量化
            mid = lerp_color(top, bot, 0.5)
            self.screen.fill(mid, (0, HUD_H, WIN_W, WIN_H))
        else:
            h = WIN_H
            band = 8
            for yy in range(0, h, band):
                t = yy / h
                col = lerp_color(top, bot, t)
                pygame.draw.rect(self.screen, col, (0, HUD_H + yy, WIN_W, band))

        if not IS_WASM:
            for pk in self.plankton:
                pk["x"] += pk["vx"]
                if pk["x"] > WIN_W:
                    pk["x"] = 0
                base = 20 + pk["layer"] * 15
                col = (int(base * 0.5), int(base * 1.2 * cycle + 10), int(base * 1.8 * cycle + 15))
                self.screen.set_at((int(pk["x"]), HUD_H + int(pk["y"])), col)

    def draw_plants(self, t):
        for i, p in enumerate(self.world.plants):
            pulse = (math.sin(t * 0.02 + i) + 1.0) / 2.0
            rot = t * 0.03 + i
            r = 3 + pulse * 2.0
            cx, cy = sx(p.x), sy(p.y)
            if self.show_glow:
                gfx.filled_circle(self.glow_layer, cx, cy, int(r * 2.2), (*COLORS["plant"], 60))
            for k in range(2):
                ang = rot + k * math.pi / 2
                x1 = cx + math.cos(ang) * r * SCALE * 0.35
                y1 = cy + math.sin(ang) * r * SCALE * 0.35
                x2 = cx - math.cos(ang) * r * SCALE * 0.35
                y2 = cy - math.sin(ang) * r * SCALE * 0.35
                pygame.draw.line(self.screen, (150, 255, 150), (x1, y1), (x2, y2), 2)
            gfx.filled_circle(self.screen, cx, cy, 2, COLORS["white"])
            gfx.aacircle(self.screen, cx, cy, 2, COLORS["white"])

    def draw_trails(self):
        self.trail_layer.fill((0, 0, 0, 0))
        for attr, colkey in TRAIL_SPECIES:
            base = COLORS[colkey]
            for e in getattr(self.world, attr):
                dq = self.trails.get(id(e))
                if not dq or len(dq) < 2:
                    continue
                n = len(dq)
                pts = list(dq)
                for i in range(n - 1):
                    a1 = int(200 * (i / n))
                    p1 = (sx(pts[i][0]), sy(pts[i][1]))
                    p2 = (sx(pts[i + 1][0]), sy(pts[i + 1][1]))
                    pygame.draw.line(self.trail_layer, (*base, a1), p1, p2,
                                      max(1, int(3 * (i / n))))
        self.screen.blit(self.trail_layer, (0, HUD_H))

    def draw_entity(self, e, color, radius, infected=False):
        cx, cy = sx(e.x), sy(e.y)
        col = COLORS["herb_infected"] if infected else color
        
        # 長生きした個体は「ベテラン」として色が変わる (ESP32版のロジックを踏襲)
        age = getattr(e, 'age', 0)
        vet_t = min(1.0, age / 5000.0)
        if not infected and vet_t > 0 and color in VET_COLORS:
            col = lerp_color(col, VET_COLORS[color], vet_t)

        if self.show_glow:
            gfx.filled_circle(self.glow_layer, cx, cy, int(radius * SCALE * 0.9), (*col, 70))
        
        fl = self.flash.get(id(e), 0.0)
        draw_col = lerp_color(col, COLORS["white"], fl) if fl > 0 else col
        
        vx = getattr(e, 'vx', 0.0)
        vy = getattr(e, 'vy', 0.0)
        speed = math.hypot(vx, vy)
        
        # リッチな尻尾（うねりアニメーション＆フェード）を描画
        dq = self.trails.get(id(e))
        if dq and len(dq) > 1:
            pts = list(dq)
            n = len(pts)
            # 頭はすべて丸なので、尻尾もそれに合わせた自然な太さに
            tail_max_r = radius * 0.95
            
            # 動きが速い時に尻尾が点線にならないよう、点と点の間を補間（極限まで滑らかに）
            dense_pts = []
            for i in range(n - 1):
                p1, p2 = pts[i], pts[i+1]
                dist = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
                steps = 1 if IS_WASM else max(1, int(dist * SCALE / 1.5)) # WASMなら補間をオフにして軽量化
                for j in range(steps):
                    t = j / steps
                    dense_pts.append((p1[0] + (p2[0] - p1[0]) * t, p1[1] + (p2[1] - p1[1]) * t))
            dense_pts.append(pts[-1])
            
            m = len(dense_pts)
            for i in range(m):
                progress = i / m
                r = max(1.0, tail_max_r * progress)
                
                # 先端に向かって背景色(深海ブルー)に溶け込むグラデーション
                bg_col = (10, 15, 30)
                tail_col = lerp_color(bg_col, draw_col, progress)
                
                px, py = sx(dense_pts[i][0]), sy(dense_pts[i][1])
                
                # 泳ぎのうねり（速度がある場合のみ）
                if speed > 0.05:
                    ang = math.atan2(vy, vx) + math.pi / 2
                    # 元の履歴インデックススケールに合わせる
                    wave = math.sin(self.tick * 0.3 - (progress * n) * 0.5) * (r * 0.7)
                    px += int(math.cos(ang) * wave)
                    py += int(math.sin(ang) * wave)

                gfx.filled_circle(self.screen, px, py, int(r), tail_col)
                
        # 頭（本体）を描画
        gfx.filled_circle(self.screen, cx, cy, radius, draw_col)
        gfx.aacircle(self.screen, cx, cy, radius, draw_col)
        
        # リッチ感を追加（進行方向を向くハイライト/コア）
        core_r = max(1, int(radius * 0.4))
        core_offset = 1.2
        if speed > 0:
            gfx.filled_circle(self.screen, cx + int((vx/speed)*core_offset), cy + int((vy/speed)*core_offset), core_r, (255, 255, 255))
        else:
            gfx.filled_circle(self.screen, cx, cy, core_r, (255, 255, 255))
        
        if fl > 0:
            self.flash[id(e)] = max(0.0, fl - 0.12)

    # ------------------------------------------------------------------
    def draw(self):
        self.update_particles()
        self.glow_layer.fill((0, 0, 0, 0))

        self.draw_background()

        t = self.tick
        self.draw_plants(t)

        for s in self.world.spores:
            cx, cy = sx(s.x), sy(s.y)
            pulse = (math.sin(t * 0.05 + cx) + 1.0) / 2.0
            r = 2 + int(pulse * 1.5)
            if self.show_glow:
                gfx.filled_circle(self.glow_layer, cx, cy, r * 2, (*COLORS["spore"], 70))
            gfx.filled_circle(self.screen, cx, cy, r, (255, 130, 255))

        for g in self.world.garbages:
            gx, gy = sx(g.x), sy(g.y)
            # 死亡場所（Garbage）を大きな「☓」マークで強調して分解者の目標をわかりやすく
            col = (200, 100, 100) # 少し赤みがかった死骸（骨）のような色
            pygame.draw.line(self.screen, col, (gx - 6, gy - 6), (gx + 6, gy + 6), 2)
            pygame.draw.line(self.screen, col, (gx + 6, gy - 6), (gx - 6, gy + 6), 2)

        for d in self.world.decomps:
            self.draw_entity(d, COLORS["decomp"], RADIUS[Decomposer])
        for h in self.world.herbs:
            self.draw_entity(h, COLORS["herb"], RADIUS[Herbivore], infected=h.infected)
        for c in self.world.carns:
            self.draw_entity(c, COLORS["carn"], RADIUS[Carnivore])
        for a in self.world.apexs:
            self.draw_entity(a, COLORS["apex"], RADIUS[ApexPredator])

        for p in self.particles:
            cx, cy = sx(p["x"]), sy(p["y"])
            a = int(255 * max(0.0, p["life"]))
            gfx.filled_circle(self.glow_layer, cx, cy, 2, (*p["color"], a))

        if self.show_glow:
            self.screen.blit(self.glow_layer, (0, HUD_H), special_flags=pygame.BLEND_RGBA_ADD)

        self.screen.blit(self.vignette, (0, HUD_H))
        self.draw_hud()
        pygame.display.flip()

    def draw_hud(self):
        screen = self.screen
        screen.fill((10, 10, 16), (0, 0, WIN_W, HUD_H))
        w = self.world
        fps = self.clock.get_fps()
        status = "PAUSED" if self.paused else f"x{self.steps_per_frame}"
        text = (f"Plant:{len(w.plants):3d} Herb:{len(w.herbs):3d} "
                f"Carn:{len(w.carns):2d} Apex:{len(w.apexs)} "
                f"Decomp:{len(w.decomps):2d} Spore:{len(w.spores):2d} "
                f"| tick:{self.tick:6d} | {status} | {fps:4.0f}fps")
        surf = self.font.render(text, True, COLORS["white"])
        screen.blit(surf, (6, 6))

    # ------------------------------------------------------------------
    async def run(self):
        while True:
            self.handle_events()
            if not self.paused:
                self.step_sim()
            self.draw()
            self.clock.tick(FPS)
            await asyncio.sleep(0)


if __name__ == "__main__":
    gui = GUI()
    asyncio.run(gui.run())
