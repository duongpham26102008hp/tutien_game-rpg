# Tu Tiên - Prototype

Game tu tiên 2D cuộn ngang làm bằng Python + Pygame, chạy được trên trình duyệt nhờ pygbag.

## Điều khiển
- A/D hoặc ← →: di chuyển
- W / Space / ↑: nhảy (2 lần)
- Shift hoặc K: lướt
- J: chém
- Giữ M: tu luyện
- E: nói chuyện với NPC

## Chạy trên máy (tùy chọn)
```
pip install pygame-ce
python main.py
```

## Sprite nhân vật
Đặt các dải khung hình nằm ngang (PNG nền trong suốt, nhân vật quay phải) vào `assets/player/`:
`idle.png`, `walk.png`, `slash.png`, `jump.png`, `dash.png`.

## Giấy phép tài nguyên
Font DejaVu Sans (assets/fonts) theo giấy phép trong `assets/fonts/LICENSE-DejaVu.txt`.
