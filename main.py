"""
TU TIÊN - Prototype game cuộn ngang (Pygame)

Chạy trên máy:  pip install pygame-ce   rồi   python main.py
Chạy trên web :  đẩy lên GitHub, workflow trong .github/workflows sẽ build bằng pygbag

Điều khiển:
  A / D hoặc ← →  : Di chuyển
  W / Space / ↑   : Nhảy (nhảy được 2 lần)
  Shift hoặc K    : Lướt (tốn 10 Linh Lực)
  J               : Chém
  Giữ M           : Tu luyện (đứng yên trên mặt đất) -> tăng Tu Vi
  E               : Nói chuyện với NPC / tiếp tục hội thoại
  Esc             : Thoát

Sprite: nếu có file trong assets/player/ (idle.png, walk.png, slash.png,
jump.png, dash.png - mỗi file là 1 dải khung hình nằm ngang, nền trong suốt,
nhân vật quay sang PHẢI) thì game sẽ dùng sprite, nếu không sẽ vẽ hình tạm.
"""
import asyncio
import math
import os
import random
import sys

import pygame

# ----------------------------------------------------------------------------
# Hằng số
# ----------------------------------------------------------------------------
W, H = 960, 540
FPS = 60
WORLD_W = 6400
GROUND_Y = 440
GRAVITY = 0.6
SAFE_END = 1400  # hết khu an toàn, quái không vào được phía trước mốc này
try:
    BASE = os.path.dirname(os.path.abspath(__file__))
except NameError:  # một số môi trường web không có __file__
    BASE = os.getcwd()
IS_WEB = sys.platform == "emscripten"


REALMS = ["Phàm Nhân", "Luyện Khí", "Trúc Cơ", "Kim Đan", "Nguyên Anh", "Hóa Thần"]

# Số khung hình của mỗi dải sprite (tên file -> số khung)
PLAYER_ANIMS = {"idle": 4, "walk": 6, "slash": 4, "jump": 4, "dash": 4}
PLAYER_DRAW_H = 84  # chiều cao sprite khi vẽ lên màn hình


def make_font(size, bold=False):
    """Dùng font đi kèm game (có tiếng Việt, chạy được cả trên web)."""
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    path = os.path.join(BASE, "assets", "fonts", name)
    if os.path.exists(path):
        return pygame.font.Font(path, size)
    return pygame.font.SysFont("arial,segoeui,tahoma,dejavusans,notosans", size, bold=bold)


def load_player_anims():
    """Đọc sprite nếu có. Trả về dict: tên -> (list_phải, list_trái)."""
    anims = {}
    for name, n in PLAYER_ANIMS.items():
        path = os.path.join(BASE, "assets", "player", name + ".png")
        if not os.path.exists(path):
            continue
        sheet = pygame.image.load(path).convert_alpha()
        fw = sheet.get_width() // n
        fh = sheet.get_height()
        scale = PLAYER_DRAW_H / fh
        right, left = [], []
        for i in range(n):
            frame = sheet.subsurface((i * fw, 0, fw, fh))
            frame = pygame.transform.scale(frame, (int(fw * scale), PLAYER_DRAW_H))
            right.append(frame)
            left.append(pygame.transform.flip(frame, True, False))
        anims[name] = (right, left)
    return anims


# ----------------------------------------------------------------------------
# Thế giới
# ----------------------------------------------------------------------------
class Level:
    def __init__(self):
        # (rect, one_way)  one_way = đứng lên được, nhảy xuyên từ dưới lên
        self.platforms = [(pygame.Rect(0, GROUND_Y, WORLD_W, 400), False)]
        floating = [
            (900, 350, 200), (1250, 300, 160), (1900, 340, 200), (2300, 290, 180),
            (2700, 350, 160), (3100, 310, 220), (3600, 280, 180), (4000, 340, 200),
            (4500, 300, 200), (5000, 330, 220), (5500, 290, 180),
        ]
        for x, y, w in floating:
            self.platforms.append((pygame.Rect(x, y, w, 18), True))

        rng = random.Random(7)
        self.decor = []  # (x, kind, size)
        x = 60
        while x < WORLD_W:
            x += rng.randint(160, 420)
            if 250 < x < 720 or abs(x - SAFE_END) < 60:
                continue
            kind = rng.choice(["tree", "tree", "bamboo", "rock"])
            self.decor.append((x, kind, rng.randint(60, 120)))


class Body:
    def __init__(self, x, y, w, h):
        self.rect = pygame.Rect(x, y, w, h)
        self.px, self.py = float(x), float(y)
        self.vx = self.vy = 0.0
        self.on_ground = False

    def physics(self, platforms):
        self.vy = min(self.vy + GRAVITY, 14.0)

        # --- trục X ---
        self.px += self.vx
        self.rect.x = round(self.px)
        for r, one_way in platforms:
            if one_way or not self.rect.colliderect(r):
                continue
            if self.vx > 0:
                self.rect.right = r.left
            elif self.vx < 0:
                self.rect.left = r.right
            self.px = float(self.rect.x)
        if self.rect.left < 0:
            self.rect.left = 0
            self.px = 0.0
        if self.rect.right > WORLD_W:
            self.rect.right = WORLD_W
            self.px = float(self.rect.x)

        # --- trục Y ---
        prev_bottom = self.rect.bottom
        self.py += self.vy
        self.rect.y = round(self.py)
        self.on_ground = False
        for r, one_way in platforms:
            if not self.rect.colliderect(r):
                continue
            if self.vy >= 0 and prev_bottom <= r.top + 2:
                self.rect.bottom = r.top
                self.vy = 0.0
                self.on_ground = True
            elif self.vy < 0 and not one_way:
                self.rect.top = r.bottom
                self.vy = 0.0
            self.py = float(self.rect.y)


# ----------------------------------------------------------------------------
# Người chơi
# ----------------------------------------------------------------------------
class Player(Body):
    def __init__(self, x, y):
        super().__init__(x, y, 34, 68)
        self.face = 1
        self.max_hp, self.hp = 100, 100
        self.max_mp, self.mp = 50, 50.0
        self.tuvi = 0.0
        self.realm = 0
        self.jumps = 2
        self.atk_t = self.atk_cd = 0
        self.hit_done = True
        self.dash_t = self.dash_cd = 0
        self.inv = 0
        self.kb = 0
        self.meditating = False
        self.tick = 0
        self.anims = load_player_anims()

    @property
    def tuvi_max(self):
        return 100 * (self.realm + 1)

    def jump(self):
        if self.jumps > 0 and self.kb == 0:
            self.vy = -12.5
            self.jumps -= 1

    def attack(self):
        if self.atk_cd == 0 and self.dash_t == 0 and self.kb == 0:
            self.atk_t, self.atk_cd = 16, 24
            self.hit_done = False

    def dash(self):
        if self.dash_cd == 0 and self.mp >= 10 and self.kb == 0:
            self.mp -= 10
            self.dash_t, self.dash_cd = 9, 40
            self.inv = max(self.inv, 12)

    def attack_rect(self):
        w = 80
        x = self.rect.right if self.face > 0 else self.rect.left - w
        return pygame.Rect(x, self.rect.y - 4, w, self.rect.h + 8)

    def hurt(self, dmg, from_x):
        if self.inv > 0:
            return False
        self.hp -= dmg
        self.inv = 50
        self.kb = 12
        self.vx = 6 if self.rect.centerx >= from_x else -6
        self.vy = -6
        return True

    def update(self, keys):
        self.tick += 1
        self.meditating = False
        for name in ("atk_cd", "dash_cd", "inv"):
            setattr(self, name, max(0, getattr(self, name) - 1))
        if self.atk_t > 0:
            self.atk_t -= 1
        if self.on_ground and self.vy >= 0:
            self.jumps = 2

        left = keys[pygame.K_a] or keys[pygame.K_LEFT]
        right = keys[pygame.K_d] or keys[pygame.K_RIGHT]
        move = int(bool(right)) - int(bool(left))

        if self.kb > 0:
            self.kb -= 1
            self.vx *= 0.9
        elif self.dash_t > 0:
            self.dash_t -= 1
            self.vx = self.face * 15
            self.vy = -GRAVITY  # không rơi khi lướt
        else:
            if move != 0:
                self.vx = move * 5
                self.face = move
            else:
                self.vx = 0
            if keys[pygame.K_m] and self.on_ground and move == 0 and self.atk_t == 0:
                self.meditating = True
                self.tuvi += 0.12
                self.mp = min(self.max_mp, self.mp + 0.25)
        self.mp = min(self.max_mp, self.mp + 0.04)

    # ---- vẽ ----
    def anim_state(self):
        if self.atk_t > 0:
            return "slash"
        if self.dash_t > 0:
            return "dash"
        if not self.on_ground:
            return "jump"
        if abs(self.vx) > 0.5:
            return "walk"
        return "idle"

    def draw(self, surf, cam):
        if self.inv > 0 and self.kb == 0 and (self.inv // 4) % 2 == 0:
            return  # nhấp nháy khi vừa bị đánh
        r = self.rect.move(-cam, 0)
        state = self.anim_state()
        if state in self.anims:
            frames = self.anims[state][0 if self.face > 0 else 1]
            if state == "slash":
                idx = min(len(frames) - 1, (16 - self.atk_t) * len(frames) // 16)
            else:
                idx = (self.tick // 6) % len(frames)
            img = frames[idx]
            surf.blit(img, img.get_rect(midbottom=r.midbottom))
        else:
            self.draw_placeholder(surf, r)
        if self.atk_t > 0:
            self.draw_slash(surf, cam)
        if self.meditating:
            pulse = 30 + 6 * math.sin(self.tick * 0.15)
            aura = pygame.Surface((120, 120), pygame.SRCALPHA)
            pygame.draw.circle(aura, (120, 200, 255, 70), (60, 60), int(pulse))
            pygame.draw.circle(aura, (180, 230, 255, 120), (60, 60), int(pulse), 3)
            surf.blit(aura, aura.get_rect(center=r.center))

    def draw_placeholder(self, surf, r):
        d = self.face
        pygame.draw.rect(surf, (45, 45, 55), (r.x + 6, r.y + 42, 22, 26))            # quần
        pygame.draw.rect(surf, (105, 112, 130), (r.x + 4, r.y + 18, 26, 28), border_radius=4)  # áo
        pygame.draw.circle(surf, (232, 200, 170), (r.centerx, r.y + 11), 10)          # đầu
        pygame.draw.rect(surf, (25, 20, 28), (r.centerx - 11, r.y, 22, 8), border_radius=4)  # tóc
        hand = (r.centerx + 14 * d, r.y + 34)
        tip = (hand[0] + 26 * d, hand[1] - 22) if self.atk_t == 0 else (hand[0] + 34 * d, hand[1])
        pygame.draw.line(surf, (200, 210, 225), hand, tip, 3)                          # kiếm

    def draw_slash(self, surf, cam):
        box = self.attack_rect().move(-cam, 0)
        progress = 1 - self.atk_t / 16
        ang = (-1.1, 1.1) if self.face > 0 else (math.pi - 1.1, math.pi + 1.1)
        arc_rect = box.inflate(40, 40)
        arc_rect.centerx += 10 * self.face
        pygame.draw.arc(surf, (210, 235, 255), arc_rect, ang[0], ang[1], max(2, int(8 * (1 - progress))))


# ----------------------------------------------------------------------------
# Quái
# ----------------------------------------------------------------------------
class Monster(Body):
    def __init__(self, x):
        super().__init__(x, GROUND_Y - 46, 76, 46)
        self.home = x
        self.max_hp = self.hp = 40
        self.face = 1
        self.dead_t = self.kb = self.flash = self.hit_cd = 0
        self.tick = random.randint(0, 100)

    def hit(self, dmg, direction):
        self.hp -= dmg
        self.kb, self.flash = 10, 8
        self.vx, self.vy = direction * 7, -5
        return self.hp <= 0

    def update(self, player):
        self.tick += 1
        if self.dead_t > 0:
            self.dead_t -= 1
            if self.dead_t == 0:  # hồi sinh
                self.hp = self.max_hp
                self.rect.x, self.rect.y = self.home, GROUND_Y - 120
                self.px, self.py = float(self.rect.x), float(self.rect.y)
                self.vx = self.vy = 0.0
            return
        self.flash = max(0, self.flash - 1)
        self.hit_cd = max(0, self.hit_cd - 1)
        if self.kb > 0:
            self.kb -= 1
            self.vx *= 0.9
        else:
            dx = player.rect.centerx - self.rect.centerx
            dy = abs(player.rect.centery - self.rect.centery)
            if abs(dx) < 380 and dy < 160 and player.rect.x > SAFE_END:
                self.face = 1 if dx > 0 else -1
                self.vx = self.face * 2.6
            else:
                if self.rect.centerx > self.home + 140:
                    self.face = -1
                elif self.rect.centerx < self.home - 140:
                    self.face = 1
                self.vx = self.face * 1.0

    def keep_out_of_safe_zone(self):
        if self.rect.left < SAFE_END:
            self.rect.left = SAFE_END
            self.px = float(self.rect.x)

    def draw(self, surf, cam):
        if self.dead_t > 0:
            return
        r = self.rect.move(-cam, 0)
        body = (200, 80, 80) if self.flash else (48, 44, 56)
        bob = int(2 * math.sin(self.tick * 0.2))
        pygame.draw.ellipse(surf, body, (r.x, r.y + 8 + bob, r.w, r.h - 8))
        for i in range(5):  # lông gai
            sx = r.x + 10 + i * 13
            pygame.draw.polygon(surf, (150, 150, 165), [(sx, r.y + 12 + bob), (sx + 6, r.y - 4 + bob), (sx + 12, r.y + 12 + bob)])
        eye_x = r.centerx + 22 * self.face
        pygame.draw.circle(surf, (255, 50, 60), (eye_x, r.y + 20 + bob), 4)
        pygame.draw.rect(surf, (35, 30, 40), (r.x + 8, r.bottom - 8, 10, 8))
        pygame.draw.rect(surf, (35, 30, 40), (r.right - 18, r.bottom - 8, 10, 8))
        if self.hp < self.max_hp:
            pygame.draw.rect(surf, (60, 20, 20), (r.x, r.y - 14, r.w, 6))
            pygame.draw.rect(surf, (210, 60, 60), (r.x, r.y - 14, int(r.w * self.hp / self.max_hp), 6))


# ----------------------------------------------------------------------------
# Game
# ----------------------------------------------------------------------------
class Game:
    def __init__(self):
        pygame.init()
        if IS_WEB:
            self.screen = pygame.display.set_mode((W, H))
        else:
            self.screen = pygame.display.set_mode((W, H), pygame.SCALED | pygame.RESIZABLE)
        pygame.display.set_caption("Tu Tiên - Prototype")
        self.clock = pygame.time.Clock()
        self.f_s, self.f_m, self.f_l = make_font(14), make_font(18), make_font(26, True)

        self.level = Level()
        self.player = Player(200, GROUND_Y - 70)
        self.monsters = [Monster(x) for x in (1800, 2400, 3000, 3800, 4600, 5400)]
        self.npc = pygame.Rect(560, GROUND_Y - 70, 36, 70)
        self.quest = {"state": 0, "kills": 0, "need": 3}
        self.dialog = None
        self.toast = ("", 0)
        self.tick = 0
        self.cam = 0

        self.sky = pygame.Surface((W, H))
        for y in range(H):
            t = y / H
            col = (int(18 + 80 * t), int(24 + 96 * t), int(48 + 100 * t))
            pygame.draw.line(self.sky, col, (0, y), (W, y))

    # ---- tiện ích ----
    def say(self, text, frames=150):
        self.toast = (text, frames)

    def text(self, s, font, color, pos, anchor="topleft", shadow=True):
        img = font.render(s, True, color)
        rect = img.get_rect(**{anchor: pos})
        if shadow:
            self.screen.blit(font.render(s, True, (0, 0, 0)), rect.move(1, 1))
        self.screen.blit(img, rect)

    # ---- nhiệm vụ / hội thoại ----
    def near_npc(self):
        return abs(self.player.rect.centerx - self.npc.centerx) < 90

    def interact(self):
        if not self.near_npc():
            return
        q = self.quest
        name = "Đạo Nhân Vân Hạc"
        if q["state"] == 0:
            lines = [f"{name}: Thiếu hiệp, Dã Thú ngoài cổng đang quấy phá thôn.",
                     f"{name}: Hãy hạ {q['need']} con Dã Thú, ta sẽ ban thưởng Tu Vi."]
            tag = "accept"
        elif q["state"] == 1 and q["kills"] >= q["need"]:
            lines = [f"{name}: Giỏi lắm! Đây là phần thưởng của ngươi."]
            tag = "reward"
        elif q["state"] == 1:
            lines = [f"{name}: Dã Thú vẫn còn ngoài kia, hãy cẩn thận."]
            tag = "remind"
        else:
            lines = [f"{name}: Cảm ơn thiếu hiệp. Hãy chăm chỉ tu luyện!"]
            tag = "thanks"
        self.dialog = {"lines": lines, "i": 0, "tag": tag}

    def advance_dialog(self):
        d = self.dialog
        d["i"] += 1
        if d["i"] < len(d["lines"]):
            return
        if d["tag"] == "accept":
            self.quest["state"] = 1
            self.say("Nhận nhiệm vụ: Hạ Dã Thú")
        elif d["tag"] == "reward":
            self.quest["state"] = 2
            self.player.tuvi += 60
            self.say("Hoàn thành nhiệm vụ! +60 Tu Vi")
        self.dialog = None

    # ---- cập nhật ----
    def update(self):
        self.tick += 1
        if self.toast[1] > 0:
            self.toast = (self.toast[0], self.toast[1] - 1)
        if self.dialog:
            return
        p = self.player
        p.update(pygame.key.get_pressed())
        p.physics(self.level.platforms)

        # đòn chém trúng quái
        if p.atk_t > 0 and not p.hit_done and p.atk_t <= 10:
            p.hit_done = True
            box = p.attack_rect()
            for m in self.monsters:
                if m.dead_t == 0 and box.colliderect(m.rect):
                    if m.hit(15, p.face):
                        m.dead_t = 480
                        p.tuvi += 20
                        self.say("+20 Tu Vi")
                        if self.quest["state"] == 1:
                            self.quest["kills"] += 1

        for m in self.monsters:
            m.update(p)
            if m.dead_t == 0:
                m.physics(self.level.platforms)
                m.keep_out_of_safe_zone()
                if m.hit_cd == 0 and m.rect.colliderect(p.rect):
                    if p.hurt(10, m.rect.centerx):
                        m.hit_cd = 40

        # đột phá cảnh giới
        if p.tuvi >= p.tuvi_max:
            if p.realm < len(REALMS) - 1:
                p.realm += 1
                p.tuvi = 0.0
                p.max_hp += 20
                p.max_mp += 10
                p.hp, p.mp = p.max_hp, float(p.max_mp)
                self.say(f"Đột phá! Cảnh giới mới: {REALMS[p.realm]}", 240)
            else:
                p.tuvi = p.tuvi_max

        # bại trận
        if p.hp <= 0:
            p.hp = p.max_hp
            p.tuvi = max(0.0, p.tuvi - 10)
            p.rect.x, p.rect.y = 200, GROUND_Y - 70
            p.px, p.py = float(p.rect.x), float(p.rect.y)
            p.vx = p.vy = 0.0
            self.say("Bạn đã bại trận... trở về thôn.", 200)

        self.cam = max(0, min(WORLD_W - W, p.rect.centerx - W // 2))

    # ---- vẽ ----
    def draw_background(self):
        self.screen.blit(self.sky, (0, 0))
        for factor, base, amp, color in ((0.15, 360, 120, (52, 70, 98)), (0.35, 410, 90, (38, 56, 80))):
            pts = [(0, H)]
            for x in range(0, W + 41, 40):
                wx = x + self.cam * factor
                y = base - amp * (0.5 + 0.5 * math.sin(wx * 0.006)) - 30 * math.sin(wx * 0.017)
                pts.append((x, y))
            pts.append((W + 40, H))
            pygame.draw.polygon(self.screen, color, pts)

    def draw_world(self):
        cam, s = self.cam, self.screen
        # trang trí
        for x, kind, size in self.level.decor:
            sx = x - cam
            if sx < -100 or sx > W + 100:
                continue
            if kind == "tree":
                pygame.draw.rect(s, (96, 66, 44), (sx - 6, GROUND_Y - size, 12, size))
                for dx, dy, rad in ((0, -size, 32), (-20, -size + 18, 24), (20, -size + 18, 24)):
                    pygame.draw.circle(s, (52, 130, 70), (sx + dx, GROUND_Y + dy), rad)
            elif kind == "bamboo":
                for i in range(3):
                    pygame.draw.rect(s, (100, 170, 90), (sx + i * 9, GROUND_Y - size - i * 8, 5, size + i * 8))
            else:
                pygame.draw.ellipse(s, (120, 124, 132), (sx - 28, GROUND_Y - 30, 56, 36))

        # nhà
        hx = 300 - cam
        pygame.draw.rect(s, (150, 110, 70), (hx, GROUND_Y - 90, 150, 90))
        pygame.draw.polygon(s, (140, 50, 50), [(hx - 15, GROUND_Y - 90), (hx + 75, GROUND_Y - 150), (hx + 165, GROUND_Y - 90)])
        pygame.draw.rect(s, (70, 45, 30), (hx + 60, GROUND_Y - 55, 30, 55))
        self.text("Thanh Thảo Cư", self.f_s, (240, 230, 200), (hx + 75, GROUND_Y - 165), "midbottom")

        # cổng ra vùng hoang dã
        gx = SAFE_END - cam
        for off in (-30, 30):
            pygame.draw.rect(s, (130, 40, 40), (gx + off - 8, GROUND_Y - 130, 16, 130))
        pygame.draw.rect(s, (130, 40, 40), (gx - 50, GROUND_Y - 140, 100, 14))
        self.text("Vùng Hoang Dã", self.f_s, (255, 220, 160), (gx, GROUND_Y - 150), "midbottom")

        # mặt đất và bục nhảy
        for r, one_way in self.level.platforms:
            rr = r.move(-cam, 0)
            if rr.right < 0 or rr.left > W:
                continue
            pygame.draw.rect(s, (110, 80, 55), rr)
            pygame.draw.rect(s, (70, 150, 80), (rr.x, rr.y, rr.w, 8))

        # NPC
        n = self.npc.move(-cam, 0)
        pygame.draw.rect(s, (60, 160, 140), (n.x, n.y + 20, n.w, n.h - 20), border_radius=4)
        pygame.draw.circle(s, (232, 200, 170), (n.centerx, n.y + 12), 10)
        pygame.draw.polygon(s, (50, 50, 70), [(n.centerx - 14, n.y + 6), (n.centerx, n.y - 8), (n.centerx + 14, n.y + 6)])
        self.text("[Đạo Nhân] Vân Hạc", self.f_s, (130, 230, 190), (n.centerx, n.y - 28), "midbottom")
        q = self.quest
        if q["state"] == 0 or (q["state"] == 1 and q["kills"] >= q["need"]):
            bob = int(4 * math.sin(self.tick * 0.12))
            self.text("!", self.f_l, (255, 215, 60), (n.centerx, n.y - 40 + bob), "midbottom")
        if self.near_npc() and not self.dialog:
            self.text("[E] Nói chuyện", self.f_s, (255, 255, 255), (n.centerx, n.y - 64), "midbottom")

        for m in self.monsters:
            m.draw(s, cam)
        self.player.draw(s, cam)

    def draw_bar(self, x, y, w, ratio, color, label):
        pygame.draw.rect(self.screen, (20, 24, 34), (x, y, w, 16), border_radius=4)
        pygame.draw.rect(self.screen, color, (x, y, int(w * max(0, min(1, ratio))), 16), border_radius=4)
        self.text(label, self.f_s, (255, 255, 255), (x + w // 2, y + 8), "center")

    def draw_hud(self):
        p, q = self.player, self.quest
        panel = pygame.Surface((250, 150), pygame.SRCALPHA)
        pygame.draw.rect(panel, (10, 14, 24, 170), panel.get_rect(), border_radius=10)
        self.screen.blit(panel, (10, 10))
        self.text(f"{REALMS[p.realm]}", self.f_m, (255, 215, 120), (22, 16))
        self.draw_bar(22, 42, 226, p.hp / p.max_hp, (210, 60, 80), f"Máu {int(p.hp)}/{p.max_hp}")
        self.draw_bar(22, 64, 226, p.mp / p.max_mp, (50, 150, 230), f"Linh Lực {int(p.mp)}/{p.max_mp}")
        self.draw_bar(22, 86, 226, p.tuvi / p.tuvi_max, (60, 200, 170), f"Tu Vi {int(p.tuvi)}/{p.tuvi_max}")
        self.text("Nhiệm Vụ", self.f_m, (255, 215, 120), (22, 112))
        if q["state"] == 0:
            msg = "Tìm Đạo Nhân Vân Hạc (!) để nhận nhiệm vụ."
        elif q["state"] == 1 and q["kills"] < q["need"]:
            msg = f"Hạ Dã Thú: {q['kills']}/{q['need']}"
        elif q["state"] == 1:
            msg = "Quay về gặp Đạo Nhân Vân Hạc."
        else:
            msg = "Đã hoàn thành. Hãy tiếp tục tu luyện!"
        self.text(msg, self.f_s, (230, 230, 240), (22, 134))

        if p.rect.x < SAFE_END:
            self.text("Khu An Toàn · Linh Hồ Trại", self.f_l, (255, 230, 150), (W // 2, 10), "midtop")
            self.text("Vùng bảo hộ trung tâm", self.f_s, (200, 210, 220), (W // 2, 42), "midtop")
        else:
            self.text("Vùng Hoang Dã", self.f_l, (255, 150, 130), (W // 2, 10), "midtop")
            self.text("Nguy hiểm - có Dã Thú", self.f_s, (220, 200, 200), (W // 2, 42), "midtop")

        if self.toast[1] > 0:
            self.text(self.toast[0], self.f_l, (255, 255, 255), (W // 2, 100), "midtop")

        hint = "A/D: Di chuyển · W/Space: Nhảy · Shift: Lướt · J: Chém · Giữ M: Tu luyện · E: Nói chuyện"
        self.text(hint, self.f_s, (210, 215, 225), (W // 2, H - 10), "midbottom")

        if self.dialog:
            box = pygame.Surface((W - 160, 110), pygame.SRCALPHA)
            pygame.draw.rect(box, (10, 14, 24, 220), box.get_rect(), border_radius=12)
            self.screen.blit(box, (80, H - 160))
            line = self.dialog["lines"][self.dialog["i"]]
            self.text(line, self.f_m, (255, 255, 255), (100, H - 140))
            self.text("[E] Tiếp tục", self.f_s, (180, 190, 210), (W - 100, H - 62), "bottomright")

    def draw(self):
        self.draw_background()
        self.draw_world()
        self.draw_hud()

    # ---- vòng lặp chính ----
    async def run(self):
        while True:
            for e in pygame.event.get():
                if e.type == pygame.QUIT:
                    return
                if e.type != pygame.KEYDOWN:
                    continue
                if e.key == pygame.K_ESCAPE and not IS_WEB:
                    return
                if self.dialog:
                    if e.key in (pygame.K_e, pygame.K_RETURN, pygame.K_SPACE):
                        self.advance_dialog()
                    continue
                if e.key in (pygame.K_SPACE, pygame.K_w, pygame.K_UP):
                    self.player.jump()
                elif e.key == pygame.K_j:
                    self.player.attack()
                elif e.key in (pygame.K_LSHIFT, pygame.K_RSHIFT, pygame.K_k):
                    self.player.dash()
                elif e.key == pygame.K_e:
                    self.interact()
            self.update()
            self.draw()
            pygame.display.flip()
            self.clock.tick(FPS)
            await asyncio.sleep(0)  # bắt buộc cho pygbag (để 0)


async def main():
    await Game().run()


asyncio.run(main())
# Không thêm gì sau dòng này (đặc biệt là pygame.quit / sys.exit) - pygbag yêu cầu vậy.
